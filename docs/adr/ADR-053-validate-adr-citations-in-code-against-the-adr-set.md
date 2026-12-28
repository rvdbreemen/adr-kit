---
id: "ADR-053"
title: "Validate @adr citations in code against the ADR set"
status: "Accepted"
date: "2026-12-28"
binding: false
gate: null
documents_shipped: false
verified_in: []
supersedes: []
superseded_by: null
related:
  - "ADR-004"
  - "ADR-010"
  - "ADR-028"
topics:
  - "adr citations"
  - "code traceability"
  - "lint"
aliases:
  - "@adr citation check"
  - "code to ADR citations"
components:
  - "bin/adr-citations"
  - "adr-lint"
symbols: []
context_scope: "selective"
format: "madr"
---

<!-- markdownlint-disable MD025 -->

# ADR-053 Validate @adr citations in code against the ADR set

## Status

Accepted, 2026-12-28.

## Status History

```yaml
status_history:
  - date: 2026-12-28
    status: Proposed
    changed_by: "User: Claude"
    reason: Initial proposal
    changed_via: adr-kit
  - date: 2026-12-28
    status: Accepted
    changed_by: "User: Robert van den Breemen"
    reason: Accepted to record citation syntax and the deterministic check location
    changed_via: adr-kit lifecycle
```

## Context and Problem Statement

The kit can point from an ADR to the code it governs (Enforcement path globs,
verified_in), but nothing points back from code to a decision. A comment such
as `// @adr ADR-014` is a useful trace, yet a free-form convention rots: the
ADR may be deleted, superseded, retired, or a file may cite a decision whose
declared scope does not cover it, and no check notices.

## Decision Drivers

* Traceability from code back to decisions should be machine-checked, not
  trusted.
* Deterministic checks only; no model call in a per-commit path (ADR-004).
* The syntax stays a plain comment so it works in every language.

## Considered Options

* A new `adr-citations` check with a comment syntax, run on the staged diff by
  pre-commit and reported by the guardian.
* Extend `adr-lint` only (ADR-file scope only; it never reads code files).
* Leave it as a convention with no check.

## Decision Outcome

Chosen option: **a dedicated `bin/adr-citations` check with a comment syntax**,
because lint reads ADR files and the citation lives in code/config.

Syntax: a code or configuration line (not Markdown) carrying
`@adr ADR-014` or `@adr 14` cites ADR-014. The citation is checked:

* **missing** — the ADR does not exist in the set;
* **superseded** — the ADR is Superseded, naming its successor;
* **historical** — the ADR is Deprecated, Rejected or Retired;
* **out-of-scope** — the citing file lies outside that ADR's declared
  Enforcement path scope.

Findings print as `file:line` messages. The check runs from the pre-commit hook
against the **staged blob** (not the worktree) when files change, and the
guardian reports code that still cites an archived or superseded ADR.

### Confirmation

`tests/test_adr_citations.py` covers every kind of finding, the staged-blob
path, and the guardian report. The check is bounded and deterministic.

## Consequences

- A stale or out-of-scope citation fails the pre-commit gate instead of
  silently misleading a reader.
- The check is a plain comment scan with no model call; its cost is bounded.

## Related Decisions

- ADR-004 (layered ADR context injection)
- ADR-010 (client outcome contract)
- ADR-028 (related links)

## References

- `bin/adr_citations.py`
- `tests/test_adr_citations.py`

## Decision Contract

### Must

* Accept `@adr ADR-NNN` and `@adr NNN` in code and configuration comments.
* Report missing, superseded, historical and out-of-scope citations with
  `file:line`.
* Read the staged blob in the pre-commit path.

### Must Not

* Treat Markdown files as code citations.
* Call a model or network from the check.

### Exceptions

* None.

### Verification

* `python bin/adr-citations --repo-root . --adr-dir docs/adr`
* `python -m pytest -q tests/test_adr_citations.py`
