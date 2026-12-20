---
id: TASK-247
title: Disambiguate adr-kit from the unrelated npm package adr-kit in install docs
status: Done
assignee: []
created_date: '2026-12-20T22:33:57Z'
updated_date: '2026-12-20T22:35:15Z'
field_updated_at:
  status: '2026-12-20T22:34:27.954Z'
  content: '2026-12-20T22:35:15.782Z'
labels: []
dependencies: []
priority: medium
type: docs
ordinal: 89000
workflow_history:
  - at: '2026-12-20T22:33:57Z'
    status: To Do
  - at: '2026-12-20T22:34:27Z'
    from: To Do
    status: Done
    checked: {ac: [1, 2, 3]}
  - at: '2026-12-20T22:35:15Z'
    checked: {ac: [1, 2, 3]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
An unrelated project, luochang212/adr-kit, publishes the unscoped npm package 'adr-kit' (command 'adrkit', skills adrkit-* in .agents/). An agent following INSTALL-AGENT.md or told to 'install adr-kit' can end up there via 'npm i -g adr-kit'. Chosen scenario: document, do not rename. Source: comparison with luochang212/adr-kit (v0.42.0, TypeScript, npm package adr-kit).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 INSTALL-AGENT.md states early and explicitly that 'npm install adr-kit' / 'adrkit' installs a different project and is never the install route
- [x] #2 TROUBLESHOOTING.md has an entry on recognising and removing the wrong package (adrkit command, .agents/skills/adrkit-*, adr/ directory with four lifecycle folders)
- [x] #3 Change made in canonical files; build-client-adapters --check reports changed=0
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
INSTALL-AGENT.md warns right after the intro that npm 'adr-kit'/'adrkit' is a different project; TROUBLESHOOTING.md gains 'Wrong package: npm adr-kit' with recognition signs and safe removal. build-client-adapters --check: changed=0; tests/test_documentation_contracts.py passes.
<!-- SECTION:FINAL_SUMMARY:END -->
