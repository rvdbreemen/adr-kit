---
id: TASK-252
title: Reject ADR path scopes whose static anchor does not exist
status: To Do
assignee: []
created_date: '2026-12-20T22:33:58Z'
labels: []
dependencies: []
priority: medium
type: enhancement
ordinal: 94000
workflow_history:
  - at: '2026-12-20T22:33:58Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
adr-judge --check-scope vangt een Enforcement path_glob die niets matcht. Aanvullend: valideer dat het statische directory-anker (of het volledige letterlijke pad) van elke scope/paths-glob bestaat, zodat een rename faalt in lint i.p.v. stil wees te raken, en weiger vormen die valideren maar nooit matchen (trailing slash, leading ./, dubbele slash, kale '.', letterlijke directorynaam zonder /**, wildcard onder een bestand zoals package.json/**). Eerst verifiëren welke van deze gevallen adr-lint nu al afvangt. Bron: vergelijking met luochang212/adr-kit (v0.42.0, TypeScript, npm-pakket adr-kit). (zie daar docs/record-format.md, ADR 22, 50).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Inventarisatie van wat adr-lint/--check-scope nu al afvangt, vastgelegd in de taak
- [ ] #2 adr-lint meldt ontbrekend anker en de nooit-matchende vormen met ADR en regel
- [ ] #3 Pre-commit faalt wanneer een staged verwijdering een letterlijk scope-pad laat wees raken
- [ ] #4 Volledige pytest-run groen
<!-- AC:END -->
