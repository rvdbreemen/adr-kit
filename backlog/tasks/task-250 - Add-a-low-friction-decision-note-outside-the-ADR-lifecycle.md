---
id: TASK-250
title: Add a low-friction decision note outside the ADR lifecycle
status: To Do
assignee: []
created_date: '2026-12-20T22:33:57Z'
labels: []
dependencies: []
priority: medium
type: feature
ordinal: 92000
workflow_history:
  - at: '2026-12-20T22:33:57Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Midden in een taak ontbreekt een goedkope parkeerplaats voor een keuze die het vastleggen waard kan zijn maar nog geen ADR-vorm heeft. Voorstel: 'adr note "<een regel>"' schrijft een regel met timestamp naar docs/adr/notes.md; buiten lint/index/inject, wel geteld door adr-status en de guardian tot de notitie is uitgewerkt (naar grilling/ADR) of verwijderd. Vergelijkbaar met 'adrkit note'. Bron: vergelijking met luochang212/adr-kit (v0.42.0, TypeScript, npm-pakket adr-kit).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 adr note schrijft atomisch naar een notes-bestand buiten de ADR-set
- [ ] #2 adr-lint, adr-index en inject negeren het bestand
- [ ] #3 adr-status en guardian tonen het aantal openstaande notities
- [ ] #4 Grill kan een notitie als bronmateriaal oppakken
<!-- AC:END -->
