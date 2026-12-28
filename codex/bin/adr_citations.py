"""Validate @adr citations in code against the ADR set (ADR-053, TASK-248).

A comment carrying ``@adr ADR-014`` or ``@adr 14`` points from code back to the
decision it implements. This module checks those citations deterministically:
the ADR must exist, must not be superseded (naming the successor) or
historical, and the citing file must sit inside that ADR's declared path scope.
"""
from __future__ import annotations

import fnmatch
import re
import subprocess
from pathlib import Path
from typing import Dict, Iterable, List, Optional

CITATION_RE = re.compile(r"@adr\s+(?:ADR-)?(\d{1,4})\b", re.IGNORECASE)
HISTORICAL = {"superseded", "deprecated", "rejected", "retired"}
SKIP_SUFFIXES = {".md", ".markdown", ".txt", ".rst"}


def _norm(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def _in_scope(path: str, globs: Iterable[str]) -> bool:
    normalized = _norm(path)
    return any(fnmatch.fnmatch(normalized, _norm(glob)) for glob in globs)


def _staged_adr_texts(repo_root: Path, adr_dir: Path) -> Dict[str, str]:
    """Read staged ADR blobs so --staged judges the snapshot, not the worktree."""
    texts: Dict[str, str] = {}
    prefix = _norm(str(adr_dir.relative_to(repo_root))) if adr_dir.is_relative_to(repo_root) else "docs/adr"
    listed = subprocess.run(
        ["git", "ls-files", "--stage"], cwd=str(repo_root), capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=10, check=False,
    )
    for line in listed.stdout.splitlines():
        if "\t" not in line:
            continue
        meta, name = line.split("\t", 1)
        if not name.lower().endswith(".md") or not name.startswith(prefix + "/ADR-"):
            continue
        blob = subprocess.run(
            ["git", "show", f":{name}"], cwd=str(repo_root), capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=10, check=False,
        )
        if blob.returncode == 0:
            texts[Path(name).name] = blob.stdout
    return texts


def load_records(adr_dir: Path, repo_root: Optional[Path] = None,
                 staged: bool = False) -> Dict[str, dict]:
    """Map ADR id to {status, successor, scope} from the ADR files."""
    records: Dict[str, dict] = {}
    staged_texts = _staged_adr_texts(repo_root, adr_dir) if repo_root is not None and staged else {}
    for path in sorted(adr_dir.glob("ADR-*.md")):
        match = re.match(r"(?i)ADR-(\d{1,4})-", path.name)
        if not match:
            continue
        adr_id = f"ADR-{int(match.group(1)):03d}"
        if path.name in staged_texts:
            text = staged_texts[path.name]
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
        status = "Unknown"
        successor: Optional[str] = None
        front = re.search(r"^status:\s*\"?([A-Za-z]+)\"?", text, re.MULTILINE)
        if front:
            status = front.group(1)
        else:
            line = re.search(r"^##\s+Status\s*$\n+([^\n]*)", text, re.MULTILINE)
            if line:
                status = line.group(1).strip().split(",")[0].strip()
        sup = re.search(r"superseded_by:\s*\"?(ADR-\d{1,4})\"?", text)
        if sup:
            successor = sup.group(1)
        else:
            prose = re.search(r"superseded\s+by\s+(ADR-\d{1,4})", text, re.IGNORECASE)
            if prose:
                successor = prose.group(1)
        globs = []
        unrestricted = False
        block = re.search(
            r"^##\s+Enforcement\s*$\n+.*?```json\s*\n(.*?)\n```",
            text, re.IGNORECASE | re.MULTILINE | re.DOTALL,
        )
        if block:
            import json

            try:
                data = json.loads(block.group(1))
            except json.JSONDecodeError:
                data = {}
            for kind in ("forbid_pattern", "forbid_import", "require_pattern"):
                for rule in (data.get(kind) or []) if isinstance(data, dict) else []:
                    glob = (rule or {}).get("path_glob")
                    if isinstance(glob, str) and glob:
                        globs.append(glob)
                    else:
                        unrestricted = True
        records[adr_id] = {
            "status": status,
            "successor": successor,
            "scope": [] if unrestricted else globs,
        }
    return records


def _staged_files(repo_root: Path) -> Dict[str, str]:
    result = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
        cwd=str(repo_root), capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=10, check=False,
    )
    files: Dict[str, str] = {}
    for name in result.stdout.splitlines():
        if not name.strip() or Path(name).suffix.lower() in SKIP_SUFFIXES:
            continue
        blob = subprocess.run(
            ["git", "show", f":{name}"], cwd=str(repo_root),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=10, check=False,
        )
        if blob.returncode == 0:
            files[name] = blob.stdout
    return files


def _tracked_files(repo_root: Path, paths: List[str]) -> Dict[str, str]:
    if paths:
        names = paths
    else:
        listed = subprocess.run(
            ["git", "ls-files"], cwd=str(repo_root), capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=10, check=False,
        )
        names = listed.stdout.splitlines()
    files: Dict[str, str] = {}
    for name in names:
        if Path(name).suffix.lower() in SKIP_SUFFIXES:
            continue
        candidate = repo_root / name
        try:
            files[name] = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
    return files


def check_files(files: Dict[str, str], records: Dict[str, dict]) -> List[dict]:
    findings: List[dict] = []
    for name in sorted(files):
        for number, line in enumerate(files[name].splitlines(), start=1):
            for match in CITATION_RE.finditer(line):
                adr_id = f"ADR-{int(match.group(1)):03d}"
                record = records.get(adr_id)
                if record is None:
                    findings.append({
                        "file": name, "line": number, "adr": adr_id, "kind": "missing",
                        "message": f"{name}:{line}: cites {adr_id}, which does not exist",
                    })
                    continue
                status = str(record["status"]).casefold()
                if status == "superseded":
                    successor = record.get("successor") or "an unnamed successor"
                    findings.append({
                        "file": name, "line": number, "adr": adr_id, "kind": "superseded",
                        "message": f"{name}:{line}: cites {adr_id}, which is Superseded by {successor}",
                    })
                elif status in HISTORICAL:
                    findings.append({
                        "file": name, "line": number, "adr": adr_id, "kind": "historical",
                        "message": f"{name}:{line}: cites {adr_id}, which is {record['status']}",
                    })
                scope = record.get("scope") or []
                if scope and not _in_scope(name, scope):
                    findings.append({
                        "file": name, "line": number, "adr": adr_id, "kind": "out-of-scope",
                        "message": f"{name}:{line}: cites {adr_id} outside its declared scope",
                    })
    return findings


def run(repo_root: Path, adr_dir: Path, *, staged: bool = False,
        paths: Optional[List[str]] = None) -> List[dict]:
    records = load_records(adr_dir, repo_root, staged)
    files = _staged_files(repo_root) if staged else _tracked_files(repo_root, paths or [])
    return check_files(files, records)
