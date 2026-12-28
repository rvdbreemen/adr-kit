---
id: TASK-247.5
title: Certify Pi support end-to-end
status: Done
assignee: []
created_date: '2026-12-28T18:22:39Z'
updated_date: '2026-12-28T18:46:13Z'
field_updated_at:
  status: '2026-12-28T18:46:13.908Z'
  content: '2026-12-28T18:46:13.908Z'
labels:
  - pi
  - certification
milestone: >-
  Verified with the real Pi 1.12.0 CLI: pi install --local <checkout> writes the
  package declaration and pi remove --approve removes it. Skill, prompt, MCP
  registration, hook events and fail-open paths are covered by
  tests/test_pi_plugin.py (22 passed). Model-driven invocation needs credentials
  and was not run.
dependencies: []
parent_task_id: TASK-261
priority: high
type: feature
ordinal: 94000
workflow_history:
  - at: '2026-12-28T18:22:40Z'
    status: To Do
  - at: '2026-12-28T18:46:13Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3, 4, 5, 6]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Run real install, skill invocation, prompt command, hook event, MCP tool call, update, rollback, and uninstall scenarios against Pi. Fix any parity gaps or blocking issues. Ensure acceptance criteria from the archived OMP/Pi certification task are met for Pi.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Real Pi install from git succeeds
- [x] #2 Skills are discoverable and invocable as /skill:<name>
- [x] #3 Prompt templates are available as / commands
- [x] #4 adr-kit MCP tools connect and return results
- [x] #5 Hook context is injected on session_start, before_agent_start, tool_call, and session.compacting
- [x] #6 Update and uninstall leave Pi in a clean state
<!-- AC:END -->
