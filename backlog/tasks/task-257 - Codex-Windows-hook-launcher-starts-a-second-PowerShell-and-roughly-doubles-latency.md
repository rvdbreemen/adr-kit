---
id: TASK-257
title: >-
  Codex Windows hook launcher starts a second PowerShell and roughly doubles
  latency
status: Done
assignee: []
created_date: '2026-12-22T09:12:57Z'
updated_date: '2026-12-22T09:50:55Z'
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
- [x] #1 commandWindows works through the Codex PowerShell pipeline and the cmd fallback without starting PowerShell itself
- [x] #2 Paths with spaces, ampersand, parentheses and exclamation marks work; a missing root or wrapper exits 0 silently
- [x] #3 Non-ASCII input and a UTF-8 BOM reach the hook intact
- [x] #4 Interleaved before and after timings are recorded
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
commandWindows runs cmd.exe /v:on directly; run-hook.cmd turns delayed expansion off again and the hook decoder strips a BOM. Interleaved timing with a stub hook on a loaded machine, 4 runs each: median 1730 ms before, 745 ms after. With the code page reset before each run, encoding results matched the old launcher in all five shell cases, and the console code page is no longer left at 65001. Windows contract tests pass in CI (PR #225). Not verified: a live Codex session. Default Windows PowerShell 5.1 still turns non-ASCII into question marks before our command sees it, as in v0.61.1.
<!-- SECTION:FINAL_SUMMARY:END -->
