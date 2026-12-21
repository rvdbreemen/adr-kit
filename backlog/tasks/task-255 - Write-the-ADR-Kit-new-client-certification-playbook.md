---
id: TASK-255
title: Write the ADR Kit new-client certification playbook
status: Done
assignee: []
created_date: '2026-12-21T09:04:51Z'
labels: []
dependencies: []
priority: medium
type: docs
ordinal: 97000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
After the Hermes certification completes (TASK-254), write a step-by-step playbook for other agents and harnesses that want to certify a new native client for ADR Kit quickly. It must turn the Hermes experience into an ordered, verifiable path: decision and ADR, event mapping with degradations, registry and schema edits, generator, simulated bundle and support matrix, installer and doctor, packaging and docs, and the native evidence capture (clean commit, shared payload hash, latency samples, lifecycle map, freshness) through the release gate, with the exact commands and the pitfalls that cost time.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 docs/CERTIFYING-A-CLIENT.md exists and is linked from docs/RELEASING.md
- [x] #2 The playbook has an ordered phase list (0-9) with the exact files/fields per phase and a command to verify each phase
- [x] #3 It names every place a new client id must appear and which order the canonical CLIENT_IDS tuple needs (including the pending OMP insert)
- [x] #4 It explains the three lifecycle mapping modes (native, backstop, unsupported), degradation entries plus fixtures, and when a new hooks/adapters/<client>.py is needed
- [x] #5 It describes the native evidence capture end to end: clean commit, shared prepared_payload_sha256 across all records, latency evidence with >=30 samples, lifecycle operations per client, 30-day freshness, and the release gate command
- [x] #6 It lists the Hermes pitfalls: manifest matcher inheritance by the capabilities registry, HOOK_RUNTIME_FILES mirror for adapter imports, generated adr_llm copies, line budgets, test fixtures, and no fabricated evidence
<!-- AC:END -->

## Implementation Notes

- Delivered as `docs/CERTIFYING-A-CLIENT.md` (phases 0-9, fast-path table, 10 pitfalls) and linked from `docs/RELEASING.md` phase 5.
- Written from the Hermes (ADR-051) run while the native evidence capture is still open; the Phase 9 commands are taken from `scripts/client_evidence.py` / `scripts/build-client-adapters.py` and must be replayed and, where needed, corrected when the shared Windows native bundle closes certification in v0.62.0.
