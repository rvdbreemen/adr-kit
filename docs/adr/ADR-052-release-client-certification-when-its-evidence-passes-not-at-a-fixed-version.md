---
id: "ADR-052"
title: "Release client certification when its evidence passes, not at a fixed version"
status: "Accepted"
date: "2026-12-22"
binding: false
gate: null
documents_shipped: false
verified_in: []
supersedes: []
superseded_by: null
related:
  - "ADR-048"
  - "ADR-050"
  - "ADR-051"
topics:
  - "client certification"
  - "release versioning"
aliases:
  - "v0.62.0 reservation"
  - "certification vehicle"
components:
  - "release process"
symbols: []
context_scope: "selective"
format: "madr"
---

<!-- markdownlint-disable MD025 -->

# ADR-052 Release client certification when its evidence passes, not at a fixed version

## Status

Accepted, 2026-12-22.

## Status History

```yaml
status_history:
  - date: 2026-12-22
    status: Proposed
    changed_by: "User: Claude"
    reason: Initial proposal
    changed_via: adr-kit
  - date: 2026-12-22
    status: Accepted
    changed_by: "User: Robert van den Breemen"
    reason: The maintainer chose to release v0.62.0 before OMP and Hermes certification and accepted this record on 2026-12-22
    changed_via: adr-kit lifecycle
```

## Context and Problem Statement

ADR-050 and ADR-051 accept OMP and Hermes as certified clients. Both also name
the release that carries the certification: v0.62.0. TASK-254 turned that into
an acceptance criterion: v0.62.0 is cut only after both clients pass the
release gate.

On 2026-12-22 neither client has a native record; `tests/certification/` holds
records for Claude, Codex and Copilot only. Meanwhile `dev` carries native
Hermes support, a new feature, and a fix for a regression in v0.61.1 that
writes index files into projects that never adopted ADR Kit (TASK-256).

Semantic versioning asks for a minor version for a release with a new feature.
The next minor version is the reserved one. Either the fix waits for
certification work of unknown length, or the feature ships under a patch
version, or the reservation goes.

## Decision Drivers

* A regression fix should not wait for unrelated certification work.
* The version number should say what a release contains (Semantic Versioning).
* No document claims certification before a native record passes (ADR-048).

## Considered Options

* Release v0.62.0 now and tie certification to evidence, not to a version.
* Release v0.61.2 from `dev` and keep the reservation.
* Hold the release until OMP and Hermes are certified.

## Decision Outcome

Chosen option: **release v0.62.0 now and tie certification to evidence, not to
a version**, because the fix reaches users at once and the version number stays
honest about the new feature. The maintainer chose this on 2026-12-22 from the
three options above.

This amends ADR-050 and ADR-051 on one point: where they name v0.62.0 as the
release that carries certification, read "the first release whose native record
for that client passes". What certification requires does not change.

### Confirmation

The v0.62.0 release notes, README and client pages describe OMP and Hermes as
native with certification in progress. The generated support matrix claims
certification only from a passing record.

## Decision Contract

### Must

* Certify OMP and Hermes in the first release whose native record for that
  client passes the release gate.
* Describe both as native, certification in progress, until then.

### Must Not

* Reserve a version number for certification work.
* Claim certification without a passing native record (ADR-048).

### Exceptions

* None.

### Verification

* `tests/test_client_certification.py` checks the records and the gate.
* `docs/client-support.md` is generated from the retained evidence.

## Consequences

### Positive

* Fixes and features ship when they are ready.
* A later certification needs no change to earlier promises.

### Negative

* Readers of ADR-050 and ADR-051 find a version there that no longer applies.
  The reciprocal `related` link leads them to this record.
* Without a target version, certification can drift. TASK-240 and TASK-254
  stay open and carry the work.

## Pros and Cons of the Options

### Release v0.62.0 now

* Good, because the regression fix ships at once under a correct version.
* Bad, because it breaks a promise recorded in two Accepted ADRs.

### Release v0.61.2 from `dev`

* Good, because the promise stays intact and the fix ships at once.
* Bad, because a patch version would carry a new client integration.

### Hold the release

* Good, because v0.62.0 would mean what the ADRs said.
* Bad, because v0.61.1 users keep a hook that writes into unrelated projects.

## Open Questions

None.

## Related Decisions

* ADR-048 certifies each client per platform from native evidence.
* ADR-050 accepts OMP as the fourth certified client; amended here.
* ADR-051 accepts Hermes as the fifth certified client; amended here.

## References

* `tests/certification/`
* `docs/clients/omp.md`, `docs/clients/hermes.md`
* Semantic Versioning 2.0.0: https://semver.org/spec/v2.0.0.html
