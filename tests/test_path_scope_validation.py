"""adr-lint rejects path_glob shapes that can never match (TASK-252)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LINT = ROOT / "bin" / "adr-lint"


def _lint(tmp_path: Path, glob: str) -> list[dict]:
    repo = tmp_path / "repo"
    adr_dir = repo / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (repo / "src").mkdir()
    (repo / "src" / "thing.py").write_text("# thing\n", encoding="utf-8")
    (repo / "package.json").write_text("{}\n", encoding="utf-8")
    enforcement = {"forbid_pattern": [{"pattern": "X", "path_glob": glob}]}
    adr = f"""---
id: "ADR-001"
title: "Scope check"
status: "Accepted"
date: "2026-01-01"
---

# ADR-001 Scope check

## Enforcement

```json
{json.dumps(enforcement)}
```
"""
    (adr_dir / "ADR-001-scope.md").write_text(adr, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(LINT), "--format", "json", "--gates", "policy", "--strict",
         "--repo-root", str(repo), str(adr_dir)],
        capture_output=True, text=True, encoding="utf-8",
    )
    parsed = json.loads(result.stdout)
    return [f for f in parsed["files"][0]["findings"] if f["code"] == "POLICY_PATH_GLOB"]


@pytest.mark.parametrize("glob", [
    "src", "src/", "./src/**", "src//*.py", ".", "package.json/**", "missing/**",
])
def test_never_matching_shapes_are_reported(tmp_path, glob):
    findings = _lint(tmp_path, glob)
    assert findings, glob
    assert findings[0]["level"] == "FAIL"
    assert "'" + glob + "'" in findings[0]["summary"]


@pytest.mark.parametrize("glob", ["src/**", "src/thing.py", "src/*.py", "src/thing_*.py", "**/*.py"])
def test_valid_scopes_pass(tmp_path, glob):
    assert _lint(tmp_path, glob) == []
