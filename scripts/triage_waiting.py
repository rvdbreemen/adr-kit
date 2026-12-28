#!/usr/bin/env python3
"""Label and chase external feedback that nobody answered (TASK-217).

Deterministic, no LLM: a daily GitHub Action runs this with GITHUB_TOKEN. An
open issue or discussion authored by anyone other than the maintainer or a bot
that has no maintainer reply gets the `needs-triage` label; after three days it
gets one mention of the maintainer, and never a second one.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

NEEDS_TRIAGE = "needs-triage"
CHASE_AFTER = timedelta(days=3)
MENTION_MARKER = "<!-- adr-kit-triage -->"


def is_bot(user: dict | None) -> bool:
    login = str((user or {}).get("login") or "")
    return (user or {}).get("type") == "Bot" or login.endswith("[bot]")


def is_external(user: dict | None, maintainer: str) -> bool:
    login = str((user or {}).get("login") or "")
    if not login:
        return False
    return login.casefold() != maintainer.casefold() and not is_bot(user)


def has_maintainer_reply(comments: Iterable[dict], maintainer: str) -> bool:
    return any(
        str((comment.get("author") or {}).get("login") or "").casefold()
        == maintainer.casefold()
        for comment in comments
    )


def already_chased(comments: Iterable[dict]) -> bool:
    return any(MENTION_MARKER in (comment.get("body") or "") for comment in comments)


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def needs_chase(created_at: str, now: datetime) -> bool:
    return now - parse_time(created_at) >= CHASE_AFTER


def gh(args: list[str], *, input_text: str | None = None) -> str:
    result = subprocess.run(
        ["gh", *args],
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"gh {' '.join(args)} failed")
    return result.stdout


def api(path: str, *, method: str = "GET", body: dict | None = None) -> Any:
    args = ["api", path, "--method", method]
    if body is not None:
        args += ["--input", "-"]
        return json.loads(gh(args, input_text=json.dumps(body)) or "null")
    return json.loads(gh(args) or "null")


def list_issues(repo: str) -> list[dict]:
    return api(f"repos/{repo}/issues?state=open&per_page=100&paginate=true")


def issue_comments(repo: str, number: int) -> list[dict]:
    raw = api(f"repos/{repo}/issues/{number}/comments?per_page=100")
    return [{"author": {"login": c["user"]["login"]}, "body": c.get("body") or ""} for c in raw]


def triage_issues(repo: str, maintainer: str, now: datetime) -> tuple[int, int]:
    labelled = mentioned = 0
    for issue in list_issues(repo):
        if issue.get("pull_request") or not is_external(issue.get("user"), maintainer):
            continue
        number = issue["number"]
        comments = issue_comments(repo, number)
        if has_maintainer_reply(comments, maintainer):
            continue
        labels = {label["name"] for label in issue.get("labels", [])}
        if NEEDS_TRIAGE not in labels:
            api(
                f"repos/{repo}/issues/{number}/labels",
                method="POST",
                body={"labels": [NEEDS_TRIAGE]},
            )
            labelled += 1
        if needs_chase(issue["created_at"], now) and not already_chased(comments):
            api(
                f"repos/{repo}/issues/{number}/comments",
                method="POST",
                body={"body": f"@{maintainer} this has been waiting for a reply.\n\n{MENTION_MARKER}"},
            )
            mentioned += 1
    return labelled, mentioned


DISCUSSIONS_QUERY = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    discussions(first: 50, states: OPEN) {
      nodes {
        id number title createdAt
        author { login ... on Bot { login } }
        labels(first: 20) { nodes { id name } }
        comments(first: 100) {
          nodes { author { login } body }
        }
      }
    }
  }
}
"""


def ensure_label(repo: str) -> str:
    """Return the node id of the needs-triage label, creating it when absent."""
    for label in api(f"repos/{repo}/labels?per_page=100"):
        if label["name"] == NEEDS_TRIAGE:
            return label["node_id"]
    created = api(
        f"repos/{repo}/labels",
        method="POST",
        body={"name": NEEDS_TRIAGE, "color": "fbca04"},
    )
    return created["node_id"]


def triage_discussions(owner: str, name: str, maintainer: str, now: datetime) -> tuple[int, int]:
    labelled = mentioned = 0
    label_id = ensure_label(f"{owner}/{name}")
    raw = gh(
        ["api", "graphql", "--input", "-"],
        input_text=json.dumps(
            {"query": DISCUSSIONS_QUERY, "variables": {"owner": owner, "name": name}}
        ),
    )
    nodes = json.loads(raw)["data"]["repository"]["discussions"]["nodes"]
    for node in nodes:
        author = node.get("author") or {}
        if str(author.get("login") or "").casefold() == maintainer.casefold() or is_bot(author):
            continue
        if not author.get("login"):
            continue
        comments = [
            {"author": c.get("author"), "body": c.get("body") or ""}
            for c in node["comments"]["nodes"]
        ]
        if has_maintainer_reply(comments, maintainer):
            continue
        labels = {label["name"] for label in node["labels"]["nodes"]}
        if NEEDS_TRIAGE not in labels:
            gh(
                ["api", "graphql", "--input", "-"],
                input_text=json.dumps({
                    "query": "mutation($id: ID!, $label: ID!) {"
                             " addLabelsToLabelable(input: {labelableId: $id, labelIds: [$label]})"
                             " { clientMutationId } }",
                    "variables": {"id": node["id"], "label": label_id},
                }),
            )
            labelled += 1
        if needs_chase(node["createdAt"], now) and not already_chased(comments):
            gh(
                ["api", "graphql", "--input", "-"],
                input_text=json.dumps({
                    "query": "mutation($id: ID!, $body: String!) {"
                             " addDiscussionComment(input: {discussionId: $id, body: $body})"
                             " { clientMutationId } }",
                    "variables": {
                        "id": node["id"],
                        "body": f"@{maintainer} this has been waiting for a reply.\n\n{MENTION_MARKER}",
                    },
                }),
            )
            mentioned += 1
    return labelled, mentioned


def main() -> int:
    repo = os.environ.get("GITHUB_REPOSITORY") or ""
    if not repo:
        print("triage_waiting: GITHUB_REPOSITORY is not set", file=sys.stderr)
        return 2
    owner, name = repo.split("/", 1)
    maintainer = os.environ.get("TRIAGE_MAINTAINER") or owner
    now = datetime.now(timezone.utc)
    try:
        labelled, mentioned = triage_issues(repo, maintainer, now)
        d_labelled, d_mentioned = triage_discussions(owner, name, maintainer, now)
    except (RuntimeError, subprocess.SubprocessError, KeyError, json.JSONDecodeError) as exc:
        print(f"triage_waiting: {exc}", file=sys.stderr)
        return 2
    print(
        f"triage: labelled {labelled + d_labelled}, mentioned {mentioned + d_mentioned}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
