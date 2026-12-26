"""TST-N (PRD-L, DSGN-F): walter-worker writes no CLAUDE.md file.

Hashes of ~/.claude/CLAUDE.md and of a project's CLAUDE.md are taken first.
Then `coworker init`, `coworker project sync`, a session with a feature active
(the SessionStart hook) and `coworker upgrade` run, each as its own process
with HOME pointed at a temporary folder. Both files must be byte-identical
afterwards, and no other CLAUDE.md may appear. coworker writes its blocks into
CLAUDE.local.md instead.

Install, update and uninstall of the plugin are not covered here: that code
comes with the plugin packaging tasks (IMPL-C, IMPL-F).
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "src" / "coworker" / "analytics" / "hooks" / "on-session-start.sh"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def machine(tmp_path):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "CLAUDE.md").write_text("# my global rules\n\nkeep me\n", encoding="utf-8")
    project = home / "project" / "demo"
    project.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    (project / "CLAUDE.md").write_text(
        "# demo\n\n<!-- COWORKER:STATIC START -->\nleft by an old release\n"
        "<!-- COWORKER:STATIC END -->\n\nteam rules\n",
        encoding="utf-8",
    )
    # coworker, gh and claude must never reach the real machine or the network.
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    for name in ("coworker", "gh", "claude"):
        tool = fakebin / name
        tool.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        tool.chmod(0o755)
    env = {
        "HOME": str(home),
        "PATH": f"{fakebin}:/usr/bin:/bin",
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "LANG": os.environ.get("LANG", "C.UTF-8"),
    }
    return home, project, env


def _coworker(env, cwd, *args, stdin=""):
    run = subprocess.run(
        [sys.executable, "-c", "from coworker.cli import main; main()", *args],
        cwd=cwd, env=env, input=stdin, capture_output=True, text=True, timeout=60,
    )
    assert run.returncode == 0, f"coworker {' '.join(args)} failed:\n{run.stdout}\n{run.stderr}"
    return run


def test_tst_n_no_step_changes_a_claude_md(machine):
    home, project, env = machine
    global_md, project_md = home / ".claude" / "CLAUDE.md", project / "CLAUDE.md"
    before = {global_md: _sha(global_md), project_md: _sha(project_md)}

    _coworker(env, project, "init", "--project", stdin="y\n")
    _coworker(env, project, "project", "add", "demo", "--path", str(project))
    _coworker(env, project, "project", "sync")
    _coworker(env, project, "feature", "activate", "demo-feature", "--create", "-p", str(project))
    session = subprocess.run(
        ["bash", str(HOOK)],
        input=json.dumps({"session_id": "tstn", "cwd": str(project), "source": "startup"}),
        cwd=project, env=env, capture_output=True, text=True, timeout=60,
    )
    assert session.returncode == 0, session.stderr
    assert "demo-feature" in session.stdout
    _coworker(env, project, "upgrade", "--yes")

    assert {p: _sha(p) for p in before} == before
    found = sorted(p for p in home.rglob("CLAUDE.md") if ".coworker" not in p.parts)
    assert found == sorted(before)

    local = (project / "CLAUDE.local.md").read_text(encoding="utf-8")
    assert "<!-- COWORKER:STATIC START -->" in local
    assert "<!-- WW-FEATURE:demo-feature START -->" in local
