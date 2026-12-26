"""Reopening an ended session (walter-worker-swarm TST-J)."""
from __future__ import annotations

import shlex
import sqlite3

import pytest
from click.testing import CliRunner

SID = "30ac9916-feb1-43aa-b1b4-c0f6edd5b32a"
CWD = "/home/u/project/app-worktrees/search"


@pytest.fixture
def reopen(monkeypatch):
    from coworker import cli_lead
    from coworker.analytics.db import SCHEMA
    from coworker.cli import main

    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    conn.execute("INSERT INTO sessions (id, ide, cwd, created_at, closed_at, name, team, agent_name) "
                 "VALUES (?, 'claude-code', ?, '2026-12-25T10:00:00Z', '2026-12-25T10:30:00Z', 'Ranking', 'session-f4016f24', 'impl-1')",
                 (SID, CWD))
    conn.execute("INSERT INTO sessions (id, ide, cwd, created_at, name) VALUES ('oc-1', 'opencode', ?, '2026-12-24T10:00:00Z', 'oc-1')", (CWD,))
    conn.execute("INSERT INTO sessions (id, ide, cwd, created_at, name) VALUES ('sid-h', 'claude-code', ?, '2026-12-24T10:00:00Z', 'hostile')",
                 ("/home/u/it's; rm -rf $HOME",))
    conn.execute("INSERT INTO sessions (id, ide, cwd, created_at, name) VALUES ('sid-d', 'claude-code', '/home/u/site.v2', '2026-12-24T10:00:00Z', 'dotted')")
    live: list[dict] = []
    ran = []
    monkeypatch.setattr("coworker.analytics.db.get_db", lambda *a, **k: type("Kept", (), {
        "execute": conn.execute, "close": lambda self: None})())
    monkeypatch.setattr(cli_lead, "_live", lambda: live)
    monkeypatch.setattr("subprocess.run", lambda *a, **k: ran.append(a))
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: ran.append(a))
    monkeypatch.setattr("os.execvp", lambda *a: ran.append(a))
    return lambda *args: CliRunner().invoke(main, ["lead", "reopen", *args]), live, ran


@pytest.mark.parametrize("wanted", [SID, "30ac9916", "Ranking", "impl-1"])
def test_prints_a_command_with_the_folder_and_the_id_and_starts_nothing(reopen, wanted):
    run, _, ran = reopen
    out = run(wanted)
    assert out.exit_code == 0, out.output
    argv = shlex.split(out.stdout.strip())
    assert argv[:5] == ["tmux", "new-session", "-d", "-s", "search"]
    assert argv[argv.index("-c") + 1] == CWD and argv[-1] == f"claude --resume {SID}"
    assert ran == []


def test_a_checkout_with_a_running_session_gets_a_pane_in_its_tmux_session(reopen):
    run, live, _ = reopen
    live.append({"id": "other", "state": "working", "cwd": CWD, "tmux": "app:1.0"})
    said = run(SID).stdout.strip()
    argv = shlex.split(said)
    assert " -t '=app:' " in said  # the exact name, and quoted: zsh expands a bare =app
    assert argv[:4] == ["tmux", "split-window", "-t", "=app:"] and argv[-1] == f"claude --resume {SID}"


def test_a_session_that_runs_now_is_not_reopened(reopen):
    run, live, _ = reopen
    live.append({"id": SID, "state": "idle", "cwd": CWD, "tmux": "app:1.2"})
    out = run("Ranking")
    assert out.exit_code != 0 and "runs now (idle, tmux app:1.2)" in out.output and "claude --resume" not in out.output


def test_a_session_of_another_tool_is_refused(reopen):
    run, _, _ = reopen
    out = run("oc-1")
    assert out.exit_code != 0 and "a session of opencode" in out.output


def test_names_with_shell_characters_stay_one_argument(reopen):
    run, _, _ = reopen
    argv = shlex.split(run("hostile").stdout.strip())
    assert argv[argv.index("-c") + 1] == "/home/u/it's; rm -rf $HOME" and argv[argv.index("-s") + 1] == "it's; rm -rf $HOME"


def test_the_tmux_session_has_the_name_tmux_keeps(reopen):
    """tmux allows no dot in a name: `coworker tmux open` finds the session by the same rule (tmux DSGN-C)."""
    run, _, _ = reopen
    argv = shlex.split(run("dotted").stdout.strip())
    assert argv[argv.index("-s") + 1] == "site_v2" and argv[argv.index("-c") + 1] == "/home/u/site.v2"


def test_an_unknown_session_is_an_error(reopen):
    out = reopen[0]("nobody")
    assert out.exit_code != 0 and "No session has the id or the name 'nobody'" in out.output
