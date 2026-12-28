"""Copilot plugin-directory helpers kept apart to stay within the line budget."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping

from .contracts import SPECS

MARKETPLACE = SPECS["copilot"].marketplace

def copilot_plugin_directory(env: Mapping[str, str] | None = None) -> Path:
    values = os.environ if env is None else env
    home = values.get("COPILOT_HOME")
    root = Path(home) if home else Path.home() / ".copilot"
    return root / "installed-plugins" / MARKETPLACE


def directory_replacement_blocked_by(path: Path) -> str | None:
    """Return why `path` cannot be replaced, or None when it can.

    Copilot upgrades a plugin by replacing its directory, so a directory that
    cannot be renamed cannot be upgraded. Two syscalls before anything is
    touched buy a great deal: without this probe the install fails halfway and
    the rollback takes the client's working registration down with it.
    """
    if not path.is_dir():
        return None
    probe = path.with_name(path.name + ".adr-kit-probe")
    try:
        path.rename(probe)
    except OSError as exc:
        return str(exc)
    try:
        probe.rename(path)
    except OSError as exc:  # pragma: no cover - the lock would have to appear mid-probe
        raise RuntimeError(
            f"probe could not restore {path}; it is now at {probe} and must be renamed back by hand"
        ) from exc
    return None


_LOCKED_PLUGIN_DIRECTORY = """copilot's plugin directory cannot be replaced, so this install would fail
  partway through and leave copilot with less than it has now. Nothing was changed.

    directory: {path}
    reason:    {reason}

  An editor holding the ADR Kit plugin keeps this directory open. VS Code is the
  usual cause: it runs the plugin as an MCP server and keeps handles on the
  plugin directory, which blocks the rename copilot needs. Closing the editor
  window for this project releases them; killing the server process alone does
  not, because the editor restarts it within seconds.

  Close the editor, then run this command again."""

