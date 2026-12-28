"""Hermes installer surface and plugin runtime-surface tests (ADR-051)."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

from clients.installer import hermes as HERMES
from clients.installer.detection import Client

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "hermes" / "__init__.py"


def _prepared(tmp_path: Path) -> Path:
    source = tmp_path / "payload" / "0.61.1"
    source.mkdir(parents=True)
    (source / "hermes").mkdir()
    for name in ("plugin.yaml", "__init__.py"):
        (source / "hermes" / name).write_text(
            (ROOT / "hermes" / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
    (source / "hooks").mkdir()
    (source / "hooks" / "adr-hook.py").write_text("# runtime\n", encoding="utf-8")
    (source / "bin").mkdir()
    (source / "bin" / "adr-mcp").write_text("# mcp\n", encoding="utf-8")
    (source / HERMES.PREPARED_MARKER).write_text(
        json.dumps({"python": sys.executable, "version": "0.61.1", "source": str(ROOT)}),
        encoding="utf-8",
    )
    return source


class _Runner:
    def __init__(self, root: str | None = None, extra: tuple[str, ...] = ()):
        self.commands: list[list[str]] = []
        self.root = root
        self.extra = extra

    def __call__(self, command):
        self.commands.append(list(command))
        joined = " ".join(command)
        if "plugins list" in joined:
            return subprocess.CompletedProcess(
                command, 0, json.dumps([{"name": "adr-kit", "status": "enabled", "version": "0.61.1"}]), ""
            )
        if "config get mcp_servers.adr-kit" in joined:
            args = [str(Path(self.root) / "bin" / "adr-mcp"), *self.extra] if self.root else []
            return subprocess.CompletedProcess(
                command, 0, json.dumps({"command": "python", "args": args, "enabled": True}), ""
            )
        if "mcp list" in joined:
            return subprocess.CompletedProcess(command, 0, "adr-kit  C:/python adr-mcp  all  enabled", "")
        return subprocess.CompletedProcess(command, 0, "", "")


def _client() -> Client:
    return Client("hermes", "C:/bin/hermes.exe", "Hermes Agent v1.0.8")


def test_install_copies_the_plugin_records_the_root_and_registers_mcp(tmp_path, monkeypatch):
    home = tmp_path / "hermes-home"
    monkeypatch.setenv("HERMES_HOME", str(home))
    source = _prepared(tmp_path)
    runner = _Runner()

    HERMES.install_hermes(_client(), source, False, runner)

    target = home / "plugins" / "adr-kit"
    assert (target / "plugin.yaml").is_file()
    assert (target / "__init__.py").is_file()
    assert (target / HERMES.ROOT_POINTER).read_text(encoding="utf-8").strip() == str(source.resolve())
    joined = [" ".join(command) for command in runner.commands]
    assert any("plugins enable adr-kit" in item for item in joined)
    mcp = next(item for item in runner.commands if "mcp_servers.adr-kit" in " ".join(item))
    payload = json.loads(mcp[-1])
    assert payload["command"] == sys.executable
    assert payload["enabled"] is True
    # --root would pin every project to ADR Kit's own ADRs (TASK-260).
    assert payload["args"] == [str(source.resolve() / "bin" / "adr-mcp")]


def test_a_registration_pinned_to_the_runtime_is_replaced(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "hermes-home"))
    source = _prepared(tmp_path)
    HERMES.install_hermes(_client(), source, False, _Runner())
    root = str(source.resolve())
    runner = _Runner(root=root, extra=("--root", root))

    HERMES.install_hermes(_client(), source, False, runner)

    written = [command for command in runner.commands if "set" in command]
    assert len(written) == 1
    assert "--root" not in json.loads(written[0][-1])["args"]


def test_the_registered_server_reads_the_project_it_starts_in(tmp_path):
    adr_dir = tmp_path / "docs" / "adr"
    adr_dir.mkdir(parents=True)
    (adr_dir / "ADR-001-only-here.md").write_text(
        "# ADR-001 Only here\n\n## Status\n\nAccepted, 2026-05-01.\n", encoding="utf-8"
    )
    config = HERMES._mcp_server_config(ROOT)
    env = {key: value for key, value in os.environ.items() if key != "PROJECT_ROOT"}
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "adr_status", "arguments": {}}},
    ]
    done = subprocess.run(
        [config["command"], *config["args"]], cwd=tmp_path, env=env, text=True, encoding="utf-8",
        input="".join(json.dumps(message) + "\n" for message in messages),
        capture_output=True, timeout=60,
    )

    reply = next(line for line in done.stdout.splitlines() if json.loads(line).get("id") == 2)
    assert "ADR-001" in reply, done.stderr
    assert "ADR-051" not in reply


def test_a_second_install_at_the_same_root_is_a_noop(tmp_path, monkeypatch):
    home = tmp_path / "hermes-home"
    monkeypatch.setenv("HERMES_HOME", str(home))
    source = _prepared(tmp_path)
    HERMES.install_hermes(_client(), source, False, _Runner())
    runner = _Runner(root=str(source.resolve()))

    HERMES.install_hermes(_client(), source, False, runner)

    joined = [" ".join(command) for command in runner.commands]
    assert all("plugins list" in item or "config get" in item for item in joined)
    assert len(joined) == 2


def test_a_retry_after_a_failed_activation_does_not_take_the_noop_path(tmp_path, monkeypatch):
    home = tmp_path / "hermes-home"
    monkeypatch.setenv("HERMES_HOME", str(home))
    source = _prepared(tmp_path)

    class StatefulRunner:
        def __init__(self):
            self.enabled = False
            self.mcp = None
            self.fail = False
            self.commands: list[list[str]] = []

        def __call__(self, command):
            self.commands.append(list(command))
            joined = " ".join(command)
            if self.fail:
                return subprocess.CompletedProcess(command, 1, "", "activation failed")
            if "plugins enable adr-kit" in joined:
                self.enabled = True
            elif "config set mcp_servers.adr-kit" in joined:
                self.mcp = json.loads(command[-1])
            elif "plugins list" in joined:
                status = "enabled" if self.enabled else "disabled"
                return subprocess.CompletedProcess(
                    command, 0, json.dumps([{"name": "adr-kit", "status": status}]), ""
                )
            elif "config get mcp_servers.adr-kit" in joined:
                return subprocess.CompletedProcess(command, 0, json.dumps(self.mcp or {}), "")
            return subprocess.CompletedProcess(command, 0, "", "")

    runner = StatefulRunner()
    runner.fail = True
    try:
        HERMES.install_hermes(_client(), source, False, runner)
    except RuntimeError:
        pass
    else:
        raise AssertionError("a failed activation did not raise")

    runner.fail = False
    runner.commands.clear()
    HERMES.install_hermes(_client(), source, False, runner)

    joined = [" ".join(command) for command in runner.commands]
    assert any("plugins enable adr-kit" in item for item in joined)
    assert any("config set mcp_servers.adr-kit" in item for item in joined)
    assert runner.enabled is True
    assert runner.mcp and runner.mcp["args"] == [str(source.resolve() / "bin" / "adr-mcp")]


def test_a_disabled_plugin_is_reactivated_instead_of_noop(tmp_path, monkeypatch):
    home = tmp_path / "hermes-home"
    monkeypatch.setenv("HERMES_HOME", str(home))
    source = _prepared(tmp_path)
    HERMES.install_hermes(_client(), source, False, _Runner())

    class DisabledRunner(_Runner):
        def __call__(self, command):
            joined = " ".join(command)
            if "plugins list" in joined:
                self.commands.append(list(command))
                return subprocess.CompletedProcess(
                    command, 0, json.dumps([{"name": "adr-kit", "status": "disabled"}]), ""
                )
            return super().__call__(command)

    runner = DisabledRunner(root=str(source.resolve()))
    HERMES.install_hermes(_client(), source, False, runner)

    joined = [" ".join(command) for command in runner.commands]
    assert any("plugins enable adr-kit" in item for item in joined)


def test_an_unowned_directory_is_refused(tmp_path, monkeypatch):
    home = tmp_path / "hermes-home"
    monkeypatch.setenv("HERMES_HOME", str(home))
    target = home / "plugins" / "adr-kit"
    target.mkdir(parents=True)
    (target / "notes.txt").write_text("someone else's plugin", encoding="utf-8")

    try:
        HERMES.install_hermes(_client(), _prepared(tmp_path), False, _Runner())
    except RuntimeError as exc:
        assert "unowned" in str(exc)
    else:
        raise AssertionError("unowned plugin directory was replaced")


def test_validate_checks_plugin_enablement_root_pointer_and_mcp(tmp_path, monkeypatch):
    home = tmp_path / "hermes-home"
    monkeypatch.setenv("HERMES_HOME", str(home))
    source = _prepared(tmp_path)
    HERMES.install_hermes(_client(), source, False, _Runner())

    HERMES.validate_hermes(_client(), _Runner())


def test_validate_fails_when_the_plugin_is_disabled(tmp_path, monkeypatch):
    home = tmp_path / "hermes-home"
    monkeypatch.setenv("HERMES_HOME", str(home))
    source = _prepared(tmp_path)
    HERMES.install_hermes(_client(), source, False, _Runner())

    def disabled_runner(command):
        return subprocess.CompletedProcess(
            command, 0, json.dumps([{"name": "adr-kit", "status": "disabled"}]), ""
        )

    try:
        HERMES.validate_hermes(_client(), disabled_runner)
    except RuntimeError as exc:
        assert "not enabled" in str(exc)
    else:
        raise AssertionError("disabled plugin validated")


def test_uninstall_removes_the_plugin_and_the_mcp_server(tmp_path, monkeypatch):
    home = tmp_path / "hermes-home"
    monkeypatch.setenv("HERMES_HOME", str(home))
    source = _prepared(tmp_path)
    HERMES.install_hermes(_client(), source, False, _Runner())
    runner = _Runner()

    HERMES.uninstall_hermes(_client(), dry_run=False, runner=runner)

    joined = [" ".join(command) for command in runner.commands]
    assert any("plugins remove adr-kit" in item for item in joined)
    assert any("config unset mcp_servers.adr-kit" in item for item in joined)
    assert not (home / "plugins" / "adr-kit").exists()


class _SurfaceCtx:
    def __init__(self, cwd: Path):
        self._cwd = cwd
        self.hooks: dict = {}
        self.env_names: list = []
        self.env_resolver = None
        self.skills: list = []

    def session_cwd(self) -> str:
        return str(self._cwd)

    def register_hook(self, name, callback) -> None:
        self.hooks[name] = callback

    def register_session_env(self, names, resolver) -> None:
        self.env_names.extend(names)
        self.env_resolver = resolver

    def register_skill(self, name, path, description="") -> None:
        self.skills.append((name, path, description))


def _load_plugin():
    spec = importlib.util.spec_from_file_location(
        "adr_kit_hermes_plugin_surface", PLUGIN, submodule_search_locations=[str(PLUGIN.parent)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_plugin_hands_hermes_its_skills_and_the_runtime_root(tmp_path, monkeypatch):
    monkeypatch.delenv("ADR_KIT", raising=False)
    source = _prepared(tmp_path)
    skill = source / "skills" / "adr" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text(
        "---\nname: adr\ndescription: Create or review Architecture Decision Records.\n---\n\n# ADR\n",
        encoding="utf-8",
    )
    plugin_copy = tmp_path / "installed" / "adr-kit"
    plugin_copy.mkdir(parents=True)
    text = (source / "hermes" / "__init__.py").read_text(encoding="utf-8")
    (plugin_copy / "__init__.py").write_text(text, encoding="utf-8")
    (plugin_copy / "plugin.yaml").write_text("name: adr-kit\n", encoding="utf-8")
    (plugin_copy / HERMES.ROOT_POINTER).write_text(str(source.resolve()) + "\n", encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "adr_kit_hermes_installed", plugin_copy / "__init__.py",
        submodule_search_locations=[str(plugin_copy)],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    ctx = _SurfaceCtx(tmp_path)

    module.register(ctx)

    assert module.adr_kit_root() == source.resolve()
    assert ctx.env_names == ["ADR_KIT_ROOT"]
    assert ctx.env_resolver("any-session") == str(source.resolve())
    assert len(ctx.skills) == 1
    assert ctx.skills[0][0] == "adr"
    assert "Architecture Decision Records" in ctx.skills[0][2]
