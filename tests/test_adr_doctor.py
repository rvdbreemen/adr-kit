"""Tests for bin/adr-doctor."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import textwrap
from datetime import date
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
ADR_DOCTOR = REPO_ROOT / "bin" / "adr-doctor"
ADR_SCHEMA = REPO_ROOT / "bin" / "adr_schema.py"


def _load_schema_module():
    spec = importlib.util.spec_from_file_location("adr_schema", ADR_SCHEMA)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SCHEMA = _load_schema_module()


def _body(num: int, title: str, status: str, date: str) -> str:
    return textwrap.dedent(
        f"""\
        # ADR-{num:03d} {title}

        ## Status

        {status}, {date}.

        ## Context

        Doctor checks keep local ADR memory fresh for agents.

        ## Decision

        Run local doctor checks around ADR work so generated indexes and recall
        metadata stay synchronized with the repository.

        ## Alternatives Considered

        - Manual review: rejected because agents forget to run it consistently.
        - Hosted scanner: rejected because adr-kit must remain local.

        ## Consequences

        **Positive:**
        - Local ADR health is visible before and after edits.

        **Negative:**
        - The doctor command adds one more local check to run.

        ## Related Decisions

        - None.

        ## References

        - tests/test_adr_doctor.py
        """
    )


# A freshly written ADR, dated whenever the suite runs. It used to be the
# literal "2026-07-06", which was recent when it was written and aged into a
# failure: doctor flags a Proposed ADR older than doctor.proposed_stale_days
# (30 by default), so on 2026-08-06 the fixture crossed the threshold and
# --fix-index started exiting 1 on a finding that has nothing to do with the
# index. Tests that want an *old* record pass date="2000-01-01" explicitly, so
# only the default needed to stop ageing.
_TODAY = date.today().isoformat()


def _write_adr(
    adr_dir: Path,
    *,
    num: int = 1,
    title: str = "Doctor Check",
    status: str = "Proposed",
    date: str = _TODAY,
    binding: bool = False,
    gate=None,
    verified_in=None,
) -> Path:
    data = {
        "id": f"ADR-{num:03d}",
        "title": title,
        "status": status,
        "date": date,
        "binding": binding,
        "gate": gate,
        "documents_shipped": bool(verified_in),
        "verified_in": verified_in or [],
        "supersedes": [],
        "superseded_by": None,
    }
    path = adr_dir / f"ADR-{num:03d}-{title.lower().replace(' ', '-')}.md"
    path.write_text(
        SCHEMA.render_frontmatter(data) + _body(num, title, status, date),
        encoding="utf-8",
    )
    return path


def _run_doctor(adr_dir: Path, repo_root: Path, *extra: str):
    result = subprocess.run(
        [
            sys.executable,
            str(ADR_DOCTOR),
            "--format",
            "json",
            "--repo-root",
            str(repo_root),
            *extra,
            str(adr_dir),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.returncode, json.loads(result.stdout)


def _repo(tmp_path: Path):
    adr_dir = tmp_path / "docs" / "adr"
    src_dir = tmp_path / "src"
    adr_dir.mkdir(parents=True)
    src_dir.mkdir()
    (src_dir / "app.py").write_text("def shipped_symbol():\n    pass\n", encoding="utf-8")
    return adr_dir


def test_doctor_detects_stale_index_and_fix_index_cleans_it(tmp_path):
    adr_dir = _repo(tmp_path)
    _write_adr(adr_dir)

    stale_code, stale = _run_doctor(adr_dir, tmp_path, "--check")
    fixed_code, fixed = _run_doctor(adr_dir, tmp_path)

    assert stale_code == 1
    assert stale["summary"]["index_ok"] is False
    assert fixed_code == 0
    assert fixed["summary"]["index_ok"] is True


def test_doctor_reports_vendored_lint_drift_without_rewriting(tmp_path):
    adr_dir = _repo(tmp_path)
    _write_adr(adr_dir)
    local = tmp_path / "bin" / "adr-lint"
    local.parent.mkdir()
    old_source = b"old project copy\n"
    local.write_bytes(old_source)

    code, report = _run_doctor(adr_dir, tmp_path)
    assert code == 0
    drift = next(check for check in report["checks"] if check["id"] == "vendored-scripts")
    assert drift["status"] == "degraded"
    assert local.read_bytes() == old_source

    bundled_source = (REPO_ROOT / "bin" / "adr-lint").read_bytes().replace(b"\r\n", b"\n")
    local.write_bytes(bundled_source.replace(b"\n", b"\r\n"))
    _, report = _run_doctor(adr_dir, tmp_path, "--check")
    assert all(check["id"] != "vendored-scripts" for check in report["checks"])


def test_doctor_names_every_vendored_script_that_drifted(tmp_path):
    adr_dir = _repo(tmp_path)
    _write_adr(adr_dir)
    vendored = tmp_path / "bin"
    vendored.mkdir()
    for name in ("adr-judge", "adr-status", "adr_schema.py"):
        (vendored / name).write_bytes(b"old project copy\n")
    (vendored / "adr-audit").write_bytes((REPO_ROOT / "bin" / "adr-audit").read_bytes())
    # Not copies of ours: another tool's `adr`, and a script the kit never shipped.
    (vendored / "adr").write_bytes(b"#!/bin/sh\n# adr-tools\n")
    (vendored / "adr-custom").write_bytes(b"mine\n")

    _, report = _run_doctor(adr_dir, tmp_path, "--check")

    drift = next(check for check in report["checks"] if check["id"] == "vendored-scripts")
    names = [Path(item["project"]).name for item in drift["evidence"]]
    assert names == ["adr-judge", "adr-status", "adr_schema.py"]
    assert "adr-judge, adr-status, adr_schema.py" in drift["summary"]


def test_doctor_reports_shipped_but_proposed(tmp_path):
    adr_dir = _repo(tmp_path)
    _write_adr(adr_dir, verified_in=["src/app.py:shipped_symbol"])

    code, out = _run_doctor(adr_dir, tmp_path, "--fix-index")

    assert code == 1
    assert any(f["type"] == "shipped_but_proposed" for f in out["findings"])


def test_doctor_reports_old_proposed(tmp_path):
    adr_dir = _repo(tmp_path)
    _write_adr(adr_dir, date="2000-01-01")

    code, out = _run_doctor(adr_dir, tmp_path, "--fix-index", "--stale-days", "30")

    assert code == 1
    assert any(f["type"] == "old_proposed" for f in out["findings"])
    assert out["audit"]["triggered"] is False


def test_doctor_reports_accepted_evidence_changed_after_acceptance(tmp_path):
    adr_dir = _repo(tmp_path)
    _write_adr(
        adr_dir,
        status="Accepted",
        date="2000-01-01",
        verified_in=["src/app.py:shipped_symbol"],
    )

    code, out = _run_doctor(adr_dir, tmp_path, "--fix-index")

    assert code == 1
    assert any(f["type"] == "accepted_evidence_changed" for f in out["findings"])
    assert out["audit"]["triggered"] is True
    assert out["audit"]["reason"] == "material_drift"


def test_doctor_honors_lifecycle_evidence_review_after_acceptance(tmp_path):
    adr_dir = _repo(tmp_path)
    path = _write_adr(
        adr_dir,
        status="Accepted",
        date="2000-01-01",
        verified_in=["src/app.py:shipped_symbol"],
    )
    path.write_text(
        path.read_text(encoding="utf-8")
        + f"""

## Status History

```yaml
status_history:
  - date: {date.today().isoformat()}
    status: Accepted
    changed_by: reviewer
    reason: Reverified changed evidence without changing the decision
    changed_via: adr-kit lifecycle
```
""",
        encoding="utf-8",
    )

    code, out = _run_doctor(adr_dir, tmp_path, "--fix-index")

    assert code == 0, {
        "findings": out["findings"],
        "summary": out["summary"],
        "adr": out["adr"]["summary"],
    }
    assert not any(
        finding["type"] == "accepted_evidence_changed"
        for finding in out["findings"]
    )


def test_doctor_surfaces_missing_named_gate_from_strict_lint(tmp_path):
    adr_dir = _repo(tmp_path)
    _write_adr(
        adr_dir,
        status="Accepted",
        binding=True,
        gate="missing_memory_gate",
    )

    code, out = _run_doctor(adr_dir, tmp_path, "--fix-index")

    assert code == 1
    assert out["summary"]["lint_ok"] is False
    assert any(f["type"] == "missing_gate" for f in out["findings"])
    assert out["audit"]["triggered"] is True
    assert out["audit"]["reason"] == "material_drift"


def test_doctor_reports_adapter_drift_in_a_source_checkout_instead_of_rewriting(
    tmp_path, monkeypatch
):
    """A git checkout regenerates through its build step, not through doctor.

    Repair mode regenerated the adapters of the tree doctor runs from. In this
    repository that is the source checkout, so every test that ran doctor
    without --check rewrote codex/ and copilot/ whenever they lagged (TASK-213).
    """
    for path in (str(REPO_ROOT / "bin"), str(REPO_ROOT / "scripts")):
        if path not in sys.path:
            sys.path.insert(0, path)
    import adr_doctor_checks
    import client_generation

    calls = []

    def fake_generate(root, output_root=None, check=False):
        calls.append(check)
        return None, ["codex/bin/adr-lint"]

    monkeypatch.setattr(client_generation, "generate", fake_generate)
    checkout = tmp_path / "checkout"
    (checkout / ".git").mkdir(parents=True)

    result, repairs = adr_doctor_checks._generated_check(checkout, check_only=False)

    assert calls == [True], "a source checkout must not be regenerated by doctor"
    assert result["status"] == "stale"
    assert repairs == []
