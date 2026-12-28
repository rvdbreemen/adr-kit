"""Offline HTML decision atlas from ADR-INDEX.json (TASK-251)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ATLAS = ROOT / "bin" / "adr-atlas"


def _repo(tmp_path: Path) -> Path:
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    for number, status, successor in ((1, "Superseded", "ADR-002"), (2, "Accepted", None)):
        (adr_dir / f"ADR-00{number}-d{number}.md").write_text(
            f"---\nid: ADR-00{number}\nstatus: {status}\n---\n# ADR-00{number}\nBody {number}\n",
            encoding="utf-8",
        )
    index = {
        "schema_version": 2,
        "adrs": [
            {"id": "ADR-001", "title": "Old", "path": "ADR-001-d1.md", "status": "Superseded",
             "date": "2026-01-01", "topics": ["alpha"], "decision_summary": "old decision"},
            {"id": "ADR-002", "title": "New", "path": "ADR-002-d2.md", "status": "Accepted",
             "date": "2026-02-01", "topics": ["beta"], "decision_summary": "new decision"},
        ],
        "relationships": [
            {"source": "ADR-001", "target": "ADR-002", "type": "superseded-by", "resolved": True}
        ],
    }
    (adr_dir / "ADR-INDEX.json").write_text(json.dumps(index), encoding="utf-8")
    return tmp_path


def test_atlas_is_deterministic_and_self_contained(tmp_path):
    repo = _repo(tmp_path)
    index = repo / "docs" / "adr" / "ADR-INDEX.json"
    first = tmp_path / "one.html"
    second = tmp_path / "two.html"

    subprocess.run([sys.executable, str(ATLAS), "--index", str(index), "--output", str(first)], check=True)
    subprocess.run([sys.executable, str(ATLAS), "--index", str(index), "--output", str(second)], check=True)

    html = first.read_text(encoding="utf-8")
    assert html == second.read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html
    assert "ADR-001" in html and "ADR-002" in html
    assert "superseded-by" in html
    assert "Body 1" in html and "Body 2" in html
    assert "historical" in html
    assert "status-accepted" in html


def test_atlas_check_reports_drift(tmp_path):
    repo = _repo(tmp_path)
    index = repo / "docs" / "adr" / "ADR-INDEX.json"
    output = tmp_path / "atlas.html"
    subprocess.run([sys.executable, str(ATLAS), "--index", str(index), "--output", str(output)], check=True)
    assert subprocess.run(
        [sys.executable, str(ATLAS), "--index", str(index), "--output", str(output), "--check"],
        capture_output=True,
    ).returncode == 0
    output.write_text("stale", encoding="utf-8")
    assert subprocess.run(
        [sys.executable, str(ATLAS), "--index", str(index), "--output", str(output), "--check"],
        capture_output=True,
    ).returncode == 1
