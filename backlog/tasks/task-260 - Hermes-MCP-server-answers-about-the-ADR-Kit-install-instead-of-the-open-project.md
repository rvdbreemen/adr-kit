---
id: TASK-260
title: >-
  Hermes MCP server answers about the ADR Kit install instead of the open
  project
status: Done
assignee: []
created_date: '2026-12-22T12:21:09Z'
updated_date: '2026-12-22T12:23:01Z'
labels: []
dependencies: []
ordinal: 102000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
clients/installer/hermes.py registers adr-mcp with --root <ADR Kit runtime>. --root is the project the tools operate on, so in any other project every call without project_root reports ADR Kit's own ADRs. Found by the Codex review of PR #226. Hermes starts a stdio server without a configured cwd in the session's working directory (tools/mcp/transport.py, _stdio_launch), and adr-mcp falls back to its cwd.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 The registration has no --root; the server reports the ADRs of the directory it starts in
- [x] #2 Reinstalling replaces an existing registration that has --root
- [x] #3 relate writes a new related block at the indentation of an indented frontmatter
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The registration no longer passes --root, and a registration that does is replaced on reinstall. A test starts the registered server in a separate project and gets that project's ADRs, not ADR Kit's. The new tests failed on the old code (5 failed) and pass now; full matrix on PR #226. Not verified: a live Hermes session; the working directory was read from the installed Hermes v1.0.8 source.
<!-- SECTION:FINAL_SUMMARY:END -->
