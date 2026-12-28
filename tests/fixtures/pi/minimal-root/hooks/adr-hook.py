"""Minimal runtime-root hook fixture for the Pi adapter tests.

Reads the event envelope and answers one context line, like the shared hook does.
"""
import json
import sys

json.load(sys.stdin)
print(json.dumps({"hookSpecificOutput": {"additionalContext": "fixture context"}}))
