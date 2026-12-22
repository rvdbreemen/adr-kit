---
id: TASK-258
title: >-
  relate rewrites unrelated frontmatter, its help is wrong, and doctor checks
  only one vendored script
status: Done
assignee: []
created_date: '2026-12-22T09:13:14Z'
updated_date: '2026-12-22T09:50:56Z'
labels:
  - bug
dependencies: []
priority: medium
ordinal: 100000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Review CR-003, CR-004 and CR-005. relate re-renders all frontmatter: comments vanish and tags: [a, b] becomes a string, while the 0.61.1 changelog says only related changes. relate --help says --changed-by refuses without a signer, which is no longer true. TASK-242 AC#3 asked for any vendored script; adr-doctor compares only adr-lint.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 relate and relate --remove change only the related lines of a record with frontmatter
- [x] #2 relate --help says the history options are ignored
- [x] #3 adr-doctor names every project bin/ copy that differs from the bundled one
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
relate edits only related item lines, keeps comments, refuses a duplicate key and reads frontmatter behind a BOM; on this repository it changed one line per linked ADR. Help corrected. adr-doctor check vendored-scripts replaces vendored-adr-lint and names every drifted copy. Tests failed on the old code and pass in CI (PR #225).
<!-- SECTION:FINAL_SUMMARY:END -->
