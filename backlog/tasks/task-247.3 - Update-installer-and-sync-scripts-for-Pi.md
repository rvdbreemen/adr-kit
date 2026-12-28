---
id: TASK-247.3
title: Update installer and sync scripts for Pi
status: Done
assignee: []
created_date: '2026-12-28T18:22:32Z'
updated_date: '2026-12-28T19:05:17Z'
field_updated_at:
  status: '2026-12-28T19:05:17.707Z'
  content: '2026-12-28T19:05:17.708Z'
labels:
  - pi
  - installer
milestone: >-
  Pi is a detected client in the installer and settings;
  tests/test_pi_installer.py covers install/update/remove/validate; doctor
  reports pi-package and pi-mcp-bridge checks.
dependencies: []
parent_task_id: TASK-261
priority: high
type: feature
ordinal: 92000
workflow_history:
  - at: '2026-12-28T18:22:33Z'
    status: To Do
  - at: '2026-12-28T19:05:17Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Extend scripts/install-agent-envs.py and scripts/sync-agent-plugins.py to detect Pi, install the ADR Kit Pi package from git/npm/local sources, pin the version, handle update/remove, preserve unrelated Pi config, and report doctor-style verification. Ensure the Pi package is included in the release artifact set.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 install-agent-envs.py supports --clients pi
- [x] #2 Pi package can be installed from git, npm, or local path
- [x] #3 Update/remove preserve unrelated Pi settings and are idempotent
- [x] #4 scripts/sync-agent-plugins.py generates the Pi manifest and includes it in the release package
- [x] #5 Doctor output reports Pi package load and MCP bridge status
<!-- AC:END -->
