---
id: TASK-249
title: Add an explicit record-worthiness bar to ADR guidance and generator
status: Done
assignee: []
created_date: '2026-12-20T22:33:57Z'
updated_date: '2026-12-28T21:18:41Z'
field_updated_at:
  content: '2026-12-28T21:18:41.864Z'
  status: '2026-12-28T21:18:41.864Z'
labels: []
dependencies: []
priority: high
type: enhancement
ordinal: 91000
workflow_history:
  - at: '2026-12-20T22:33:57Z'
    status: To Do
  - at: '2026-12-28T21:18:41Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Because adr-kit makes ADRs cheap to write (generator, grilling), the risk of noise ADRs that dilute injection and the judge grows. Add an explicit bar: record only what code, tests and existing docs cannot reliably explain; weigh importance, breadth of impact, longevity, resistance to going stale and hiddenness; routine upgrades are not decisions; an existing ADR is no precedent for similar ones; name a veto test. Source: comparison with luochang212/adr-kit (v0.42.0, TypeScript, npm package adr-kit). (see its ADRs 45, 54 and docs/recording-evaluation.md).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 .adr-kit/ADR-guide.md contains the worthiness bar with examples of what to record and what not to
- [x] #2 The generator agent, /adr-kit:adr and /adr-kit:grill apply the bar and can conclude 'no ADR needed'
- [x] #3 Change made in canonical files; build-client-adapters --check reports changed=0
<!-- AC:END -->
