"""Pi package install, update and removal through Pi's own package manager."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Callable, Mapping, Sequence

from .detection import Client

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


def _normalized_path_text(value: str) -> str:
    return value.replace("\\\\?\\", "").replace("\\", "/").rstrip("/").casefold()

def pi_agent_dir(env: Mapping[str, str] | None = None) -> Path:
    values = os.environ if env is None else env
    override = values.get("PI_CODING_AGENT_DIR")
    return Path(override) if override else Path.home() / ".pi" / "agent"


def pi_configured_packages(env: Mapping[str, str] | None = None) -> list[str]:
    """The package entries in Pi's user settings, fail-soft."""
    try:
        document = json.loads(
            (pi_agent_dir(env) / "settings.json").read_text(encoding="utf-8")
        )
    except (OSError, UnicodeError, json.JSONDecodeError):
        return []
    entries = document.get("packages") if isinstance(document, dict) else None
    if not isinstance(entries, list):
        return []
    values: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            values.append(entry)
        elif isinstance(entry, dict) and isinstance(entry.get("source"), str):
            values.append(entry["source"])
    return values


def is_adr_kit_package(entry: str, source: Path | None = None) -> bool:
    """Does this Pi package entry point at ADR Kit?

    The source path may be a checkout under any directory name, so the package
    manifest's own name is the authority; the path text is only a fallback.
    """
    if "adr-kit" in entry.lower():
        return True
    candidate = Path(entry)
    if not candidate.is_dir() and source is not None:
        candidate = source
    try:
        name = json.loads((candidate / "package.json").read_text(encoding="utf-8")).get("name")
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    return isinstance(name, str) and "adr-kit" in name.lower()


def pi_installed_version(source: Path | None = None) -> str | None:
    """Read the version of an ADR Kit package Pi has configured, fail-soft."""
    for entry in pi_configured_packages():
        if not is_adr_kit_package(entry, source):
            continue
        candidate = Path(entry)
        if not candidate.is_dir() and source is not None:
            candidate = source
        try:
            version = json.loads(
                (candidate / "package.json").read_text(encoding="utf-8")
            ).get("version")
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(version, str) and version:
            return version
    return None


def _pi_source_configured(source: Path) -> bool:
    expected = _normalized_path_text(str(source.resolve()))
    return any(
        _normalized_path_text(entry) == expected or expected in _normalized_path_text(entry)
        for entry in pi_configured_packages()
    )


def install_pi(
    client: Client, source: Path, dry_run: bool, runner: Runner,
    desired_version: str | None = None, *, invoke=None,
) -> None:
    """Install the repository as a Pi package (git, npm, or local path)."""
    desired = desired_version or json.loads(
        (source / "package.json").read_text(encoding="utf-8")
    ).get("version")
    configured = _pi_source_configured(source)
    if configured and desired and pi_installed_version(source) == desired:
        print(f"  no-op: adr-kit {desired} is already configured in Pi")
        return
    command = (
        [client.executable, "update", "--extensions"]
        if configured
        else [client.executable, "install", str(source)]
    )
    invoke(command, dry_run=dry_run, runner=runner)
    if not dry_run and not _pi_source_configured(source):
        # Pi may normalise the source wording; make the mismatch loud.
        raise RuntimeError(
            "pi install finished but the ADR Kit package is not in Pi's settings"
        )



def validate_pi_install() -> None:
    if pi_installed_version() is None:
        raise RuntimeError("pi validation failed: ADR Kit package not configured")
    print("  validation: PASS (pi)")


def uninstall_pi(client: Client, *, dry_run: bool, runner: Runner, invoke) -> None:
    commands = [
        [client.executable, "remove", entry]
        for entry in pi_configured_packages()
        if is_adr_kit_package(entry)
    ]
    for command in commands:
        result = invoke(command, dry_run=dry_run, runner=runner)
        if not dry_run and result.returncode:
            raise RuntimeError("pi uninstall failed")
