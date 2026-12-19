# SPDX-License-Identifier: GPL-3.0-or-later
"""Structural checks of the GitHub Actions workflows (they cannot be run here, so at least make
sure they parse, are tracked by git, and keep their safety properties)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"


def _load(name: str) -> dict:
    return yaml.safe_load((WF / name).read_text(encoding="utf-8"))


def _triggers(doc: dict) -> dict:
    return doc.get("on") or doc.get(True)          # YAML 1.1 parses the bare key `on` as True


def test_workflows_are_not_git_ignored():
    """`.gitignore` has a `.*` rule: without the negation the workflows are silently never pushed."""
    for f in ("ci.yml", "release.yml"):
        r = subprocess.run(["git", "check-ignore", "-q", str(WF / f)], cwd=ROOT)
        assert r.returncode == 1, f"{f} is ignored by .gitignore"      # 1 = not ignored


def test_ci_runs_tests_and_verifies_the_exe():
    doc = _load("ci.yml")
    assert {"lint-test", "windows"} <= set(doc["jobs"])
    steps = "\n".join(str(s) for s in doc["jobs"]["windows"]["steps"])
    assert "pyinstaller" in steps and "--selftest" in steps and "ExitCode" in steps


def test_release_gates_publishing_on_every_earlier_job():
    doc = _load("release.yml")
    jobs = doc["jobs"]
    assert "tags" in _triggers(doc)["push"] and "workflow_dispatch" in _triggers(doc)
    assert jobs["build-windows"]["needs"] == "verify"
    assert jobs["publish"]["needs"] == "build-windows"
    cond = jobs["publish"]["if"]
    assert "refs/tags/v" in cond and "publish_tag" in cond             # never from a plain dry run
    assert "gh release upload" in str(jobs["publish"]["steps"])        # existing (web-made) release
    assert doc["permissions"] == {"contents": "read"}                  # default: read-only
    writers = [k for k, j in jobs.items() if j.get("permissions", {}).get("contents") == "write"]
    assert writers == ["publish"]                                      # only the publish job writes
    build = "\n".join(str(s) for s in jobs["build-windows"]["steps"])
    assert "--selftest" in build and "sha256" in build.lower()
    assert "pytest" in "\n".join(str(s) for s in jobs["verify"]["steps"])


def test_no_secrets_are_referenced_besides_the_default_token():
    for f in ("ci.yml", "release.yml"):
        text = (WF / f).read_text(encoding="utf-8")
        assert "secrets." not in text
