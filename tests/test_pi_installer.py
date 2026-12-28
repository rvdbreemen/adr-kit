"""Pi package install, update and removal through the installer (TASK-247.3)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from clients.installer import native
from clients.installer.detection import Client, detect_clients


def completed(command, stdout=""):
    return subprocess.CompletedProcess(command, 0, stdout, "")


def _source(tmp_path: Path, version: str = "1.2.3") -> Path:
    source = tmp_path / "checkout"
    (source / "pi").mkdir(parents=True)
    (source / "pi" / "extension.ts").write_text("// extension\n", encoding="utf-8")
    (source / "package.json").write_text(
        json.dumps({"name": "@rvdbreemen/adr-kit", "version": version, "pi": {"extensions": ["./pi/extension.ts"]}}),
        encoding="utf-8",
    )
    return source


def _pi_settings(tmp_path: Path, packages: list) -> Path:
    agent = tmp_path / "pi-agent"
    agent.mkdir(parents=True, exist_ok=True)
    (agent / "settings.json").write_text(
        json.dumps({"packages": packages, "defaultModel": "keep-me"}), encoding="utf-8"
    )
    return agent


def test_pi_detection_accepts_a_bare_version_banner(tmp_path):
    executable = tmp_path / "pi"
    executable.write_text("", encoding="utf-8")

    detected = detect_clients(
        which=lambda name: str(executable) if name == "pi" else None,
        runner=lambda command: completed(command, "1.12.0\n"),
    )

    assert set(detected) == {"pi"}
    assert detected["pi"].version == "1.12.0"


def test_pi_detection_rejects_another_binary(tmp_path):
    executable = tmp_path / "pi"
    executable.write_text("", encoding="utf-8")

    detected = detect_clients(
        which=lambda name: str(executable) if name == "pi" else None,
        runner=lambda command: completed(command, "GitHub Copilot CLI 1.0.70"),
    )

    assert detected == {}


def test_install_pi_uses_the_pi_package_manager(tmp_path, monkeypatch):
    agent = _pi_settings(tmp_path, [])
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(agent))
    source = _source(tmp_path)
    calls = []

    def runner(command):
        calls.append(list(command))
        if command[1:2] == ["install"]:
            settings = json.loads((agent / "settings.json").read_text(encoding="utf-8"))
            settings["packages"].append(str(source))
            (agent / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        return completed(command)

    native.install_pi(Client("pi", "pi", "1.12.0"), source, False, runner)

    assert calls == [["pi", "install", str(source)]]


def test_install_pi_is_a_no_op_when_the_configured_version_matches(tmp_path, monkeypatch):
    source = _source(tmp_path, "1.2.3")
    agent = _pi_settings(tmp_path, [str(source)])
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(agent))
    calls = []

    native.install_pi(
        Client("pi", "pi", "1.12.0"), source, False,
        lambda command: (calls.append(list(command)), completed(command))[1],
        desired_version="1.2.3",
    )

    assert calls == []


def test_install_pi_updates_an_existing_configured_package(tmp_path, monkeypatch):
    source = _source(tmp_path, "1.2.3")
    other = str(tmp_path / "unrelated-package")
    agent = _pi_settings(tmp_path, [other, str(source)])
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(agent))
    calls = []

    native.install_pi(
        Client("pi", "pi", "1.12.0"), source, False,
        lambda command: (calls.append(list(command)), completed(command))[1],
        desired_version="9.9.9",
    )

    assert calls == [["pi", "update", "--extensions"]]
    settings = json.loads((agent / "settings.json").read_text(encoding="utf-8"))
    assert settings["defaultModel"] == "keep-me"
    assert other in settings["packages"]


def test_uninstall_pi_removes_only_the_adr_kit_package(tmp_path, monkeypatch):
    agent = _pi_settings(tmp_path, ["/some/unrelated", "/opt/adr-kit-checkout"])
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(agent))
    calls = []

    naive = lambda command: (calls.append(list(command)), completed(command))[1]
    native.uninstall_client(Client("pi", "pi", "1.12.0"), dry_run=False, runner=naive)

    assert calls == [["pi", "remove", "/opt/adr-kit-checkout"]]


def test_validate_install_pi_requires_a_configured_adr_kit_package(tmp_path, monkeypatch):
    source = _source(tmp_path)
    agent = _pi_settings(tmp_path, [])
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(agent))

    with pytest.raises(RuntimeError, match="not configured"):
        native.validate_install("pi", Client("pi", "pi", "1.12.0"), lambda command: completed(command))

    agent = _pi_settings(tmp_path / "second", [str(source)])
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(agent))
    native.validate_install("pi", Client("pi", "pi", "1.12.0"), lambda command: completed(command))
