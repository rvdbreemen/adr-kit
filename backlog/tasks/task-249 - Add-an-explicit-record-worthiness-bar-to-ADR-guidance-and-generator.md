---
id: TASK-249
title: Add an explicit record-worthiness bar to ADR guidance and generator
status: To Do
assignee: []
created_date: '2026-12-20T22:33:57Z'
labels: []
dependencies: []
priority: high
type: enhancement
ordinal: 91000
workflow_history:
  - at: '2026-12-20T22:33:57Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Omdat adr-kit ADR's goedkoop maakt (generator, grilling), groeit het risico op ruis-ADR's die injectie en judge verwateren. Neem een expliciet criterium op: leg alleen vast wat code, tests en bestaande docs niet betrouwbaar uitleggen; weeg belang, reikwijdte, levensduur, bestendigheid tegen veroudering en verborgenheid; routine-upgrades zijn geen besluit; een bestaande ADR is geen precedent; benoem een veto-test. Bron: vergelijking met luochang212/adr-kit (v0.42.0, TypeScript, npm-pakket adr-kit). (zie daar ADR 45, 54 en docs/recording-evaluation.md).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 .adr-kit/ADR-guide.md bevat de worthiness-bar met voorbeelden van wel/niet vastleggen
- [ ] #2 Generator-agent en /adr-kit:adr en /adr-kit:grill passen de bar toe en kunnen 'geen ADR nodig' als uitkomst geven
- [ ] #3 Wijziging staat in canonieke bestanden; build-client-adapters --check geeft changed=0
<!-- AC:END -->
