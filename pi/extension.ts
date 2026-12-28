// Native Pi (earendil-works/pi) package extension for ADR Kit.
//
// Pi installs this repository as a package (npm, git, or local path) and reads
// its skills, prompts and this extension. The extension registers the adr-kit
// MCP server and forwards Pi lifecycle events to the shared Python hook core.
// Every ADR decision is made by `hooks/adr-hook.py`; this module carries no
// ADR domain logic.
import { spawn, spawnSync } from "node:child_process"
import { existsSync } from "node:fs"
import { delimiter, dirname, join, resolve } from "node:path"
import { fileURLToPath } from "node:url"

type AnyRecord = Record<string, any>

type HookResult = {
  context: string
  denied: boolean
  reason: string
}

type HandlerContext = {
  cwd: string
  sessionManager?: { getSessionId?(): string }
}

type Handler = (event: AnyRecord, ctx: HandlerContext) => Promise<AnyRecord | void>

type ExtensionAPI = {
  on(event: string, handler: Handler): void
  registerMcpServer?(name: string, config: AnyRecord): void
  sendMessage?(message: AnyRecord, options?: AnyRecord): void
}

// Node.js replacement for Bun.which: search PATH, honouring PATHEXT on Windows.
function findExecutable(name: string): string | undefined {
  const hasExt = /\.[^\\/]+$/.test(name)
  const exts = process.platform === "win32" && !hasExt
    ? (process.env.PATHEXT || ".COM;.EXE;.BAT;.CMD").split(";").filter(Boolean)
    : [""]
  const dirs = (process.env.PATH || "").split(delimiter).filter(Boolean)
  for (const dir of dirs) {
    const base = join(dir, name)
    for (const ext of exts) {
      const candidate = base + ext
      try {
        if (existsSync(candidate)) return candidate
      } catch {
        // Ignore unreadable PATH entries and keep searching.
      }
    }
  }
  return undefined
}

const PACKAGE_ROOT = dirname(dirname(fileURLToPath(import.meta.url)))
const MAX_CONTEXT_CHARS = 4096
const MAX_INPUT_CHARS = 8192
const MAX_OUTPUT_CHARS = 16384
const MAX_EDIT_PATHS = 32
const DEFAULT_HOOK_TIMEOUT_MS = 2000
const PR_HOOK_TIMEOUT_MS = 5000
const CONTEXT_MESSAGE_TYPE = "adr-kit-context"
const SYSTEM_MARKER = "<adr-kit-instructions>"
const MCP_SERVER_NAME = "adr-kit"
// Pi tool names that write files. `ast_edit` rewrites code in place.
const WRITE_TOOLS: Record<string, string> = { edit: "Edit", write: "Write", ast_edit: "Edit" }
const SHELL_TOOL = "bash"
const NO_RESULT: HookResult = { context: "", denied: false, reason: "" }

const STATIC_INSTRUCTIONS = `${SYSTEM_MARKER}
ADR Kit is active in this Pi session. Use the adr-kit MCP tools to find the
governing Accepted ADRs before implementation and to judge diffs when asked;
read the linked Markdown ADR before treating a result as binding. ADR Kit
workflows are skills: invoke them as /skill:<name>, for example /skill:grill.
Hook context is advisory and fail-open; the pre-commit and CI judge are the
enforcement floor.
</adr-kit-instructions>`

// Child sessions may rebind this factory but share module state, so the latest
// context of a workspace's main session is kept here for subagent and
// compaction hooks, which only forward what they are given.
const lastContext = new Map<string, string>()

// A duplicate package load (the same root installed twice, or a session that
// re-imports the extension) must not register a second set of handlers: every
// hook would fire twice for one event. The guard lives on globalThis so it
// survives a fresh module instance inside the same Bun process.
const LOADED_ROOTS_KEY = "__adrKitPiLoadedRoots"

function claimRuntimeRoot(runtimeRoot: string): boolean {
  const registers = ((globalThis as AnyRecord)[LOADED_ROOTS_KEY] ??= {}) as Record<string, boolean>
  if (registers[runtimeRoot]) return false
  registers[runtimeRoot] = true
  return true
}

// ADR-044: an explicit ADR_KIT_ROOT wins; otherwise the package this module
// was installed with.
function findRuntimeRoot(): string | undefined {
  for (const candidate of [process.env.ADR_KIT_ROOT, PACKAGE_ROOT]) {
    if (!candidate) continue
    const root = resolve(candidate)
    if (
      existsSync(join(root, "bin", "adr-mcp")) &&
      existsSync(join(root, "hooks", "adr-hook.py")) &&
      existsSync(join(root, "skills"))
    ) return root
  }
  return undefined
}

// ADR-044's interpreter order: ADR_KIT_PYTHON, then the first of python3,
// python and, on Windows, py -3 that runs Python 3.10 or newer.
function resolvePython(): string[] {
  if (process.env.ADR_KIT_PYTHON) return [process.env.ADR_KIT_PYTHON]
  const candidates = [["python3"], ["python"]]
  if (process.platform === "win32") candidates.push(["py", "-3"])
  for (const [name, ...args] of candidates) {
    const executable = findExecutable(name)
    if (!executable) continue
    try {
      const probe = spawnSync(
        executable,
        [...args, "-c", "import sys; sys.exit(sys.version_info < (3, 10))"],
        { stdio: "ignore", timeout: 5000 },
      )
      if (probe.status === 0) return [executable, ...args]
    } catch {
      // Not runnable here; try the next candidate.
    }
  }
  return []
}

function bounded(value: unknown, limit: number): string {
  return typeof value === "string" ? value.slice(0, limit) : ""
}

function extractHookResult(raw: string): HookResult {
  for (const line of raw.split(/\r?\n/).filter(Boolean)) {
    try {
      const value = JSON.parse(line) as AnyRecord
      const specific = value.hookSpecificOutput && typeof value.hookSpecificOutput === "object"
        ? value.hookSpecificOutput
        : {}
      const context = bounded(specific.additionalContext, MAX_CONTEXT_CHARS)
      const denied = specific.permissionDecision === "deny"
      const reason = bounded(specific.permissionDecisionReason || context, MAX_CONTEXT_CHARS)
      return { context, denied, reason }
    } catch {
      // The shared hook is fail-open. Ignore malformed output and continue.
    }
  }
  return NO_RESULT
}

// The hook renders Claude Code's grill command; Pi exposes it as a skill.
function piCommands(context: string): string {
  return context
    .replaceAll("/adr-kit:grill", "/skill:grill")
    .replaceAll("$adr-kit:grill", "/skill:grill")
    .replaceAll("adr-kit:grill", "/skill:grill")
}

// Only the paths an edit touches go to the hook: a written file's content can
// exceed the hook's 64 KiB input bound, which would drop the whole event. One
// path is sent as `file_path`; several as apply_patch headers, the shape the
// hook core already reads for multi-file edits.
function editInput(input: AnyRecord): AnyRecord | undefined {
  const paths: string[] = []
  for (const value of [input.path, input.file_path, ...(Array.isArray(input.paths) ? input.paths : [])]) {
    if (typeof value === "string" && value && !paths.includes(value)) paths.push(value)
  }
  if (!paths.length) return undefined
  if (paths.length === 1) return { file_path: paths[0] }
  return {
    patchText: paths
      .slice(0, MAX_EDIT_PATHS)
      .map((path) => `*** Update File: ${path}`)
      .join("\n"),
  }
}

function sessionId(ctx: HandlerContext): string | undefined {
  try {
    return ctx.sessionManager?.getSessionId?.() || undefined
  } catch {
    return undefined
  }
}

function wrap(context: string): string {
  return `<adr-kit-context>\n${context}\n</adr-kit-context>`
}

export default function adrKitPiExtension(pi: ExtensionAPI): void {
  const runtimeRoot = findRuntimeRoot()
  if (!runtimeRoot) return
  if (!claimRuntimeRoot(runtimeRoot)) return
  // Skills resolve the engine as ${ADR_KIT_ROOT:-${CLAUDE_PLUGIN_ROOT}}; Pi
  // provides neither, and its shell tools inherit this process's environment.
  if (!process.env.ADR_KIT_ROOT) process.env.ADR_KIT_ROOT = runtimeRoot
  const hook = join(runtimeRoot, "hooks", "adr-hook.py")

  // ADR-050: the MCP server is registered from this extension so Pi does not
  // depend on a committed mcp.json with a Claude-only root variable.
  pi.registerMcpServer?.(MCP_SERVER_NAME, {
    command: (resolvePython()[0] || "python"),
    args: [join(runtimeRoot, "bin", "adr-mcp")],
    enabled: true,
  })

  let python: string[] | undefined

  async function runHook(
    cwd: string,
    event: string,
    session: string | undefined,
    payload: AnyRecord,
    timeoutMs: number,
  ): Promise<HookResult> {
    python ??= resolvePython()
    if (!python.length) return NO_RESULT
    let child
    try {
      child = spawn(python[0], [...python.slice(1), hook, "--client", "claude-code-cli", "--event", event], {
        cwd,
        stdio: ["pipe", "pipe", "ignore"],
        // The hook renders Claude-shaped output for this adapter, but the LLM
        // layers must run on Pi's own model (ADR-049, ADR-050).
        env: { ...process.env, ADR_KIT_HOST_CLIENT: "pi-cli" },
      })
    } catch {
      return NO_RESULT
    }

    // A hook that exits before reading its payload emits an asynchronous
    // EPIPE on stdin. Unhandled, that stream error terminates the Pi process.
    child.stdin?.on("error", () => {})

    let value = ""
    child.stdout?.setEncoding("utf8")
    child.stdout?.on("data", (chunk: string) => { value += chunk })
    const exited = new Promise<number>((resolveExit) => {
      let settled = false
      const done = (code: number) => {
        if (settled) return
        settled = true
        resolveExit(code)
      }
      child.on("error", () => done(-1))
      child.on("close", (code) => done(code ?? -1))
    })

    try {
      child.stdin?.write(JSON.stringify({ cwd, hook_event_name: event, session_id: session, ...payload }))
      child.stdin?.end()
    } catch {
      // The hook is fail-open; a broken pipe just yields no context.
    }

    // The deadline must resolve on its own: a hook that ignores SIGTERM, or a
    // descendant that keeps the pipe open, would otherwise outlive it.
    let timer: ReturnType<typeof setTimeout> | undefined
    const timedOut = new Promise<null>((resolveTimeout) => {
      timer = setTimeout(() => {
        // SIGTERM is not enough: a hook that ignores it must not hold the event.
        try { child.kill("SIGKILL") } catch { /* fail open */ }
        // Drop the pipes and unref the child so an abandoned hook cannot keep
        // this process alive after the handler has returned.
        try { child.stdout?.destroy() } catch { /* fail open */ }
        try { child.stdin?.destroy() } catch { /* fail open */ }
        try { child.unref() } catch { /* fail open */ }
        resolveTimeout(null)
      }, timeoutMs)
    })
    const result = await Promise.race([exited.then((code) => ({ code })), timedOut])
    clearTimeout(timer)
    if (result === null || result.code !== 0) return NO_RESULT
    const parsed = extractHookResult(value.slice(0, MAX_OUTPUT_CHARS))
    return { ...parsed, context: piCommands(parsed.context) }
  }

  // A fault in a handler must never surface: Pi treats a throwing tool_call
  // handler as a block, and every other moment here is advisory.
  function on(event: string, handler: Handler): void {
    pi.on(event, async (payload, ctx) => {
      try {
        return await handler(payload, ctx)
      } catch {
        return undefined
      }
    })
  }

  // Session context waits here until the first prompt, the first moment Pi
  // lets an extension add a message to the conversation.
  let pending = ""
  let subagentStarted = false

  on("session_start", async (_event, ctx) => {
    const result = await runHook(ctx.cwd, "SessionStart", sessionId(ctx), {}, DEFAULT_HOOK_TIMEOUT_MS)
    pending = result.context
  })

  on("before_agent_start", async (event, ctx) => {
    const parts: string[] = []
    if (subagentStarted) {
      const parent = lastContext.get(ctx.cwd)
      if (parent) {
        const result = await runHook(
          ctx.cwd,
          "SubagentStart",
          sessionId(ctx),
          { parent_context: parent },
          DEFAULT_HOOK_TIMEOUT_MS,
        )
        if (result.context) parts.push(result.context)
      }
    } else {
      if (pending) parts.push(pending)
      pending = ""
      const prompt = bounded(event.prompt, MAX_INPUT_CHARS)
      if (prompt.trim()) {
        const result = await runHook(
          ctx.cwd,
          "UserPromptSubmit",
          sessionId(ctx),
          { prompt },
          DEFAULT_HOOK_TIMEOUT_MS,
        )
        if (result.context) parts.push(result.context)
      }
    }
    // Pi supplies the chained system prompt as a string; older harnesses and
    // some wrappers hand over an array. Support both shapes.
    const rawSystemPrompt = event.systemPrompt
    const output: AnyRecord = {}
    if (typeof rawSystemPrompt === "string") {
      if (!rawSystemPrompt.includes(SYSTEM_MARKER)) {
        output.systemPrompt = [rawSystemPrompt, STATIC_INSTRUCTIONS].filter(Boolean).join("\n\n")
      }
    } else {
      const systemPrompt = Array.isArray(rawSystemPrompt) ? rawSystemPrompt : []
      if (!systemPrompt.some((item: unknown) => typeof item === "string" && item.includes(SYSTEM_MARKER))) {
        output.systemPrompt = [...systemPrompt, STATIC_INSTRUCTIONS]
      }
    }
    const context = parts.join("\n\n").slice(0, MAX_CONTEXT_CHARS)
    if (context) {
      lastContext.set(ctx.cwd, context)
      output.message = { customType: CONTEXT_MESSAGE_TYPE, content: wrap(context), display: false }
    }
    return output
  })

  on("tool_call", async (event, ctx) => {
    const tool = String(event.toolName || "").toLowerCase()
    const input = event.input && typeof event.input === "object" ? event.input : {}
    if (tool === SHELL_TOOL && typeof input.command === "string") {
      const result = await runHook(
        ctx.cwd,
        "PreToolUse",
        sessionId(ctx),
        { tool_name: "Bash", tool_input: { command: bounded(input.command, MAX_INPUT_CHARS) } },
        PR_HOOK_TIMEOUT_MS,
      )
      if (result.denied) return { block: true, reason: result.reason || "ADR Kit blocked this pull-request command." }
      if (result.context) {
        pi.sendMessage?.(
          { customType: CONTEXT_MESSAGE_TYPE, content: wrap(result.context), display: false },
          { deliverAs: "steer" },
        )
      }
      return undefined
    }
    const toolName = WRITE_TOOLS[tool]
    const toolInput = toolName ? editInput(input) : undefined
    if (!toolName || !toolInput) return undefined
    const result = await runHook(
      ctx.cwd,
      "PreToolUse",
      sessionId(ctx),
      { tool_name: toolName, tool_input: toolInput },
      DEFAULT_HOOK_TIMEOUT_MS,
    )
    // Pi's tool_call result can only block; it has no additional-context field.
    // Deliver the guidance as a custom message steered after the current turn.
    if (result.context) {
      pi.sendMessage?.(
        { customType: CONTEXT_MESSAGE_TYPE, content: wrap(result.context), display: false },
        { deliverAs: "steer" },
      )
    }
    return undefined
  })

  on("tool_result", async (event, ctx) => {
    if (event.isError) return undefined
    const toolName = WRITE_TOOLS[String(event.toolName || "").toLowerCase()]
    const toolInput = toolName && event.input && typeof event.input === "object" ? editInput(event.input) : undefined
    if (!toolName || !toolInput) return undefined
    const result = await runHook(
      ctx.cwd,
      "PostToolUse",
      sessionId(ctx),
      { tool_name: toolName, tool_input: toolInput },
      DEFAULT_HOOK_TIMEOUT_MS,
    )
    if (!result.context) return undefined
    // tool_result patches the result content; it has no additionalContext.
    const content = Array.isArray(event.content) ? event.content : []
    return { content: [...content, { type: "text", text: wrap(result.context) }] }
  })

  on("session.compacting", async (_event, ctx) => {
    const parent = lastContext.get(ctx.cwd)
    if (!parent) return undefined
    const result = await runHook(
      ctx.cwd,
      "PreCompact",
      sessionId(ctx),
      { parent_context: parent },
      DEFAULT_HOOK_TIMEOUT_MS,
    )
    return result.context ? { context: [wrap(result.context)] } : undefined
  })
}
