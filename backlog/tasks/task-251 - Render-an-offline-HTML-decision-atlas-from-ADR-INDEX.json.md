---
id: TASK-251
title: Render an offline HTML decision atlas from ADR-INDEX.json
status: To Do
assignee: []
created_date: '2026-12-20T22:33:58Z'
labels: []
dependencies: []
priority: low
type: feature
ordinal: 93000
workflow_history:
  - at: '2026-12-20T22:33:58Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Een enkel zelfstandig HTML-bestand (geen server/CDN) met beslissingskaart, tijdlijn, supersessie- en relatieketens en een doorzoekbare lijst van alle ADR's met volledige tekst. Nuttig voor communicatie naar architectuurteams en bestuurlijke verantwoording. Data staat al in docs/adr/ADR-INDEX.json. Bron: vergelijking met luochang212/adr-kit (v0.42.0, TypeScript, npm-pakket adr-kit). (zie daar 'adrkit atlas' en ADR 9, 11, 39).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Nieuw commando (bijv. bin/adr-atlas) schrijft een offline HTML uit het index, stdlib-only
- [ ] #2 Toont lifecycle-status, supersedes/superseded-by en relaties; historische ADR's apart gemarkeerd
- [ ] #3 Deterministisch: zelfde index geeft byte-identieke output
- [ ] #4 Respecteert ADR-010 regellimieten
<!-- AC:END -->
