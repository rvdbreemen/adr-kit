---
id: TASK-247.3
title: Update installer and sync scripts for Pi
status: To Do
assignee: []
created_date: '2026-12-28T18:22:32Z'
labels:
  - pi
  - installer
dependencies: []
parent_task_id: TASK-247
priority: high
type: feature
ordinal: 92000
workflow_history:
  - at: '2026-12-28T18:22:33Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Extend scripts/install-agent-envs.py and scripts/sync-agent-plugins.py to detect Pi, install the ADR Kit Pi package from git/npm/local sources, pin the version, handle update/remove, preserve unrelated Pi config, and report doctor-style verification. Ensure the Pi package is included in the release artifact set.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 install-agent-envs.py supports --clients pi
- [ ] #2 Pi package can be installed from git, npm, or local path
- [ ] #3 Update/remove preserve unrelated Pi settings and are idempotent
- [ ] #4 scripts/sync-agent-plugins.py generates the Pi manifest and includes it in the release package
- [ ] #5 Doctor output reports Pi package load and MCP bridge status
<!-- AC:END -->
