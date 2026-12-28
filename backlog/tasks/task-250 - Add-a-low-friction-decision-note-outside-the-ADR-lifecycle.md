---
id: TASK-250
title: Add a low-friction decision note outside the ADR lifecycle
status: Done
assignee: []
created_date: '2026-12-20T22:33:57Z'
updated_date: '2026-12-28T21:21:37Z'
field_updated_at:
  content: '2026-12-28T21:21:37.791Z'
  status: '2026-12-28T21:21:37.791Z'
labels: []
dependencies: []
priority: medium
type: feature
ordinal: 92000
workflow_history:
  - at: '2026-12-20T22:33:57Z'
    status: To Do
  - at: '2026-12-28T21:21:37Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Mid-task there is no cheap place to park a choice that may deserve recording but does not yet have the shape of an ADR. Proposal: 'adr note "<one line>"' appends a timestamped line to docs/adr/notes.md; outside lint, index and inject, but counted by adr-status and the guardian until the note is worked out (into grilling or an ADR) or deleted. Comparable to 'adrkit note'. Source: comparison with luochang212/adr-kit (v0.42.0, TypeScript, npm package adr-kit).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 adr note writes atomically to a notes file outside the ADR set
- [x] #2 adr-lint, adr-index and inject ignore the file
- [x] #3 adr-status and the guardian show the number of open notes
- [x] #4 Grill can take a note as source material
<!-- AC:END -->
