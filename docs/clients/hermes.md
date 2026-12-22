# Hermes support

ADR Kit supports [Hermes Agent](https://hermesagent.com/docs) through a native
Python plugin that ships in the same checkout as the Claude Code distribution.
The plugin is a thin bridge over the shared Python engines: every ADR decision
still runs in `hooks/adr-hook.py`, prompt rendering in `bin/adr-llm.py` and the
seven read-only queries in the `adr-kit` MCP server. ADR-051 accepts Hermes as
the fifth certified client with the id `hermes-cli`, amending ADR-010's client
list. Certification is in progress: Hermes is in `clients/capabilities.json`,
the automatic installer, `adr-doctor` and the generated
[client support matrix](../client-support.md), but no native Hermes record
exists yet, so Hermes is not claimed as certified (ADR-048). A passing record
closes the certification.

Verified on Hermes Agent v1.0.8, Windows.

## Install

```bash
python scripts/install-agent-envs.py --clients hermes
```

The installer copies the prepared payload's `hermes/` tree to
`$HERMES_HOME/plugins/adr-kit`, writes `adr-kit-root.txt` next to it with the
absolute path of the prepared runtime, enables the plugin with
`hermes plugins enable adr-kit` and registers the MCP server with
`hermes config set mcp_servers.adr-kit` (the interactive `hermes mcp add` can
not run unattended). `--uninstall` runs `hermes plugins remove adr-kit` and
`hermes mcp remove adr-kit`.

A manual install is the same four steps: copy `hermes/` into
`$HERMES_HOME/plugins/adr-kit`, write the checkout path into
`adr-kit-root.txt` there, enable the plugin and add the MCP server:

```bash
hermes plugins enable adr-kit
hermes mcp add adr-kit --command python --args <root>/bin/adr-mcp
```

Do not add `--root`: it names the project the tools read, so it would pin every
project to one set of ADRs. Without it the server uses the directory Hermes
starts it in, which is the working directory of the session.

The plugin resolves the runtime root in this order: `ADR_KIT`, the
`adr-kit-root.txt` pointer written by the installer, the plugin's parent
directory, the plugin directory.

Then initialize each project once:

```text
/adr-kit:init
```

Hermes reads `AGENTS.md` and `.hermes.md` hierarchically; the project setup
block is written into `AGENTS.md`.

## Native surface

| Surface | Behaviour under Hermes |
|---|---|
| Skills | `register(ctx)` registers every `skills/<id>/SKILL.md` from the runtime via `ctx.register_skill`, so the workflows resolve as `adr-kit:<id>` without copying anything into `$HERMES_HOME/skills`. |
| Engine root | `ctx.register_session_env(["ADR_KIT_ROOT"], ...)` exports the root to each session's tool subprocesses, so skill commands resolve `${ADR_KIT_ROOT:-${CLAUDE_PLUGIN_ROOT}}` (ADR-044). |
| MCP | `mcp_servers.adr-kit` in `$HERMES_HOME/config.yaml` runs `<python> <root>/bin/adr-mcp` in the session's working directory, with the seven read-only tools (`adr_context`, `adr_judge`, `adr_status`, `adr_quality`, `adr_readiness`, `adr_lint`, `adr_related`). |
| Python | The interpreter recorded in the prepared payload marker (`python`), else the installer's own interpreter. |
| Hooks | Three plugin hooks (`pre_llm_call`, `pre_tool_call`, `post_tool_call`) call `hooks/adr-hook.py`; Hermes has no `hooks.json`. |

## Hooks

| ADR Kit moment | Hermes hook | How the context arrives |
|---|---|---|
| Session + prompt | `pre_llm_call` | `{"context": ...}` is appended to the user message of that turn; work happens in `session_cwd()` |
| Edit (`write_file`, `patch`) | `pre_tool_call` | Runs the shared pre-edit decision; a deny blocks the tool call |
| Pull-request moment (`terminal`) | `pre_tool_call` | Blocks the call only on the shared guard's explicit deny |
| Post-edit backstop | `post_tool_call` | Runs after a successful edit and queues its context for the next `pre_llm_call` |
| Task context after a tool call | queued | Hermes gives tool events no context channel, so tool-event context is delivered with the next prompt |

Hermes has no plan-exit, subagent-start or pre-compact hook moment, so those
lifecycle moments do not fire. Both gaps are declared as degradations in
`clients/capabilities.json`: `hermes-deferred-tool-context` and
`hermes-missing-lifecycle-moments`.

Every handler is fail-open and bounded: a missing runtime, a timeout or a hook
error yields no context instead of breaking the session. Only file paths and
tool names are forwarded to the hook, never file content. The PR guard does not
read `terminal` tool output, so combined shell commands can hide a push from
the path heuristic; the pre-commit gate and the judge stay the deterministic
floor.
