---
id: TASK-262
title: The Pi extension only loads under Bun and fails on Node-based Pi
status: Done
assignee: []
created_date: '2026-12-28T22:32:40Z'
updated_date: '2026-12-28T22:33:49Z'
field_updated_at:
  status: '2026-12-28T22:33:49.358Z'
  content: '2026-12-28T22:33:49.359Z'
labels: []
dependencies: []
priority: high
type: bug
ordinal: 103000
workflow_history:
  - at: '2026-12-28T22:32:40Z'
    status: In Progress
  - at: '2026-12-28T22:33:49Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
pi/extension.ts calls Bun.spawn/spawnSync/which directly, and calls pi.setLabel('ADR Kit') from the factory. Pi runs extensions under Node (jiti) on Node-based installs, so import fails with 'Bun is not defined'; setLabel is a session-entry label in Pi 1.12 and throws 'Extension runtime not initialized' during loading. The Bun-based test harness masked both.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The Pi extension loads and registers its handlers on Node without a Bun global
- [x] #2 No call to pi action methods that are unavailable during extension loading
- [x] #3 tests/test_pi_plugin.py drives the extension under Node when available and passes
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
pi/extension.ts now uses node:child_process spawn/spawnSync and a PATHEXT-aware PATH lookup instead of Bun.spawn/spawnSync/which, and the factory no longer calls pi.setLabel (a session-entry label in Pi 1.12 that throws while the extension loads). The Pi extension harness in tests/test_pi_plugin.py prefers Node (type stripping) with Bun as fallback, and a static regression test forbids the Bun runtime symbols and setLabel. tests/test_pi_plugin.py: 24 passed under Node 26 on Windows.
<!-- SECTION:FINAL_SUMMARY:END -->
