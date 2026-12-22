"""ADR Kit integration for Hermes (ADR-051).

Bridges Hermes plugin hooks to ADR Kit's deterministic hook core in the ADR Kit
runtime (``$ADR_KIT``, else the checkout this plugin lives in, else the plugin
directory itself when the installer shipped a prepared runtime):

* ``pre_llm_call``: ``SessionStart`` on the first turn and ``UserPromptSubmit``
  on every turn. The context is returned as ``{"context": ...}``; Hermes appends
  it to the user message, never the system prompt.
* ``pre_tool_call``: ``PreToolUse``. A denied ``gh pr create`` terminal command
  becomes ``{"action": "block", "message": ...}``; the edit tier
  (``write_file``/``patch``) produces context.
* ``post_tool_call``: ``PostToolUse`` on ``write_file``/``patch`` -- the
  post-edit ADR backstop.

Hermes has no context channel on tool events (its pre_tool_call wire accepts
only block/modify/approve, post_tool_call returns are ignored), so context from
those events is queued per session and delivered on the next ``pre_llm_call``,
labelled with the event it came from. Plan exit, subagent context and
compaction context have no Hermes event and stay out.

The core runs as a subprocess exactly as the shipped clients call it
(``--client claude-code-cli``, ``ADR_KIT_HOST_CLIENT=hermes-cli``), so its
per-event budgets, duplicate-event dedupe and fail-open behavior stay as
shipped. Any failure returns None and the turn continues. Only the paths an
edit touches are forwarded, never file content.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from threading import Lock

logger = logging.getLogger(__name__)

HOST_CLIENT = "hermes-cli"
POINTER_NAME = "adr-kit-root.txt"
MAX_CONTEXT_CHARS = 8000
WRITE_TOOLS = {"write_file": "Write", "patch": "Edit"}
PR_CREATE_RE = re.compile(r"(?:^|[;&|]\s*)gh\s+pr\s+create\b")
_LABELS = {
    "PreToolUse": "ADR Kit pre-tool check",
    "PostToolUse": "ADR Kit post-edit backstop",
}

_PENDING: dict[str, str] = {}
_PENDING_LOCK = Lock()


def _is_runtime(path: Path) -> bool:
    return (path / "hooks" / "adr-hook.py").is_file()


def _pointer_root(plugin_dir: Path) -> Path | None:
    """The checkout the installer recorded next to the plugin, if any."""
    try:
        raw = (plugin_dir / POINTER_NAME).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return None
    if not raw:
        return None
    candidate = Path(raw)
    try:
        return candidate if _is_runtime(candidate) else None
    except OSError:
        return None


def adr_kit_root() -> Path | None:
    """The checkout that carries hooks/adr-hook.py, or None when there is none."""
    env = os.environ.get("ADR_KIT")
    plugin_dir = Path(__file__).resolve().parent
    candidates = [Path(env)] if env else []
    pointer = _pointer_root(plugin_dir)
    if pointer is not None:
        candidates.append(pointer)
    candidates.extend([plugin_dir.parent, plugin_dir])
    for candidate in candidates:
        try:
            if _is_runtime(candidate):
                return candidate
        except OSError:
            continue
    return None


def _user_text(message) -> str:
    if isinstance(message, str):
        return message
    if isinstance(message, list):  # multimodal turn: text parts only
        return " ".join(
            part.get("text", "")
            for part in message
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def _queue(session_id: str, label: str, context: str) -> None:
    if not context.strip():
        return
    piece = f"{label}:\n{context.strip()}"
    with _PENDING_LOCK:
        previous = _PENDING.get(session_id, "")
        combined = f"{previous}\n\n{piece}" if previous else piece
        _PENDING[session_id] = combined[:MAX_CONTEXT_CHARS]


def _drain(session_id: str) -> str:
    with _PENDING_LOCK:
        return _PENDING.pop(session_id, "")


def _run(root: Path, event: str, payload: dict, timeout: float = 8.0) -> dict:
    """Run hooks/adr-hook.py for one Claude-shaped event; return hookSpecificOutput."""
    hook = root / "hooks" / "adr-hook.py"
    env = dict(os.environ)
    env["ADR_KIT_HOST_CLIENT"] = HOST_CLIENT
    env.setdefault("ADR_KIT_NO_LLM", "1")  # no extensions inside the judge host path
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        proc = subprocess.run(
            [sys.executable, str(hook), "--client", "claude-code-cli", "--event", event],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
    except Exception as exc:  # noqa: BLE001 -- fail-open is the contract
        logger.debug("adr-kit hook %s did not run: %s", event, exc)
        return {}
    lines = [line for line in (proc.stdout or "").splitlines() if line.strip()]
    if not lines:
        return {}
    try:
        reply = json.loads(lines[-1])
    except json.JSONDecodeError:
        return {}
    specific = reply.get("hookSpecificOutput") if isinstance(reply, dict) else None
    return specific if isinstance(specific, dict) else {}


def _workspace(ctx) -> str:
    try:
        return str(ctx.session_cwd() or "")
    except Exception:  # noqa: BLE001
        return ""


def _edit_payload(args: dict, event: str, workspace: str, session_id: str) -> dict:
    path = args.get("path") if isinstance(args, dict) else None
    return {
        "hook_event_name": event,
        "tool_name": "",
        "tool_input": {"file_path": path} if isinstance(path, str) else {},
        "session_id": session_id,
        "cwd": workspace,
    }


def _skill_description(skill_md: Path) -> str:
    try:
        text = skill_md.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ""
    if not text.startswith("---"):
        return ""
    frontmatter = text.split("---", 2)[1] if text.count("---") >= 2 else ""
    match = re.search(r"^description:\s*['\"]?(.+?)['\"]?\s*$", frontmatter, re.MULTILINE)
    if not match:
        return ""
    return " ".join(match.group(1).split())[:60]


def _register_surface(ctx, root: Path) -> None:
    """Hand Hermes the skills and the root the skill commands resolve (ADR-051)."""
    register_env = getattr(ctx, "register_session_env", None)
    if callable(register_env):
        try:
            register_env(["ADR_KIT_ROOT"], lambda _session_id, value=str(root): value)
        except Exception:  # noqa: BLE001 -- fail-open is the contract
            logger.debug("adr-kit: register_session_env refused", exc_info=True)
    register_skill = getattr(ctx, "register_skill", None)
    if not callable(register_skill):
        return
    skills_dir = root / "skills"
    try:
        entries = sorted(skills_dir.glob("*/SKILL.md"))
    except OSError:
        return
    for skill_md in entries:
        try:
            register_skill(
                skill_md.parent.name,
                str(skill_md),
                description=_skill_description(skill_md),
            )
        except Exception:  # noqa: BLE001 -- one bad skill must not take the plugin down
            logger.debug("adr-kit: register_skill refused %s", skill_md.parent.name, exc_info=True)


def register(ctx) -> None:
    def on_pre_llm_call(
        user_message=None,
        is_first_turn=False,
        session_id: str = "",
        **kwargs,
    ) -> dict | None:
        del kwargs
        root = adr_kit_root()
        workspace = _workspace(ctx)
        if root is None or not workspace:
            return None
        parts: list[str] = []
        if is_first_turn:
            out = _run(
                root,
                "SessionStart",
                {
                    "hook_event_name": "SessionStart",
                    "source": "startup",
                    "session_id": session_id,
                    "cwd": workspace,
                },
            )
            if out.get("additionalContext"):
                parts.append(str(out["additionalContext"]))
        prompt = _user_text(user_message).strip()
        if prompt:
            out = _run(
                root,
                "UserPromptSubmit",
                {
                    "hook_event_name": "UserPromptSubmit",
                    "prompt": prompt,
                    "session_id": session_id,
                    "cwd": workspace,
                },
            )
            if out.get("additionalContext"):
                parts.append(str(out["additionalContext"]))
        pending = _drain(session_id)
        if pending:
            parts.append(pending)
        joined = "\n\n".join(parts)[:MAX_CONTEXT_CHARS].strip()
        return {"context": joined} if joined else None

    def on_pre_tool_call(
        tool_name: str = "", args=None, session_id: str = "", **kwargs
    ) -> dict | None:
        del kwargs
        root = adr_kit_root()
        if root is None:
            return None
        args = args if isinstance(args, dict) else {}
        workspace = _workspace(ctx)
        if not workspace:
            return None
        if tool_name == "terminal":
            command = args.get("command")
            if not isinstance(command, str) or not PR_CREATE_RE.search(command):
                return None
            out = _run(
                root,
                "PreToolUse",
                {
                    "hook_event_name": "PreToolUse",
                    "tool_name": "Bash",
                    "tool_input": {"command": command},
                    "session_id": session_id,
                    "cwd": workspace,
                },
                timeout=15.0,
            )
            if out.get("permissionDecision") == "deny":
                message = str(
                    out.get("permissionDecisionReason")
                    or out.get("additionalContext")
                    or ""
                ).strip() or "ADR Kit pull-request guard denied this command."
                return {"action": "block", "message": message}
            if out.get("additionalContext"):
                _queue(session_id, _LABELS["PreToolUse"], str(out["additionalContext"]))
            return None
        mapped = WRITE_TOOLS.get(tool_name)
        if mapped is None or not isinstance(args.get("path"), str):
            return None
        payload = _edit_payload(args, "PreToolUse", workspace, session_id)
        payload["tool_name"] = mapped
        out = _run(root, "PreToolUse", payload)
        if out.get("additionalContext"):
            _queue(session_id, _LABELS["PreToolUse"], str(out["additionalContext"]))
        return None

    def on_post_tool_call(
        tool_name: str = "", args=None, session_id: str = "", **kwargs
    ) -> None:
        del kwargs
        root = adr_kit_root()
        args = args if isinstance(args, dict) else {}
        mapped = WRITE_TOOLS.get(tool_name)
        if root is None or mapped is None or not isinstance(args.get("path"), str):
            return None
        workspace = _workspace(ctx)
        if not workspace:
            return None
        payload = _edit_payload(args, "PostToolUse", workspace, session_id)
        payload["tool_name"] = mapped
        out = _run(root, "PostToolUse", payload)
        if out.get("additionalContext"):
            _queue(session_id, _LABELS["PostToolUse"], str(out["additionalContext"]))
        return None

    ctx.register_hook("pre_llm_call", on_pre_llm_call)
    ctx.register_hook("pre_tool_call", on_pre_tool_call)
    ctx.register_hook("post_tool_call", on_post_tool_call)
    root = adr_kit_root()
    if root is not None:
        _register_surface(ctx, root)
