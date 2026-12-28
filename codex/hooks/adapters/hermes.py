"""Hermes Agent hook output (ADR-051): the plugin reads one JSON object on stdout."""

from __future__ import annotations


def render(event: str, context: str, kind: str) -> dict:
    if not context:
        return {}
    del event
    if kind == "pr-guard-deny":
        # Hermes' pre_tool_call directive: block the one tool call the guard
        # denies. Every other outcome is context for the plugin's deferred queue.
        return {"action": "block", "message": context}
    return {"context": context}
