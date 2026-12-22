---
id: TASK-259
title: Release adr-kit v0.62.0
status: In Progress
assignee: []
created_date: '2026-12-22T09:34:20Z'
labels:
  - chore
dependencies: []
priority: high
ordinal: 101000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Minor release: native Hermes support (new feature, not yet certified), the v0.61.1 review fixes (TASK-256, TASK-257, TASK-258) and the npm name-holder package. The maintainer chose v0.62.0 on 2026-12-22 over a patch release and over waiting for certification; ADR-052 records it. Follow docs/RELEASING.md and ADR-042.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Version sites and release notes prepared and release verification passes
- [ ] #2 The release PR lands on main and the workflow-created tag equals the merge commit
- [ ] #3 npm staging verified; latest checked after the maintainer approves with 2FA
- [ ] #4 The release is merged back into dev and branch sync passes
<!-- AC:END -->
