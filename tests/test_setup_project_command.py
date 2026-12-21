"""The command the setup skills document has to be a command that runs.

`clients/workflows.json` told every generated client to run

    python <plugin-root>/scripts/setup-project.py --client <client-id> <workspace>

and that invocation could not work. The script defined no positional argument,
so the workspace was `unrecognized arguments`; the flag is `--clients`, plural,
taking `claude`/`codex`/`copilot`, so `--client codex-cli` survived argparse
prefix matching and then died on a dictionary lookup with exit 2. The working
form -- `--clients codex --project-root <path>` -- appeared in no skill, no
template and no document.

The consequence was not cosmetic. A Codex or Copilot user following the
documented path got no ADR instructions in the file their agent reads, and on
Copilot, where there is no PreToolUse tier by design, nothing else tells the
agent either.

This module runs what the documentation says, rather than asserting that the
documentation contains a string.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SETUP = REPO_ROOT / "scripts" / "setup-project.py"

SKILLS = {
    "claude-code-cli": REPO_ROOT / "skills" / "setup" / "SKILL.md",
    "codex-cli": REPO_ROOT / "codex" / "skills" / "setup" / "SKILL.md",
    "github-copilot-cli": REPO_ROOT / "copilot" / "skills" / "setup" / "SKILL.md",
}

TREES = {"codex-cli": REPO_ROOT / "codex", "github-copilot-cli": REPO_ROOT / "copilot"}

DOCUMENTED = re.compile(
    r"<python>\s+<plugin-root>/scripts/setup-project\.py\s+(?P<args>[^`\n]+)"
)


def _run(*args: str, cwd: Path):
    return subprocess.run(
        [sys.executable, str(SETUP), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd,
    )


@pytest.mark.parametrize("client", ["codex-cli", "github-copilot-cli"])
def test_the_command_each_skill_documents_actually_runs(client, tmp_path):
    """Substitute the placeholders and execute it. No string assertions."""
    skill = SKILLS[client]
    if not skill.is_file():
        pytest.skip(f"{client} ships no setup skill")
    match = DOCUMENTED.search(skill.read_text(encoding="utf-8"))
    assert match, f"{client} setup skill no longer documents the command"

    argv = (
        match.group("args")
        .replace("<client-id>", client)
        .replace("<workspace>", str(tmp_path))
        .split("`")[0]
        .split()
    )
    result = _run(*argv, "--dry-run", cwd=tmp_path)

    assert result.returncode == 0, (
        f"the command {client}'s setup skill documents exits "
        f"{result.returncode}:\n{result.stderr}"
    )


@pytest.mark.parametrize("client", ["codex-cli", "github-copilot-cli"])
def test_the_documented_command_runs_from_the_tree_the_skill_ships_in(client, tmp_path):
    """An installed skill's <plugin-root> is its own tree, not a checkout.

    The test above runs the checkout's script, so it never saw that codex/ and
    copilot/ did not ship one (DEF-34).
    """
    match = DOCUMENTED.search(SKILLS[client].read_text(encoding="utf-8"))
    assert match, f"{client} setup skill no longer documents the command"
    argv = (
        match.group("args")
        .replace("<client-id>", client)
        .replace("<workspace>", str(tmp_path))
        .split("`")[0]
        .split()
    )
    script = TREES[client] / "scripts" / "setup-project.py"

    result = subprocess.run(
        [sys.executable, str(script), *argv, "--dry-run"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["--client", "codex-cli", "{ws}"], id="documented-positional"),
        pytest.param(["--clients", "codex", "--project-root", "{ws}"], id="long-form"),
        pytest.param(["{ws}"], id="positional-only"),
        pytest.param(["--project-root", "{ws}"], id="flag-only"),
        pytest.param(["--client", "codex", "--project-root", "{ws}"], id="short-name"),
    ],
)
def test_every_spelling_a_caller_might_reasonably_use(argv, tmp_path):
    """Both vocabularies reach this command from real callers.

    The settings surface uses `claude`/`codex`/`copilot`; every skill and
    workflow that names a client elsewhere uses the full ids from
    `clients/capabilities.json`. Accepting one and dying on the other is what
    shipped.
    """
    resolved = [item.replace("{ws}", str(tmp_path)) for item in argv]

    result = _run(*resolved, "--dry-run", cwd=tmp_path)

    assert result.returncode == 0, result.stderr


def test_an_unknown_client_is_refused_by_name(tmp_path):
    """A dictionary lookup failing with a traceback is not an error message."""
    result = _run("--client", "emacs", str(tmp_path), "--dry-run", cwd=tmp_path)

    assert result.returncode != 0
    assert "emacs" in result.stderr
    assert "claude, codex, copilot" in result.stderr


def test_contradicting_the_workspace_twice_is_refused(tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()

    result = _run(
        str(tmp_path), "--project-root", str(other), "--dry-run", cwd=tmp_path
    )

    assert result.returncode != 0
    assert "disagree" in result.stderr


def test_a_fresh_project_ends_with_instructions_where_the_agent_reads_them(tmp_path):
    """The user-visible outcome, not the mechanism.

    On Copilot this is the whole story: with no PreToolUse tier, the instruction
    file is the only thing that tells the agent the ADRs exist.
    """
    result = _run("--client", "codex-cli", "--project-root", str(tmp_path), cwd=tmp_path)

    assert result.returncode == 0, result.stderr
    agents = tmp_path / "AGENTS.md"
    assert agents.is_file(), "AGENTS.md is the file a Codex session reads"
    assert "ADR" in agents.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# One layout, and R16's detection on every client
# ---------------------------------------------------------------------------

LEGACY_MARKERS = ("<!-- ADR-KIT STUB START -->", ".claude/adr-kit-guide.md")


@pytest.mark.parametrize("skill", ["setup", "init"])
def test_the_claude_skills_no_longer_hand_write_an_older_layout(skill):
    """Prose describing a layout is prose that drifts from the writer.

    `skills/setup/SKILL.md` and `skills/init/SKILL.md` each carried a full
    `<!-- ADR-KIT STUB START -->` block and a `.claude/adr-kit-guide.md` write --
    exactly the footprint `scripts/project_setup.py` classifies as `LEGACY_GUIDES`
    and migrates away from -- while the Codex and Copilot skills delegated to
    `scripts/setup-project.py`. Neither mentioned `AGENTS.md`, so a Claude-set-up
    project and a Codex-set-up project ended in different shapes.
    """
    text = (REPO_ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")

    assert "setup-project.py" in text, f"{skill} does not delegate to the writer"
    for marker in LEGACY_MARKERS:
        assert marker not in text, (
            f"{skill} still hand-writes {marker}, which the writer has owned "
            f"since the layout changed"
        )


def test_no_client_setup_path_mentions_the_embedding_runtime():
    """spec R16 was retired by ADR-036: setup asks no backend question.

    Inverted from the test that enforced R16 on all three clients, so the
    dialogue cannot quietly return through one mirror.
    """
    for skill_path in [
        REPO_ROOT / "skills" / "setup" / "SKILL.md",
        REPO_ROOT / "codex" / "skills" / "setup" / "SKILL.md",
        REPO_ROOT / "copilot" / "skills" / "setup" / "SKILL.md",
    ]:
        text = skill_path.read_text(encoding="utf-8")
        assert "--check-embedding" not in text, skill_path
        assert "embedding runtime" not in text, skill_path


# ---------------------------------------------------------------------------
# The pre-commit hook has three states, not two (TASK-119)
# ---------------------------------------------------------------------------

FOREIGN_HOOK = "#!/bin/sh\n# husky\nexit 0\n"


def _project(tmp_path: Path, hook_body: str | None = None) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], capture_output=True, check=True)
    if hook_body is not None:
        (tmp_path / ".githooks").mkdir()
        (tmp_path / ".githooks" / "pre-commit").write_text(hook_body, encoding="utf-8")
    return tmp_path


def _setup(ws: Path, *extra: str):
    return subprocess.run(
        [sys.executable, str(SETUP), "--project-root", str(ws), *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ws,
    )


def test_no_pre_commit_leaves_a_foreign_hook_byte_identical(tmp_path):
    """The flag reads as "do not install one" and used to mean "remove one".

    A project using husky, lefthook or a hand-written hook lost it to a flag
    whose name promises a non-act. Skipping was not expressible at all: every
    invocation either installed this kit's hook or removed whatever was there.
    """
    ws = _project(tmp_path, FOREIGN_HOOK)
    hook = ws / ".githooks" / "pre-commit"
    before = hook.read_bytes()

    result = _setup(ws, "--no-pre-commit")

    assert result.returncode == 0, result.stderr
    assert hook.read_bytes() == before


def test_no_pre_commit_leaves_our_own_hook_alone_too(tmp_path):
    """"Leave it alone" means leave it alone, whoever wrote it."""
    ws = _project(tmp_path)
    assert _setup(ws).returncode == 0
    hook = ws / ".githooks" / "pre-commit"
    ours = hook.read_bytes()

    result = _setup(ws, "--no-pre-commit")

    assert result.returncode == 0, result.stderr
    assert hook.read_bytes() == ours


def test_remove_pre_commit_removes_ours(tmp_path):
    ws = _project(tmp_path)
    assert _setup(ws).returncode == 0
    hook = ws / ".githooks" / "pre-commit"
    assert hook.exists()

    result = _setup(ws, "--remove-pre-commit")

    assert result.returncode == 0, result.stderr
    assert not hook.exists()


def test_remove_pre_commit_will_not_delete_someone_elses_hook(tmp_path):
    """Removal is bounded by the marker this kit writes into its own wrapper."""
    ws = _project(tmp_path, FOREIGN_HOOK)
    hook = ws / ".githooks" / "pre-commit"
    before = hook.read_bytes()

    result = _setup(ws, "--remove-pre-commit")

    assert result.returncode == 0, result.stderr
    assert hook.read_bytes() == before


def test_the_two_flags_contradict_each_other_and_are_refused(tmp_path):
    ws = _project(tmp_path)

    result = _setup(ws, "--no-pre-commit", "--remove-pre-commit")

    assert result.returncode != 0
    assert "pass one" in result.stderr


# ---------------------------------------------------------------------------
# The capability registry must not lag the manifest it governs (TASK-116)
# ---------------------------------------------------------------------------

def test_every_manifest_event_a_client_offers_is_in_the_registry():
    """`clients/capabilities.json` lists `hooks/manifest.json` under
    `ownership.canonical`, and carried neither of the two most recently added
    moments. A registry that lags the file it claims to govern is a registry
    that will be trusted and be wrong.
    """
    import json

    manifest = json.loads(
        (REPO_ROOT / "hooks" / "manifest.json").read_text(encoding="utf-8")
    )
    capabilities = json.loads(
        (REPO_ROOT / "clients" / "capabilities.json").read_text(encoding="utf-8")
    )
    by_client = {
        entry["id"]: entry["event_mappings"] for entry in capabilities["clients"]
    }

    missing = []
    for event in manifest["events"]:
        for client_id, native in event["clients"].items():
            if native is None:
                continue  # the client does not offer this moment; R17 allows it
            mappings = by_client.get(client_id, {})
            if not any(
                mapping.get("native_event") == native
                and mapping.get("matcher", event["matcher"]) == event["matcher"]
                for mapping in mappings.values()
            ):
                missing.append((client_id, event["id"]))

    assert not missing, f"registry does not cover: {missing}"


# ---------------------------------------------------------------------------
# The support matrix derives its claims (TASK-115)
# ---------------------------------------------------------------------------

MATRIX = REPO_ROOT / "docs" / "client-support.md"


def test_the_lifecycle_table_is_not_hand_written():
    """It was three hardcoded strings, which is why it could be wrong.

    `Plan exit | supported (ExitPlanMode)` sat in this file through a release in
    which that event never fired, because nothing derived the row and so nothing
    could contradict it.
    """
    # Read both halves of the certification module. Rendering moved from
    # client_certification.py to client_support_matrix.py when the former
    # outgrew ADR-010's 400-line support-module budget, and this guard is about
    # the table being *derived* rather than about which file derives it -- so it
    # must not break, or silently pass, on the next split either.
    source = "\n".join(
        (REPO_ROOT / "scripts" / name).read_text(encoding="utf-8")
        for name in ("client_certification.py", "client_support_matrix.py")
    )

    assert "LIFECYCLE_COLUMNS" in source
    assert "hooks/manifest.json" in source
    assert "| Claude Code CLI | Accepted global only |" not in source, (
        "a hardcoded lifecycle row is back"
    )


LABELS = {
    "claude-code-cli": "Claude Code CLI",
    "codex-cli": "Codex CLI",
    "github-copilot-cli": "GitHub Copilot CLI",
    "hermes-cli": "Hermes",
}


def _lifecycle_section() -> list[str]:
    """Only the lifecycle table.

    The document opens with a per-platform surface table whose rows begin with
    the same client labels, so an unscoped search reads the wrong one -- which
    is what these tests did on the first run.
    """
    lines = MATRIX.read_text(encoding="utf-8").splitlines()
    start = next(
        index for index, line in enumerate(lines)
        if line.startswith("## Lifecycle retrieval support")
    )
    # Bounded at the next section. The observed-evidence table below has a
    # different column count on purpose -- it answers a different question --
    # so letting the slice run to the end of the file makes a column-count
    # check compare two unrelated tables.
    end = next(
        (index for index, line in enumerate(lines[start + 1:], start + 1)
         if line.startswith("## ")),
        len(lines),
    )
    return lines[start:end]


def _cells(row: str) -> list[str]:
    """Split a Markdown row on unescaped pipes."""
    import re

    return [cell.strip() for cell in re.split(r"(?<!\\)\|", row)[1:-1]]


def test_every_cell_matches_the_manifest():
    """The document and the registry must not be able to disagree."""
    import json

    manifest = json.loads(
        (REPO_ROOT / "hooks" / "manifest.json").read_text(encoding="utf-8")
    )
    events = {event["id"]: event for event in manifest["events"]}
    section = _lifecycle_section()

    for event_id in ("plan-exit", "pr-create", "post-tool-use", "session-start"):
        for client, native in events[event_id]["clients"].items():
            label = LABELS[client]
            row = next(
                line for line in section if line.startswith(f"| {label} |")
            )
            if native is None:
                assert "no native event" in row, (event_id, client, row)
            else:
                assert f"`{native}`" in row, (event_id, client, row)


def test_the_table_states_what_it_does_not_claim():
    """Registered is not the same as working, and the file has to say so.

    Conflating them is the exact failure this task exists to fix; separating
    them is what lets the table be derived at all.
    """
    text = MATRIX.read_text(encoding="utf-8")

    assert "does not say the wiring behind it works" in text
    assert "Evidence" in text, "the evidence class must stay visible"


def test_a_matcher_pipe_cannot_break_the_table():
    """`Edit|MultiEdit|Write` is a regex alternation inside a Markdown cell.

    Unescaped, its pipes end the cell and shift every column right -- a table
    that renders as nonsense while every underlying value is correct.
    """
    section = _lifecycle_section()
    header = next(line for line in section if line.startswith("| Client |"))
    rows = [line for line in section if line.startswith("| ") and "CLI |" in line]

    assert rows, "the lifecycle rows are missing"
    for row in rows:
        assert "Edit|MultiEdit" not in row, f"unescaped matcher pipe: {row}"
        assert len(_cells(row)) == len(_cells(header)), f"column count drifted: {row}"


# ---------------------------------------------------------------------------
# Observed client evidence is separate from what we are wired for (TASK-120)
# ---------------------------------------------------------------------------

PROBE = REPO_ROOT / "scripts" / "probe-client-events.py"


def test_the_probe_records_not_run_rather_than_failing(tmp_path):
    """An unmeasured client is a normal outcome, not a build failure.

    A certification that fails when it cannot measure is one people learn to
    skip, and `not-run` is an evidence class this matrix already carries for
    macOS and Linux.
    """
    result = subprocess.run(
        [sys.executable, str(PROBE), "--clients", "codex-cli,github-copilot-cli"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    for record in payload["records"]:
        assert record["evidence_mode"] in {"native", "not-run"}
        if record["evidence_mode"] == "not-run":
            assert record["reason"], "a not-run record must say why"


def test_an_unknown_client_is_refused_by_the_probe():
    result = subprocess.run(
        [sys.executable, str(PROBE), "--clients", "emacs"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )

    assert result.returncode == 2
    assert "emacs" in result.stderr


def test_the_matrix_reports_observed_evidence_separately():
    """Two claims, two sections. Folding them together hides the gap.

    The lifecycle table is derived from our own manifest, so it says what
    adr-kit is wired for. The evidence section says what a client did. Every
    hook defect this kit has shipped lived between the two.
    """
    text = MATRIX.read_text(encoding="utf-8")

    assert "## Observed client evidence" in text
    assert "not-observed" in text, "absence must not read as unsupported"
    assert "scripts/probe-client-events.py" in text


def test_the_recorded_probe_is_real_evidence():
    """The committed record has to name a version and a platform.

    A probe record without them is a fixture wearing a probe's name, which is
    what this whole task exists to replace.
    """
    probes = sorted((REPO_ROOT / "tests" / "certification").glob("probe-*.json"))
    assert probes, "no probe evidence is recorded"

    for path in probes:
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["probe_id"] == "adr-kit-client-event-probe-v1"
        for record in payload["records"]:
            assert record["client"] in LABELS
            if record["evidence_mode"] == "native":
                assert record["version"], path.name
                assert record["platform"], path.name
                assert record["observed_events"], path.name


def test_hermes_instructions_share_agents_md_with_codex(tmp_path):
    """Hermes reads AGENTS.md hierarchically; its block owns its own markers.

    Selecting codex and hermes together must not overwrite either block, and a
    project-level uninstall of hermes may only remove hermes' block (ADR-051).
    """
    agents = tmp_path / "AGENTS.md"
    agents.write_text("# Team rules\n\nKEEP-THIS-GUIDANCE\n", encoding="utf-8")

    result = _run(
        "--clients", "codex-cli,hermes-cli", "--project-root", str(tmp_path),
        "--no-pre-commit", cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr
    text = agents.read_text(encoding="utf-8")
    assert "<!-- ADR-KIT CODEX START -->" in text
    assert "<!-- ADR-KIT HERMES START -->" in text
    assert "adr-kit:context" in text
    assert "KEEP-THIS-GUIDANCE" in text

    uninstall = (
        "import sys\n"
        f"sys.path.insert(0, {str(REPO_ROOT / 'scripts')!r})\n"
        "from pathlib import Path\n"
        "from project_setup import plan_uninstall, apply_changes\n"
        f"root = Path({str(tmp_path)!r})\n"
        "apply_changes(root, plan_uninstall(root, ['hermes']), configure_hooks_path=False)\n"
    )
    removed = subprocess.run(
        [sys.executable, "-c", uninstall], capture_output=True, text=True,
        encoding="utf-8", errors="replace", cwd=tmp_path,
    )

    assert removed.returncode == 0, removed.stderr
    after = agents.read_text(encoding="utf-8")
    assert "ADR-KIT HERMES" not in after
    assert "<!-- ADR-KIT CODEX START -->" in after
    assert "KEEP-THIS-GUIDANCE" in after
