# Certify a new native client for ADR Kit

This playbook is for an agent or maintainer adding a **new certified native
client** to ADR Kit (next to `claude-code-cli`, `codex-cli`,
`github-copilot-cli`, and the pending `omp-cli` and `hermes-cli` entries). It
turns the Hermes certification (ADR-051, TASK-254) into an ordered path with
one verification command per phase. Worked example throughout: `hermes-cli`
(commit `feat/hermes-certified-client`).

Read first: ADR-010, ADR-039, ADR-043, ADR-048, ADR-049, ADR-050 and, when
present, the ADR you are implementing (write one with `bin/adr new`; status
`Proposed` until a human accepts it with `bin/adr accept ADR-NNN --confirm`).
The release gate, not this document, is the source of truth: it is defined in
`scripts/client_certification.py`, `scripts/client_evidence.py` and
`.github/workflows/release-candidate.yml`.

Rules that cost a release if broken:

- Never write native evidence by hand. An observation is a measurement on one
  clean commit with one prepared payload; every record in a bundle must share
  `prepared_payload_sha256`, `contract_date` and `release_policy`.
- A missing client event is not a pass: it is `not-run` or a declared
  degradation with a fixture. `not-run` never counts as certified.
- Certification ages out: `CERTIFICATION_MAX_AGE_DAYS = 30`.
- Acceptance of ADRs and enabling release evidence stay human-gated.

## Phase 0: Decide what you are building

1. A certified client runs the shared engines (`hooks/adr-hook.py`,
   `bin/adr-llm.py`, `bin/adr-mcp`) through a thin native artifact. If the
   client cannot host that contract, ship a native package **without**
   expanding the certified gate (the OpenCode pattern, ADR-039) instead.
2. Create the backlog task with testable acceptance criteria (see TASK-254,
   TASK-240 for OMP).
3. Write the ADR: client id, host client id (ADR-049), lifecycle mapping, every
   degradation, delivery channel, and what closes certification. Relate it to
   ADR-010 and the client ADRs. Lint: `python bin/adr-lint --strict docs/adr`.

## Phase 1: Map the client's real surface

Read the client's official documentation before copying any pattern:

- Which events exist (session, prompt, pre-edit, post-edit, shell/PR moment,
  plan exit, subagent, compaction) and what data/answer shape each event has.
- How the client exposes an environment variable to tool subprocesses, how it
  discovers skills, how it registers MCP servers and whether those commands are
  interactive or scriptable.
- How plugins are installed and removed natively (marketplace, local plugin
  directory, git identifier) and whether user state must be preserved.
- Record every gap as a named degradation in `clients/capabilities.json` plus a
  fixture under `clients/fixtures/<client>-<degradation>.json`.

## Phase 2: Registry and schema

Insert the new id everywhere the certified registry lives, in this order:

1. `scripts/client_generation_model.py`: `CLIENT_IDS` (tuple order decides which
   generated mirrors exist and how the gate reports clients) and
   `scripts/client_evidence.py`: `NATIVE_LIFECYCLE[client]` (the lifecycle
   operations native evidence must prove) plus `NATIVE_EVIDENCE_PATHS`. Add it
   before or after `omp-cli` deliberately: pending OMP is fourth, Hermes fifth.
2. `clients/capabilities.json`: the client entry with `outcomes`,
   `event_mappings`, `degradation_id`s. **Matcher pitfall:** the registry must
   not lag `hooks/manifest.json`. The manifest's `matcher` value is global per
   event; a mapping that omits `matcher` inherits the manifest's matcher. A
   capability mapping with a client-only matcher (`write_file|patch`) fails
   `tests/test_setup_project_command.py`. Express client-specific tool names in
   the adapter, not in the registry.
3. `schemas/client-capabilities.schema.json` and
   `schemas/client-certification.schema.json`: `CLIENT_IDS`, array `minItems`/
   `maxItems`, enum values, `contains` entries if present.
4. `clients/workflows.json`: prompt paths for the new client if needed.
5. `hooks/manifest.json`: client key on every event it really receives.
6. `scripts/client_support_matrix.py`, `scripts/client_evidence.py`
   (both `NATIVE_EVIDENCE_PATHS` and `NATIVE_LIFECYCLE`),
   `scripts/probe-client-events.py` (client binary table and whether the
   client exposes an event stream).
7. `scripts/adr_settings.py` defaults (`clients.<name>`) and `bin/adr-settings`
   enum for `judge.host_client`.
8. `bin/adr_llm.py`: `HOST_COMMANDS[<client-id>]` (a host command without a
   pinned model flag, ADR-043) and `hooks/adapters/__init__.py` `ADAPTERS`.
9. `prompts/<client-id>/*.md`: generate the 17 prompts from the canonical set
   with `python scripts/build-client-adapters.py`.
10. Tests that enumerate clients: `tests/test_client_capabilities_schema.py`,
    `tests/test_client_certification.py` fixtures, `tests/test_setup_project_command.py`
    `LABELS`.

Mapping modes in `clients/capabilities.json`: each `event_mappings` entry is
`native` (the client fires a real hook for this moment), `backstop` (no native
moment, a later deterministic gate such as pre-commit or the post-edit backstop
covers it), or `unsupported` (neither; the degradation is declared and a
fixture records the honest gap). Do not call a moment `native` for a hook
that receives no context on that event.

Verify: `python scripts/build-client-adapters.py --check` reports
`changed=0`; `python -m pytest -q tests/test_client_capabilities_schema.py
tests/test_setup_project_command.py`.

## Phase 3: Adapter layer

If the client's event names or answer shapes differ, add
`hooks/adapters/<client>.py` and register it in `hooks/adapters/__init__.py`
(`ADAPTERS`). The adapter translates event in/out; decisions stay in
`hooks/adr-hook.py`. If a generated mirror tree needs that module, add it to
`HOOK_RUNTIME_FILES` and regenerate, otherwise the codex/copilot trees fail on
import. `bin/adr_llm.py` is copied into generated trees too: edit the source,
never a mirror.

Verify: `python -m pytest -q tests/test_adr_hook_dispatch_matrix.py`, and the
generated trees still import (`tests/test_release_allowlist.py`).

## Phase 4: The native repo artifact

Add the thinnest artifact the client's plugin API needs (example: `hermes/`
with `plugin.yaml` and `__init__.py`; other shapes: `opencode/plugin.ts`,
`omp/extension.ts`). The artifact must:

- resolve the runtime root (env, installer pointer file, plugin parents) and
  fail open when it cannot;
- bridge hooks to `hooks/adr-hook.py` with bounded timeouts and no file
  content sent, only paths and tool names;
- hand the client the skills and root through its own API when it has one
  (Hermes: `ctx.register_skill` for every `skills/<id>/SKILL.md`,
  `ctx.register_session_env(["ADR_KIT_ROOT"], ...)` for tool subprocesses);
- never duplicate engines or prompts.

Add focused tests for the artifact (`tests/test_hermes_plugin.py`; 7 tests for
the Hermes bridge) and register the plugin version file as a release site in
`packaging/version-sites.json` (regex sites support `(?m)`; group 1 is prefix,
group 2 the version, group 3 optional suffix).

Verify: `python scripts/check-release-version.py --expect v<current>`;
`python -m pytest -q tests/test_<client>_plugin.py`.

## Phase 5: Simulated evidence and support matrix

Add the new client record to `tests/certification/simulated-pass.json`
(`evidence_mode: "simulated"`, `release_eligible` style content from the other
records, `degradations` list matching capabilities, real doc links in
`source_links` and `evidence_links`). Then render and verify the matrix:

```bash
python scripts/build-client-adapters.py \
  --certify tests/certification/simulated-pass.json \
  --candidate-commit simulated-task40 \
  --support-output docs/client-support.md --max-age-days 36500
# repeat with --check: must report no drift
```

The gate must name the new client in `docs/client-support.md` as simulated
only. `tests/test_client_certification.py` copies real observations from
`tests/certification/<client>/windows-native.json`; it stays red until Phase 9
delivers a genuine observation, so do not rename it to pass.

## Phase 6: Installer

Touch points, in order: `clients/installer/contracts.py` (`ClientId`,
`CLIENT_IDS`, `SPECS`), `detection.py` (override env key), `registrations.py`
(installed-version reader), `judge_backend.py` (`HOST_CLIENT_IDS`),
`payload.py` (`REQUIRED_INSTALL_FILES`), `packaging/public-artifacts.json`
(`include_roots` must contain the artifact directory or the prepared payload
lacks it). `clients/installer/native.py` is at its 400-line budget: put new
installer code in a new module (`clients/installer/hermes.py`) and keep only
dispatch lines in `native.py`.

For Hermes: copy `hermes/` to `$HERMES_HOME/plugins/adr-kit`, write the
prepared root into `adr-kit-root.txt`, run `hermes plugins enable adr-kit` and
`hermes config set mcp_servers.adr-kit '<json>'`. Use `hermes config set`, not
`hermes mcp add`: the latter prompts for tool selection and cancels on a
closed stdin. Guard unowned plugin directories; make a second install at the
same version and root a no-op.

Test with a fake runner and a temporary home, then prove it end to end on a
scratch `HERMES_HOME` and a scratch `--install-root` (copying the prepared
payload is slow on Windows; allow minutes), and verify the native commands
took effect: `hermes plugins list --json`, `hermes mcp list`, plugin dir,
`config.yaml`. Uninstall must leave the configuration free of `adr-kit`.

Verify: `python -m pytest -q tests/test_agent_installer.py
tests/test_hermes_installer.py` and the scratch-home run.

## Phase 7: Doctor

`bin/adr_doctor_checks.py`: add the client's hook events to `HOOK_EVENTS`
and a `check_hook_package` branch when the plugin has no `hooks.json`
(Hermes: check `$HERMES_HOME/plugins/adr-kit`, manifest `name: adr-kit`,
`__init__.py`, pointer to a runtime with `hooks/adr-hook.py`).
`bin/adr_doctor_models.py`: `client_root` (Hermes reuses the canonical root
manifests; it has no mirror tree) and the client tuple in
`build_report`. `bin/adr_doctor_probes.py`: `_native_deep` command per client
(Hermes: `hermes plugins list --json`). Regenerate mirrors after every bin
edit.

Verify: `python -m pytest -q tests/test_adr_doctor.py
tests/test_client_doctor.py` and a real `bin/adr-doctor --format json` run
against the scratch home (the Hermes checks then report healthy and the
plugin bridge resolves).

## Phase 8: Packaging, docs, release notes

- `packaging/version-sites.json` if the client manifest carries a version.
- `docs/clients/<client>.md`, a row in the README "Supported clients" table and
  the README intro list, a CHANGELOG `Unreleased` entry naming the ADR.
- Run the release driver's check (`python scripts/release.py <version>
  --status`) before proposing a version bump.

Verify: `python scripts/check-release-version.py --expect v<current>`;
`git grep -n "<client-id>"` shows no missing obvious mirror (the generated
trees come from `build-client-adapters.py`, never hand-edit them).

## Phase 9: Native evidence and the release gate

Do this on a clean commit of the candidate branch, on the platform the client
is certified on (Windows is the reference platform), with the client installed
and a prepared payload built from that same commit.

1. Record one observation per certified client:
   `tests/certification/<client>/windows-native.json` (schema_version 1) with
   `client`, `source_commit` = full candidate hash, `working_tree_clean: true`,
   `release_eligible: true`, `adr_kit_version`, `client_version`,
   `prepared_payload_sha256`, `official_contract.url` (https), `environment`,
   `native_lifecycle` (must be true for every entry in
   `NATIVE_LIFECYCLE[client]`), `discovery`, `smoke`, `latency_evidence`
   (method `adr-kit-hook-latency-v1`, at least 30 samples, `all_targets_met`),
   `evidence_links`, `degradations`, and the `certification` outcome maps.
   Existing files in the repo from 0.36.0 are
   stale demonstrations (`release_eligible: false`) and cannot certify
   anything. An observation is backed by retained, redacted evidence
   (command output, transcript, timing); never synthesized. The generation
   benchmark the bundle carries comes from
   `packaging/client-generation-benchmark.json` and needs at least 5 samples
   per state with `timed_out: false`.
2. Gather all observations for the release into one directory and one bundle:

```bash
python scripts/build-client-adapters.py \
  --assemble-native-evidence <DIRECTORY> \
  --candidate-commit <full-sha> \
  --evidence-output <bundle.json> \
  --certify <bundle.json> --release-candidate
```

   The assembler refuses mixed payload hashes, mixed contract dates, mixed
   release policies, a non-https official contract, a dirty tree, or a stale
   contract date (30 days).
3. The optional manual workflow `.github/workflows/release-candidate.yml`
   certifies a candidate SHA against that redacted Windows evidence for all
   clients; it validates and uploads evidence and never publishes.

`NATIVE_EVIDENCE_PATHS` lists every registered certified client on purpose
(ADR-048): currently claude, codex, copilot and hermes; when OMP registers
(TASK-240) its observation joins the same bundle. If any listed client lacks a
valid observation, the assemble step cannot succeed. Hermes is therefore
certified with fresh Windows observations for all four records on one prepared
payload. No version is reserved for it (ADR-052).

## Fast-path checklist

| Phase | Core files | Verify |
|---|---|---|
| 0 | ADR, backlog task | `bin/adr-lint --strict docs/adr` |
| 1 | capabilities, fixtures | manifest/mapping test |
| 2 | client_certification, capabilities, schemas, manifest, client_*, adr_settings, adr_llm | `build-client-adapters.py --check` |
| 3 | hooks/adapters/<client>.py | dispatch-matrix test |
| 4 | artifact dir, version-sites | plugin tests, `check-release-version.py` |
| 5 | simulated-pass.json, docs/client-support.md | `--certify ... --max-age-days 36500` |
| 6 | installer contracts/detection/registrations/native/<client>.py, public-artifacts | installer tests + scratch-home E2E |
| 7 | adr_doctor_checks/models/probes | doctor tests + live doctor run |
| 8 | docs/clients/<client>.md, README, CHANGELOG | release status |
| 9 | tests/certification/<client>/windows-native.json | assemble + `--certify --release-candidate` |

## Pitfalls the Hermes run taught

1. Manifest matcher vs capabilities matcher: omit `matcher` in the mapping
   unless it equals the manifest's global matcher; otherwise the registry-lag
   test fails and the diff is misleading.
2. Mirrors: `scripts/adr_settings.py`, `clients/installer/contracts.py`,
   `detection.py`, `bin/adr_doctor_*`, `bin/adr_llm.py` are copied into the
   generated codex/copilot trees. Edit the source and run
   `build-client-adapters.py`; a forgotten regenerate shows up as
   `test_codex_payload_is_synced`, not as a client bug.
3. Line budgets: `clients/installer/native.py` caps at 400 lines; new client
   installer logic belongs in its own module.
4. Settings fixtures: adding `clients.hermes` to `scripts/adr_settings.py`
   defaults breaks tests that build a fixed settings dict
   (`planning.py` `effective_settings["clients"][name]`) until they include
   the client.
5. `hermes mcp add` is interactive (tool selection prompt, cancels on closed
   stdin). Use `hermes config set mcp_servers.adr-kit '<json>'` in automation.
6. A Hermes plugin installed outside the checkout needs the runtime root
   pointer (`adr-kit-root.txt`); without it `adr_kit_root()` fails and every
   hook goes silent (fail-open).
7. Skills in Hermes are registered by the plugin (`ctx.register_skill`), not
   copied into `$HERMES_HOME/skills`; copying would duplicate them and drift.
8. Test isolation: `ADR_KIT` in the environment overrides the pointer file, so
   plugin-root tests must `monkeypatch.delenv("ADR_KIT")`.
9. The installer E2E is slow on Windows (prepared payload copy, Defender); a
   timeout kill leaves `0.61.1.tmp` behind. Give the run minutes and inspect
   the destination instead of guessing from an empty log.
10. Duplicate backlog ids: check `backlog/tasks/` before claiming a TASK-NNN in
    commit messages; PR merges can consume the next number (TASK-247 became
    TASK-253 in the Hermes run).
