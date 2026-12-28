---
id: TASK-253
title: Claim @rvdbreemen/adr-kit as a thin npm name-holder package
status: Done
assignee: []
created_date: '2026-12-21T08:36:23Z'
updated_date: '2026-12-28T21:15:17Z'
field_updated_at:
  content: '2026-12-28T21:15:17.620Z'
  status: '2026-12-28T21:15:17.620Z'
labels: []
dependencies: []
priority: medium
type: chore
ordinal: 95000
workflow_history:
  - at: '2026-12-28T21:15:17Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
The npm scope @rvdbreemen/adr-kit is unclaimed while the unscoped adr-kit belongs to an unrelated project (luochang212/adr-kit). Publish a thin name-holder package (package.json, README, LICENSE at version 0.61.1) that points at the repository and @rvdbreemen/adr-kit-opencode, so the canonical scoped name cannot be taken by a third party. The first publish is a manual bootstrap by the maintainer with npm 2FA; npm Trusted Publishers only work on an existing package.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 npm/adr-kit/ holds package.json, README.md and LICENSE for @rvdbreemen/adr-kit@0.61.1
- [x] #2 The package tarball contains only README.md, LICENSE and package.json (npm publish --dry-run)
- [x] #3 npm/adr-kit/package.json is registered in packaging/version-sites.json and the release-version check passes
- [x] #4 README names the GitHub repository as the only source and states that the unscoped npm adr-kit is not this project
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Prepared in npm/adr-kit/ (package.json + README + LICENSE) and registered as a regex site in packaging/version-sites.json; json kind collided with the plugin-manifest name check in bump-version, regex is how the root package.json is declared. Test fixture test_bump_version.py now carries the holder package.json. Full pytest on Windows: 2162 passed, 25 skipped, 3 failed (test_adr_readiness_ci shallow clone file URI, test_guardian_entry_portability x2) — all three fail identically on origin/dev 9d5eab7, environmental. Remaining human step: npm login + npm publish --access public in npm/adr-kit (local npm token returns 401). Renumbered from TASK-247 because PR #221 took that id.

2026-12-28: publish-adr-kit-npm.yml toegevoegd op main en gedispatcht voor v0.63.0; staging faalde met ENEEDAUTH omdat npm nog geen Trusted Publisher voor @rvdbreemen/adr-kit heeft. Handmatig: npm login; cd npm/adr-kit; npm publish --access public (2FA), of eerst Trusted Publisher koppelen aan rvdbreemen/adr-kit + publish-adr-kit-npm.yml.

2026-12-28: @rvdbreemen/adr-kit@0.63.0 gepubliceerd (latest).
<!-- SECTION:NOTES:END -->
