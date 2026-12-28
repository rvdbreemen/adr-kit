"""JS runtime harness and packaging contracts for the native Pi package (ADR-050).

The extension is driven through a stand-in for Pi's `ExtensionAPI`: the
harness records the handlers and MCP registrations the extension makes, then
calls them with the event and context shapes Pi 1.12 passes, and prints what
each handler returned.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
def _js_runtime() -> list[str] | None:
    """Return the argv prefix of a runtime that can import the .ts extension.

    Pi runs extensions on Node, so Node is tried first. Type stripping is
    available by default from Node 23 and behind a flag on Node 22.6+; Bun is
    the fallback for machines that only have it.
    """
    node = shutil.which("node")
    if node:
        probe = subprocess.run(
            [node, "-e", "process.stdout.write(process.versions.node)"],
            capture_output=True,
            check=False,
            text=True,
        )
        parts = probe.stdout.strip().split(".")
        if probe.returncode == 0 and len(parts) >= 2 and parts[0].isdigit():
            major, minor = int(parts[0]), int(parts[1])
            if major >= 23:
                return [node]
            if major == 22 and minor >= 6:
                return [node, "--experimental-strip-types"]
    bun = shutil.which("bun")
    if bun:
        return [bun, "run"]
    return None


JS_RUNTIME = _js_runtime()
requires_bun = pytest.mark.skipif(
    JS_RUNTIME is None,
    reason="A Node 22.6+ or Bun runtime is required for the Pi extension harness",
)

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
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "ADR-001-governed-source-path.md").write_text(ADR, encoding="utf-8")
    (adr_dir / ".adr-kit.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "thing.py").write_text("# governed\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "adr-index"), str(adr_dir)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return tmp_path


def _drive(
    project: Path,
    tmp_path: Path,
    steps: str,
    env: dict | None = None,
    extension: Path | None = None,
) -> dict:
    """Load the extension, run `steps` (JS using `call` and `out`), print `out`."""
    extension = (extension or ROOT / "pi" / "extension.ts").as_uri()
    script = f"""
const handlers = {{}};
const mcpServers = {{}};
const sentMessages = [];
const pi = {{
  on(event, handler) {{ (handlers[event] ||= []).push(handler); }},
  registerMcpServer(name, config) {{ mcpServers[name] = config; }},
  setLabel() {{}},
  sendMessage(message, options) {{ sentMessages.push({{ message, options }}); }},
}};
const mod = await import({json.dumps(extension)});
mod.default(pi);
const cwd = {json.dumps(str(project))};
const main = {{ cwd, sessionManager: {{ getSessionId: () => "pi-main" }} }};
async function call(event, payload, ctx = main) {{
  let result;
  for (const handler of handlers[event] || []) result = await handler(payload, ctx);
  return result ?? null;
}}
const out = {{ registered: Object.keys(handlers), mcpServers, sentMessages }};
{steps}
out.adrKitRoot = process.env.ADR_KIT_ROOT ?? null;
console.log(JSON.stringify(out));
"""
    harness = tmp_path / "pi-extension-harness.mjs"
    harness.write_text(script, encoding="utf-8")
    run_env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"ADR_KIT_ROOT", "ADR_KIT_HOST_CLIENT", "ADR_KIT_NO_LLM"}
    }
    run_env["ADR_KIT_PYTHON"] = sys.executable
    # No test may reach a model or the network: the hooks must stay offline.
    run_env["ADR_KIT_NO_LLM"] = "1"
    run_env.update(env or {})
    result = subprocess.run(
        [*JS_RUNTIME, str(harness)],
        cwd=project,
        env=run_env,
        capture_output=True,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


# --- package contracts ------------------------------------------------------


def _json(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def test_pi_package_manifest_points_at_the_native_surface():
    package = _json("package.json")
    pi = package["pi"]

    assert package["version"] == _json(".claude-plugin/plugin.json")["version"]
    assert "pi-package" in package["keywords"]
    assert pi["extensions"] == ["./pi/extension.ts"]
    assert pi["skills"] == ["./skills"]
    assert pi["prompts"] == ["./prompts/pi-cli/*.md"]
    assert "pi/extension.ts" in package["files"]
    for pattern in package["files"]:
        assert list(ROOT.glob(pattern)), pattern


def test_pi_prompts_cover_the_canonical_workflow_set():
    workflows = _json("clients/workflows.json")["workflows"]
    prompts = sorted(path.stem for path in (ROOT / "prompts" / "pi-cli").glob("*.md"))

    assert prompts == sorted(item["id"] for item in workflows)


def test_public_artifact_allowlist_carries_the_pi_package():
    allowlist = _json("packaging/public-artifacts.json")
    roots = set(allowlist["include_roots"])

    assert {"pi", "prompts/pi-cli"} <= roots


def test_pi_source_uses_native_surface_and_delegates_to_shared_engines():
    source = (ROOT / "pi" / "extension.ts").read_text(encoding="utf-8")

    for hook in (
        "session_start",
        "before_agent_start",
        "tool_call",
        "tool_result",
        "session.compacting",
        'registerMcpServer',
        "ADR_KIT_HOST_CLIENT",
    ):
        assert hook in source
    assert 'join(runtimeRoot, "bin", "adr-mcp")' in source
    assert 'join(runtimeRoot, "hooks", "adr-hook.py")' in source
    assert "permissionDecision" in source


def test_pi_does_not_enter_the_certified_three_client_registry():
    for relative in ("clients/capabilities.json", "clients/workflows.json"):
        raw = (ROOT / relative).read_text(encoding="utf-8").lower()
        assert "pi-cli" not in raw


def test_canonical_skills_are_valid_pi_skill_definitions():
    name_pattern = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    for skill in sorted((ROOT / "skills").glob("*/SKILL.md")):
        text = skill.read_text(encoding="utf-8")
        assert text.startswith("---\n"), skill
        frontmatter = text.split("---", 2)[1]
        name = re.search(r"^name:\s*['\"]?([^'\"\n]+)", frontmatter, re.MULTILINE)
        description = re.search(r"^description:\s*['\"]?(.+)", frontmatter, re.MULTILINE)
        assert name and name.group(1).strip() == skill.parent.name
        assert description and description.group(1).strip()
        assert name_pattern.fullmatch(skill.parent.name)


# --- runtime behaviour ------------------------------------------------------


@requires_bun
def test_a_prompt_brings_in_its_decisions_and_records_pi_as_the_judge_host(tmp_path):
    project = _project(tmp_path / "project")
    out = _drive(
        project,
        tmp_path,
        """
await call("session_start", { type: "session_start" });
out.start = await call("before_agent_start", {
  type: "before_agent_start",
  prompt: "Update the governed source path",
  systemPrompt: ["base prompt"],
});
""",
    )

    message = out["start"]["message"]
    assert message["display"] is False
    assert "<adr-kit-context>" in message["content"]
    assert "ADR-001" in message["content"]
    system = out["start"]["systemPrompt"]
    assert system[0] == "base prompt"
    assert "<adr-kit-instructions>" in system[-1]
    local = json.loads(
        (project / "docs" / "adr" / ".adr-kit.local.json").read_text(encoding="utf-8")
    )
    assert local["judge"]["host_client"] == "pi-cli"
    assert Path(out["adrKitRoot"]) == ROOT


@requires_bun
def test_the_adr_kit_mcp_server_is_registered_from_the_extension(tmp_path):
    project = _project(tmp_path / "project")
    out = _drive(project, tmp_path, "")

    server = out["mcpServers"]["adr-kit"]
    assert server["enabled"] is True
    assert server["args"] == [str(ROOT / "bin" / "adr-mcp")]
    assert server["command"]


@requires_bun
def test_a_root_the_user_set_is_left_in_place(tmp_path):
    project = _project(tmp_path / "project")
    chosen = str(tmp_path / "elsewhere")

    out = _drive(project, tmp_path, "", env={"ADR_KIT_ROOT": chosen})

    assert out["adrKitRoot"] == chosen
    assert "tool_call" in out["registered"]


@pytest.mark.parametrize(
    "tool, tool_input",
    [
        ("edit", {"path": "src/thing.py"}),
        # A large write must still be judged: the hook drops input over 64 KiB,
        # so only the path may cross.
        ("write", {"path": "src/thing.py", "content": "x" * 100_000}),
        ("ast_edit", {"paths": ["src/thing.py", "src/other.py"]}),
    ],
)
@requires_bun
def test_an_edit_brings_in_the_decisions_for_the_files_it_touches(
    tmp_path, tool, tool_input
):
    project = _project(tmp_path / "project")
    payload = json.dumps({"toolName": tool, "input": tool_input})
    out = _drive(
        project,
        tmp_path,
        f"""
const payload = {payload};
out.before = await call("tool_call", {{ type: "tool_call", toolCallId: "1", ...payload }});
out.after = await call("tool_result", {{ type: "tool_result", toolCallId: "1", content: [], isError: false, ...payload }});
out.failed = await call("tool_result", {{ type: "tool_result", toolCallId: "2", content: [], isError: true, ...payload }});
""",
    )

    # Pi's tool_call result can only block, so edit guidance is steered as a
    # custom message; tool_result patches the result content instead.
    assert out["before"] is None
    assert any(
        "ADR-001" in item["message"]["content"]
        and item["message"]["content"].startswith("<adr-kit-context>")
        for item in out["sentMessages"]
    ), out
    assert "block" not in out["after"]
    assert "ADR-001" in out["after"]["content"][-1]["text"]
    assert out["failed"] is None


@requires_bun
def test_a_hook_that_cannot_run_never_blocks_a_tool(tmp_path):
    project = _project(tmp_path / "project")
    out = _drive(
        project,
        tmp_path,
        """
out.shell = await call("tool_call", { type: "tool_call", toolCallId: "1", toolName: "bash", input: { command: "gh pr create" } });
out.edit = await call("tool_call", { type: "tool_call", toolCallId: "2", toolName: "edit", input: { path: "src/thing.py" } });
out.prompt = await call("before_agent_start", { type: "before_agent_start", prompt: "hello", systemPrompt: [] });
""",
        env={"ADR_KIT_PYTHON": str(tmp_path / "no-such-python")},
    )

    assert out["shell"] is None
    assert out["edit"] is None
    assert "message" not in out["prompt"]


@requires_bun
def test_an_explicit_guard_deny_blocks_the_pull_request_command(tmp_path):
    project = _project(tmp_path / "project")
    fake = tmp_path / "fake-root"
    (fake / "bin").mkdir(parents=True)
    (fake / "bin" / "adr-mcp").write_text("", encoding="utf-8")
    (fake / "skills").mkdir()
    (fake / "hooks").mkdir()
    (fake / "hooks" / "adr-hook.py").write_text(
        "import json, sys\n"
        "payload = json.load(sys.stdin)\n"
        "if 'gh pr create' in payload.get('tool_input', {}).get('command', ''):\n"
        "    print(json.dumps({'hookSpecificOutput': {'permissionDecision': 'deny',"
        " 'permissionDecisionReason': 'ADR-001 violated'}}))\n",
        encoding="utf-8",
    )
    out = _drive(
        project,
        tmp_path,
        """
out.pr = await call("tool_call", { type: "tool_call", toolCallId: "1", toolName: "bash", input: { command: "gh pr create --fill" } });
out.other = await call("tool_call", { type: "tool_call", toolCallId: "2", toolName: "bash", input: { command: "git status" } });
""",
        env={"ADR_KIT_ROOT": str(fake)},
    )

    assert out["pr"] == {"block": True, "reason": "ADR-001 violated"}
    assert out["other"] is None


@requires_bun
def test_a_duplicate_package_load_registers_nothing_twice(tmp_path):
    project = _project(tmp_path / "project")
    out = _drive(
        project,
        tmp_path,
        """
const secondHandlers = {};
const secondMcp = {};
const pi2 = {
  on(event, handler) { (secondHandlers[event] ||= []).push(handler); },
  registerMcpServer(name, config) { secondMcp[name] = config; },
  setLabel() {},
};
mod.default(pi2);
out.secondHandlers = Object.keys(secondHandlers);
out.secondMcp = Object.keys(secondMcp);
""",
    )

    assert out["secondHandlers"] == []
    assert out["secondMcp"] == []


@requires_bun
def test_a_compaction_carries_the_main_session_context(tmp_path):
    project = _project(tmp_path / "project")
    out = _drive(
        project,
        tmp_path,
        """
await call("before_agent_start", { type: "before_agent_start", prompt: "Update the governed source path", systemPrompt: [] });
out.compact = await call("session.compacting", { sessionId: "pi-main", messages: [] });
""",
    )

    assert "ADR-001" in "\n".join(out["compact"]["context"])


@requires_bun
def test_an_automatic_grill_handoff_names_the_pi_skill(tmp_path):
    project = _project(tmp_path / "project")
    now = datetime.now(timezone.utc)
    (project / "docs" / "adr" / ".adr-kit-readiness.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "generated_at": now.isoformat(),
                "expires_at": (now + timedelta(hours=24)).isoformat(),
                "authoritative": False,
                "actions": [
                    {
                        "adr_id": "ADR-001",
                        "classification": "needs-human-input",
                        "command": "/adr-kit:grill ADR-001",
                        "reasons": ["open human questions"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    out = _drive(
        project,
        tmp_path,
        f"""
out.start = await call("before_agent_start", {{ type: "before_agent_start", prompt: "carry on", systemPrompt: [] }},
  {{ ...main, sessionManager: {{ getSessionId: () => {json.dumps("grill-" + tmp_path.name)} }} }});
""",
    )

    content = out["start"]["message"]["content"]
    assert "AUTO_GRILL_PENDING" in content
    assert "/skill:grill ADR-001" in content
    assert "/adr-kit:grill" not in content


@requires_bun
def test_the_fixture_runtime_root_answers_with_its_context(tmp_path):
    project = _project(tmp_path / "project")
    out = _drive(
        project,
        tmp_path,
        "out.edit = await call(\"tool_call\", { type: \"tool_call\", toolCallId: \"1\", toolName: \"edit\", input: { path: \"src/thing.py\" } });",
        env={"ADR_KIT_ROOT": str(ROOT / "tests" / "fixtures" / "pi" / "minimal-root")},
    )

    assert out["edit"] is None
    assert out["sentMessages"][0]["message"]["content"] == "<adr-kit-context>\nfixture context\n</adr-kit-context>"


@requires_bun
def test_a_missing_runtime_root_leaves_pi_untouched(tmp_path):
    """No runtime root means no handlers at all, and no error (fail-open)."""
    isolated = tmp_path / "isolated"
    (isolated / "pi").mkdir(parents=True)
    copy = isolated / "pi" / "extension.ts"
    copy.write_text((ROOT / "pi" / "extension.ts").read_text(encoding="utf-8"), encoding="utf-8")
    project = _project(tmp_path / "project")

    out = _drive(
        project,
        tmp_path,
        "",
        env={"ADR_KIT_ROOT": str(tmp_path / "nowhere")},
        extension=copy,
    )

    assert out["registered"] == []
    assert out["mcpServers"] == {}


@requires_bun
def test_a_hook_that_never_answers_never_blocks_a_tool(tmp_path):
    project = _project(tmp_path / "project")
    slow = tmp_path / "slow-root"
    (slow / "bin").mkdir(parents=True)
    (slow / "bin" / "adr-mcp").write_text("", encoding="utf-8")
    (slow / "skills").mkdir()
    (slow / "hooks").mkdir()
    # A hook that ignores SIGTERM still must not hold the event past its deadline.
    (slow / "hooks" / "adr-hook.py").write_text(
        "import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(30)\n",
        encoding="utf-8",
    )
    started = time.monotonic()
    out = _drive(
        project,
        tmp_path,
        "out.edit = await call(\"tool_call\", { type: \"tool_call\", toolCallId: \"1\", toolName: \"edit\", input: { path: \"src/thing.py\" } });",
        env={"ADR_KIT_ROOT": str(slow)},
    )
    elapsed = time.monotonic() - started

    assert out["edit"] is None
    assert elapsed < 10


@requires_bun
def test_a_hook_that_exits_before_reading_its_payload_does_not_crash_pi(tmp_path):
    project = _project(tmp_path / "project")
    broken = tmp_path / "broken-root"
    (broken / "bin").mkdir(parents=True)
    (broken / "bin" / "adr-mcp").write_text("", encoding="utf-8")
    (broken / "skills").mkdir()
    (broken / "hooks").mkdir()
    # Exits without reading stdin, so an 8 KiB write hits a closed pipe (EPIPE).
    (broken / "hooks" / "adr-hook.py").write_text(
        "import os\nos._exit(0)\n", encoding="utf-8"
    )
    big_prompt = json.dumps("x" * 8192)
    out = _drive(
        project,
        tmp_path,
        f"""
out.start = await call("before_agent_start", {{
  type: "before_agent_start",
  prompt: {big_prompt},
  systemPrompt: [],
}});
""",
        env={"ADR_KIT_ROOT": str(broken)},
    )

    assert "message" not in out["start"]


@requires_bun
def test_a_project_path_with_spaces_is_quoted_correctly(tmp_path):
    project = _project(tmp_path / "My Projects" / "adr kit project")
    out = _drive(
        project,
        tmp_path,
        "out.edit = await call(\"tool_call\", { type: \"tool_call\", toolCallId: \"1\", toolName: \"edit\", input: { path: \"src/thing.py\" } });",
    )

    assert "ADR-001" in out["sentMessages"][0]["message"]["content"]


def test_the_extension_does_not_require_a_bun_runtime():
    source = (ROOT / "pi" / "extension.ts").read_text(encoding="utf-8")

    # Pi loads extensions under Node; a bare Bun global fails at import time.
    assert "declare const Bun" not in source
    for forbidden in ("Bun.spawn(", "Bun.spawnSync(", "Bun.which("):
        assert forbidden not in source
    # Pi 1.12's setLabel labels a session entry and throws while loading.
    assert "setLabel" not in source


def test_the_extension_makes_no_network_calls():
    source = (ROOT / "pi" / "extension.ts").read_text(encoding="utf-8")

    for forbidden in ("fetch(", "node:http", "node:net", "https://"):
        assert forbidden not in source


@requires_bun
def test_instructions_are_appended_to_pis_string_system_prompt(tmp_path):
    project = _project(tmp_path / "project")
    out = _drive(
        project,
        tmp_path,
        """
out.start = await call("before_agent_start", {
  type: "before_agent_start",
  prompt: "Update the governed source path",
  systemPrompt: "base prompt",
});
""",
    )

    system = out["start"]["systemPrompt"]
    assert isinstance(system, str)
    assert system.startswith("base prompt")
    assert "<adr-kit-instructions>" in system
