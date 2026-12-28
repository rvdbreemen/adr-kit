"""Deterministic triage rules for unanswered external feedback (TASK-217)."""
from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_bots_and_the_maintainer_are_not_external():
    triage = _load("triage_waiting")

    assert not triage.is_external({"login": "rvdbreemen", "type": "User"}, "rvdbreemen")
    assert not triage.is_external({"login": "github-actions[bot]", "type": "Bot"}, "rvdbreemen")
    assert triage.is_external({"login": "external-user", "type": "User"}, "rvdbreemen")


def test_a_maintainer_reply_settles_the_item():
    triage = _load("triage_waiting")
    comments = [{"author": {"login": "someone"}}, {"author": {"login": "rvdbreemen"}}]

    assert triage.has_maintainer_reply(comments, "rvdbreemen")
    assert not triage.has_maintainer_reply(comments[:1], "rvdbreemen")


def test_a_chase_happens_once_after_three_days():
    triage = _load("triage_waiting")
    now = datetime(2026, 10, 5, tzinfo=timezone.utc)
    created = (now - timedelta(days=4)).isoformat().replace("+00:00", "Z")

    assert triage.needs_chase(created, now)
    assert not triage.needs_chase(now.isoformat().replace("+00:00", "Z"), now)
    assert not triage.already_chased([{"body": "hi"}])
    assert triage.already_chased([{"body": f"@{'x'}\n\n{triage.MENTION_MARKER}"}])


def test_the_notice_is_silent_when_the_oldest_item_is_new_but_reports_otherwise():
    notice = _load("triage_notice")
    now = datetime(2026, 10, 5, tzinfo=timezone.utc)

    assert notice.oldest_days(now.isoformat().replace("+00:00", "Z"), now) == 0
    assert notice.oldest_days("2026-10-02T00:00:00Z", now) == 3
