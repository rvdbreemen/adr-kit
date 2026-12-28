"""Decision notes parked outside the ADR lifecycle (TASK-250).

A note is a one-line choice that may deserve an ADR later, kept in
``docs/adr/notes.md`` -- outside the ``ADR-*.md`` set, so lint, the index and
context injection never treat it as a record. ``adr-status`` and the guardian
count the open notes until the line is ticked (worked out) or deleted.
"""
from __future__ import annotations

import os
import re
import tempfile
from datetime import date
from pathlib import Path
from typing import List, Optional

NOTES_NAME = "notes.md"
NOTE_RE = re.compile(r"^- \[(?P<done>[ xX])\] (?P<date>\d{4}-\d{2}-\d{2}) — (?P<text>.+)$")
HEADER = (
    "# Decision notes\n\n"
    "Open choices parked outside the ADR lifecycle. A note is not an ADR: it\n"
    "never enters lint, the index or context injection. Counted by adr-status\n"
    "and the guardian until it is worked out (into an ADR or a grill) or deleted.\n\n"
)


def notes_path(adr_dir: Path) -> Path:
    return adr_dir / NOTES_NAME


def parse_notes(text: str) -> List[dict]:
    notes = []
    for number, line in enumerate(text.splitlines(), start=1):
        match = NOTE_RE.match(line.strip())
        if not match:
            continue
        notes.append({
            "line": number,
            "done": match.group("done").strip().lower() == "x",
            "date": match.group("date"),
            "text": match.group("text"),
        })
    return notes


def open_notes(adr_dir: Path) -> List[dict]:
    path = notes_path(adr_dir)
    try:
        return [note for note in parse_notes(path.read_text(encoding="utf-8")) if not note["done"]]
    except (OSError, UnicodeError):
        return []


def append_note(adr_dir: Path, text: str, *, when: Optional[str] = None) -> Path:
    """Append one timestamped note atomically and return the notes file."""
    cleaned = " ".join(str(text).split())
    if not cleaned:
        raise ValueError("a note needs one line of text")
    adr_dir.mkdir(parents=True, exist_ok=True)
    path = notes_path(adr_dir)
    existing = path.read_text(encoding="utf-8") if path.exists() else HEADER
    if existing and not existing.endswith("\n"):
        existing += "\n"
    stamp = when or date.today().isoformat()
    entry = f"- [ ] {stamp} — {cleaned}\n"
    handle, temporary = tempfile.mkstemp(prefix=".notes-", dir=str(adr_dir))
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(existing + entry)
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return path
