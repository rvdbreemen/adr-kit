---
id: TASK-251
title: Render an offline HTML decision atlas from ADR-INDEX.json
status: Done
assignee: []
created_date: '2026-12-20T22:33:58Z'
updated_date: '2026-12-28T21:21:38Z'
field_updated_at:
  content: '2026-12-28T21:21:38.264Z'
  status: '2026-12-28T21:21:38.264Z'
labels: []
dependencies: []
priority: low
type: feature
ordinal: 93000
workflow_history:
  - at: '2026-12-20T22:33:58Z'
    status: To Do
  - at: '2026-12-28T21:21:38Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
A single self-contained HTML file (no server, no CDN) with a decision map, timeline, supersession and relationship chains, and a searchable list of every ADR with its full text. Useful for communicating with architecture teams and for governance accountability. The data is already in docs/adr/ADR-INDEX.json. Source: comparison with luochang212/adr-kit (v0.42.0, TypeScript, npm package adr-kit). (see its 'adrkit atlas' and ADRs 9, 11, 39).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 A new command (for example bin/adr-atlas) writes an offline HTML file from the index, stdlib-only
- [x] #2 Shows lifecycle status, supersedes/superseded-by and relationships; historical ADRs are marked separately
- [x] #3 Deterministic: the same index gives byte-identical output
- [x] #4 Respects the ADR-010 line limits
<!-- AC:END -->
