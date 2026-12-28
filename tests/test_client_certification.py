"""Three-client release certification gate contracts."""

from __future__ import annotations

import copy
import datetime as dt
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/client_certification.py"
BUILD = ROOT / "scripts/build-client-adapters.py"
sys.path.insert(0, str(ROOT / "scripts"))
import client_evidence as EVIDENCE  # noqa: E402

SPEC = importlib.util.spec_from_file_location("client_certification", SCRIPT)
assert SPEC and SPEC.loader
CERTIFY = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CERTIFY
SPEC.loader.exec_module(CERTIFY)


def passing() -> dict:
    value = json.loads(
        (ROOT / "tests/certification/simulated-pass.json").read_text()
    )
    today = dt.date.today().isoformat()
    value["contract_date"] = today
    for record in value["records"]:
        record["contract_date"] = today
    return value


def errors(value: dict, release: bool = False) -> list[str]:
    return CERTIFY.validate(
        value,
        value["candidate_commit"],
        release,
        30,
    )


def test_simulated_bundle_passes_pr_gate_but_not_native_release_gate():
    value = passing()
    assert errors(value) == []
    release_errors = errors(value, release=True)
    assert len(release_errors) == 11
    assert any("real commit hash" in item for item in release_errors)
    assert sum("native release-candidate evidence missing" in item for item in release_errors) == 5
    assert sum("clean commit-bound artifact hash missing" in item for item in release_errors) == 5


def test_failing_fixture_and_missing_client_are_rejected():
    failed = json.loads(
        (ROOT / "tests/certification/simulated-fail.json").read_text()
    )
    assert CERTIFY.validate(failed, "simulated-fail", False, 36500)
    value = passing()
    value["records"].pop()
    assert "records must contain exactly the native clients" in "\n".join(errors(value))


def test_candidate_freshness_and_windows_identity_are_binding():
    value = passing()
    value["records"][0]["candidate_commit"] = "another"
    value["records"][1]["surface"] = "ide"
    value["contract_date"] = "2000-01-01"
    result = errors(value)
    assert any("candidate commit mismatch" in item for item in result)
    assert any("only a CLI identity" in item for item in result)
    assert any("stale" in item for item in result)


def test_fixture_latency_archive_inventory_and_dependency_failures_block():
    value = passing()
    record = value["records"][0]
    record["fixtures"]["hook"] = False
    record["benchmarks"][1]["p95_ms"] = 501
    record["benchmarks"][1]["writes"] = 1
    record["release_policy"]["archive_allowlist_clean"] = False
    record["inventory"]["task_40_added"] = 5
    record["dependencies"]["runtime"] = ["coverage"]
    result = errors(value)
    for expected in (
        "fixtures",
        "latency budget",
        "rewrote output",
        "archive",
        "executable budget",
        "runtime dependency",
    ):
        assert expected in "\n".join(result)


def test_same_day_release_and_policy_reversal_require_explicit_evidence():
    value = passing()
    policy = value["records"][0]["release_policy"]
    policy["stable_releases_today"] = 1
    policy["default_or_hook_reversal"] = True
    # The fixture now carries a real reversal (ADR-035 defaults adr-suggest on),
    # so the naming evidence has to be removed for this to still test the gate
    # rather than the fixture. Setting the flag alone stopped proving anything
    # the moment the flag became true for a legitimate reason.
    policy.pop("superseding_proposed_adr", None)
    result = errors(value)
    assert any("same-day stable release" in item for item in result)
    assert any("Proposed ADR" in item for item in result)


def test_a_declared_reversal_with_its_adr_named_passes():
    """The other half: the gate must accept a reversal that carries its record.

    Without this, the fixture could quietly drop `superseding_proposed_adr` and
    only the negative case above would still be exercised.
    """
    value = passing()
    policy = value["records"][0]["release_policy"]
    assert policy["default_or_hook_reversal"] is True
    assert policy["superseding_proposed_adr"] == "ADR-035"
    assert not [item for item in errors(value) if "Proposed ADR" in item]


def test_schema_and_fixture_scope_exclude_future_clients():
    raw = (
        (ROOT / "schemas/client-certification.schema.json").read_text()
        + json.dumps(passing())
    ).lower()
    for future in ("opencode", "kilocode", "kimicode", "cursor", "gemini", "qwen"):
        assert future not in raw
    assert [item["client"] for item in passing()["records"]] == list(
        CERTIFY.CLIENTS
    )


def test_public_generator_entrypoint_validates_and_renders_support_matrix(tmp_path):
    # The fixture's contract date is fixed, so under the default 30-day rule
    # this test expired 30 days after it. It passes the same wide window that
    # validate.yml passes; the freshness rule has its own test above.
    fixture = ROOT / "tests/certification/simulated-pass.json"
    output = tmp_path / "support.md"
    command = [
        sys.executable,
        str(BUILD),
        "--certify",
        str(fixture),
        "--candidate-commit",
        "simulated-task40",
        "--max-age-days",
        "36500",
        "--support-output",
        str(output),
        "--format",
        "json",
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["passed"] is True
    text = output.read_text(encoding="utf-8")
    assert text.count("| CLI |") == 5
    assert "simulated only" in text
    assert subprocess.run([*command, "--check"]).returncode == 0


def test_support_matrix_never_claims_a_fail_closed_edit_tier():
    """ADR-004 rejected a fail-closed edit gate; the document may not grant one.

    It granted one for several releases. A hardcoded paragraph called the
    pre-edit tier "the *fail-closed* floor of the injection model" and headed a
    section "no fail-closed edit floor on GitHub Copilot CLI" -- describing a
    floor ADR-004 lists under its rejected alternatives, in the document that
    tells users what each client guarantees, generated by the tool whose job is
    catching exactly this (TASK-138).

    The assertions are on the claims rather than on any one paragraph: the
    paragraph is what got rewritten and the claims are what have to stay gone.
    Matching bare words would be simpler and wrong -- the sentence that *denies*
    a fail-closed edit gate necessarily contains the phrase -- so this reads the
    document with its line wrapping collapsed and looks for the assertions.
    """
    text = CERTIFY.support_matrix(passing())
    flat = " ".join(text.split()).lower()
    for claim in (
        "names the pre-edit tier the *fail-closed* floor",
        "fail-closed floor of the injection model",
        "no fail-closed edit floor",
        "fail-closed edit tier",
    ):
        assert claim not in flat, (
            f"the generated support matrix claims {claim!r}. ADR-004 rejected a "
            "fail-closed edit gate by name: injection hooks steer, they do not "
            "block, and the absence of a pre-edit floor is not a degradation."
        )
    assert "it rejected a fail-closed edit gate by name" in flat
    assert (
        "there is no pre-edit floor on any client, and the absence of one is "
        "not a degradation" in flat
    )
    # The two tiers that do block are named, and the second one is qualified per
    # client rather than asserted flatly (ADR-023).
    assert "## Where enforcement is fail-closed" in text
    assert "commit tier" in flat and "pull-request tier" in flat
    assert "advisory only (`codex-pr-guard-advisory-only`)" in text
    assert "no native event: the commit tier is the only floor here" in text


def test_support_matrix_claims_no_degradation_that_is_not_declared():
    """Every degradation in the document comes from the capability registry."""
    text = CERTIFY.support_matrix(passing())
    declared = {
        entry["id"]: entry
        for client in json.loads(
            (ROOT / "clients/capabilities.json").read_text(encoding="utf-8")
        )["clients"]
        for entry in client.get("degradations", [])
    }
    assert declared, "capability registry declares no degradations to render"
    for entry in declared.values():
        assert entry["reason"] in text
        assert entry["user_effect"] in text


def test_failing_evidence_never_writes_support_claims(tmp_path):
    output = tmp_path / "support.md"
    result = subprocess.run(
        [
            sys.executable,
            str(BUILD),
            "--certify",
            str(ROOT / "tests/certification/simulated-fail.json"),
            "--candidate-commit",
            "simulated-task40",
            "--support-output",
            str(output),
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 1
    assert not output.exists()


OBSERVATION_DIRECTORIES = {
    "claude-code-cli": "claude",
    "codex-cli": "codex",
    "github-copilot-cli": "copilot",
    "hermes-cli": "hermes",
    "omp-cli": "omp",
}

# Hermes has no retained native observation yet (TASK-254: the shared Windows
# capture is still open). These tests exercise the assembler, so they build a
# Hermes observation in tmp_path from the simulated template and the shared
# artifact hash of the copied observations; it never enters the repository.
_HERMES_LIFECYCLE = (
    "install", "list", "disable", "enable", "no_op_update", "uninstall", "reinstall",
)


def _hermes_observation(template: dict, candidate: str, artifact: str) -> dict:
    return {
        "schema_version": 1,
        "client": "hermes-cli",
        "contract_date": dt.date.today().isoformat(),
        "client_version": "Hermes Agent v1.0.8",
        "adr_kit_version": "0.61.1",
        "source_commit": candidate,
        "working_tree_clean": True,
        "release_eligible": True,
        "prepared_payload_sha256": artifact,
        "official_contract": {
            "url": "https://hermesagent.com/docs/developer-guide/plugins"
        },
        "environment": "windows-hermes-1.0.8",
        "native_lifecycle": {action: True for action in _HERMES_LIFECYCLE},
        "evidence_links": ["tests/test_client_certification.py#hermes-cli fixture"],
        "degradations": [
            "hermes-deferred-tool-context",
            "hermes-missing-lifecycle-moments",
        ],
        "platforms": {
            "windows": {"status": "pass"},
            "macos": {"status": "not-run", "reason": "windows reference platform"},
            "linux": {"status": "not-run", "reason": "windows reference platform"},
        },
        "latency_evidence": {
            "hooks": {
                "method_id": "adr-kit-hook-latency-v1",
                "samples": 30,
                "all_targets_met": True,
            }
        },
        "certification": {
            key: copy.deepcopy(template[key])
            for key in (
                "required_outcomes",
                "fixtures",
                "native_smoke",
                "lifecycle_preservation",
                "native_optimization",
                "release_policy",
            )
        },
    }


def _native_observations(tmp_path: Path, *, candidate: str) -> Path:
    evidence_root = tmp_path / "native"
    templates = {item["client"]: item for item in passing()["records"]}
    observations: list[tuple[str, Path, dict]] = []
    for client, directory in OBSERVATION_DIRECTORIES.items():
        template = templates[client]
        source = ROOT / "tests" / "certification" / directory / "windows-native.json"
        if source.is_file():
            observation = json.loads(source.read_text(encoding="utf-8"))
        else:
            # Fabricate only the missing Hermes observation; the shared hash is
            # applied below so the assembler exercises a unified payload.
            observation = _hermes_observation(template, candidate, "0" * 64)
        observation.update({
            "source_commit": candidate,
            "working_tree_clean": True,
            "release_eligible": True,
            "contract_date": dt.date.today().isoformat(),
            "certification": {
                key: copy.deepcopy(template[key])
                for key in (
                    "required_outcomes",
                    "fixtures",
                    "native_smoke",
                    "lifecycle_preservation",
                    "native_optimization",
                    "release_policy",
                )
            },
        })
        observations.append((directory, source if source.is_file() else None, observation))
    # Native observations are captured independently; the test harness normalizes
    # them to one payload so it exercises the assembler rather than the capture.
    artifact = next(obs["prepared_payload_sha256"] for _, _, obs in observations if obs["prepared_payload_sha256"] != "0" * 64)
    for directory, _source, observation in observations:
        observation["prepared_payload_sha256"] = artifact
        destination = evidence_root / directory / "windows-native.json"
        destination.parent.mkdir(parents=True)
        destination.write_text(json.dumps(observation), encoding="utf-8")
    return evidence_root


def test_native_observations_assemble_into_a_release_gate_bundle(tmp_path):
    candidate = "a" * 40
    evidence_root = _native_observations(tmp_path, candidate=candidate)
    bundle = EVIDENCE.assemble_native_bundle(evidence_root, ROOT, candidate)

    assert [record["client"] for record in bundle["records"]] == list(
        CERTIFY.CLIENTS
    )
    assert errors(bundle, release=True) == []
    assert {record["artifact_sha256"] for record in bundle["records"]} == {
        bundle["records"][0]["artifact_sha256"]
    }
    assert all(record["evidence_mode"] == "native" for record in bundle["records"])


def test_native_assembler_rejects_dirty_or_cross_commit_observations(tmp_path):
    candidate = "b" * 40
    evidence_root = _native_observations(tmp_path, candidate=candidate)
    claude = evidence_root / "claude/windows-native.json"
    observation = json.loads(claude.read_text(encoding="utf-8"))
    observation["working_tree_clean"] = False
    claude.write_text(json.dumps(observation), encoding="utf-8")

    try:
        EVIDENCE.assemble_native_bundle(evidence_root, ROOT, candidate)
    except EVIDENCE.CertificationError as exc:
        assert "not captured clean" in str(exc)
    else:
        raise AssertionError("dirty native evidence unexpectedly assembled")

    observation["working_tree_clean"] = True
    observation["source_commit"] = "c" * 40
    claude.write_text(json.dumps(observation), encoding="utf-8")
    try:
        EVIDENCE.assemble_native_bundle(evidence_root, ROOT, candidate)
    except EVIDENCE.CertificationError as exc:
        assert "commit mismatch" in str(exc)
    else:
        raise AssertionError("cross-commit native evidence unexpectedly assembled")


def test_native_assembler_rejects_mixed_payloads_and_release_policy(tmp_path):
    candidate = "e" * 40
    evidence_root = _native_observations(tmp_path, candidate=candidate)
    copilot = evidence_root / "copilot/windows-native.json"
    observation = json.loads(copilot.read_text(encoding="utf-8"))
    observation["prepared_payload_sha256"] = "f" * 64
    copilot.write_text(json.dumps(observation), encoding="utf-8")
    try:
        EVIDENCE.assemble_native_bundle(evidence_root, ROOT, candidate)
    except EVIDENCE.CertificationError as exc:
        assert "one prepared payload" in str(exc)
    else:
        raise AssertionError("mixed prepared payloads unexpectedly assembled")

    observation["prepared_payload_sha256"] = json.loads(
        (evidence_root / "claude/windows-native.json").read_text(encoding="utf-8")
    )["prepared_payload_sha256"]
    observation["certification"]["release_policy"]["stable_releases_today"] = 1
    copilot.write_text(json.dumps(observation), encoding="utf-8")
    try:
        EVIDENCE.assemble_native_bundle(evidence_root, ROOT, candidate)
    except EVIDENCE.CertificationError as exc:
        assert "one release policy" in str(exc)
    else:
        raise AssertionError("mixed release policy unexpectedly assembled")


def test_public_entrypoint_assembles_and_checks_external_native_bundle(tmp_path):
    candidate = "d" * 40
    evidence_root = _native_observations(tmp_path, candidate=candidate)
    output = tmp_path / "release-candidate.json"
    command = [
        sys.executable,
        str(BUILD),
        "--root",
        str(ROOT),
        "--assemble-native-evidence",
        str(evidence_root),
        "--candidate-commit",
        candidate,
        "--evidence-output",
        str(output),
        "--format",
        "json",
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["passed"] is True
    assert output.is_file()
    checked = subprocess.run(
        [*command, "--check"], capture_output=True, text=True, encoding="utf-8"
    )
    assert checked.returncode == 0, checked.stdout + checked.stderr
    output.write_text("{}\n", encoding="utf-8")
    drift = subprocess.run(
        [*command, "--check"], capture_output=True, text=True, encoding="utf-8"
    )
    assert drift.returncode == 1
    assert json.loads(drift.stdout)["errors"] == ["assembled evidence bundle drift"]
    assert output.read_text(encoding="utf-8") == "{}\n"


def test_release_workflow_pins_evidence_separately_from_candidate():
    workflow = (ROOT / ".github/workflows/release-candidate.yml").read_text(
        encoding="utf-8"
    )
    assert "ADR_KIT_GATE_ID: three-client-release" in workflow
    assert "evidence_ref:" in workflow
    assert "Evidence ref must be an exact 40-character commit SHA" in workflow
    assert "path: .release-evidence" in workflow
    assert "git -C .release-evidence rev-parse HEAD" in workflow
    assert "${{ steps.evidence.outputs.bundle }}" in workflow
    assert '--certify "${{ inputs.evidence_bundle }}"' not in workflow
    assert "--support-output .release-output/client-support.md" in workflow
    assert "actions/upload-artifact@v4" in workflow
    assert "include-hidden-files: true" in workflow
    assert "docs/client-support.md `" not in workflow


def test_release_candidate_evidence_cannot_widen_the_freshness_window():
    result = subprocess.run(
        [
            sys.executable,
            str(BUILD),
            "--certify",
            str(ROOT / "tests/certification/simulated-pass.json"),
            "--candidate-commit",
            "0123456789abcdef",
            "--release-candidate",
            "--max-age-days",
            "36500",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 2
    assert "cannot relax --release-candidate" in result.stderr


def test_default_freshness_window_still_rejects_the_fixed_fixture():
    # Guards the default: without the explicit flag the 2026-08-19 fixture is
    # older than 30 days and must be refused.
    result = subprocess.run(
        [
            sys.executable,
            str(BUILD),
            "--certify",
            str(ROOT / "tests/certification/simulated-pass.json"),
            "--candidate-commit",
            "simulated-task40",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if (dt.date.today() - dt.date(2026, 8, 19)).days <= 30:
        pytest.skip("fixture still inside the default window")
    assert result.returncode == 1
    assert "stale" in result.stdout


def test_a_record_certifies_the_platform_it_ran_on():
    """ADR-048: a native record names its platform and certifies only that one."""
    value = passing()
    record = value["records"][0]
    record["os"] = "linux"
    record["platforms"]["linux"] = {"status": "pass"}
    assert not [item for item in errors(value) if "is not passing" in item]

    record["platforms"]["linux"] = {"status": "not-run", "reason": "not run yet"}
    assert any("linux evidence is not passing" in item for item in errors(value))


def test_an_unknown_platform_is_refused():
    value = passing()
    value["records"][0]["os"] = "solaris"
    assert any("known platform" in item for item in errors(value))
