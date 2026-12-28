#!/usr/bin/env python3
"""Session-start notice: how many external items are waiting for a reply (TASK-217).

Prints one line only when something is waiting. Silent when zero and silent
when `gh` or the network is unavailable: the notice must never break a session.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone


def oldest_days(created_at: str, now: datetime) -> int:
    created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    return max(0, (now - created).days)


def main() -> int:
    repo = os.environ.get("GITHUB_REPOSITORY") or "rvdbreemen/adr-kit"
    maintainer = (os.environ.get("TRIAGE_MAINTAINER") or repo.split("/", 1)[0]).casefold()
    try:
        result = subprocess.run(
            [
                "gh", "api",
                f"repos/{repo}/issues?state=open&per_page=100",
            ],
            capture_output=True, text=True, encoding="utf-8", timeout=8, check=False,
        )
        if result.returncode != 0:
            return 0
        issues = json.loads(result.stdout or "[]")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return 0
    now = datetime.now(timezone.utc)
    waiting = []
    for issue in issues:
        if issue.get("pull_request"):
            continue
        user = issue.get("user") or {}
        login = str(user.get("login") or "")
        if not login or user.get("type") == "Bot" or login.endswith("[bot]"):
            continue
        if login.casefold() == maintainer:
            continue
        try:
            comments = json.loads(
                subprocess.run(
                    ["gh", "api", f"repos/{repo}/issues/{issue['number']}/comments?per_page=100"],
                    capture_output=True, text=True, encoding="utf-8", timeout=8, check=False,
                ).stdout or "[]"
            )
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
            comments = []
        if any(
            str((comment.get("user") or {}).get("login") or "").casefold() == maintainer
            for comment in comments
        ):
            continue
        waiting.append(issue)
    if not waiting:
        return 0
    oldest = max(oldest_days(issue["created_at"], now) for issue in waiting)
    print(f"{len(waiting)} issues waiting for a reply, oldest {oldest} days")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
