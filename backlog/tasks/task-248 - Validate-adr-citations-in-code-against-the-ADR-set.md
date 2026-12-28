---
id: TASK-248
title: Validate @adr citations in code against the ADR set
status: Done
assignee: []
created_date: '2026-12-20T22:33:57Z'
updated_date: '2026-12-28T22:02:53Z'
field_updated_at:
  status: '2026-12-28T22:02:53.435Z'
  content: '2026-12-28T22:02:53.435Z'
labels: []
dependencies: []
priority: high
type: feature
ordinal: 90000
workflow_history:
  - at: '2026-12-20T22:33:57Z'
    status: To Do
  - at: '2026-12-28T21:22:30Z'
    checked: {ac: [1, 2, 3, 4, 5]}
  - at: '2026-12-28T21:32:50Z'
    from: To Do
    status: In Progress
  - at: '2026-12-28T22:02:53Z'
    from: In Progress
    status: Done
    checked: {ac: [6]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Counterpart of adr-inject: injection points from ADR to code, citations point from code to ADR. A comment such as '// @adr 14' or '# @adr ADR-014' in code or configuration (not Markdown) is checked: fail when the ADR does not exist, is Superseded (name the successor), is Deprecated or historical, or when the citing file lies outside that ADR's paths/scope. Current state: no @adr citation support found in bin/, hooks/ or docs/. Needs an ADR first (/adr-kit:adr) for syntax, accepted ID forms and where the check runs. Source: comparison with luochang212/adr-kit (v0.42.0, TypeScript, npm package adr-kit). (see its src/core/markers.ts and ADRs 26, 46).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 New ADR records citation syntax and check location (lint, judge pre-commit and/or guardian)
- [x] #2 Deterministic check with file:line messages for missing, superseded, historical and out-of-scope citations
- [x] #3 Pre-commit reads the staged blob, not the worktree
- [x] #4 Guardian or status reports code that still cites an archived or superseded ADR
- [x] #5 Latency stays within the 2 s budget of tests/fixtures/cli/latency-corpus.json
- [x] #6 Full pytest run passes
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
ADR-053 records syntax (@adr ADR-NNN / @adr N) and the check location (bin/adr-citations, pre-commit staged blob, guardian state). Deterministic, bounded, no model call.
<!-- SECTION:NOTES:END -->
