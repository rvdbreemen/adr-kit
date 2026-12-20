---
id: TASK-247
title: Disambiguate adr-kit from the unrelated npm package adr-kit in install docs
status: Done
assignee: []
created_date: '2026-12-20T22:33:57Z'
updated_date: '2026-12-20T22:34:27Z'
field_updated_at:
  status: '2026-12-20T22:34:27.954Z'
  content: '2026-12-20T22:34:27.954Z'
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
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Een onafhankelijk project, luochang212/adr-kit, publiceert het ongescopete npm-pakket 'adr-kit' (CLI 'adrkit', skills adrkit-* in .agents/). Een agent die INSTALL-AGENT.md volgt of 'installeer adr-kit' leest kan via 'npm i -g adr-kit' bij dat project uitkomen. Gekozen scenario B: alleen documenteren, niet hernoemen. Bron: vergelijking met luochang212/adr-kit (v0.42.0, TypeScript, npm-pakket adr-kit).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 INSTALL-AGENT.md zegt vroeg en expliciet dat 'npm install adr-kit' / 'adrkit' een ander project installeert en nooit de installroute is
- [x] #2 TROUBLESHOOTING.md heeft een entry voor het herkennen en verwijderen van het verkeerde pakket (adrkit-commando, .agents/skills/adrkit-*, adr/-map met vier lifecycle-mappen)
- [x] #3 Wijziging staat in canonieke bestanden; build-client-adapters --check geeft changed=0
<!-- AC:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
INSTALL-AGENT.md waarschuwt direct na de intro dat npm 'adr-kit'/'adrkit' een ander project is; TROUBLESHOOTING.md heeft de sectie 'Wrong package: npm adr-kit' met herkenning en veilige verwijdering. build-client-adapters --check: changed=0; tests/test_documentation_contracts.py groen.
<!-- SECTION:FINAL_SUMMARY:END -->
