---
id: TASK-240
title: Certify OMP as the fourth native client (ADR-050)
status: Done
assignee: []
created_date: '2026-10-21T20:05:00Z'
updated_date: '2026-12-28T22:03:18Z'
field_updated_at:
  status: '2026-12-28T22:03:18.083Z'
  content: '2026-12-28T22:03:18.083Z'
labels:
  - omp
  - client
  - certification
dependencies: []
references:
  - >-
    docs/adr/ADR-050-certify-omp-as-a-fourth-native-client-through-a-thin-extension.md
  - docs/clients/omp.md
priority: high
ordinal: 82000
workflow_history:
  - at: '2026-12-28T19:26:44Z'
    checked: {ac: [1, 2, 3, 4, 7]}
  - at: '2026-12-28T19:27:52Z'
    checked: {ac: [5]}
  - at: '2026-12-28T21:32:50Z'
    from: To Do
    status: In Progress
  - at: '2026-12-28T22:03:18Z'
    from: In Progress
    status: Done
    checked: {ac: [6]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
ADR-050 (Accepted 2026-10-21) makes omp-cli the fourth certified client, amending ADR-010's client list. v0.61.0 ships the native extension (omp/extension.ts) and the omp-cli judge host; this task adds the certification so v0.62.0 can claim it.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 omp-cli is registered in clients/capabilities.json with all ADR-010 required outcomes and event mappings
- [x] #2 Late pre-edit context is declared as an edit-governance degradation (reason, user effect, backstop) and plan exit is mapped as no native event
- [x] #3 client-capabilities and client-certification schemas, client_certification.py and client_evidence.py accept omp-cli
- [x] #4 install-agent-envs.py detects omp and installs, updates, rolls back, disables and removes ADR Kit through omp plugin commands without clobbering user state
- [x] #5 adr-doctor fast and deep cover omp-cli: registration, extension load, MCP handshake, hook smoke
- [x] #6 A passing native record tests/certification/omp/windows-native.json binds to the candidate commit and payload, and the release gate accepts it
- [x] #7 The generated support matrix, README and docs/clients/omp.md claim OMP certification only per platform with a passing record (ADR-048)
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Remaining: AC6 needs a real clean-tree native observation at tests/certification/omp/windows-native.json bound to the candidate commit (the committed file is a non-release placeholder).

2026-12-22: v0.62.0 is no longer reserved for this work (ADR-052). Certification ships in the first release whose native OMP record passes.

2026-12-28: omp windows-native record bound to candidate commit a295051dd8372642ffb9c28dfb8c43386c10ec5d and prepared payload 143fb9ad… (clean worktree); verified omp --version omp/19.8.15, plugin list adr-kit 0.63.0, MCP initialize/tools-list, and client_evidence._record accepts it.
<!-- SECTION:NOTES:END -->
