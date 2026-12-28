# GitHub Copilot CLI support

ADR Kit supports GitHub Copilot CLI with root `plugin.json`, `skills/`,
`hooks.json`, `.mcp.json`, and local executables. Install with
`python scripts/install-agent-envs.py --clients copilot`.

Copilot discovers the 17 ADR Kit skills, including `grill`, through `/skills`.
The package does not claim Claude namespaced commands, Codex `$skill` syntax,
or a separate prompt surface. Managed `.github/copilot-instructions.md` content
remains inside replaceable ADR Kit markers; user content stays byte-identical
outside them.

The package exposes the seven key-free, read-only MCP tools `adr_context`,
`adr_judge`, `adr_status`, `adr_quality`, `adr_readiness`, `adr_lint`, and
`adr_related` (ADR-040). The
[ADR Grilling user guide](../adr-grilling.md) documents the complete
Proposed-to-Accepted flow.

Copilot hooks use lower-camel event names and declare both `bash` and
`powershell` commands. Session start and prompt submission provide proactive
context. Copilot PreToolUse cannot inject arbitrary model context, so ADR Kit
does not fake deny/retry behavior: PostToolUse and the deterministic pre-commit
gate are the edit backstops.

`adr-doctor --deep` checks native registration, lower-camel hook shape, both
platform commands, MCP initialize/list/call, version state, and latency.
Verified update and rollback preserve the previous payload and unrelated
configuration. On Copilot CLI versions without a working native enable/disable
subcommand, ADR Kit uses uninstall/reinstall plus the project/global settings
opt-out. Windows native certification uses the client version recorded in
`tests/certification/copilot/windows-native.json`; macOS/Linux are covered only
by a record for that platform (ADR-048).

## LLM layers

The per-commit judge pass, the `adr-suggest` nudge and the guardian's LLM
tier are on by default and run on Copilot CLI's own model through
`copilot -p`: no API key and no pinned model (ADR-036, ADR-043).
SessionStart in a project records `github-copilot-cli` as the judge's host when
none is recorded; a recorded choice is never replaced. The next prompt then
asks once whether to keep each layer on or turn it off for this machine,
and `/adr-kit:init` and `/adr-kit:upgrade` ask the same per layer. An "off"
goes to the gitignored `.adr-kit.local.json`, so teammates keep the layers
on (ADR-049). `ADR_KIT_NO_LLM=1` switches every layer off for a run.
