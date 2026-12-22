---
id: TASK-258
title: >-
  relate rewrites unrelated frontmatter, its help is wrong, and doctor checks
  only one vendored script
status: In Progress
assignee: []
created_date: '2026-12-22T09:13:14Z'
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
- [ ] #1 relate and relate --remove change only the related lines of a record with frontmatter
- [ ] #2 relate --help says the history options are ignored
- [ ] #3 adr-doctor names every project bin/ copy that differs from the bundled one
<!-- AC:END -->
