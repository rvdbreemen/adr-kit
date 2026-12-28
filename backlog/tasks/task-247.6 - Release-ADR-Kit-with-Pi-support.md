---
id: TASK-247.6
title: Release ADR Kit with Pi support
status: To Do
assignee: []
created_date: '2026-12-28T18:22:44Z'
updated_date: '2026-12-28T19:41:41Z'
field_updated_at:
  content: '2026-12-28T19:41:41.349Z'
labels:
  - pi
  - release
milestone: m-0
dependencies: []
parent_task_id: TASK-247
priority: high
type: chore
ordinal: 95000
workflow_history:
  - at: '2026-12-28T18:22:45Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Bump version, write release notes, update README highlight sections, run the full certification gate including Pi tests, publish the Pi package to npm and/or the Pi package gallery, and verify a fresh Pi install from the published source.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Version bumped and CHANGELOG.md updated
- [ ] #2 Release notes mention Pi support
- [ ] #3 Full certification gate passes including new Pi tests
- [ ] #4 Pi package is published and installable via pi install npm:@rvdbreemen/adr-kit-pi
- [ ] #5 Fresh Pi install from published source verified
<!-- AC:END -->
