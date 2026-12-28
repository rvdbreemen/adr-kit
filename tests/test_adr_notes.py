"""Decision notes parked outside the ADR lifecycle (TASK-250)."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADR = ROOT / "bin" / "adr"


def _notes_module():
    loader = importlib.machinery.SourceFileLoader("adr_notes", str(ROOT / "bin" / "adr_notes.py"))
    spec = importlib.util.spec_from_loader("adr_notes", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_note_writes_atomically_and_lists_open_notes(tmp_path):
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    result = subprocess.run(
        [sys.executable, str(ADR), "note", "park this", "--adr-dir", str(adr_dir), "--date", "2026-12-28"],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    text = (adr_dir / "notes.md").read_text(encoding="utf-8")
    assert "- [ ] 2026-12-28 — park this" in text
    listed = subprocess.run(
        [sys.executable, str(ADR), "note", "--list", "--adr-dir", str(adr_dir)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert "park this" in listed.stdout
    notes = _notes_module()
    assert len(notes.open_notes(adr_dir)) == 1


def test_notes_are_outside_lint_index_and_status(tmp_path):
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    _notes_module().append_note(adr_dir, "a parked choice", when="2026-12-28")
    lint = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "adr-lint"), "--format", "json", str(adr_dir)],
        capture_output=True, text=True, encoding="utf-8",
    )
    report = json.loads(lint.stdout)
    assert all(f["file"] != "notes.md" for f in report["files"])
    status = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "adr-status"), "--format", "markdown", "--adr-dir", str(adr_dir)],
        capture_output=True, text=True, encoding="utf-8",
    )
    assert "| Decision notes (open) | 1 |" in status.stdout
    guardian = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "adr-guardian"), "state",
         "--state-dir", str(tmp_path)],
        capture_output=True, text=True, encoding="utf-8", cwd=str(tmp_path),
    )
    assert json.loads(guardian.stdout)["open_notes"] == 1


def test_grill_skill_accepts_a_note_as_source():
    skill = (ROOT / "skills" / "grill" / "SKILL.md").read_text(encoding="utf-8")
    assert "notes.md" in skill
