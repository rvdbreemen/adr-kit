---
id: TASK-247.6
title: Release ADR Kit with Pi support
status: In Progress
assignee: []
created_date: '2026-12-28T18:22:44Z'
updated_date: '2026-12-28T20:20:33Z'
field_updated_at:
  content: '2026-12-28T20:20:30.961Z'
  status: '2026-12-28T20:20:33.210Z'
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
  - at: '2026-12-28T20:20:26Z'
    checked: {ac: [1, 2, 3]}
  - at: '2026-12-28T20:20:33Z'
    from: To Do
    status: In Progress
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Bump version, write release notes, update README highlight sections, run the full certification gate including Pi tests, publish the Pi package to npm and/or the Pi package gallery, and verify a fresh Pi install from the published source.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Version bumped and CHANGELOG.md updated
- [x] #2 Release notes mention Pi support
- [x] #3 Full certification gate passes including new Pi tests
- [ ] #4 Pi package is published and installable via pi install npm:@rvdbreemen/adr-kit-pi
- [ ] #5 Fresh Pi install from published source verified
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
v0.63.0 released 2026-12-28 (release PR #231, syncback #232). Remaining: AC4 npm staging approval needs maintainer 2FA (npm stage list @rvdbreemen/adr-kit-opencode; npm stage approve), then AC5 verify pi install from the published package.
<!-- SECTION:NOTES:END -->
