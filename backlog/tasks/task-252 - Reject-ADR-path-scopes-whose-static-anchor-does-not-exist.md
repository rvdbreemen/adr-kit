---
id: TASK-252
title: Reject ADR path scopes whose static anchor does not exist
status: To Do
assignee: []
created_date: '2026-12-20T22:33:58Z'
updated_date: '2026-12-20T22:35:16Z'
field_updated_at:
  content: '2026-12-20T22:35:16.932Z'
labels: []
dependencies: []
priority: medium
type: enhancement
ordinal: 94000
workflow_history:
  - at: '2026-12-20T22:33:58Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
adr-judge --check-scope catches an Enforcement path_glob that matches nothing. In addition: validate that the static directory anchor (or the full literal path) of each scope/paths glob exists, so a rename fails lint instead of silently stranding the scope, and reject shapes that validate but never match (trailing slash, leading ./, doubled slash, bare '.', a literal directory name without /**, a wildcard under a file such as package.json/**). First verify which of these cases adr-lint already catches. Source: comparison with luochang212/adr-kit (v0.42.0, TypeScript, npm package adr-kit). (see its docs/record-format.md and ADRs 22, 50).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Inventory of what adr-lint and --check-scope already catch, recorded in the task
- [ ] #2 adr-lint reports a missing anchor and the never-matching shapes with ADR and line
- [ ] #3 Pre-commit fails when a staged deletion strands a literal scope path
- [ ] #4 Full pytest run passes
<!-- AC:END -->
