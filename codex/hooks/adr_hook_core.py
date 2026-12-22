"""Deterministic, bounded ADR hook core. Read-only except for one narrow write.

This file was read-only, and said so here, until ADR-021. It now regenerates a
stale generated index on `session-start` and `user-prompt-submit` -- and only
those two, under a lock, only when the projected cost fits the event's declared
budget, and only ever writing the generated index artefacts. Everything else
still reads.

The exception is stated at the top rather than left to be discovered because the
read-only property is what makes this file safe to reason about: an edit-tier
hook fires before every single write a user makes, and a surprise write there is
not a thing anyone should have to find by grepping. See `refresh_index`.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shlex
import tempfile
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_BIN_DIR = Path(__file__).resolve().parents[1] / "bin"
if str(_BIN_DIR) not in sys.path:
    sys.path.insert(0, str(_BIN_DIR))

from adr_query import IndexQueryError, query_adr_context

MAX_INPUT_BYTES = 64 * 1024
MAX_PARENT_CHARS = 8 * 1024
MAX_CONTEXT_CHARS = 4 * 1024
# spec.md R5 asks for five relevant ADRs at the moment work begins. This was 3,
# and the documented knob (context.default_limit) never reached the hook, so a
# user who set 5 still got 3. Both are fixed: the default is five, and the
# project setting wins when it is present.
DEFAULT_MAX_RESULTS = 5
MAX_RESULTS = DEFAULT_MAX_RESULTS
QUEUE_CACHE_NAME = ".adr-kit-readiness.json"
QUEUE_MAX_BYTES = 256 * 1024
AUTO_GRILL_DISABLE_ENV = "ADR_KIT_AUTO_GRILL_DISABLE"
WRITE_TOOLS = {
    "edit",
    "multiedit",
    "write",
    "applypatch",
    "create",
    "notebookedit",
}
PLAN_EXIT_TOOLS = {"exitplanmode", "exitplan", "planexit"}
# The header lines of an apply_patch patch, one per file it touches.
PATCH_HEADER = re.compile(
    r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+?)\s*$", re.MULTILINE
)
# query_adr_context takes at most 32 path filters of at most 240 characters,
# and raises on more, which would leave the whole edit without context.
MAX_EDIT_PATHS = 32
MAX_EDIT_PATH_CHARS = 240

# Events this hook accepts and deliberately answers with nothing. Silence here
# is a decision, not an oversight, so each entry carries its reason: a future
# reader deciding whether to wire one of these up should inherit the argument
# rather than re-derive it.
NOOP_EVENTS = {
    # The three end-of-work events. "Work finished -- were decisions made?" is a
    # real question and this is where it would live, but answering it honestly
    # means reading a whole session, which wants a model. Every hook here is
    # deterministic, model-free and inside a 2 s budget (ADR-015); spending at
    # session end would make this the first hook that costs money, on an event
    # the user cannot see fire. Recorded as a deliberate silence in ADR-019.
    "stop",
    "subagentstop",
    "sessionend",
    # Not about the work at all. A permission dialog and a notification are UI
    # moments; injecting ADR context into either would put architectural text
    # where the user is answering an unrelated question.
    "permissionrequest",
    "notification",
    # The user stopped the agent. Adding output to an interrupt is the one time
    # nobody wants more text.
    "interrupt",
    # Compaction context is injected at PreCompact, while the transcript still
    # exists. Afterwards there is nothing left to carry forward, so a second
    # injection would be new context rather than preserved context.
    "postcompact",
}
EVENT_ALIASES = {
    "sessionstart": "SessionStart",
    "userpromptsubmit": "UserPromptSubmit",
    "userpromptsubmitted": "UserPromptSubmit",
    "pretooluse": "PreToolUse",
    "posttooluse": "PostToolUse",
    "subagentstart": "SubagentStart",
    "precompact": "PreCompact",
    "stop": "Stop",
    "subagentstop": "SubagentStop",
    "sessionend": "SessionEnd",
    "permissionrequest": "PermissionRequest",
    "notification": "Notification",
    "interrupt": "Interrupt",
    "postcompact": "PostCompact",
}


@dataclass(frozen=True)
class Envelope:
    client: str
    client_version: str | None
    event: str
    session_id: str | None
    agent_id: str | None
    workspace: Path
    tool_name: str | None
    tool_input: dict[str, Any]
    prompt: str | None
    parent_context: str | None


def _bounded_text(value: object, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    return value[:limit]


def _first(payload: dict, *keys: str) -> object:
    for key in keys:
        if key in payload:
            return payload[key]
    return None


def normalize(payload: dict[str, Any], client: str, event: str | None) -> Envelope:
    native = event or _first(payload, "hook_event_name", "hookEventName", "event")
    compact = re.sub(r"[^a-z]", "", str(native or "").lower())
    normalized_event = EVENT_ALIASES.get(compact, str(native or "Unknown"))
    workspace_raw = _first(payload, "cwd", "workspace", "workspace_root")
    workspace = Path(str(workspace_raw or Path.cwd())).expanduser().resolve()
    tool_input = _first(payload, "tool_input", "toolInput", "tool")
    if not isinstance(tool_input, dict):
        tool_input = {}
    tool_name = _bounded_text(
        _first(payload, "tool_name", "toolName", "tool_name_normalized"), 80
    )
    prompt = _bounded_text(
        _first(payload, "prompt", "user_prompt", "userPrompt"), MAX_INPUT_BYTES // 2
    )
    parent = _bounded_text(
        _first(payload, "parent_context", "parentContext", "adr_context"),
        MAX_PARENT_CHARS,
    )
    return Envelope(
        client=client,
        client_version=_bounded_text(
            _first(payload, "client_version", "version"), 80
        ),
        event=normalized_event,
        session_id=_bounded_text(
            _first(payload, "session_id", "sessionId"), 160
        ),
        agent_id=_bounded_text(
            _first(payload, "agent_id", "agentId", "subagent_id"), 160
        ),
        workspace=workspace,
        tool_name=tool_name,
        tool_input=tool_input,
        prompt=prompt,
        parent_context=parent,
    )


def parse_payload(raw: bytes, client: str, event: str | None = None) -> Envelope | None:
    if len(raw) > MAX_INPUT_BYTES:
        return None
    try:
        # Windows PowerShell can put a BOM, or two, before piped input.
        text = raw.decode("utf-8").lstrip("\ufeff")
        payload = json.loads(text) if text.strip() else {}
    except (UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("adr_kit_disabled") is True:
        return None
    return normalize(payload, client, event)


def duplicate_event(envelope: Envelope) -> bool:
    """Best-effort cross-process dedupe in OS temp; failures stay fail-open.

    Only the same event delivered twice is a duplicate, so the signature names
    the whole tool input and the workspace. It used to name only a file path:
    Bash has no PostToolUse hook, so `gh pr create` straight after `git push`
    matched the push and was dropped before the PR guard ran, and so was every
    apply_patch edit after another one, since a patch carries no file path.
    """
    if not envelope.session_id:
        return False
    tool_input = hashlib.sha256(
        json.dumps(
            envelope.tool_input,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        ).encode("utf-8")
    ).hexdigest()
    signature = json.dumps(
        [
            str(envelope.workspace),
            envelope.event,
            envelope.tool_name,
            tool_input,
            envelope.prompt,
            envelope.agent_id,
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    safe_session = re.sub(r"[^A-Za-z0-9._-]", "_", envelope.session_id)[:80]
    state = Path(tempfile.gettempdir()) / f"adr-kit-hook-{safe_session}.seen"
    try:
        if state.is_file() and state.read_text(encoding="utf-8") == signature:
            return True
        temporary = state.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(signature, encoding="utf-8")
        os.replace(temporary, state)
    except OSError:
        return False
    return False


def _adr_dirs(workspace: Path) -> tuple[Path, Path]:
    return workspace / "docs" / "adr", workspace / "adr"


def _index_path(workspace: Path) -> Path | None:
    for adr_dir in _adr_dirs(workspace):
        path = adr_dir / "ADR-INDEX.json"
        if path.is_file():
            return path
    return None


def load_index_records(workspace: Path) -> list[dict[str, Any]]:
    path = _index_path(workspace)
    if path is None or path.stat().st_size > 2 * 1024 * 1024:
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return []
    records = payload.get("adrs", []) if isinstance(payload, dict) else []
    return [item for item in records if isinstance(item, dict)]


def load_records(workspace: Path) -> list[dict[str, Any]]:
    return [
        item for item in load_index_records(workspace) if item.get("status") == "Accepted"
    ]


def _load_queue_payload(workspace: Path) -> dict[str, Any] | None:
    """Read the prepared queue; missing, stale, or corrupt data fails open."""
    path = workspace / "docs" / "adr" / QUEUE_CACHE_NAME
    try:
        if not path.is_file() or path.stat().st_size > QUEUE_MAX_BYTES:
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            return None
        from datetime import datetime, timezone

        expires_at = datetime.fromisoformat(str(payload["expires_at"]))
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) >= expires_at.astimezone(timezone.utc):
            return None
        return payload
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None


def load_queue_context(workspace: Path) -> str:
    """Read the prepared Proposed queue only; missing/stale/corrupt fails open."""
    payload = _load_queue_payload(workspace)
    if payload is None:
        return ""
    lines = ["Proposed ADR decision queue (derived, non-authoritative):"]
    count = 0
    for item in payload.get("actions", []):
        if not isinstance(item, dict):
            continue
        adr_id = str(item.get("adr_id", ""))
        command = str(item.get("command", ""))
        if not re.fullmatch(r"ADR-\d{3,4}", adr_id):
            continue
        if command != f"/adr-kit:grill {adr_id}":
            continue
        reasons = [
            re.sub(r"[\r\n]+", " ", str(reason))[:160]
            for reason in item.get("reasons", [])
            if str(reason)
        ][:2]
        lines.append(f"- {adr_id}: {', '.join(reasons)} -> {command}")
        count += 1
        if count == MAX_RESULTS:
            break
    return "\n".join(lines)[:MAX_CONTEXT_CHARS] if count else ""


def _auto_grill_seen(
    workspace: Path,
    session_id: str | None,
    adr_id: str,
    queue_marker: str,
) -> bool:
    """Suppress a second automatic handoff for one session and queue state."""
    if not session_id:
        return False
    safe_session = re.sub(r"[^A-Za-z0-9._-]", "_", session_id)[:80]
    state = Path(tempfile.gettempdir()) / f"adr-kit-auto-grill-{safe_session}.seen"
    try:
        signature = f"{workspace.resolve()}|{adr_id}|{queue_marker}"
        if state.is_file() and state.read_text(encoding="utf-8") == signature:
            return True
        temporary = state.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(signature, encoding="utf-8")
        os.replace(temporary, state)
    except OSError:
        return False
    return False


def load_auto_grill_context(
    workspace: Path,
    client: str,
    session_id: str | None = None,
) -> str:
    """Return one deterministic, user-present grill handoff from the queue.

    The hook never invokes a client command. It gives the active model one
    exact native command at UserPromptSubmit; the model-facing workflow then
    starts the interactive grill. Mechanical findings stay on the repair path.
    """
    if not _auto_grill_enabled(workspace):
        return ""
    payload = _load_queue_payload(workspace)
    if payload is None:
        return ""
    queue_marker = str(payload.get("generated_at", ""))
    for item in payload.get("actions", []):
        if not isinstance(item, dict):
            continue
        adr_id = str(item.get("adr_id", ""))
        command = str(item.get("command", ""))
        classification = str(item.get("classification", ""))
        if not re.fullmatch(r"ADR-\d{3,4}", adr_id):
            continue
        if command != f"/adr-kit:grill {adr_id}":
            continue
        if classification not in {
            "needs-human-input",
            "ready-for-confirmation",
            "supersession-required",
        }:
            continue
        if _auto_grill_seen(workspace, session_id, adr_id, queue_marker):
            return ""
        reasons = [
            re.sub(r"[\r\n]+", " ", str(reason))[:160]
            for reason in item.get("reasons", [])
            if str(reason)
        ][:3]
        native_command = _client_grill(client, adr_id)
        reason_text = ", ".join(reasons) or "readiness requires human attention"
        return (
            "AUTO_GRILL_PENDING: The deterministic ADR readiness queue found an "
            "unfinished or unclear Proposed ADR in this interactive session. "
            f"Start {native_command} now before continuing the user's task. "
            f"Target: {adr_id}. Reason: {reason_text}. "
            "The grill must ask exactly one human question at a time; never "
            "accept the ADR automatically, and do not repeat this automatic "
            "handoff while the current grill is active."
        )[:MAX_CONTEXT_CHARS]
    return ""


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9][a-z0-9._/-]{2,}", text.lower())
        if token not in {"the", "and", "for", "with", "from", "this", "that"}
    }


def _record_text(record: dict[str, Any]) -> str:
    scope = record.get("scope", {})
    globs = scope.get("path_globs", []) if isinstance(scope, dict) else []
    return " ".join(
        [
            str(record.get("id", "")),
            str(record.get("title", "")),
            str(record.get("decision_summary", "")),
            " ".join(str(value) for value in globs),
        ]
    )


def rank(records: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    query_tokens = _tokens(query)
    scored = []
    for record in records:
        overlap = len(query_tokens & _tokens(_record_text(record)))
        scored.append((overlap, str(record.get("id", "")), record))
    scored.sort(key=lambda item: (-item[0], item[1]))
    positive = [record for score, _id, record in scored if score > 0]
    return (positive or [item[2] for item in scored])[:MAX_RESULTS]


def _project_config(workspace: Path) -> dict[str, Any]:
    """The project config, or an empty one. Never raises; never blocks a hook."""
    try:
        raw = json.loads(
            (workspace / "docs" / "adr" / ".adr-kit.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _switched_off(workspace: Path, block: str) -> bool:
    """Honour `inject.enabled` and `watch.enabled` from the project config.

    Both keys shipped in `schemas/adr-kit-config.schema.json` describing exactly
    this behaviour -- "when false, the PreToolUse injector never emits context
    and the hook is a no-op for this project" -- and neither was read by anything
    a hook reaches. `inject.enabled` had one reader, `bin/adr-watch`, which no
    client's `hooks.json` invokes. So a user who turned injection off was told
    the hook was now a no-op, and the injection kept firing.

    `guardian.enabled` has worked this way since v0.18, so the pattern is the
    kit's own rather than a new invention. Only an explicit `false` switches a
    tier off: a missing key, a missing file and a malformed file all mean on,
    because a settings surface must not be able to silence governance by being
    unreadable.
    """
    block_config = _project_config(workspace).get(block)
    if not isinstance(block_config, dict):
        return False
    return block_config.get("enabled") is False


def _auto_grill_enabled(workspace: Path) -> bool:
    """Return whether the interactive prompt handoff is enabled.

    Detection remains fail-open: an unreadable project setting keeps the feature
    enabled, while the explicit environment override is useful when a host
    cannot safely dispatch a client workflow.
    """
    if os.environ.get(AUTO_GRILL_DISABLE_ENV) == "1":
        return False
    grill_config = _project_config(workspace).get("grill")
    if not isinstance(grill_config, dict):
        return True
    return grill_config.get("auto_start") is not False


def _configured_limit(workspace: Path) -> int:
    """context.default_limit when set, else the default. Bounded and fail-soft.

    Read here rather than threaded through, because the hook is the one caller
    that used to ignore it. The bound keeps a typo from turning one prompt into
    a context flood.
    """
    value = (_project_config(workspace).get("context") or {}).get("default_limit")
    if isinstance(value, int) and 1 <= value <= 20:
        return value
    return DEFAULT_MAX_RESULTS

# Only these two may write. They carry a 500 ms budget; the edit-tier events
# carry far less and cannot hold a render at any realistic ADR count (ADR-021).
# R5: retrieval narrows, the model chooses. Appended after the candidate lists
# at prompt time; both hosts carry the same text and the parity test pins it.
PROMPT_SELECTION_INSTRUCTION = (
    "These are retrieval candidates, not confirmed matches: apply "
    "the ones that actually govern this work and ignore the rest."
)


def _prompt_candidates_context(parts: "list[str]", prefix: str = "") -> str:
    """Join candidate sections and append the selection instruction, in budget.

    The instruction is the one line that must never be lost: without it the
    candidate list reads as settled relevance again. So its length is reserved
    up front and the CANDIDATES are truncated to make room — appending first
    and slicing afterwards cut the instruction precisely when the candidate
    set was biggest. The native host mirrors this arithmetic.
    """
    candidates = "\n".join(parts)
    prefix = prefix[: max(0, MAX_CONTEXT_CHARS - len(PROMPT_SELECTION_INSTRUCTION) - 3)]
    prefix_overhead = len(prefix) + 2 if prefix else 0
    room = (
        MAX_CONTEXT_CHARS
        - len(PROMPT_SELECTION_INSTRUCTION)
        - 1
        - prefix_overhead
    )
    if len(candidates) > room:
        candidates = candidates[:room]
    body = candidates + "\n" + PROMPT_SELECTION_INSTRUCTION
    return prefix + "\n\n" + body if prefix else body


REFRESHING_EVENTS = {"SessionStart", "UserPromptSubmit"}

STALE_INDEX_MESSAGE = (
    "The generated ADR index is stale, so ADR context is unavailable for this "
    "step."
)


def stale_index_message(adr_dir: Path) -> str:
    args = (Path(sys.executable), _BIN_DIR / "adr-index", adr_dir)
    if os.name == "nt":
        quoted = ("'" + path.as_posix().replace("'", "''") + "'" for path in args)
        command = "& " + " ".join(quoted)
        return f"{STALE_INDEX_MESSAGE} Run in PowerShell to regenerate it: `{command}`."
    command = shlex.join(str(path) for path in args)
    return f"{STALE_INDEX_MESSAGE} Run to regenerate it: `{command}`."


# What a project that uses ADR Kit has besides plain ADR files. Not on the list:
# `.adr-kit.local.json`, which this hook writes itself on first contact.
_ADOPTION_MARKERS = (
    ".adr-kit.json",
    ".adr-kit/ADR-guide.md",
    ".claude/adr-kit-guide.md",
    ".agents/adr-kit-guide.md",
)
_KIT_HISTORY = re.compile(rb"^\s*changed_via:\s*[\"']?adr-kit\b", re.MULTILINE)
_ADOPTION_MAX_ADRS = 5
_ADOPTION_HEAD_BYTES = 8 * 1024


def _uses_adr_kit(workspace: Path, adr_dir: Path) -> bool:
    """Whether a missing index is a lost one rather than one nobody asked for.

    `docs/adr/ADR-001-*.md` is a common convention, and the plugin runs in every
    project. Without this check a session start wrote index files, and a block in
    a hand-written README, into projects that never used the kit (TASK-256).
    """
    markers = [workspace / name for name in _ADOPTION_MARKERS]
    markers += [adr_dir / "ADR-INDEX.md", adr_dir / ".adr-kit.json"]
    if any(path.is_file() for path in markers):
        return True
    from adr_index_core import BEGIN, discover_adr_files

    try:
        if BEGIN in (adr_dir / "README.md").read_text(encoding="utf-8"):
            return True
    except (OSError, UnicodeError):
        pass
    # An agent that wrote the project's first ADR from the kit's template has not
    # run the indexer yet. Its status history names the kit. Newest few only: this
    # runs on every event of a project that does not use the kit.
    for path in discover_adr_files(adr_dir)[-_ADOPTION_MAX_ADRS:]:
        try:
            with path.open("rb") as stream:
                if _KIT_HISTORY.search(stream.read(_ADOPTION_HEAD_BYTES)):
                    return True
        except OSError:
            continue
    return False


def _stale_index_dir(workspace: Path) -> Path | None:
    """Cheap precondition, ~2.8 ms measured, not a certification.

    `index_probably_fresh` is an mtime comparison and says so in its own
    docstring. Used here to avoid work, never to certify a result -- the caller
    treats a false negative as "read what is there", which is what it would have
    done anyway.
    """
    try:
        from adr_index_core import index_probably_fresh

        index = _index_path(workspace)
        if index is not None:
            return None if index_probably_fresh(index.parent) else index.parent
        return next(
            (
                path for path in _adr_dirs(workspace)
                if not index_probably_fresh(path) and _uses_adr_kit(workspace, path)
            ),
            None,
        )
    except (ImportError, OSError, ValueError):
        return None


def refresh_index(workspace: Path, event: str) -> str:
    """Regenerate a stale index in place, when this event may and can afford it.

    Returns "" when nothing needed doing or the regeneration succeeded, and the
    staleness message otherwise. The message matters more than the write: an
    agent that gets silence from a stale index cannot tell it from "no ADR was
    relevant", and that silence is the defect ADR-021 exists to remove.

    Every failure path here returns the message rather than raising. This runs
    inside a fail-open hook, and a governance tool that breaks a session is
    worse than one that asks for a command to be run.
    """
    adr_dir = _stale_index_dir(workspace)
    if adr_dir is None:
        return ""
    notice = stale_index_message(adr_dir)
    if event not in REFRESHING_EVENTS:
        # The edit tier reads only. Rendering there would put a write on the
        # path taken before every single edit.
        return notice

    try:
        from adr_index_core import projected_render_ms, regenerate_index
    except ImportError:
        return notice

    budget_ms = _event_budget_ms(event)
    projected = projected_render_ms(adr_dir)
    if projected > budget_ms:
        # A large ADR set degrades to a nudge rather than to a timeout. The
        # client kills the hook at its own bound, and a process killed mid-write
        # is worse than one that never started.
        return notice

    lock = adr_dir / ".adr-index.lock"
    try:
        # O_EXCL is the whole lock: whoever creates the file owns the render.
        handle = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        # Another session is rendering. Read what is there and continue -- ADR-021
        # forbids waiting, because the loser would spend a budget it cannot
        # recover on work someone else is already doing.
        return notice
    except OSError:
        return notice

    try:
        os.close(handle)
        regenerate_index(adr_dir)
        return ""
    except (OSError, ValueError, KeyError, TypeError):
        return notice
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def _event_budget_ms(event: str) -> float:
    """This event's declared budget, from the manifest the client enforces.

    Read rather than hardcoded for the same reason the pull-request guard reads
    its own: whoever changes the manifest changes this, and the two cannot drift
    into disagreeing.
    """
    manifest = Path(__file__).resolve().parent / "manifest.json"
    wanted = {"SessionStart": "session-start", "UserPromptSubmit": "user-prompt-submit"}
    try:
        events = json.loads(manifest.read_text(encoding="utf-8"))["events"]
        return float(
            next(
                entry["latency"]["p50_ms"]
                for entry in events
                if entry.get("id") == wanted.get(event)
            )
        )
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return 400.0


def _query(
    workspace: Path,
    query: str,
    *,
    paths: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    """Rank the ADRs for this query, lexically over the generated index.

    This file must not be able to reach a model or the network -- a test
    asserts that by walking its imports (ADR-036 retired the one exception
    ADR-020 had carved out for query embedding).
    """
    index = _index_path(workspace)
    if index is None:
        return []
    limit = _configured_limit(workspace)
    try:
        outcome = query_adr_context(
            query,
            index.parent,
            limit=limit,
            strict_index=True,
            include_history=False,
            statuses=("Accepted", "Proposed"),
            paths=tuple(
                path for path in paths if len(path) <= MAX_EDIT_PATH_CHARS
            )[:MAX_EDIT_PATHS],
        )
    except (IndexQueryError, OSError, UnicodeError, ValueError):
        return []
    return [
        item
        for item in outcome["results"]
        if item.get("status") in {"Accepted", "Proposed"}
    ][:limit]


def _safe_path(envelope: Envelope, value: object) -> Path | None:
    if not isinstance(value, str) or not value or len(value) > 4096:
        return None
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = envelope.workspace / candidate
    resolved = candidate.resolve()
    try:
        resolved.relative_to(envelope.workspace)
    except ValueError:
        return None
    return resolved


def _safe_edit_paths(envelope: Envelope) -> list[Path]:
    """The in-workspace files an edit touches, at most MAX_EDIT_PATHS.

    Most edit tools name one file. An apply_patch edit names none: Codex sends
    the patch as `command` and OpenCode as `patchText`, and each header line
    names a file it adds, updates, deletes or moves to. Hunk lines start with
    `+`, `-`, a space or `@@`, so their text can never pass for a header.
    """
    value = _first(
        envelope.tool_input, "file_path", "filePath", "path", "notebook_path"
    )
    if value is not None:
        path = _safe_path(envelope, value)
        return [path] if path else []
    patch = _first(envelope.tool_input, "command", "patchText")
    if not isinstance(patch, str):
        return []
    paths: list[Path] = []
    for match in PATCH_HEADER.finditer(patch):
        path = _safe_path(envelope, match.group(1))
        if path and path not in paths:
            paths.append(path)
            if len(paths) == MAX_EDIT_PATHS:
                break
    return paths


def _matching_path_records(
    records: list[dict[str, Any]], workspace: Path, path: Path
) -> list[dict[str, Any]]:
    relative = path.relative_to(workspace).as_posix()
    matches = []
    for record in records:
        scope = record.get("scope", {})
        globs = scope.get("path_globs", []) if isinstance(scope, dict) else []
        if any(fnmatch.fnmatchcase(relative, str(pattern)) for pattern in globs):
            matches.append(record)
    return matches or rank(records, relative)


def _render(records: list[dict[str, Any]], heading: str) -> str:
    if not records:
        return ""
    lines = [heading]
    for record in records[:MAX_RESULTS]:
        raw_path = str(record.get("path", ""))
        source = f"docs/adr/{Path(raw_path).name}"
        adr_id = record.get("id") or record.get("adr_id")
        lines.append(
            f"- {adr_id}: {record.get('title')} — "
            f"{record.get('decision_summary')} (source: {source})"
        )
    return "\n".join(lines)[:MAX_CONTEXT_CHARS]


def _client_grill(client: str, arguments: str) -> str:
    prefix = {
        "claude-code-cli": "/adr-kit:grill",
        "codex-cli": "$adr-kit:grill",
        "github-copilot-cli": "adr-kit:grill",
        "hermes-cli": "/adr-kit-grill",
    }.get(client, "adr-kit:grill")
    return f"{prefix} {arguments}"


def _safe_source_argument(path: str) -> str | None:
    if not re.fullmatch(r"[A-Za-z0-9_./\\ -]{1,4096}", path):
        return None
    return '"' + path.replace("\\", "/").replace('"', '\\"') + '"'


def _proposed_advisory(
    proposed: list[dict[str, Any]],
    relatives: list[str],
    client: str,
) -> str:
    linked = []
    for record in proposed:
        metadata = record.get("metadata", {})
        verified = metadata.get("verified_in", []) if isinstance(metadata, dict) else []
        scope = record.get("scope", {})
        globs = scope.get("path_globs", []) if isinstance(scope, dict) else []
        if any(
            fnmatch.fnmatchcase(relative.casefold(), str(value).casefold())
            or relative.casefold() == str(value).replace("\\", "/").casefold()
            for relative in relatives
            for value in list(verified) + list(globs)
        ):
            linked.append(record)
    lines = []
    for record in sorted(linked, key=lambda item: str(item.get("id", "")))[:MAX_RESULTS]:
        adr_id = str(record.get("id", ""))
        if re.fullmatch(r"ADR-\d{3,4}", adr_id):
            lines.append(
                f"Proposed ADR implementation link: {adr_id} -> "
                f"{_client_grill(client, adr_id)}"
            )
    # At most one suggestion: the first file that looks architectural.
    architectural = (
        relative
        for relative in relatives
        if re.search(
            r"(^|/)(?:architecture|infra(?:structure)?|migrations?|schemas?|"
            r"api|contracts?|config|deploy|security)(?:/|[-_.])|"
            r"(^|/)(?:dockerfile|compose\.ya?ml|pyproject\.toml|package\.json|"
            r"Cargo\.toml|go\.mod)$",
            relative,
            re.IGNORECASE,
        )
    )
    if not lines:
        quoted = _safe_source_argument(next(architectural, ""))
        if quoted:
            lines.append(
                "Possible durable architecture decision -> "
                + _client_grill(client, f"--source {quoted}")
            )
    return "\n".join(lines)[:MAX_CONTEXT_CHARS]


def _plan_text(envelope: Envelope) -> str:
    """The plan a plan-exit tool call carries, bounded like every other input."""
    raw = _first(envelope.tool_input, "plan", "content", "text", "summary")
    return (_bounded_text(raw, MAX_CONTEXT_CHARS) or "").strip()


#: Both lists must hit on one line before it counts as a candidate. Verb-only
#: matches every imperative bullet in any plan; noun-only matches prose that
#: merely mentions the architecture. Precision is the constraint: a nudge that
#: names noise teaches the reader to skip the nudge (spec B1: deterministic,
#: injection-only; the model reading the context does the actual judging).
_DECISION_VERBS = re.compile(
    r"(?i)\b(add|adopt|introduce|switch|migrate|replace|choose|pick|drop|"
    r"remove|rewrite|standardi[sz]e|upgrade|consolidate|split|pin|use)\b"
)
_DECISION_NOUNS = re.compile(
    r"(?i)\b(dependenc\w+|librar\w+|framework|database|storage|cache|queue|"
    r"protocol|api|interface|contract|schema|auth\w*|encryption|format|"
    r"service|endpoint|runtime|package|backend|index|pipeline|architecture)\b"
)


def _plan_decision_candidates(plan: str, limit: int = 5) -> list[str]:
    """Decision-shaped lines in the plan, found deterministically.

    Named so the question below lands on something concrete: "does this plan
    decide anything?" is easy to wave past, "this line looks like a decision"
    is not. Bounded because the sixth candidate adds noise, not signal.
    """
    found: list[str] = []
    for raw in plan.splitlines():
        line = raw.strip().lstrip("-*#0123456789. ").strip()
        if not line or len(line) > 240:
            continue
        if _DECISION_VERBS.search(line) and _DECISION_NOUNS.search(line):
            found.append(line)
            if len(found) >= limit:
                break
    return found


def _plan_decision_prompt(client: str) -> str:
    """Ask the question this moment exists for.

    Deliberately a question and not a gate. A hook that blocked here would teach
    people to write an empty ADR to get past it, which is the failure mode that
    produced six rule-less Enforcement blocks in this very repository.
    """
    return (
        "Before leaving plan mode: does this plan make an architectural decision "
        "no ADR records yet? A new dependency, an interface or contract change, a "
        "shift in a non-functional requirement, or a new pattern all qualify. If "
        "so, write it now with " + _client_grill(client, "") + " while the "
        "reasoning is still in front of you; afterwards it becomes justification."
    )

def evaluate(envelope: Envelope) -> tuple[str, str]:
    """Refresh a stale index where the budget allows, then render the context.

    An agent that writes docs/adr/ADR-NNN.md directly -- the common case in a
    harness -- leaves the generated index stale. `query_adr_context` then raises
    IndexQueryError, `_query` swallows it into an empty list, and ADR injection
    goes dark for the rest of the session with no message at all. Silence is the
    defect ADR-021 exists to remove: an empty answer reads exactly like "no ADR
    was relevant".

    Wrapped rather than inlined so every return path in the renderer carries the
    notice. Missing one of them would reproduce the silence on exactly the
    branch nobody thought about.
    """
    try:
        notice = refresh_index(envelope.workspace, envelope.event)
    except Exception:  # noqa: BLE001 -- fail-open is this file's contract
        notice = STALE_INDEX_MESSAGE

    try:
        onboarding = llm_onboarding(envelope)
    except Exception:  # noqa: BLE001 -- fail-open is this file's contract
        onboarding = ""

    context, kind = _evaluate_context(envelope)
    if onboarding:
        context = "\n\n".join(part for part in (context, onboarding) if part)
        kind = kind if kind != "noop" else "llm-onboarding"
    if not notice:
        return context[:MAX_CONTEXT_CHARS], kind
    if not context:
        return notice, "stale-index"
    return "\n\n".join((notice, context))[:MAX_CONTEXT_CHARS], kind


ONBOARDING_EVENTS = {"SessionStart", "UserPromptSubmit"}
ONBOARDING_COOLDOWN_HOURS = 24


def llm_onboarding(envelope: Envelope) -> str:
    """Turn the LLM layers on for a default install, and ask once (ADR-049).

    Records the client this session runs in as the judge's host when nothing
    is recorded yet, on the session-scoped events only (ADR-021 is the
    precedent for a session hook that writes; the edit-tier hooks stay
    read-only). On a real prompt it then asks the user, through the session
    model, whether to keep the layers on, until a confirmation is recorded,
    at most once per ONBOARDING_COOLDOWN_HOURS.
    """
    if envelope.event not in ONBOARDING_EVENTS:
        return ""
    adr_dir = envelope.workspace / "docs" / "adr"
    if not adr_dir.is_dir():
        return ""
    import adr_llm

    # A client whose hook output borrows another client's shape (OpenCode
    # renders as claude-code-cli) names its own host through this variable.
    host_client = os.environ.get("ADR_KIT_HOST_CLIENT") or envelope.client
    adr_llm.record_host_client_if_absent(adr_dir, host_client)
    if envelope.event != "UserPromptSubmit" or not (envelope.prompt or "").strip():
        return ""
    if os.environ.get("ADR_KIT_NO_LLM") == "1":
        return ""
    local_path = adr_dir / adr_llm.LOCAL_CONFIG_NAME
    try:
        local = json.loads(local_path.read_text(encoding="utf-8")) if local_path.exists() else {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ""
    llm_block = local.get("llm") if isinstance(local, dict) and isinstance(local.get("llm"), dict) else {}
    if llm_block.get("confirmed"):
        return ""
    now = datetime.now(timezone.utc)
    asked = _parse_utc(llm_block.get("asked_at"))
    if asked is not None and now - asked < timedelta(hours=ONBOARDING_COOLDOWN_HOURS):
        return ""
    adr_llm.write_local_value(adr_dir, "llm", "asked_at", now.isoformat())
    host = ((local.get("judge") or {}) if isinstance(local.get("judge"), dict) else {}).get("host_client")
    return _onboarding_question(host or host_client)


def _parse_utc(value: object):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _onboarding_question(host: str) -> str:
    # The interpreter running this hook exists by construction; a bare `python`
    # does not on macOS and most Linux distributions (DEF-34).
    settings = (
        f'"{Path(sys.executable).as_posix()}" '
        f'"{(_BIN_DIR / "adr-settings").as_posix()}" --adr-dir docs/adr'
    )
    return (
        "[adr-kit] The LLM layers are on by default and run on this coding "
        f"assistant's own model ({host}); no API key is involved:\n"
        "- the per-commit judge pass (judge.llm_enabled), which can block a commit;\n"
        "- the missing-decision nudge, adr-suggest (suggest.enabled), which never blocks;\n"
        "- the guardian's LLM tier (guardian.llm_enabled), which asks before each run.\n"
        "Before continuing with the user's request, ask the user once whether to "
        "keep them on (recommended) or turn any of them off for this machine. "
        "Apply only what the user answers: for each layer to turn off run "
        f"`{settings} --set <switch>=false --local`. Then record the answer, also "
        f"when everything stays on, with `{settings} --set llm.confirmed=<today, "
        "YYYY-MM-DD> --local`. Until that is recorded this question returns once a day."
    )


def _evaluate_context(envelope: Envelope) -> tuple[str, str]:
    """Render the context for this moment."""
    compact_event = re.sub(r"[^a-z]", "", envelope.event.lower())
    if compact_event in NOOP_EVENTS:
        return "", "noop"
    if envelope.event == "SubagentStart":
        context = (envelope.parent_context or "")[:MAX_CONTEXT_CHARS]
        return (context, "subagent") if context else ("", "noop")
    if envelope.event == "PreCompact":
        context = (envelope.parent_context or "")[:MAX_CONTEXT_CHARS]
        return (context, "compact") if context else ("", "noop")

    all_records = load_index_records(envelope.workspace)
    records = [item for item in all_records if item.get("status") == "Accepted"]
    proposed = [item for item in all_records if item.get("status") == "Proposed"]
    if envelope.event == "SessionStart":
        global_records = sorted(
            (
                item
                for item in records
                if item.get("context_scope") == "global"
            ),
            key=lambda item: str(item.get("id", "")),
        )
        parts = [
            part
            for part in (
                _render(
                    global_records[:MAX_RESULTS],
                    "Global Accepted ADR orientation:",
                ),
                load_queue_context(envelope.workspace),
            )
            if part
        ]
        return ("\n\n".join(parts)[:MAX_CONTEXT_CHARS], "session") if parts else ("", "noop")
    if not (records or proposed) and envelope.event not in {"PreToolUse", "PostToolUse"}:
        return "", "noop"
    if envelope.event == "UserPromptSubmit":
        selected = _query(envelope.workspace, envelope.prompt or "")
        governing = [item for item in selected if item.get("status") == "Accepted"]
        advisory = [item for item in selected if item.get("status") == "Proposed"]
        candidate_parts = [
            part
            for part in (
                _render(governing, "Accepted ADR candidates for this prompt (retrieval-ranked):"),
                _render(advisory, "Proposed ADR candidates for this prompt (advisory):"),
            )
            if part
        ]
        auto_grill = (
            load_auto_grill_context(
                envelope.workspace,
                envelope.client,
                envelope.session_id,
            )
            if (envelope.prompt or "").strip()
            else ""
        )
        if not candidate_parts and not auto_grill:
            return "", "noop"
        # R5: retrieval narrows, the model chooses. The old heading asserted
        # relevance ("relevant to this prompt"), which read as a settled
        # answer; candidates plus one selection instruction hand the final
        # relevance call to the session model without spending a model call
        # in the hook itself (ADR-036). The instruction's length is reserved
        # in _prompt_candidates_context: append-then-slice cut it precisely
        # when the candidate set was biggest.
        if not candidate_parts:
            return auto_grill, "prompt"
        return _prompt_candidates_context(candidate_parts, auto_grill), "prompt"
    if envelope.event in {"PreToolUse", "PostToolUse"}:
        tool = (envelope.tool_name or "").lower().replace("_", "")
        if envelope.event == "PreToolUse" and tool in PLAN_EXIT_TOOLS:
            # Leaving plan mode: the plan is complete and no code exists yet.
            # Cheapest moment to notice a missing decision, and the only one
            # where the answer can still shape the implementation instead of
            # justifying it afterwards. Same contract as every other hook:
            # deterministic, injection-only, model-free, never blocking.
            plan = _plan_text(envelope)
            if not plan:
                return "", "noop"
            selected = _query(envelope.workspace, plan)
            governing = [item for item in selected if item.get("status") == "Accepted"]
            advisory = [item for item in selected if item.get("status") == "Proposed"]
            candidates = _plan_decision_candidates(plan)
            named = (
                "Decision-shaped lines in this plan - each either falls under "
                "an ADR above or needs a new one:\n"
                + "\n".join(f"- {line}" for line in candidates)
                if candidates
                else ""
            )
            parts = [
                part
                for part in (
                    _render(governing, "ADRs that govern this plan:"),
                    _render(advisory, "Advisory Proposed ADRs for this plan:"),
                    named,
                    _plan_decision_prompt(envelope.client),
                )
                if part
            ]
            joined = "\n".join(parts)[:MAX_CONTEXT_CHARS]
            return (joined, "plan-exit") if parts else ("", "noop")
        if tool not in WRITE_TOOLS:
            return "", "noop"
        # The edit tier is switchable per project, which is what the config
        # schema has claimed since it shipped. PreToolUse is `inject`, PostToolUse
        # is `watch`; they are separate because a team may want the pre-edit
        # constraint without the post-edit backstop, or the reverse.
        if _switched_off(
            envelope.workspace,
            "inject" if envelope.event == "PreToolUse" else "watch",
        ):
            return "", "noop"
        paths = _safe_edit_paths(envelope)
        if not paths:
            return "", "noop"
        relatives = [path.relative_to(envelope.workspace).as_posix() for path in paths]
        # One query ranks the decisions for all the files a patch touches. The
        # hook shows the same few either way, and one index load per file costs
        # about ten times as much.
        selected = _query(
            envelope.workspace, " ".join(relatives), paths=tuple(relatives)
        )
        governing = [item for item in selected if item.get("status") == "Accepted"]
        advisory = [item for item in selected if item.get("status") == "Proposed"]
        heading = (
            "Governing Accepted ADRs before this edit:"
            if envelope.event == "PreToolUse"
            else "Post-edit ADR backstop; verify this change against:"
        )
        context_parts = [
            part
            for part in (
                _render(governing, heading),
                _render(advisory, "Advisory Proposed ADRs for this edit:"),
                _proposed_advisory(
                    proposed, relatives, envelope.client
                ),
            )
            if part
        ]
        return "\n".join(context_parts)[:MAX_CONTEXT_CHARS], (
            "pre-edit" if envelope.event == "PreToolUse" else "post-edit"
        )
    return "", "noop"
