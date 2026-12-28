"""Pytest harness for the native Hermes plugin (ADR-051).

The plugin is loaded straight from `hermes/__init__.py` and driven through a
stand-in for Hermes' plugin context: the harness records the hooks registered
through `register(ctx)` and calls them with the kwargs Hermes passes, while
`ctx.session_cwd()` returns the fixture project the way the gateway does.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "hermes" / "__init__.py"

# Scoped to src/** so an edit alone brings it in, and frontmatter in block
# style so the index keeps its topics for prompt retrieval.
ADR = """---
id: "ADR-001"
title: "Use the governed source path"
status: "Accepted"
date: "2026-10-21"
binding: true
gate: null
documents_shipped: false
verified_in: []
supersedes: []
superseded_by: null
topics:
  - "governed source path"
components:
  - "src"
context_scope: "selective"
format: "madr"
---

# ADR-001 Use the governed source path

## Status

Accepted, 2026-10-21.

## Context and Problem Statement

The source path is governed by an accepted decision.

## Decision Outcome

Use the governed source path for all edits.

## Alternatives Considered

- Use an ungoverned path: rejected.
- Use the governed path: accepted.

## Consequences

- The source remains discoverable.

## References

- `src/thing.py`

## Enforcement

```json
{
  "forbid_pattern": [{"pattern": "UNGOVERNED", "path_glob": "src/**", "message": "Keep src governed (ADR-001)."}],
  "forbid_import": [],
  "require_pattern": []
}
```
"""


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    adr_dir = project / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "ADR-001-governed-source-path.md").write_text(ADR, encoding="utf-8")
    (adr_dir / ".adr-kit.json").write_text("{}\n", encoding="utf-8")
    (project / "src").mkdir()
    (project / "src" / "thing.py").write_text("# governed\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "adr-index"), str(adr_dir)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return project


class _Ctx:
    """The slice of Hermes' plugin context the bridge uses."""

    def __init__(self, cwd: Path) -> None:
        self._cwd = cwd
        self.hooks: dict = {}

    def session_cwd(self) -> str:
        return str(self._cwd)

    def register_hook(self, name: str, callback) -> None:
        self.hooks[name] = callback


def _load(monkeypatch: pytest.MonkeyPatch, cwd: Path, adr_kit: Path | None = None):
    if adr_kit is None:
        monkeypatch.delenv("ADR_KIT", raising=False)
    else:
        monkeypatch.setenv("ADR_KIT", str(adr_kit))
    for name in ("ADR_KIT_HOST_CLIENT", "ADR_KIT_NO_LLM"):
        monkeypatch.delenv(name, raising=False)
    spec = importlib.util.spec_from_file_location(
        "adr_kit_hermes_plugin", PLUGIN, submodule_search_locations=[str(PLUGIN.parent)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    ctx = _Ctx(cwd)
    module.register(ctx)
    return module, ctx


def _fake_runtime(tmp_path: Path, body: str) -> Path:
    root = tmp_path / "runtime"
    (root / "hooks").mkdir(parents=True)
    (root / "hooks" / "adr-hook.py").write_text(body, encoding="utf-8")
    return root


def test_registers_the_three_hooks_and_finds_the_checkout(tmp_path, monkeypatch):
    project = _project(tmp_path)
    module, ctx = _load(monkeypatch, project)

    assert sorted(ctx.hooks) == ["post_tool_call", "pre_llm_call", "pre_tool_call"]
    assert module.adr_kit_root() == ROOT


def test_a_prompt_brings_in_its_decisions(tmp_path, monkeypatch):
    project = _project(tmp_path)
    _, ctx = _load(monkeypatch, project)

    out = ctx.hooks["pre_llm_call"](
        user_message="Update the governed source path", is_first_turn=True, session_id="hermes-main"
    )

    assert out is not None
    assert "ADR-001" in out["context"]


def test_an_edit_queues_its_decisions_for_the_next_turn_without_forwards_content(
    tmp_path, monkeypatch
):
    project = _project(tmp_path)
    module, ctx = _load(monkeypatch, project)

    result = ctx.hooks["pre_tool_call"](
        tool_name="write_file",
        args={"path": "src/thing.py", "content": "x" * 100_000},
        session_id="hermes-main",
    )

    assert result is None
    pending = module._PENDING["hermes-main"]
    assert "ADR-001" in pending
    assert "x" * 100 not in pending

    out = ctx.hooks["pre_llm_call"](
        user_message="Carry on", is_first_turn=False, session_id="hermes-main"
    )
    assert out is not None
    assert "ADR-001" in out["context"]
    assert "pre-tool" in out["context"].lower()
    assert "hermes-main" not in module._PENDING

    again = ctx.hooks["pre_llm_call"](
        user_message="Carry on", is_first_turn=False, session_id="hermes-main"
    )
    assert again is None or "ADR-001" not in again.get("context", "")


def test_only_a_path_crosses_the_hook_boundary(tmp_path, monkeypatch):
    project = _project(tmp_path)
    seen = tmp_path / "seen.json"
    root = _fake_runtime(
        tmp_path,
        "import json, sys\n"
        f"open({str(seen)!r}, 'w', encoding='utf-8').write(sys.stdin.read())\n"
        "print(json.dumps({'hookSpecificOutput': {'additionalContext': 'ok'}}))\n",
    )
    _, ctx = _load(monkeypatch, project, adr_kit=root)

    ctx.hooks["pre_tool_call"](
        tool_name="write_file",
        args={"path": "src/thing.py", "content": "y" * 80_000},
        session_id="hermes-main",
    )

    payload = json.loads(seen.read_text(encoding="utf-8"))
    assert payload["tool_input"] == {"file_path": "src/thing.py"}


def test_queued_context_accumulates_across_tool_events(tmp_path, monkeypatch):
    project = _project(tmp_path)
    module, _ = _load(monkeypatch, project)

    module._queue("s", "PreToolUse", "first file decisions")
    module._queue("s", "PreToolUse", "second file decisions")

    drained = module._drain("s")
    assert "first file decisions" in drained
    assert "second file decisions" in drained
    module._queue("bounded", "PreToolUse", "x" * 10_000)
    module._queue("bounded", "PreToolUse", "y" * 10_000)
    assert len(module._PENDING["bounded"]) == module.MAX_CONTEXT_CHARS


def test_post_edit_backstop_is_delivered_on_the_next_turn(tmp_path, monkeypatch):
    project = _project(tmp_path)
    module, ctx = _load(monkeypatch, project)

    ctx.hooks["post_tool_call"](
        tool_name="patch",
        args={"path": "src/thing.py", "old_string": "a", "new_string": "b"},
        session_id="hermes-main",
    )
    assert "post-edit" in module._PENDING["hermes-main"].lower()

    out = ctx.hooks["pre_llm_call"](
        user_message="Carry on", is_first_turn=False, session_id="hermes-main"
    )
    assert out is not None
    assert "post-edit" in out["context"].lower()


def test_an_explicit_guard_deny_blocks_the_pull_request_command(tmp_path, monkeypatch):
    project = _project(tmp_path)
    root = _fake_runtime(
        tmp_path,
        "import json, sys\n"
        "payload = json.loads(sys.stdin.read())\n"
        "command = payload.get('tool_input', {}).get('command', '')\n"
        "if 'gh pr create' in command:\n"
        "    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse',\n"
        "        'permissionDecision': 'deny', 'permissionDecisionReason': 'ADR-001 violated.'}}))\n"
        "else:\n"
        "    print('{}')\n",
    )
    _, ctx = _load(monkeypatch, project, adr_kit=root)

    blocked = ctx.hooks["pre_tool_call"](
        tool_name="terminal", args={"command": "gh pr create --fill"}, session_id="hermes-main"
    )
    other = ctx.hooks["pre_tool_call"](
        tool_name="terminal", args={"command": "git status"}, session_id="hermes-main"
    )

    assert blocked == {"action": "block", "message": "ADR-001 violated."}
    assert other is None


def test_a_missing_or_broken_runtime_is_fail_open(tmp_path, monkeypatch):
    project = _project(tmp_path)
    missing = tmp_path / "empty"
    missing.mkdir()
    module, ctx = _load(monkeypatch, project, adr_kit=missing)
    monkeypatch.setattr(module, "adr_kit_root", lambda: None)
    assert ctx.hooks["pre_llm_call"](user_message="Update it", is_first_turn=True, session_id="s") is None

    broken = _fake_runtime(tmp_path, "print('not json')\n")
    monkeypatch.setenv("ADR_KIT", str(broken))
    assert ctx.hooks["pre_llm_call"](user_message="Update it", is_first_turn=False, session_id="s") is None
