"""Both npm packages move together on every release."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _json(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_the_plugin_and_the_name_holder_share_one_version():
    plugin = _json("package.json")
    holder = _json("npm/adr-kit/package.json")

    assert plugin["name"] == "@rvdbreemen/adr-kit-opencode"
    assert holder["name"] == "@rvdbreemen/adr-kit"
    assert holder["version"] == plugin["version"]


def test_a_release_stages_both_npm_packages():
    release = (ROOT / ".github/workflows/release-publish.yml").read_text(encoding="utf-8")

    assert "./.github/workflows/publish-opencode-npm.yml" in release
    assert "./.github/workflows/publish-adr-kit-npm.yml" in release
    assert "@rvdbreemen/adr-kit-opencode" in release
    assert "@rvdbreemen/adr-kit" in release


def test_each_publish_workflow_names_its_own_package():
    opencode = (ROOT / ".github/workflows/publish-opencode-npm.yml").read_text(encoding="utf-8")
    holder = (ROOT / ".github/workflows/publish-adr-kit-npm.yml").read_text(encoding="utf-8")

    assert '@rvdbreemen/adr-kit-opencode' in opencode
    assert '@rvdbreemen/adr-kit' in holder
    assert "npm/adr-kit" in holder


def test_the_release_runbook_requires_both_packages():
    doc = (ROOT / "docs/RELEASING.md").read_text(encoding="utf-8")

    assert "Every release updates both npm packages" in doc
    assert "Never publish or stage one without the" in doc
