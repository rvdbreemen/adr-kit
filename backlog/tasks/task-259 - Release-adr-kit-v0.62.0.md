---
id: TASK-259
title: Release adr-kit v0.62.0
status: Done
assignee: []
created_date: '2026-12-22T09:34:20Z'
updated_date: '2026-12-22T12:33:17Z'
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
- [x] #1 Version sites and release notes prepared and release verification passes
- [x] #2 The release PR lands on main and the workflow-created tag equals the merge commit
- [x] #3 npm staging verified; latest checked after the maintainer approves with 2FA
- [x] #4 The release is merged back into dev and branch sync passes
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
v0.62.0 released on 2026-12-22. PR #226 merged as 5b41eb9 with all 14 checks passing; tag v0.62.0 resolves to the same commit and the GitHub Release is public. npm latest for @rvdbreemen/adr-kit-opencode is 0.62.0 and its shasum 19715e7c equals the tarball the workflow staged. Sync-back PR #227 merged; branch sync passes. Not done: updating the client plugins on the maintainer's machine, publishing the name-holder @rvdbreemen/adr-kit 0.62.0 (npm still has 0.61.1), and live Codex and Hermes sessions.
<!-- SECTION:FINAL_SUMMARY:END -->
