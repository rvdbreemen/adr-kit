---
id: TASK-252
title: Reject ADR path scopes whose static anchor does not exist
status: Done
assignee: []
created_date: '2026-12-20T22:33:58Z'
updated_date: '2026-12-28T21:33:14Z'
field_updated_at:
  status: '2026-12-28T21:33:14.967Z'
  content: '2026-12-28T21:22:30.919Z'
labels: []
dependencies: []
priority: medium
type: enhancement
ordinal: 94000
workflow_history:
  - at: '2026-12-20T22:33:58Z'
    status: To Do
  - at: '2026-12-28T21:21:40Z'
    checked: {ac: [1, 2, 3]}
  - at: '2026-12-28T21:22:30Z'
    checked: {ac: [4]}
  - at: '2026-12-28T21:32:51Z'
    from: To Do
    status: In Progress
  - at: '2026-12-28T21:33:14Z'
    from: In Progress
    status: Done
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
adr-judge --check-scope catches an Enforcement path_glob that matches nothing. In addition: validate that the static directory anchor (or the full literal path) of each scope/paths glob exists, so a rename fails lint instead of silently stranding the scope, and reject shapes that validate but never match (trailing slash, leading ./, doubled slash, bare '.', a literal directory name without /**, a wildcard under a file such as package.json/**). First verify which of these cases adr-lint already catches. Source: comparison with luochang212/adr-kit (v0.42.0, TypeScript, npm package adr-kit). (see its docs/record-format.md and ADRs 22, 50).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Inventory of what adr-lint and --check-scope already catch, recorded in the task
- [x] #2 adr-lint reports a missing anchor and the never-matching shapes with ADR and line
- [x] #3 Pre-commit fails when a staged deletion strands a literal scope path
- [x] #4 Full pytest run passes
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Inventory: adr-lint only had a broad-glob advisory and never validated the anchor or shape; adr-judge --check-scope only reported rules matching no tracked file. Added POLICY_PATH_GLOB in adr-lint (shape + anchor + literal dir + wildcard-under-file) and a pre-commit block that runs --gates policy when ADRs change or files are deleted.
<!-- SECTION:NOTES:END -->
