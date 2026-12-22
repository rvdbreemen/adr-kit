---
id: TASK-257
title: >-
  Codex Windows hook launcher starts a second PowerShell and roughly doubles
  latency
status: In Progress
assignee: []
created_date: '2026-12-22T09:12:57Z'
labels:
  - bug
dependencies: []
priority: medium
ordinal: 99000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Review CR-002, introduced in v0.61.1 (TASK-244). commandWindows starts powershell.exe, which starts cmd.exe, which starts Python. Interleaved medians on a loaded machine: 1426 ms before, 2914 ms after, worst run 4819 ms against a 5 s timeout. It also leaves the shared console code page at 65001.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 commandWindows works through the Codex PowerShell pipeline and the cmd fallback without starting PowerShell itself
- [ ] #2 Paths with spaces, ampersand, parentheses and exclamation marks work; a missing root or wrapper exits 0 silently
- [ ] #3 Non-ASCII input and a UTF-8 BOM reach the hook intact
- [ ] #4 Interleaved before and after timings are recorded
<!-- AC:END -->
