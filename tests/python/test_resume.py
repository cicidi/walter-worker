"""The command that continues a session (analytics-dashboard DSGN-I)."""

from __future__ import annotations

import os
import shlex
import sqlite3
import subprocess

import pytest

from coworker.dashboard import resume


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def ran_in(home, folder, sid, *, exists=True, at=None):
    if exists:
        folder.mkdir(parents=True, exist_ok=True)
    place = home / ".claude" / "projects" / resume._slug(str(folder))
    place.mkdir(parents=True, exist_ok=True)
    (place / f"{sid}.jsonl").write_text("{}\n")
    if at:
        os.utime(place / f"{sid}.jsonl", (at, at))


def one(sid, cwd, ide="claude-code"):
    return resume.commands([{"id": sid, "ide": ide, "cwd": str(cwd)}]).get(sid)


def test_the_command_goes_to_the_folder_and_resumes(home):
    ran_in(home, home / "shop", "s1")
    assert one("s1", home / "shop")["command"] == f"cd {home}/shop && claude --resume s1"


def test_a_moved_checkout_is_found_by_the_place_of_its_transcript(home):
    """The database still names the old folder, which may even exist."""
    (home / "shop").mkdir()
    ran_in(home, home / "shop-worktrees" / "shop.v2", "s1")
    assert one("s1", home / "shop")["command"].startswith(f"cd {home}/shop-worktrees/shop.v2 &&")


def test_the_newest_copy_of_a_transcript_counts(home):
    ran_in(home, home / "old", "s1", at=1000)
    ran_in(home, home / "new", "s1", at=2000)
    assert one("s1", home / "old")["command"].startswith(f"cd {home}/new &&")


@pytest.mark.parametrize("name", ["it's here", "a b; touch owned", "$(touch owned)"])
def test_a_folder_name_cannot_add_a_command(home, name):
    ran_in(home, home / name, "s1")
    command = one("s1", home / name)["command"]
    assert shlex.split(command) == ["cd", str(home / name), "&&", "claude", "--resume", "s1"]
    place = subprocess.run(["sh", "-c", command.split(" && claude")[0] + " && pwd"], capture_output=True, text=True, cwd=home)
    assert place.stdout.strip() == str(home / name)
    assert not list(home.rglob("owned"))


def test_what_cannot_be_resumed_says_why(home):
    ran_in(home, home / "gone", "s1", exists=False)
    assert one("s1", home / "gone")["command"] is None
    assert "folder" in one("s1", home / "gone")["reason"]
    assert "transcript" in one("s2", home)["reason"]


def test_an_opencode_session_is_opened_by_opencode(home):
    db = home / ".local" / "share" / "opencode" / "opencode.db"
    db.parent.mkdir(parents=True)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE session (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO session VALUES ('ses_1')")
    (home / "my shop").mkdir()
    assert one("ses_1", home / "my shop", ide="opencode") == {"command": f"cd '{home}/my shop' && opencode -s ses_1", "reason": None}
    moved = one("ses_1", home / "gone", ide="opencode")  # OpenCode opens it from any folder
    assert moved["command"] == "opencode -s ses_1" and "no longer exists" in moved["reason"]
    assert one("ses_2", home, ide="opencode")["command"] is None  # deleted in OpenCode


def test_without_opencode_its_session_says_why(home):
    assert "OpenCode no longer holds" in one("ses_1", home, ide="opencode")["reason"]
    assert not (home / ".local").exists()


def test_another_agents_session_has_no_command(home):
    assert one("s1", home, ide="cursor") is None
