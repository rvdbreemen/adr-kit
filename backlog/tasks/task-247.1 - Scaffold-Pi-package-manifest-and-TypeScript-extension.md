---
id: TASK-247.1
title: Scaffold Pi package manifest and TypeScript extension
status: Done
assignee: []
created_date: '2026-12-28T18:22:25Z'
updated_date: '2026-12-28T18:43:51Z'
field_updated_at:
  status: '2026-12-28T18:43:51.386Z'
  content: '2026-12-28T18:43:51.386Z'
labels:
  - pi
  - typescript
  - mcp
dependencies: []
parent_task_id: TASK-247
priority: high
type: feature
ordinal: 90000
workflow_history:
  - at: '2026-12-28T18:22:25Z'
    status: To Do
  - at: '2026-12-28T18:22:50Z'
    from: To Do
    status: In Progress
  - at: '2026-12-28T18:43:51Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Create the Pi package adapter: add pi key to package.json, create pi/extension.ts that registers the adr-kit MCP server, maps Pi lifecycle events to hooks/adr-hook.py, injects system instructions and ADR context, and handles fail-open behavior and idempotency. Reuse existing skills/ and add Pi prompts under prompts/pi-cli/.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 package.json has a pi manifest pointing to pi/extension.ts, skills/, and prompts/pi-cli/
- [x] #2 pi/extension.ts registers the adr-kit MCP server with the resolved runtime root and python interpreter
- [x] #3 Pi events session_start, before_agent_start, tool_call, tool_result, and session.compacting are forwarded to hooks/adr-hook.py
- [x] #4 Fail-open behavior: hook errors/timeouts/non-zero exits never block Pi
- [x] #5 Duplicate-load protection prevents multiple package instances from running hooks twice
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Starting implementation: create pi/extension.ts, update package.json, add prompts/pi-cli/.
<!-- SECTION:NOTES:END -->
