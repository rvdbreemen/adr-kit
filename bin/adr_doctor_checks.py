"""Fast client checks, bounded deep probes, and enumerated safe repairs."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

from adr_doctor_models import check, client_root, generated_tree_owner
from adr_settings import (
    SettingsError,
    resolve_settings,
)
from clients.installer.contracts import CLIENT_IDS
from clients.installer.detection import detect_clients
# client_generation is deliberately NOT imported here. It is the generator's own
# source and is not mirrored into a client tree, so a module-scope import would
# kill bin/adr-doctor at import time in codex/ and copilot/ -- the same shape as
# the v0.44.1 outage. _generated_check imports it lazily, behind a check that a
# mirror never passes.
from project_setup import (
    SetupError,
    apply_changes,
    collect_changes,
    validate_markers,
)

HOOK_EVENTS = {
    "claude": {
        "SessionStart",
        "UserPromptSubmit",
        "PreToolUse",
        "PostToolUse",
        "SubagentStart",
        "PreCompact",
    },
    "codex": {
        "SessionStart",
        "UserPromptSubmit",
        "PreToolUse",
        "PostToolUse",
        "SubagentStart",
        "PreCompact",
    },
    "copilot": {"sessionStart", "userPromptSubmitted", "postToolUse"},
    "hermes": {"pre_llm_call", "pre_tool_call", "post_tool_call"},
}


def resolve_launcher_target(
    plugin_root: Path, command: str, args: list[str]
) -> tuple[str | None, list[str], list[str]]:
    """The resolved command, the payload files it runs, and the whole argv."""
    expanded = [
        value.replace("${PLUGIN_ROOT}", str(plugin_root))
        .replace("${CLAUDE_PLUGIN_ROOT}", str(plugin_root))
        for value in args
    ]
    command_path = Path(command).expanduser()
    resolved_command = (
        str(command_path.resolve())
        if command_path.is_absolute()
        else shutil.which(command)
    )
    targets = []
    argv = [resolved_command or command]
    for value in expanded:
        candidate = Path(value)
        if not candidate.is_absolute() and value.startswith("."):
            candidate = plugin_root / candidate
        if candidate.suffix in {"", ".py", ".cmd", ".sh"} and (
            "/" in value or "\\" in value
        ):
            targets.append(str(candidate.resolve()))
            argv.append(targets[-1])
        else:
            argv.append(value)
    return resolved_command, targets, argv


def check_mcp_launcher(
    plugin_root: Path, client: str, *, required: bool
) -> dict[str, Any]:
    root = client_root(plugin_root, client)
    if root is None:
        return check(
            "mcp-launcher", client=client, status="unsupported", required=False,
            summary=f"{client} is not installed in this generated client tree",
        )
    config_path = root / ".mcp.json"
    if not config_path.is_file():
        return check(
            "mcp-launcher", client=client, status="failed", required=required,
            summary=f"missing owned MCP manifest {config_path}",
            actions=[{"detail": f"Reinstall ADR Kit for {client}."}],
        )
    try:
        server = json.loads(config_path.read_text(encoding="utf-8"))[
            "mcpServers"
        ]["adr-kit"]
        command, args = server["command"], server["args"]
        if not isinstance(command, str) or not isinstance(args, list):
            raise TypeError("command/args")
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return check(
            "mcp-launcher", client=client, status="failed", required=required,
            summary=f"invalid owned MCP manifest {config_path}: {exc}",
            actions=[{"detail": f"Reinstall ADR Kit for {client}."}],
        )
    resolved, targets, argv = resolve_launcher_target(root, command, args)
    missing = [target for target in targets if not Path(target).is_file()]
    if resolved is None or missing:
        return check(
            "mcp-launcher", client=client, status="stale", required=required,
            summary="MCP launcher resolves to a missing command or removed payload",
            evidence=[
                {
                    "path": str(config_path),
                    "command": command,
                    "resolved_command": resolved,
                    "missing_targets": missing,
                }
            ],
            actions=[
                {
                    "command": (
                        f"{sys.executable} scripts/install-agent-envs.py "
                        f"--clients {client}"
                    )
                }
            ],
        )
    return check(
        "mcp-launcher", client=client, status="healthy", required=required,
        summary="MCP command and payload target resolve",
        evidence=[
            {
                "path": str(config_path),
                "resolved_command": resolved,
                "targets": targets,
                "argv": argv,
            }
        ],
    )


def _hermes_plugin_check(client: str) -> dict[str, Any]:
    """Hermes registers ADR Kit as a user plugin under $HERMES_HOME/plugins."""
    import os

    home = os.environ.get("HERMES_HOME")
    if home:
        hermes_home = Path(home).expanduser()
    elif os.name == "nt":
        hermes_home = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "hermes"
    else:
        hermes_home = Path.home() / ".hermes"
    target = hermes_home / "plugins" / "adr-kit"
    manifest = target / "plugin.yaml"
    pointer = target / "adr-kit-root.txt"
    if not manifest.is_file() or not (target / "__init__.py").is_file():
        return check(
            "hook-package", client=client, status="stale", required=False,
            summary=f"Hermes plugin not installed at {target}",
            actions=[{"detail": "Run scripts/install-agent-envs.py --clients hermes."}],
        )
    try:
        text = manifest.read_text(encoding="utf-8")
        runtime = Path(pointer.read_text(encoding="utf-8").strip())
    except (OSError, UnicodeError) as exc:
        return check(
            "hook-package", client=client, status="failed", required=False,
            summary=f"Hermes plugin is unreadable at {target}: {exc}",
            actions=[{"detail": "Run scripts/install-agent-envs.py --clients hermes."}],
        )
    if "name: adr-kit" not in text or not (runtime / "hooks" / "adr-hook.py").is_file():
        return check(
            "hook-package", client=client, status="stale", required=False,
            summary="Hermes plugin manifest or recorded runtime root is stale",
            evidence=[{"plugin": str(target), "runtime": str(runtime)}],
            actions=[{"detail": "Run scripts/install-agent-envs.py --clients hermes."}],
        )
    return check(
        "hook-package", client=client, status="healthy", required=False,
        summary="Hermes plugin bridge present with a resolvable runtime root",
        evidence=[{"plugin": str(target), "runtime": str(runtime)}],
    )


def check_hook_package(plugin_root: Path, client: str) -> dict[str, Any]:
    if client == "hermes":
        return _hermes_plugin_check(client)
    root = client_root(plugin_root, client)
    if root is None:
        return check(
            "hook-package", client=client, status="unsupported", required=False,
            summary=f"{client} is not installed in this generated client tree",
        )
    config_path = (
        root / "hooks" / "hooks.json"
        if client != "copilot"
        else root / "hooks.json"
    )
    try:
        payload = json.loads(config_path.read_text(encoding="utf-8"))
        hooks = payload["hooks"]
        if not isinstance(hooks, dict) or set(hooks) != HOOK_EVENTS[client]:
            raise ValueError("event set differs from the certified contract")
        handlers = [
            handler
            for groups in hooks.values()
            for group in groups
            for handler in (
                group.get("hooks", []) if client != "copilot" else [group]
            )
        ]
        if not handlers:
            raise ValueError("no command handlers")
        if client == "copilot":
            if any(
                not isinstance(handler.get("bash"), str)
                or not isinstance(handler.get("powershell"), str)
                for handler in handlers
            ):
                raise ValueError("missing bash or PowerShell command")
        elif any(handler.get("type") != "command" for handler in handlers):
            raise ValueError("non-command handler")
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        return check(
            "hook-package",
            client=client,
            status="failed",
            required=False,
            summary=f"broken native hook package: {config_path}: {exc}",
            actions=[{"detail": f"Reinstall ADR Kit for {client}."}],
        )
    runtime = root / "hooks" / "adr-hook.py"
    wrapper = root / "hooks" / "run-hook.cmd"
    # The Rust host used to be required here too. ADR-029 retired it, so
    # demanding the artefact would now fail every healthy install: Python is
    # the runtime on every platform.
    required_files = [runtime]
    if client != "copilot":
        required_files.append(wrapper)
    missing = [str(path) for path in required_files if not path.is_file()]
    if missing:
        return check(
            "hook-package",
            client=client,
            status="failed",
            required=False,
            summary="native hook config points at a missing runtime",
            evidence=[{"missing": missing}],
            actions=[{"detail": f"Reinstall ADR Kit for {client}."}],
        )
    return check(
        "hook-package",
        client=client,
        status="healthy",
        required=False,
        summary="native hook shape and Windows/POSIX launchers resolve",
        evidence=[{"path": str(config_path), "events": sorted(hooks)}],
    )


def _generated_check(plugin_root: Path, check_only: bool) -> tuple[dict, list[dict]]:
    # A generated tree holds no canonical inputs to diff against, so there is
    # nothing here to be stale. Returning before the import matters twice: the
    # generator's source is not mirrored, and in repair mode generate() would
    # otherwise write into the very tree it is inspecting.
    if generated_tree_owner(plugin_root) is not None:
        return check(
            "generated-adapters", status="unsupported", required=False,
            summary="generated client tree carries no canonical inputs to diff",
            actions=[{
                "detail": (
                    "Run adr-doctor from the ADR Kit payload root to check "
                    "adapter drift."
                )
            }],
        ), []
    from client_generation import GenerationError, generate  # not mirrored
    try:
        _stats, drift = generate(plugin_root, check=True)
    except (GenerationError, OSError) as exc:
        return check(
            "generated-adapters", status="failed",
            summary=f"generated artifact check failed: {exc}",
        ), []
    if not drift:
        return check(
            "generated-adapters", status="healthy",
            summary="generated client artifacts match canonical inputs",
        ), []
    # A git checkout is source: its adapters are regenerated by the build step
    # a developer runs and commits. Repairing them here rewrote this
    # repository's codex/ and copilot/ from every test that ran doctor in
    # repair mode (TASK-213). Installed payloads are not checkouts and keep
    # the repair.
    if check_only or (plugin_root / ".git").exists():
        return check(
            "generated-adapters", status="stale",
            summary="generated client artifacts drifted",
            actions=[{
                "command": (
                    f"{sys.executable} "
                    f"{plugin_root / 'scripts' / 'build-client-adapters.py'}"
                )
            }],
        ), []
    try:
        generate(plugin_root, check=False)
    except (GenerationError, OSError) as exc:
        return check(
            "generated-adapters", status="failed",
            summary=f"safe regeneration failed: {exc}",
        ), []
    evidence = {"kind": "generated-adapters", "path": str(plugin_root)}
    return check(
        "generated-adapters", status="repaired",
        summary="regenerated owned client artifacts",
        repairs=[evidence],
    ), [evidence]


def _guidance_check(root: Path) -> dict:
    guide = root / ".adr-kit" / "ADR-guide.md"
    problems = []
    for relative in ("AGENTS.md", "CLAUDE.md", ".github/copilot-instructions.md"):
        path = root / relative
        if not path.is_file():
            continue
        try:
            validate_markers(path.read_text(encoding="utf-8-sig"), path)
        except (OSError, UnicodeError, SetupError) as exc:
            problems.append(str(exc))
    if problems:
        return check(
            "project-guidance", status="failed",
            summary="managed instruction markers are malformed",
            evidence=[{"problems": problems}],
            actions=[{"command": "python scripts/setup-project.py --dry-run"}],
        )
    if not guide.is_file():
        return check(
            "project-guidance", status="degraded", required=False,
            summary="project has no generated ADR guide",
            actions=[{"command": "python scripts/setup-project.py"}],
        )
    return check(
        "project-guidance", status="healthy",
        summary="guide and managed instruction markers are structurally valid",
        evidence=[{"path": str(guide)}],
    )


def _vendored_scripts_check(root: Path, plugin_root: Path) -> dict[str, Any] | None:
    """Report project copies of kit scripts that differ from the bundled ones."""
    local_bin, bundled_bin = root / "bin", plugin_root / "bin"
    if not local_bin.is_dir() or local_bin.resolve() == bundled_bin.resolve():
        return None
    drifted = []
    for bundled in sorted(bundled_bin.glob("adr*")):
        local = local_bin / bundled.name
        if not bundled.is_file() or not local.is_file():
            continue
        try:
            local_source = local.read_bytes().replace(b"\r\n", b"\n")
            bundled_source = bundled.read_bytes().replace(b"\r\n", b"\n")
        except OSError:
            continue
        # adr-tools installs a command called `adr` too; only ours names the kit.
        if bundled.name == "adr" and b"adr-kit" not in local_source:
            continue
        if local_source != bundled_source:
            drifted.append((local, bundled))
    if not drifted:
        return None
    names = ", ".join(local.name for local, _ in drifted)
    return check(
        "vendored-scripts", status="degraded", required=False,
        summary=f"project bin/ copies differ from the bundled ADR Kit scripts: {names}",
        evidence=[{"project": str(local), "bundled": str(bundled)} for local, bundled in drifted],
        actions=[{"detail": f"Use the bundled scripts in {bundled_bin} or review and update the project copies."}],
    )



def check_pi_package(plugin_root: Path) -> list[dict]:
    """Pi package load and MCP bridge status.

    Pi is not a generated client tree, so the generic launcher and hook package
    checks do not apply. The package is loadable when its manifest points at
    the extension and the extension registers the MCP server, and it is
    configured when Pi's own settings list an ADR Kit package.
    """
    manifest = plugin_root / "package.json"
    extension = plugin_root / "pi" / "extension.ts"
    problems = []
    try:
        pi_block = json.loads(manifest.read_text(encoding="utf-8")).get("pi") or {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        pi_block = {}
    if not pi_block.get("extensions"):
        problems.append("package.json carries no pi.extensions manifest")
    source = extension.read_text(encoding="utf-8") if extension.is_file() else ""
    if "registerMcpServer" not in source:
        problems.append("pi/extension.ts does not register the adr-kit MCP server")
    package = check(
        "pi-package", client="pi",
        status="failed" if problems else "healthy",
        required=False,
        summary="; ".join(problems) if problems else "Pi package manifest and extension load",
        actions=[{"detail": "Reinstall ADR Kit for pi."}] if problems else [],
    )
    # Read Pi's user settings directly: the mirrored client trees carry only
    # the shared installer modules, and this check must not import a module
    # that exists only in the canonical tree.
    import os

    agent = os.environ.get("PI_CODING_AGENT_DIR")
    settings_path = (
        Path(agent) if agent else Path.home() / ".pi" / "agent"
    ) / "settings.json"
    configured: list[str] = []
    try:
        document = json.loads(settings_path.read_text(encoding="utf-8"))
        entries = document.get("packages") if isinstance(document, dict) else []
        configured = [
            entry if isinstance(entry, str) else str(entry.get("source", ""))
            for entry in (entries or [])
        ]
        configured = [entry for entry in configured if "adr-kit" in entry.lower()]
    except (OSError, UnicodeError, json.JSONDecodeError):
        configured = []
    bridge = check(
        "pi-mcp-bridge", client="pi",
        status="healthy" if configured else "unsupported",
        required=False,
        summary=(
            f"adr-kit MCP bridge configured via Pi package {configured[0]}"
            if configured else "ADR Kit Pi package not configured in Pi settings"
        ),
        actions=[{"detail": "Run the installer with --clients pi."}] if not configured else [],
    )
    return [package, bridge]



def check_omp_package(plugin_root: Path) -> list[dict]:
    """OMP extension load and MCP bridge status from the package surface."""
    manifest = plugin_root / "package.json"
    extension = plugin_root / "omp" / "extension.ts"
    problems = []
    try:
        omp_block = json.loads(manifest.read_text(encoding="utf-8")).get("omp") or {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        omp_block = {}
    if not omp_block.get("extensions"):
        problems.append("package.json carries no omp.extensions manifest")
    if not extension.is_file():
        problems.append("omp/extension.ts is missing")
    package = check(
        "omp-package", client="omp",
        status="failed" if problems else "healthy",
        required=False,
        summary="; ".join(problems) if problems else "OMP extension declared and present",
        actions=[{"detail": "Reinstall ADR Kit for omp."}] if problems else [],
    )
    try:
        servers = json.loads(
            (plugin_root / ".mcp.json").read_text(encoding="utf-8")
        ).get("mcpServers", {})
    except (OSError, UnicodeError, json.JSONDecodeError):
        servers = {}
    bridge = check(
        "omp-mcp-bridge", client="omp",
        status="healthy" if "adr-kit" in servers else "failed",
        required=False,
        summary=(
            "adr-kit MCP server registered in .mcp.json"
            if "adr-kit" in servers else "adr-kit MCP server missing from .mcp.json"
        ),
        actions=[{"detail": "Reinstall ADR Kit for omp."}] if "adr-kit" not in servers else [],
    )
    return [package, bridge]


def run_client_checks(
    root: Path,
    plugin_root: Path,
    *,
    global_settings: Path | None,
    check_only: bool,
    allow_fix: bool,
) -> tuple[list[dict], list[dict]]:
    checks, repairs = [], []
    generated, generated_repairs = _generated_check(plugin_root, check_only)
    checks.append(generated)
    repairs.extend(generated_repairs)
    vendored_scripts = _vendored_scripts_check(root, plugin_root)
    if vendored_scripts:
        checks.append(vendored_scripts)
    try:
        settings = resolve_settings(root, global_path=global_settings)["values"]
        checks.append(check(
            "settings", status="healthy",
            summary="global/project settings parsed with known keys",
        ))
    except SettingsError as exc:
        settings = None
        checks.append(check(
            "settings", status="failed", summary=str(exc),
            actions=[{"detail": "Correct the named ADR Kit settings file."}],
        ))
    guidance = _guidance_check(root)
    checks.append(guidance)
    integration_required = (root / ".adr-kit" / "ADR-guide.md").is_file()
    detected = detect_clients()
    for name in CLIENT_IDS:
        enabled = settings["clients"][name]["enabled"] if settings else None
        if enabled is False:
            checks.append(check(
                "native-client", client=name, status="disabled", required=False,
                summary="client disabled by effective settings",
            ))
            continue
        client = detected.get(name)
        checks.append(check(
            "native-client", client=name,
            status="healthy" if client else "unsupported",
            required=False,
            summary=(
                f"detected {client.version} at {client.executable}"
                if client else "native CLI not installed"
            ),
            evidence=[{"version": client.version, "path": client.executable}] if client else [],
        ))
        if name in {"pi", "omp"}:
            if client_root(plugin_root, name) is None:
                checks.append(check(
                    "pi-package" if name == "pi" else "omp-package",
                    client=name, status="unsupported", required=False,
                    summary=f"{name} is not installed in this generated client tree",
                ))
                continue
            checks.extend(
                check_pi_package(plugin_root) if name == "pi"
                else check_omp_package(plugin_root)
            )
            continue
        checks.append(
            check_mcp_launcher(
                plugin_root, name, required=integration_required
            )
        )
        checks.append(check_hook_package(plugin_root, name))
    if allow_fix and guidance["status"] in {
        "degraded",
        "failed",
    }:
        selected = [
            name for name in CLIENT_IDS
            if name in detected
            and settings
            and settings["clients"][name]["enabled"] is not False
        ]
        try:
            changes, configure = collect_changes(
                root,
                plugin_root,
                selected,
                pre_commit_enabled=bool(
                    settings and settings["pre_commit"]["enabled"]
                ),
            )
            apply_changes(root, changes, configure_hooks_path=configure)
            for change in changes:
                repair = {
                    "kind": change.action,
                    "path": str(change.path),
                }
                repairs.append(repair)
            if changes:
                checks.append(check(
                    "project-guidance-fix",
                    status="repaired",
                    summary="backed up and converged ADR Kit-owned project guidance",
                    repairs=repairs[-len(changes):],
                    actions=[
                        {
                            "detail": (
                                f"Restore backups under "
                                f"{root / '.adr-kit' / 'backups'} if needed."
                            )
                        }
                    ],
                ))
        except SetupError as exc:
            checks.append(check(
                "project-guidance-fix",
                status="failed",
                summary=f"managed repair stopped safely: {exc}",
            ))
    return checks, repairs
