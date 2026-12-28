"""Hermes Agent native installer surface (ADR-051).

Hermes loads a user plugin from ``$HERMES_HOME/plugins/<name>``. The installer
copies the prepared payload's ``hermes/`` tree there, records the prepared
runtime root in ``adr-kit-root.txt`` (the bridge reads it before falling back
to the plugin's parents), enables the plugin with ``hermes plugins enable`` and
registers the adr-kit MCP server with ``hermes config set mcp_servers.adr-kit``
(``hermes mcp add`` is interactive and cannot run unattended).

Every command goes through the runner so the installer tests can drive it; the
directory copy is the one non-runner side effect.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, Mapping, Sequence

from .detection import Client

Runner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
PLUGIN_NAME = "adr-kit"
ROOT_POINTER = "adr-kit-root.txt"
PREPARED_MARKER = ".adr-kit-prepared-source.json"
_VERSION_RE = re.compile(r"(?m)^version:\s*['\"]?(\d+\.\d+\.\d+)['\"]?\s*$")


def hermes_home(env: Mapping[str, str] | None = None) -> Path:
    values = os.environ if env is None else env
    override = values.get("HERMES_HOME")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = Path(values.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "hermes"
    return Path.home() / ".hermes"


def hermes_plugin_directory(env: Mapping[str, str] | None = None) -> Path:
    return hermes_home(env) / "plugins" / PLUGIN_NAME


def installed_plugin_version(path: Path | None = None) -> str | None:
    target = path or hermes_plugin_directory()
    try:
        text = (target / "plugin.yaml").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    match = _VERSION_RE.search(text)
    return match.group(1) if match else None


def _require(result: subprocess.CompletedProcess[str], description: str) -> None:
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"{description} failed ({result.returncode}): {detail}")


def _invoke(client: Client, command: Sequence[str], *, dry_run: bool, runner: Runner) -> subprocess.CompletedProcess[str]:
    printable = " ".join(str(part) for part in command)
    print(f"  $ {printable}")
    if dry_run:
        return subprocess.CompletedProcess(list(command), 0, "", "")
    result = runner(list(command))
    _require(result, f"Hermes command ({printable})")
    return result


def _payload_python(source: Path) -> str:
    try:
        marker = json.loads((source / PREPARED_MARKER).read_text(encoding="utf-8"))
        python = marker.get("python")
        if isinstance(python, str) and python:
            return python
    except (OSError, UnicodeError, json.JSONDecodeError):
        pass
    return sys.executable


def _mcp_server_config(source: Path) -> dict:
    # No --root: that names the project the tools read, not this runtime. Hermes
    # starts the server in the session's directory, which adr-mcp falls back to.
    runtime = source.resolve()
    return {
        "command": _payload_python(runtime),
        "args": [str(runtime / "bin" / "adr-mcp")],
        "enabled": True,
    }


def install_hermes(
    client: Client,
    source: Path,
    dry_run: bool,
    runner: Runner,
    desired_version: str | None = None,
) -> None:
    del desired_version
    plugin_source = Path(source) / "hermes"
    if not (plugin_source / "plugin.yaml").is_file() or not (plugin_source / "__init__.py").is_file():
        raise RuntimeError(f"Hermes plugin artifact missing from the prepared payload: {plugin_source}")
    target = hermes_plugin_directory()
    if target.exists() and not (target / "plugin.yaml").is_file():
        raise RuntimeError(f"refusing to replace an unowned directory: {target}")
    pointer = target / ROOT_POINTER
    current_root = None
    installed_version = installed_plugin_version(target)
    try:
        current_root = pointer.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        current_root = None
    desired_root = str(Path(source).resolve())
    if (
        not dry_run
        and installed_version
        and current_root == desired_root
        and installed_version == _source_version(plugin_source)
        and _activation_healthy(client, runner, desired_root)
    ):
        print(f"  no-op: {PLUGIN_NAME} {installed_version} is already healthy at {target}")
        return
    if not dry_run:
        print(f"  plugin: {target}")
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(plugin_source, target)
        pointer.write_text(desired_root + "\n", encoding="utf-8")
    else:
        print(f"  plugin: would install {plugin_source} -> {target}")
    _invoke(client, [client.executable, "plugins", "enable", PLUGIN_NAME], dry_run=dry_run, runner=runner)
    payload = json.dumps(_mcp_server_config(Path(source)), separators=(",", ":"))
    _invoke(
        client,
        [client.executable, "config", "set", f"mcp_servers.{PLUGIN_NAME}", payload],
        dry_run=dry_run,
        runner=runner,
    )


def _source_version(plugin_source: Path) -> str | None:
    try:
        text = (plugin_source / "plugin.yaml").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    match = _VERSION_RE.search(text)
    return match.group(1) if match else None


def _activation_healthy(client: Client, runner: Runner, desired_root: str) -> bool:
    """True only when the plugin is enabled and the MCP server points here."""
    listed = runner([client.executable, "plugins", "list", "--json"])
    if listed.returncode:
        return False
    try:
        entries = json.loads(listed.stdout or "[]")
    except json.JSONDecodeError:
        return False
    entry = (
        next(
            (item for item in entries if isinstance(item, dict) and item.get("name") == PLUGIN_NAME),
            None,
        )
        if isinstance(entries, list)
        else None
    )
    if entry is None or entry.get("status") != "enabled":
        return False
    mcp = runner([client.executable, "config", "get", f"mcp_servers.{PLUGIN_NAME}", "--json"])
    if mcp.returncode:
        return False
    try:
        config = json.loads(mcp.stdout or "{}")
    except json.JSONDecodeError:
        return False
    if not isinstance(config, dict) or config.get("enabled") is not True:
        return False
    return config.get("args") == _mcp_server_config(Path(desired_root))["args"]


def validate_hermes(client: Client, runner: Runner) -> None:
    listed = runner([client.executable, "plugins", "list", "--json"])
    _require(listed, "Hermes plugin listing")
    entries = json.loads(listed.stdout or "[]") if isinstance(listed.stdout, str) else []
    if not isinstance(entries, list):
        entries = []
    entry = next(
        (item for item in entries if isinstance(item, dict) and item.get("name") == PLUGIN_NAME),
        None,
    )
    if entry is None or entry.get("status") != "enabled":
        raise RuntimeError("hermes validation failed: ADR Kit plugin not enabled")
    target = hermes_plugin_directory()
    pointer = target / ROOT_POINTER
    try:
        root = Path(pointer.read_text(encoding="utf-8").strip())
    except (OSError, UnicodeError) as exc:
        raise RuntimeError(f"hermes validation failed: runtime root pointer missing: {pointer}") from exc
    if not (root / "hooks" / "adr-hook.py").is_file():
        raise RuntimeError(f"hermes validation failed: runtime root is not an ADR Kit runtime: {root}")
    mcp = runner([client.executable, "mcp", "list"])
    if mcp.returncode or PLUGIN_NAME not in (mcp.stdout + mcp.stderr):
        raise RuntimeError("hermes validation failed: adr-kit MCP server not listed")
    print("  validation: PASS (hermes)")


def uninstall_hermes(client: Client, *, dry_run: bool, runner: Runner) -> None:
    # `hermes mcp remove` is interactive and hangs when stdin is DEVNULL; use
    # the non-interactive `config unset` equivalent instead (ADR-051).
    commands = [
        [client.executable, "plugins", "remove", PLUGIN_NAME],
        [client.executable, "config", "unset", f"mcp_servers.{PLUGIN_NAME}"],
    ]
    for command in commands:
        result = _invoke(client, command, dry_run=dry_run, runner=runner)
        if not dry_run and result.returncode:
            raise RuntimeError("hermes uninstall failed")
    target = hermes_plugin_directory()
    if not dry_run and target.exists() and (target / "plugin.yaml").is_file():
        shutil.rmtree(target, ignore_errors=True)
