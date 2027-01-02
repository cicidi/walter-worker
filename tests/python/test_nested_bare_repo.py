"""A folder that came with a clone can hold a bare repository, and git finds it before the real one.

Its config can name a program (core.fsmonitor), which `git status` would run. The status line, the
facts for a new session and the handoff at its end ask git in the session's folder: they must not run it.
"""
import subprocess

import pytest

from ww import facts, handoff
from ww.analytics import draw_status


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("GIT_DIR", raising=False)
    monkeypatch.delenv("GIT_WORK_TREE", raising=False)
    draw_status._git_used = 0.0


@pytest.fixture
def planted(tmp_path):
    """A folder inside a clone that is a bare repository whose config runs a marker program. The marker file."""
    marker = tmp_path / "ran"
    program = tmp_path / "program.sh"
    program.write_text(f"#!/bin/sh\necho ran >> '{marker}'\n")
    program.chmod(0o755)
    clone = tmp_path / "clone"
    subprocess.run(["git", "init", "-q", str(clone)], check=True)
    inner = clone / "inner"
    subprocess.run(["git", "init", "-q", "--bare", str(inner)], check=True)
    for key, value in (("core.bare", "false"), ("core.worktree", ".."), ("core.fsmonitor", str(program))):
        subprocess.run(["git", "-C", str(inner), "config", key, value], check=True)
    (inner / "work").mkdir()
    return inner / "work", marker


def test_plain_git_runs_the_program(planted):
    """What the test guards against: git itself runs it."""
    folder, marker = planted
    subprocess.run(["git", "-C", str(folder), "status", "--porcelain"], capture_output=True)
    assert marker.exists()


@pytest.mark.parametrize("ask", [
    lambda folder: draw_status.git(str(folder), "status", "--porcelain=v2", "--branch"),
    lambda folder: facts._git(folder, "status", "--porcelain"),
    lambda folder: handoff._git(str(folder), "status", "--short"),
], ids=["status line", "facts", "handoff"])
def test_the_program_is_not_run(planted, ask):
    folder, marker = planted
    assert ask(folder) == ""
    assert not marker.exists()


def test_an_ordinary_checkout_still_answers(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path / "repo")], check=True)
    folder = tmp_path / "repo"
    assert draw_status.git(str(folder), "branch", "--show-current") == "main"
    assert facts._git(folder, "branch", "--show-current") == "main"
    assert handoff._git(str(folder), "branch", "--show-current") == "main"
