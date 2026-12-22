---
id: TASK-256
title: SessionStart writes an ADR index into projects that never adopted ADR Kit
status: Done
assignee: []
created_date: '2026-12-22T09:12:48Z'
updated_date: '2026-12-22T09:50:53Z'
labels:
  - bug
dependencies: []
priority: high
ordinal: 98000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Regression in v0.61.1 (TASK-242), found in review CR-001. A missing ADR-INDEX.json counts as stale without any check that the project uses ADR Kit. Reproduced: a repository with only docs/adr/ADR-001-*.md and a hand-written README.md gets ADR-INDEX.json, ADR-INDEX.md and an index block appended to README.md on SessionStart. v0.61.0 wrote no index there. .adr-kit.local.json is no adoption marker: the hook writes that file itself.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 SessionStart, UserPromptSubmit and PreToolUse leave a project without adoption evidence without index files, README changes or a notice
- [x] #2 An adopted project whose ADR-INDEX.json is missing is still repaired
- [x] #3 The regression test fails on the v0.61.1 code
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
A missing index is repaired only with adoption evidence: ADR-INDEX.md, .adr-kit.json, an installed guide, the README index block, or an ADR whose status history names adr-kit (one of the five newest). New tests: 6 failed on the v0.61.1 code; green in CI on Linux, macOS and Windows (PR #225). An independent review found the template-written first ADR case; it is covered.
<!-- SECTION:FINAL_SUMMARY:END -->
