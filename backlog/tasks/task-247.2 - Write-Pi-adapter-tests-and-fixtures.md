---
id: TASK-247.2
title: Write Pi adapter tests and fixtures
status: Done
assignee: []
created_date: '2026-12-28T18:22:28Z'
updated_date: '2026-12-28T18:45:27Z'
field_updated_at:
  status: '2026-12-28T18:45:27.989Z'
  content: '2026-12-28T18:45:27.989Z'
labels:
  - pi
  - tests
dependencies: []
parent_task_id: TASK-247
priority: high
type: feature
ordinal: 91000
workflow_history:
  - at: '2026-12-28T18:22:29Z'
    status: To Do
  - at: '2026-12-28T18:45:27Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Add automated certification tests for the Pi adapter. Cover package manifest validation, extension load, MCP server registration, hook invocation for each supported event, skill/prompt discovery, Python resolution, runtime root discovery, fail-open paths, Windows path quoting, and duplicate-load protection.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 tests/test_pi_plugin.py exists and runs in the certification gate
- [x] #2 tests/fixtures/pi/ contains minimal runtime root fixtures
- [x] #3 Tests assert no LLM/network calls inside hooks
- [x] #4 Tests cover fail-open on missing Python, missing runtime root, and hook timeout
- [x] #5 Tests cover Windows-style paths and quoting
<!-- AC:END -->
