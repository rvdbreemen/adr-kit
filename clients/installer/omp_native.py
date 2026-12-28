"""OMP plugin-manager mutations through `omp plugin` commands."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Callable, Sequence

from .contracts import SPECS
from .detection import Client

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
MARKETPLACE = SPECS["omp"].marketplace


def omp_plugin_entries(result: subprocess.CompletedProcess[str]) -> list[dict]:
    try:
        document = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return []
    if not isinstance(document, dict):
        return []
    for entry in document.get("marketplace", []):
        if isinstance(entry, dict) and entry.get("id") == f"adr-kit@{MARKETPLACE}":
            return [item for item in entry.get("entries", []) if isinstance(item, dict)]
    return []


def install_omp(client: Client, source: Path, dry_run: bool, runner: Runner,
                desired_version: str | None = None, *, invoke=None) -> None:
    listing = runner([client.executable, "plugin", "marketplace", "list"])
    if listing.returncode:
        raise RuntimeError("OMP marketplace listing failed: " + (listing.stderr or listing.stdout).strip())
    text = listing.stdout + listing.stderr
    registered = MARKETPLACE in text
    if registered and str(source.resolve()).casefold() not in text.casefold():
        invoke([client.executable, "plugin", "marketplace", "remove", MARKETPLACE],
               dry_run=dry_run, runner=runner)
        registered = False
    if not registered:
        invoke([client.executable, "plugin", "marketplace", "add", str(source)],
               dry_run=dry_run, runner=runner)
    installed = runner([client.executable, "plugin", "list", "--json"])
    entries = omp_plugin_entries(installed) if installed.returncode == 0 else []
    if entries and desired_version and any(e.get("version") == desired_version for e in entries):
        print(f"  no-op: adr-kit@{MARKETPLACE} {desired_version} is already healthy")
        return
    command = (
        [client.executable, "plugin", "upgrade", f"adr-kit@{MARKETPLACE}"]
        if entries
        else [client.executable, "plugin", "install", f"adr-kit@{MARKETPLACE}", "--scope", "user"]
    )
    invoke(command, dry_run=dry_run, runner=runner)


def validate_omp_install(client: Client, runner: Runner) -> None:
    result = runner([client.executable, "plugin", "list", "--json"])
    if result.returncode or not omp_plugin_entries(result):
        raise RuntimeError("omp validation failed: ADR Kit plugin not listed")
    print("  validation: PASS (omp)")


def uninstall_omp(client: Client, *, dry_run: bool, runner: Runner, invoke) -> None:
    plugin_id = f"adr-kit@{MARKETPLACE}"
    for command in (
        [client.executable, "plugin", "uninstall", plugin_id],
        [client.executable, "plugin", "marketplace", "remove", MARKETPLACE],
    ):
        result = invoke(command, dry_run=dry_run, runner=runner)
        if not dry_run and result.returncode:
            raise RuntimeError("omp uninstall failed")
