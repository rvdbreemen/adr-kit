---
id: "ADR-051"
title: "Certify Hermes as a Fifth Native Client Through a Thin Plugin"
status: "Accepted"
date: "2026-12-21"
binding: false
gate: null
documents_shipped: false
verified_in: []
supersedes: []
superseded_by: null
related:
  - "ADR-004"
  - "ADR-010"
  - "ADR-039"
  - "ADR-043"
  - "ADR-048"
  - "ADR-049"
  - "ADR-050"
  - "ADR-052"
topics:
  - "Hermes"
  - "native plugin"
  - "client certification"
  - "lifecycle hooks"
  - "fifth certified client"
aliases:
  - "Hermes adapter"
  - "Hermes plugin"
  - "hermes-cli"
  - "fifth certified client"
components:
  - "Hermes plugin bridge"
  - "client capability registry"
symbols:
  - "hermes/plugin.yaml"
  - "hermes/__init__.py"
  - "HOST_COMMANDS"
  - "clients/capabilities.json"
context_scope: "selective"
format: "madr"
---

<!-- markdownlint-disable MD025 -->

# ADR-051 Certify Hermes as a Fifth Native Client Through a Thin Plugin

## Status

Accepted, 2026-12-21.

## Status History

```yaml
status_history:
  - date: 2026-12-21
    status: Proposed
    changed_by: "User: Robert van den Breemen"
    reason: Initial proposal
    changed_via: adr-kit
  - date: 2026-12-21
    status: Accepted
    changed_by: "User: Robert van den Breemen"
    reason: Accepted decision after all four verification gates passed
    changed_via: adr-kit lifecycle
```

## Context and Problem Statement

Hermes Agent (hermesagent.com) is a Python coding-agent framework Robert uses as
a daily driver, alongside Claude Code, Codex, GitHub Copilot CLI, OpenCode and
OMP. Its documented extension surfaces are plugins under
`$HERMES_HOME/plugins/<name>` (`plugin.yaml` plus `__init__.py` with
`register(ctx)`), shell hooks in `config.yaml`, MCP servers, skills under
`$HERMES_HOME/skills`, and project context files (`.hermes.md`, `AGENTS.md`,
`CLAUDE.md`). Plugin hooks are registered with `ctx.register_hook(event,
callback)` for the events in `hermes_cli.plugins.VALID_HOOKS`, and the running
session's workspace is read through `ctx.session_cwd()`.

A working bridge was built and verified on this machine on 2026-12-21 as a
local Hermes plugin that drives `hooks/adr-hook.py` through the Claude-shaped
envelope (`--client claude-code-cli`, `ADR_KIT_HOST_CLIENT=hermes`):

* `pre_llm_call` runs `SessionStart` on the first turn and `UserPromptSubmit` on
  every turn, returning `{"context": ...}`, which Hermes appends to the user
  message. Measured: first turn 2027 characters in 0.87 s.
* `pre_tool_call` runs `PreToolUse` for `terminal` commands shaped like
  `gh pr create`; the pull-request guard's deny becomes
  `{"action": "block", "message": ...}`. A non-pull-request terminal call
  returns in 0.24 s. For `write_file` and `patch` the edit tier returns
  context, measured at 0.45 s.
* `post_tool_call` runs `PostToolUse` for `write_file` and `patch`, the
  post-edit backstop.
* Hermes has no context channel on tool events: the `pre_tool_call` wire
  accepts only block, modify and approve, and `post_tool_call` returns are
  ignored. Tool-event context is therefore queued per session and delivered on
  the next `pre_llm_call`, labelled with the event it came from.
* Hermes has no `PreCompact`, no plan-exit event and no context channel on
  subagent events; `post_compaction` runs after a committed compaction.
* `bin/adr-mcp` runs as a Hermes MCP server (7 tools: `adr_context`,
  `adr_judge`, `adr_status`, `adr_quality`, `adr_readiness`, `adr_lint`,
  `adr_related`).

ADR-010 names exactly three first-class clients and requires each to meet one
outcome contract, with every native shortfall declared in
`clients/capabilities.json`. ADR-048 certifies a client per platform only from
a fresh native record. ADR-039 kept OpenCode native but outside the certified
gate; ADR-050 certifies OMP as a fourth client in v0.62.0. Nothing about
Hermes lives in the repository yet: the plugin, its enablement and the MCP
server registration are machine-local.

## Decision Drivers

* Hermes is a daily-driver coding agent on Robert's machine; ADR governance
  should reach it with no manual configuration.
* Hermes should carry the same guarantees as the certified clients: install,
  update, rollback, removal, doctor and native evidence.
* The Python engines stay the single implementation of retrieval, hook policy,
  MCP and enforcement (ADR-029). The plugin only bridges events.
* Hook work stays bounded, deterministic and fail-open (ADR-004, ADR-043). The
  plug-in mirrors the subprocess contract the shipped clients use.
* Claims follow evidence (ADR-048): certification is stated only once a
  native `hermes-cli` record exists.
* v0.62.0 is already the vehicle ADR-050 names for client certification work,
  so the fifth client can land in the same release as the fourth.

## Considered Options

* Keep Hermes as a compatibility path only: MCP and skills, no hooks.
* Add a native Hermes plugin but keep Hermes outside the certified gate, as
  ADR-039 did for OpenCode.
* Add the thin native Hermes plugin and certify Hermes as a fifth client under
  ADR-010's outcome contract.

## Decision Outcome

Chosen option: **certify Hermes as a fifth native client, carried by a thin
plugin**, because the maintainer wants Hermes held to the same guarantees as
the other certified clients and the plugin closes the lifecycle gap through
Hermes' documented plugin API without a second governance engine.

This amends ADR-010 on the same point as ADR-050: its list of first-class
clients grows to five with `hermes-cli`. ADR-010's outcome contract, its
capability registry, its degradation rules and every other part of it keep
governing, and Hermes must meet them in full.

The plugin lives in the repository at `hermes/plugin.yaml` and
`hermes/__init__.py` (hand-authored, like `opencode/` and `omp/`, never part of
the generated `codex/` and `copilot/` trees). `scripts/install-agent-envs.py`
detects `hermes`, installs or updates the plugin under
`$HERMES_HOME/plugins/adr-kit`, enables it (`hermes plugins enable adr-kit`)
and registers the `adr-kit` MCP server (`hermes mcp add adr-kit -- ...`), and
`adr-doctor` checks registration, hook smoke and the MCP handshake. Every hook
subprocess runs with `ADR_KIT_HOST_CLIENT=hermes-cli`, and `hermes chat
--query-file - --oneshot --quiet` joins `HOST_COMMANDS` as the `hermes-cli`
judge host, so the LLM layers run on Hermes' own model without loading the
plugin inside a judging call (ADR-049).

The bridge maps:

| ADR Kit moment | Hermes event | Delivery |
| --- | --- | --- |
| Session global | `pre_llm_call` (`is_first_turn`) | context in the user message |
| Prompt/task query | `pre_llm_call` | context in the user message |
| Edit query | `pre_tool_call` on `write_file`/`patch` | queued, next `pre_llm_call` |
| Post-edit backstop | `post_tool_call` on `write_file`/`patch` | queued, next `pre_llm_call` |
| Shell tool / PR moment | `pre_tool_call` on `terminal` | deny blocks the call; other outcomes queued |
| Plan exit | none | declared no native event |
| Subagent | no context channel | declared no native event |
| Compaction | none (`post_compaction` is after the fact) | declared no native event |

Hermes' shortfalls are declared, not hidden:

* `hermes-deferred-tool-context` is an `edit-governance` degradation: because
  the tool-event wire has no context channel, pre-edit and post-edit context
  reach the model on the next `pre_llm_call` instead of during the edit. The
  backstop is the deferred post-edit context together with the pre-commit hook
  and CI.
* Plan exit, subagent context and compaction context are mapped as no native
  event, as for Copilot's unsupported events. Edits are never blocked to work
  around the first degradation (ADR-004).

Delivery follows ADR-050's staging: the plugin, the `hermes-cli` host and the
documentation ship as native support, and certification lands in v0.62.0
together with the OMP registry work (TASK-240) and a native Windows record at
`tests/certification/hermes/windows-native.json`. Until that record passes, no
document claims Hermes is certified (ADR-048).

### Confirmation

A pytest harness drives the plugin's callbacks with a fake `ctx` against a
fixture project and checks the context each event returns, the deny on the
pull-request guard, the deferred tool-context queue, fail-open behaviour when
Python or the checkout is missing, and the host name it passes. A real Hermes
session with the installed plugin shows ADR context in a turn's user message.
Certification is confirmed when the native Windows record for `hermes-cli`
passes every required outcome and the release gate accepts it.

## Decision Contract

### Must

* Keep `hermes/` separate from the generated `codex/` and `copilot/` trees and
  from `opencode/` and `omp/`.
* Delegate every ADR operation to `hooks/adr-hook.py`, `bin/adr-mcp` and the
  other Python engines.
* Resolve the session workspace through `ctx.session_cwd()`, never the
  gateway process's own cwd.
* Catch every fault and bound every hook's input, output and runtime, so a
  callback never blocks a tool call except on the guard's explicit deny.
* Name the host as `hermes-cli` in every hook subprocess, and keep the
  `hermes-cli` host command free of a model flag (ADR-043).
* Meet ADR-010's outcome contract for `hermes-cli`: register it in
  `clients/capabilities.json`, the schemas, the installer, `adr-doctor`, the
  support matrix and the release gate.
* Declare `hermes-deferred-tool-context` as an `edit-governance` degradation
  with its reason, user effect and backstop, and map plan exit, subagent and
  compaction context as no native event.
* Claim Hermes certification only per platform where a passing native record
  exists (ADR-048).

### Must Not

* Implement ADR retrieval, judging or MCP in the plugin.
* Forward a whole tool input, such as a written file's content, to the hook;
  only the paths an edit touches are sent.
* Block an edit to deliver pre-edit context earlier.
* Claim Hermes is certified before its native record passes.

### Exceptions

* The plugin reuses the Claude-shaped hook envelope internally, as the OpenCode
  plugin and OMP extension do (ADR-039, ADR-050), and names its own host
  through `ADR_KIT_HOST_CLIENT`.
* The pull-request guard may block a Hermes terminal call on an explicit
  `permissionDecision: deny`.
* Until v0.62.0 lands the registry work, Hermes ships as a native but not yet
  certified client.

### Verification

* `tests/test_hermes_plugin.py`
* `tests/certification/hermes/windows-native.json` (from v0.62.0)
* `python scripts/build-client-adapters.py --check`
* `hermes plugins doctor <plugin dir>`
* `python -m pytest -q`

## Consequences

### Positive

* A Hermes session gets session, prompt and deferred edit context, the
  pull-request guard and a recorded judge host with no manual step.
* Once certified, Hermes carries the same install, update, rollback, doctor and
  evidence guarantees as the other certified clients.
* Fixes in the Python engines reach Hermes without a plugin change.

### Negative

* Certification widens ADR-010's maintenance ceiling again: every release must
  keep five native clients green, and Hermes' plugin-hook API is versioned with
  Hermes. The pytest harness and the native record make a breaking change
  visible as a failing test or an expired record rather than as silent loss of
  context.
* Tool-event context arrives one model call late. The degradation is declared
  and the pre-commit hook and CI still hold (ADR-004).
* The bridge duplicates the subprocess handling of the OpenCode plugin and OMP
  extension; the three clients share the hook contract, not a module.
* Three lifecycle moments (plan exit, subagent, compaction) have no native
  event in Hermes; Hermes is certified with those declared gaps, as Copilot is
  for some of the same moments.

## Pros and Cons of the Options

### Keep Hermes as a compatibility path only

* Good, because nothing needs certifying and no hook bridge has to be
  maintained.
* Bad, because Hermes gets no prompt or edit context and no pull-request guard,
  which is the gap this ADR exists to close.

### Native but outside the certified gate (OpenCode model)

* Good, because it ships hooks without the installer, doctor and evidence work.
* Bad, because Hermes would miss the install, rollback and native-evidence
  guarantees the maintainer asked for.

### Certify Hermes as a fifth native client (chosen)

* Good, because Hermes gets the full outcome contract and the same guarantees
  as Claude Code, Codex, Copilot and OMP.
* Bad, because the installer, doctor, schemas and evidence record add work,
  and every future release keeps one more client green.

## Open Questions

None.

## Related Decisions

* ADR-010: the outcome contract every certified client meets.
* ADR-004: injection tiers are fail-open; blocking belongs at commit.
* ADR-039: OpenCode native outside the certified gate.
* ADR-043: no pinned model or default LLM command in model-calling entry
  points.
* ADR-048: claims follow native evidence.
* ADR-049: record the judge host client at the first session.
* ADR-050: OMP as the fourth certified client; the v0.62.0 vehicle.

## References

* Hermes Agent documentation: https://hermesagent.com/docs
* Event hooks: https://hermesagent.com/docs/user-guide/features/hooks
* Plugins: https://hermesagent.com/docs/user-guide/features/plugins
* Plugin development: https://hermesagent.com/docs/developer-guide/plugins
* `hooks/adr-hook.py`, `hooks/adr_hook_core.py`, `hooks/manifest.json`
* `clients/capabilities.json`, `scripts/client_certification.py`,
  `scripts/install-agent-envs.py`
