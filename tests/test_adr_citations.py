"""@adr citations in code checked against the ADR set (ADR-053, TASK-248)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CITE = ROOT / "bin" / "adr-citations"


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    adr_dir = repo / "docs" / "adr"
    (repo / "src").mkdir(parents=True)
    adr_dir.mkdir(parents=True)
    (adr_dir / "ADR-001-live.md").write_text(
        '---\nid: "ADR-001"\nstatus: "Accepted"\n---\n# ADR-001\n\n## Enforcement\n\n'
        '```json\n{"forbid_pattern": [{"pattern": "X", "path_glob": "src/**"}]}\n```\n',
        encoding="utf-8",
    )
    (adr_dir / "ADR-002-old.md").write_text(
        '---\nid: "ADR-002"\nstatus: "Superseded"\nsuperseded_by: "ADR-001"\n---\n# ADR-002\n',
        encoding="utf-8",
    )
    (adr_dir / "ADR-003-gone.md").write_text(
        '---\nid: "ADR-003"\nstatus: "Deprecated"\n---\n# ADR-003\n', encoding="utf-8",
    )
    (repo / "src" / "good.py").write_text("# @adr ADR-001\n", encoding="utf-8")
    (repo / "src" / "bad.py").write_text(
        "# @adr ADR-099\n# @adr 2\n# @adr 3\n", encoding="utf-8",
    )
    (repo / "other.py").write_text("# @adr 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    return repo


def _run(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CITE), "--repo-root", str(repo), "--adr-dir", "docs/adr",
         "--format", "json", *args],
        capture_output=True, text=True, encoding="utf-8",
    )


def test_citations_report_every_kind_with_file_line(tmp_path):
    repo = _repo(tmp_path)
    result = _run(repo)
    findings = json.loads(result.stdout)["findings"]
    kinds = {(item["file"], item["kind"]) for item in findings}
    assert ("src/bad.py", "missing") in kinds
    assert ("src/bad.py", "superseded") in kinds
    assert ("src/bad.py", "historical") in kinds
    assert ("other.py", "out-of-scope") in kinds
    assert all(item["line"] > 0 for item in findings)
    superseded = next(i for i in findings if i["kind"] == "superseded")
    assert "ADR-001" in superseded["message"]
    assert result.returncode == 1


def test_a_clean_citation_passes(tmp_path):
    repo = _repo(tmp_path)
    (repo / "src" / "bad.py").write_text("# nothing\n", encoding="utf-8")
    (repo / "other.py").unlink()
    result = _run(repo)
    assert json.loads(result.stdout)["findings"] == []
    assert result.returncode == 0


def test_staged_check_reads_the_staged_blob(tmp_path):
    repo = _repo(tmp_path)
    (repo / "src" / "good.py").write_text("# nothing\n", encoding="utf-8")
    subprocess.run(["git", "add", "src/good.py"], cwd=repo, check=True)
    # worktree now carries a stale citation that is not staged
    (repo / "src" / "good.py").write_text("# @adr 2\n", encoding="utf-8")
    result = _run(repo, "--staged")
    findings = json.loads(result.stdout)["findings"]
    assert all(item["file"] != "src/good.py" for item in findings)
