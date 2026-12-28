---
id: TASK-254
title: Certify Hermes as a fifth native client (ADR-051)
status: In Progress
assignee: []
created_date: '2026-12-21T08:40:23Z'
updated_date: '2026-12-22T09:34:06Z'
labels: []
dependencies: []
priority: high
type: feature
ordinal: 96000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Hermes Agent (hermesagent.com) is a Python coding-agent framework with plugin hooks (pre_llm_call, pre_tool_call, post_tool_call, subagent_start/stop, post_compaction), MCP servers and skills. A working local bridge exists (HERMES_HOME/plugins/adr-kit) that drives hooks/adr-hook.py via --client claude-code-cli with ADR_KIT_HOST_CLIENT=hermes and queues tool-event context to the next pre_llm_call, plus the adr-kit MCP server (7 tools). This task turns that into a certified fifth client for v0.62.0: a repository artifact, capabilities/registry entries, installer and doctor support, and a native Windows evidence record. Hermes has no context channel on tool events and no PreCompact/plan-exit event, so the edit tier is delivered one turn late and those events are declared degradations.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 An ADR records certifying Hermes as a fifth native client and names every degraded lifecycle moment
- [ ] #2 hermes-cli is registered in clients/capabilities.json with all ADR-010 required outcomes and event mappings
- [ ] #3 A Hermes plugin ships from the repository and reaches hooks/adr-hook.py for session, prompt, edit, post-edit and pr-create events; failures fail open
- [ ] #4 client-capabilities and client-certification schemas, client_certification.py and client_evidence.py accept hermes-cli
- [ ] #5 install-agent-envs.py detects hermes and installs, updates, rolls back and removes the ADR Kit plugin without clobbering user state
- [ ] #6 adr-doctor fast and deep cover hermes-cli: plugin registration, hook smoke, MCP handshake
- [ ] #7 A passing native record tests/certification/hermes/windows-native.json binds to the candidate commit and payload and the release gate accepts it
- [ ] #8 The generated support matrix, README and docs/clients/hermes.md claim Hermes certification only per platform with a passing record (ADR-048)
- [ ] #9 Hermes certification ships in the first release whose native Hermes record passes the release gate; no version is reserved for it (ADR-052)
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
WIP 2026-12-21: ADR-051 Proposed written and related to ADR-004/010/039/043/048/049/050 (adr-lint --strict green); repo artifact hermes/plugin.yaml + hermes/__init__.py (bridge resolves $ADR_KIT -> checkout -> plugin dir; ADR_KIT_HOST_CLIENT=hermes-cli; only paths forwarded; fail-open) with tests/test_hermes_plugin.py (7 passed). Registry slice: CLIENT_IDS + capabilities.json hermes-cli entry (2 degradations hermes-deferred-tool-context, hermes-missing-lifecycle-moments + fixtures), client-capabilities/certification schemas (counts 3->4, enum+contains), workflows.json hermes-cli (canonical-rich skills, prompts/hermes-cli), hooks/manifest.json hermes-cli per event, hooks/adapters/hermes.py + ADAPTERS + _client_grill + adr_llm HOST_COMMANDS hermes-cli, client_certification/client_evidence/client_support_matrix/probe-client-events CLIENT lists, dispatch matrix TREES entry, regenerated codex/copilot mirrors + prompts/hermes-cli (build-client-adapters --check clean). Still open: tests/certification/simulated-pass.json 4th record + docs/client-support.md regen, test_client_certification fixture helpers, REAL native observation tests/certification/hermes/windows-native.json from a clean committed tree (cannot be fabricated; needs real Hermes run + shared prepared_payload_sha256 with the other three records), installer (clients/installer/*), adr-doctor, adr_settings/project_setup, release_shell/workflows, packaging/version-sites + public-artifacts, docs/clients/hermes.md + README/CHANGELOG. Coordination: TASK-240 adds omp-cli as 4th certified client; final v0.62.0 order is claude, codex, copilot, omp-cli, hermes-cli, so OMP insert must keep CLIENT_IDS/workflows/capabilities order in sync.

2026-12-22: the maintainer chose to release v0.62.0 before certification. ADR-052 amends ADR-050 and ADR-051 on that point; the old AC #9 reserved v0.62.0.
<!-- SECTION:NOTES:END -->
