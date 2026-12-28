# Pi support

ADR Kit supports [Pi](https://pi.dev/) as a native package. The repository is
itself an installable Pi package: `package.json` declares the `pi` manifest
that points at the extension, the canonical skills and the Pi prompt
templates. The extension is a thin adapter over the shared Python engines and
carries no ADR logic. Pi is installable through `install-agent-envs.py
--clients pi` and reported by `adr-doctor`, but it is not in the certified
three-client registry (`clients/capabilities.json`) or the release gate.

The client version used for verification is recorded with the evidence in `tests/certification/pi/`.

## Install

The installer detects Pi and can install, update and remove the package for
you, or you can use Pi's own package manager directly from npm, git, or a
local path:

```bash
python scripts/install-agent-envs.py --clients pi
```

```bash
pi install npm:@rvdbreemen/adr-kit-opencode
pi install git:github.com/rvdbreemen/adr-kit
pi install ./adr-kit
pi list
```

Add `--local` (`-l`) to write the package declaration to `.pi/settings.json`
instead of `~/.pi/agent/settings.json`. Project packages only load after
project trust is granted.

Then initialize each project once:

```text
/skill:init
```

This installs the ADR Kit pre-commit gate and the managed guidance blocks in
`AGENTS.md` and `CLAUDE.md`. Copy the CI workflows from
`templates/github-workflows/` for the pull-request tier.

## Native surface

| Surface | Behaviour under Pi |
|---|---|
| Skills | All 17 skills load from `skills/` and run as `/skill:<name>`. They resolve the engine as `${ADR_KIT_ROOT:-${CLAUDE_PLUGIN_ROOT}}`; the extension sets `ADR_KIT_ROOT` for the session when it is unset, and a value you set yourself is kept. |
| Prompts | The canonical workflow prompts ship under `prompts/pi-cli/*.md` and appear as Pi prompt templates. |
| MCP | The extension registers the `adr-kit` MCP server (`bin/adr-mcp`) with the seven read-only tools: `adr_context`, `adr_judge`, `adr_status`, `adr_quality`, `adr_readiness`, `adr_lint`, `adr_related`. |
| Python | `ADR_KIT_PYTHON`, then the first of `python3`, `python` and, on Windows, `py -3` that runs Python 3.10 or newer. |

## Hooks

Pi runs TypeScript extensions. The extension maps Pi's events onto
`hooks/adr-hook.py`, the same shared hook core the other clients use:

| ADR Kit moment | Pi event | How the context arrives |
|---|---|---|
| Session | `session_start` | With the first prompt, as a hidden custom message |
| Prompt | `before_agent_start` | Hidden custom message; static ADR Kit instructions are appended to the system prompt |
| Edit (`edit`, `write`, `ast_edit`) | `tool_call` | Additional tool context |
| Post-edit backstop | `tool_result` | Additional tool context, only after a successful edit |
| Pull-request moment (`bash`) | `tool_call` | Blocks the call only on the shared guard's explicit deny |
| Subagent | `before_agent_start` in a child session | Hidden custom message carrying the main session's context, once |
| Compaction | `session.compacting` | Compaction context |

Only the paths an edit touches are sent to the hook, never file content. Every
handler is bounded (2 s, 5 s for the pull-request guard), catches its own
faults, and treats a missing interpreter, a timeout or a hook error as no
context, so a hook never blocks Pi. A duplicate package load registers no
second set of handlers.

## LLM layers

The per-commit judge pass, `adr-suggest` and the guardian's LLM tier are on by
default and run on Pi's own model through
`pi -p --no-extensions --no-session --no-tools`: no API key and no pinned
model (ADR-036, ADR-043). `--no-extensions` keeps ADR Kit's own extension out
of a judging call. The hook renders Claude Code's output shape, so the
extension names its own host through `ADR_KIT_HOST_CLIENT=pi-cli`. The first
prompt in a project records `pi-cli` as the judge's host when none is
recorded; a recorded choice is never replaced, and the next prompt asks once
whether to keep each layer on (ADR-049). `ADR_KIT_NO_LLM=1` switches every
layer off for a run.

## Update and removal

```bash
pi update --extensions
pi remove npm:@rvdbreemen/adr-kit-opencode
```

Removing the package does not touch project files: remove the pre-commit gate
first with
`python "$ADR_KIT_ROOT/scripts/setup-project.py" --project-root <project> --remove-pre-commit`.

## Verify

```bash
pi list
```

In a new session inside a project with `docs/adr/`:

- `/skill:lint` runs `adr-lint` without a `plugin root not found` error;
- the `adr-kit` MCP server answers `adr_context`;
- `docs/adr/.adr-kit.local.json` names `pi-cli` as `judge.host_client` after
  the first prompt.

Focused evidence: `tests/test_pi_plugin.py` drives every handler through a Bun
harness against a fixture project, and `tests/fixtures/pi/minimal-root/` is a
minimal runtime root.

## Troubleshooting

- **No context appears.** The extension needs a runtime root containing
  `bin/adr-mcp`, `hooks/adr-hook.py` and `skills/`. Set `ADR_KIT_ROOT` to the
  installed package directory if the package root cannot be resolved.
- **Hooks silently do nothing.** No Python 3.10+ interpreter was found. Set
  `ADR_KIT_PYTHON` to an absolute interpreter path. Hooks fail open on
  purpose, so a missing interpreter never blocks a tool.
- **Windows paths with spaces.** The extension passes the working directory
  and edit paths as structured arguments and JSON, so a project under a path
  with spaces works without quoting.
- **A judge call fails.** Check `judge.host_client` in
  `docs/adr/.adr-kit.local.json` and confirm `pi --version` works in the same
  shell.

Report Pi API or runtime issues with the Pi version, platform, ADR Kit version
and the result of `python -m pytest -q tests/test_pi_plugin.py`.
