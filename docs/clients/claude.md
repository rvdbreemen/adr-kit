# Claude Code CLI support

ADR Kit supports Claude Code CLI as a native plugin. The certified Windows
package keeps only `plugin.json` under `.claude-plugin/`; skills, agents,
`hooks/hooks.json`, `.mcp.json`, and executables live at plugin root.

## Setup and workflows

Run `python scripts/install-agent-envs.py --clients claude`. The installer
detects Claude, prepares an immutable payload with an absolute Python runtime,
registers the local marketplace, and installs `adr-kit@rvdbreemen-adr-kit`.
Project setup preserves bytes outside its managed `CLAUDE.md` markers and
writes the generated guide under `.adr-kit/`.

Claude discovers 17 namespaced skills such as `/adr-kit:context`,
`/adr-kit:grill`, `/adr-kit:judge`, and `/adr-kit:setup`. Skill descriptions
carry the trigger catalog; `$ARGUMENTS` carries explicit slash-command input.
Side-effecting or deliberately timed workflows use
`disable-model-invocation: true`. The
[ADR Grilling user guide](../adr-grilling.md) documents the complete
Proposed-to-Accepted flow.

## LLM layers

The per-commit judge pass, the `adr-suggest` nudge and the guardian's LLM
tier are on by default and run on Claude Code's own model through
`claude -p`: no API key and no pinned model (ADR-036, ADR-043).
SessionStart in a project records `claude-code-cli` as the judge's host when
none is recorded; a recorded choice is never replaced. The next prompt then
asks once whether to keep each layer on or turn it off for this machine,
and `/adr-kit:init` and `/adr-kit:upgrade` ask the same per layer. An "off"
goes to the gitignored `.adr-kit.local.json`, so teammates keep the layers
on (ADR-049). `ADR_KIT_NO_LLM=1` switches every layer off for a run.

## Hooks and MCP

The plugin registers SessionStart, UserPromptSubmit, PreToolUse, PostToolUse,
SubagentStart, and PreCompact. All are bounded, deterministic and fail open.
The edit-tier hooks are read-only; the session-scoped ones may write the
gitignored `docs/adr/.adr-kit.local.json` (see LLM layers above).
`hooks/run-hook.cmd` runs `hooks/adr-hook.py` on the prepared Python runtime, falling back to `python3`, `python` or `py -3`; Python is the
only hook host since the native binary was retired in 0.55.1 (ADR-029).
Stop-like and unsupported events are successful no-ops.

The root `.mcp.json` exposes seven read-only, deterministic tools:
`adr_context`, `adr_judge`, `adr_status`, `adr_quality`, `adr_readiness`,
`adr_lint`, and `adr_related` (ADR-040). Model-visible hook context is
advisory; the git pre-commit gate remains the deterministic enforcement floor.

## Doctor, updates, and removal

`adr-doctor` is fast and local. `adr-doctor --deep` adds native registration,
live MCP, hook, and latency probes. `--fix` permits backups,
config rewrites, and re-registration; safe owned repairs remain automatic.

Stable updates use Claude's native update flow after source verification.
Failed activation restores the previous healthy payload. Breaking migrations
pause for confirmation. Use Claude's disable command for a reversible pause,
or `python scripts/install-agent-envs.py --clients claude --remove` to remove
only ADR Kit-owned registration and payloads. Reinstall is idempotent.

Windows native certification uses the client version recorded in
`tests/certification/claude/windows-native.json`. macOS and Linux are covered
only by a record for that platform (ADR-048).
