---
id: TASK-248
title: Validate @adr citations in code against the ADR set
status: To Do
assignee: []
created_date: '2026-12-20T22:33:57Z'
labels: []
dependencies: []
priority: high
type: feature
ordinal: 90000
workflow_history:
  - at: '2026-12-20T22:33:57Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Tegenhanger van adr-inject: injectie wijst van ADR naar code, citaties van code naar ADR. Een comment als '// @adr 14' of '# @adr ADR-014' in code/config (niet Markdown) wordt gecontroleerd: faalt wanneer de ADR niet bestaat, Superseded is (noem opvolger), Deprecated/historisch is, of wanneer het citerende bestand buiten de paths/scope van die ADR valt. Huidige stand: geen @adr-citatieondersteuning gevonden in bin/, hooks/, docs/. Vereist eerst een ADR (/adr-kit:adr) voor syntaxis, ondersteunde ID-vormen en waar de check draait. Bron: vergelijking met luochang212/adr-kit (v0.42.0, TypeScript, npm-pakket adr-kit). (zie daar src/core/markers.ts en ADR 26, 46).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Nieuwe ADR vastgelegd voor citatiesyntaxis en controlelocatie (lint, judge pre-commit en/of guardian)
- [ ] #2 Deterministische check met file:line-meldingen voor ontbrekende, superseded, historische en out-of-scope citaties
- [ ] #3 Pre-commit leest de staged blob, niet de worktree
- [ ] #4 Guardian of status rapporteert code die nog een gearchiveerde/superseded ADR citeert
- [ ] #5 Latency blijft binnen het 2s-budget van tests/fixtures/cli/latency-corpus.json
- [ ] #6 Volledige pytest-run groen
<!-- AC:END -->
