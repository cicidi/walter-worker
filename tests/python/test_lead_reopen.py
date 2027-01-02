"""Reopening an ended session (walter-worker-swarm TST-J)."""
from __future__ import annotations

import os
import shlex
import sqlite3
import subprocess
import time

import pytest
from click.testing import CliRunner

from ww.dashboard import resume as resume_module

PLACE = resume_module.place
SID = "30ac9916-feb1-43aa-b1b4-c0f6edd5b32a"
CWD = "/home/u/project/app-worktrees/search"


@pytest.fixture
def reopen(monkeypatch):
    from ww import cli_lead
    from ww.analytics.db import SCHEMA
    from ww.cli import main
    from ww.dashboard import resume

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
    monkeypatch.setattr("ww.analytics.db.get_db", lambda *a, **k: type("Kept", (), {
        "execute": conn.execute, "close": lambda self: None})())
    monkeypatch.setattr(cli_lead, "_live", lambda: live)
    monkeypatch.setattr("ww.dashboard.live.running", lambda now: ({}, False))
    monkeypatch.setattr(resume, "place", lambda sid, cwd: (cwd, ""))  # these folders are names only; `real` has others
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
    from ww.analytics.db import get_db

    get_db().execute("INSERT INTO sessions (id, ide, cwd, created_at) VALUES ('cu-1', 'cursor', ?, '2026-12-24T10:00:00Z')", (CWD,))
    out = reopen[0]("cu-1")
    assert out.exit_code != 0 and "a session of cursor" in out.output


def test_names_with_shell_characters_stay_one_argument(reopen):
    run, _, _ = reopen
    argv = shlex.split(run("hostile").stdout.strip())
    assert argv[argv.index("-c") + 1] == "/home/u/it's; rm -rf $HOME" and argv[argv.index("-s") + 1] == "it's; rm -rf $HOME"


def test_the_tmux_session_has_the_name_tmux_keeps(reopen):
    """tmux allows no dot in a name: `ww tmux open` finds the session by the same rule (tmux DSGN-C)."""
    run, _, _ = reopen
    argv = shlex.split(run("dotted").stdout.strip())
    assert argv[argv.index("-s") + 1] == "site_v2" and argv[argv.index("-c") + 1] == "/home/u/site.v2"


def test_a_number_sign_is_no_format_for_tmux():
    from ww import lead

    session = {"id": SID, "cwd": "/home/u/C#Project"}
    new, more = shlex.split(lead.reopen_command(session, []))[4:7], lead.reopen_command(session, []).split("||")[1]
    assert new == ["C##Project", "-c", "/home/u/C##Project"]
    assert "=C#Project:" in more and "-c '/home/u/C##Project'" in more  # a target is read as it is
    beside = lead.reopen_command(session, [{"state": "idle", "cwd": session["cwd"], "tmux": "C#Project:1.0"}])
    assert "=C#Project:" in beside and "-c '/home/u/C##Project'" in beside
    enter = lead.enter_command(session["cwd"])
    assert "-s 'C##Project' -c '/home/u/C##Project'" in enter and "'C#Project:'" in enter


def test_an_unknown_session_is_an_error(reopen):
    out = reopen[0]("nobody")
    assert out.exit_code != 0 and "No session has the id or the name 'nobody'" in out.output


def test_a_teammates_name_means_the_one_of_this_checkout(reopen, tmp_path, monkeypatch):
    """TST-AO: this checkout's impl-k is printed though another checkout has a newer one, which is listed."""
    from ww.analytics.db import get_db

    run, _, ran = reopen
    for name, day in (("here", 20), ("there", 24)):
        (tmp_path / name / ".git").mkdir(parents=True)
        (tmp_path / name / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
        get_db().execute("INSERT INTO sessions (id, ide, cwd, created_at, agent_name) VALUES (?, 'claude-code', ?, ?, 'impl-k')",
                         (f"sid-{name}", str(tmp_path / name), f"2026-12-{day}T10:00:00Z"))
    monkeypatch.chdir(tmp_path / "here")
    out = run("impl-k")
    assert out.exit_code == 0 and out.stdout.strip().endswith("'claude --resume sid-here'")
    assert "2 sessions match" in out.stderr and "sid-there" in out.stderr and "sid-here" not in out.stderr and ran == []


def test_the_sessions_of_this_checkout_come_first(tmp_path):
    """TST-AO: every feature has a task K; the one of the checkout the command is run in is meant, though another is newer."""
    from ww import lead
    from ww.analytics.db import SCHEMA

    here, there = tmp_path / "here", tmp_path / "there"
    for folder in (here, there):
        (folder / ".git").mkdir(parents=True)
        (folder / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (here / "docs").mkdir()
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    for sid, cwd, day in (("old", here / "docs", 20), ("new", here, 21), ("other", there, 24), ("nowhere", None, 25)):
        conn.execute("INSERT INTO sessions (id, ide, cwd, created_at, agent_name) VALUES (?, 'claude-code', ?, ?, 'impl-k')",
                     (sid, cwd and str(cwd), f"2026-12-{day}T10:00:00Z"))

    def found(*args) -> list[str]:
        return [s["id"] for s in lead.find_session(conn, *args)]
    assert found("impl-k", here / "docs") == ["new", "old", "nowhere", "other"]
    assert found("impl-k", there)[0] == "other" and found("impl-k") == ["nowhere", "other", "new", "old"]
    conn.execute("UPDATE sessions SET agent_name = 'other' WHERE id = 'new'")
    assert found("other", here)[0] == "other"  # a whole id is no name
    conn.close()


@pytest.fixture
def real(reopen, tmp_path, monkeypatch):
    """`reopen` with sessions whose folders and transcripts are on the disk, or not."""
    from ww.analytics.db import get_db
    from ww.dashboard import resume

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(resume, "place", PLACE)

    def add(sid, cwd, transcript_of=None):
        get_db().execute("INSERT INTO sessions (id, ide, cwd, created_at, name) VALUES (?, 'claude-code', ?, '2026-12-26T10:00:00Z', ?)",
                         (sid, str(cwd), sid))
        if transcript_of:
            kept = tmp_path / ".claude" / "projects" / resume._slug(str(transcript_of)) / f"{sid}.jsonl"
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_text("{}")
    return reopen[0], add


def test_a_session_without_a_transcript_is_refused(real, tmp_path):
    """Claude Code removes old transcripts: the printed command opened a tmux session that ended at once, without a word."""
    run, add = real
    add("sid-old", tmp_path)
    out = run("sid-old")
    assert out.exit_code != 0 and "transcript is no longer on this machine" in out.output and "tmux" not in out.output


def test_a_session_whose_folder_is_gone_is_refused(real, tmp_path):
    """tmux opens the home folder instead, and says nothing."""
    run, add = real
    add("sid-gone", tmp_path / "gone", tmp_path / "gone")
    out = run("sid-gone")
    assert out.exit_code != 0 and f"{tmp_path / 'gone'}" in out.output and "no longer exists" in out.output and "tmux" not in out.output


def test_a_checkout_that_moved_is_found(real, tmp_path):
    run, add = real
    (tmp_path / "new place").mkdir()
    add("sid-moved", tmp_path / "old", tmp_path / "new place")
    argv = shlex.split(run("sid-moved").stdout.strip())
    assert argv[argv.index("-c") + 1] == str(tmp_path / "new place")


def test_a_tmux_session_of_that_name_gets_a_window(reopen):
    """The command failed with `duplicate session`, and a checkout's tmux session is there more often than not."""
    said = reopen[0](SID).stdout.strip()
    first, _, second = said.partition(" 2>/dev/null || ")
    assert shlex.split(first)[:2] == ["tmux", "new-session"]
    assert shlex.split(second) == ["tmux", "new-window", "-t", "=search:", "-c", CWD, f"claude --resume {SID}"]
    assert "'=search:'" in second


@pytest.mark.parametrize("wanted", ["", " ", "%", "3%", "_0ac9916"])
def test_what_is_no_id_and_no_name_finds_nothing(reopen, wanted):
    """An empty word and the signs SQL reads as "anything" meant the newest session of all."""
    out = reopen[0](wanted)
    assert out.exit_code != 0 and "No session has the id or the name" in out.output


# TST-FB: `--run` starts the session itself, in the teammates' tmux session, and types into no pane (ARD-BD).
@pytest.fixture
def started(reopen, monkeypatch):
    from ww import cli_lead, lead

    calls, there = [], []

    def tmux(*args, data=None):
        calls.append(list(args))
        ok = args[0] != "has-session" or bool(there)
        return __import__("subprocess").CompletedProcess(["tmux", *args], 0 if ok and "fail" not in there else 1, b"", b"no server")
    monkeypatch.setattr(lead, "_tmux", tmux)
    monkeypatch.setattr(cli_lead, "_catalog", lambda: [{"name": "app", "local_path": "/home/u/project/app-worktrees"}, {"name": "u", "local_path": "/home/u"}])
    return reopen[0], calls, there


def test_run_makes_the_teammates_tmux_session_and_prints_the_name(started):
    run, calls, _ = started
    out = run(SID, "--run")
    assert out.exit_code == 0, out.output
    assert calls == [["has-session", "-t", "=app-search-swarm"],
                     ["new-session", "-d", "-s", "app-search-swarm", "-c", CWD, "claude", "--resume", SID]]
    # Claude Code lists a teammate under its name in the team, not under its title (tried 2027-01-02).
    assert "'impl-1'" in out.stdout and "Ranking" not in out.stdout and "app-search-swarm" in out.stdout and SID in out.stdout


def test_run_prints_the_title_of_a_session_that_was_no_teammate(started):
    out = started[0]("sid-d", "--run")
    assert out.exit_code == 0 and "'dotted'" in out.stdout


def test_run_takes_a_new_window_in_a_tmux_session_that_is_there(started):
    run, calls, there = started
    there.append("yes")
    assert run(SID, "--run").exit_code == 0
    assert calls[1] == ["new-window", "-d", "-t", "=app-search-swarm:", "-c", CWD, "claude", "--resume", SID]


def test_run_types_into_no_pane(started):
    run, calls, there = started
    for present in ([], ["yes"]):
        there[:] = present
        run(SID, "--run")
    assert {c[0] for c in calls} <= {"has-session", "new-session", "new-window"}


def test_run_says_when_tmux_failed(started):
    run, _, there = started
    there.append("fail")
    out = run(SID, "--run")
    assert out.exit_code != 0 and "was not started" in out.output and "no server" in out.output


def test_run_refuses_a_session_that_runs_now(started, reopen):
    run, calls, _ = started
    reopen[1].append({"id": SID, "state": "idle", "cwd": CWD, "tmux": "app:1.2"})
    out = run(SID, "--run")
    assert out.exit_code != 0 and "runs now" in out.output and calls == []


def test_run_quotes_what_comes_from_the_database(started):
    run, calls, _ = started
    assert run("sid-h", "--run").exit_code == 0
    made = calls[-1]
    assert made[made.index("-c") + 1:] == ["/home/u/it's; rm -rf $HOME", "claude", "--resume", "sid-h"]


@pytest.mark.parametrize("alive, said", [({SID: {}}, "runs now (not on the Live page"), (None, "cannot be told")])
def test_a_session_that_the_live_page_does_not_show_is_asked_for(started, monkeypatch, alive, said):
    """The page leaves out a session without an event for 48 hours: no second one starts beside it (ARD-BJ)."""
    run, calls, _ = started
    monkeypatch.setattr("ww.dashboard.live.running", lambda now: (alive, False))
    out = run(SID, "--run")
    assert out.exit_code != 0 and said in out.output and calls == []
    assert (f"claude --resume {SID}" in out.output) is (alive is None), "the owner gets the command when nobody can tell"
    printed = run(SID)
    assert (printed.exit_code == 0) is (alive is None) and (alive is not None or "cannot be told" in printed.stderr)


def test_a_session_that_may_run_and_cannot_be_opened_is_called_both(started, monkeypatch):
    """A new session takes its work only after it has ended, so the reason alone would mislead (ARD-BJ)."""
    monkeypatch.setattr("ww.dashboard.live.running", lambda now: (None, False))
    monkeypatch.setattr(resume_module, "place", lambda sid, cwd: (None, "Its transcript is gone."))
    for args in ((SID,), (SID, "--run")):
        out = started[0](*args)
        assert out.exit_code != 0 and "cannot be told" in out.output and "Its transcript is gone." in out.output


@pytest.mark.parametrize("text", ["/exit", "/clear", "!ls", "# note", "exit", " ", "two\nlines", "ends\\"])
def test_a_text_that_is_no_message_starts_nothing(started, text):
    """The same check as for `ww lead tell`."""
    out = started[0](SID, "--run", "--say", text)
    assert out.exit_code != 0 and "Nothing was started" in out.output and started[1] == []


def test_what_tmux_did_not_start_can_be_tried_again_at_once(started):
    run, calls, there = started
    there.append("fail")
    assert "no server" in run(SID, "--run").output
    there.clear()
    assert run(SID, "--run").exit_code == 0 and len(calls) == 4


def test_run_starts_no_session_of_another_checkout_by_name(started, tmp_path, monkeypatch):
    """A teammate name such as issue-170 can be in every checkout: only a whole id reaches another one (review of #435)."""
    from ww.analytics.db import get_db

    run, calls, _ = started
    (tmp_path / "here" / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "here")
    out = run("impl-1", "--run")
    assert out.exit_code != 0 and "another checkout" in out.output and SID in out.output and calls == []
    assert run(SID, "--run").exit_code == 0, "a whole id still works"
    for n in (1, 2):
        get_db().execute("INSERT INTO sessions (id, ide, cwd, created_at, agent_name) VALUES (?, 'claude-code', ?, ?, 'issue-9')",
                         (f"sid-9-{n}", str(tmp_path / "here"), f"2026-12-2{n}T10:00:00Z"))
    calls.clear()
    out = run("issue-9", "--run")
    assert out.exit_code != 0 and "sid-9-1" in out.output and "sid-9-2" in out.output and calls == [], "a name two sessions have"
    from ww import cli_lead
    monkeypatch.setattr(cli_lead, "_catalog", lambda: [{"name": "app", "local_path": str(tmp_path)}])
    out = run("sid-9-2", "--run")
    assert out.exit_code == 0 and "'issue-9'" in out.stdout, out.output


def test_run_checks_the_folder_the_session_really_starts_in(started, tmp_path, monkeypatch):
    """The recorded folder is of this checkout, but the transcript moved to another: by a name that is refused (review of #435)."""
    from ww import cli_lead
    from ww.analytics.db import get_db
    from ww.dashboard import resume

    run, calls, _ = started
    for folder in ("here", "there"):
        (tmp_path / folder / ".git").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "here")
    monkeypatch.setattr(cli_lead, "_catalog", lambda: [{"name": "app", "local_path": str(tmp_path)}])
    monkeypatch.setattr(resume, "place", lambda sid, cwd: (str(tmp_path / "there"), ""))
    get_db().execute("INSERT INTO sessions (id, ide, cwd, created_at, agent_name) VALUES ('sid-mv', 'claude-code', ?, "
                     "'2026-12-27T10:00:00Z', 'issue-mv')", (str(tmp_path / "here"),))
    out = run("issue-mv", "--run")
    assert out.exit_code != 0 and "another checkout" in out.output and str(tmp_path / "there") in out.output, out.output
    assert calls == [], "tmux starts nothing"
    out = run("sid-mv", "--run")
    assert out.exit_code == 0 and str(tmp_path / "there") in out.stdout, out.output


# TST-LV: a session of each of the three tools is opened again in a real tmux, with stand-ins for the programs (ARD-BJ).
IDS = {"claude-code": SID, "codex": "01a2bbd5-d328-74e1-a660-a02422cd7e58", "opencode": "ses_main"}
OPENED = {"claude-code": ["claude", "--resume", SID], "codex": ["codex", "resume", IDS["codex"]], "opencode": ["opencode", "-s", "ses_main"]}
PROGRAM = """#!/bin/sh
{ printf '%s\\n' "$(basename "$0")" "$PWD" "$#" "$@"; } > "$HOME/new" && mv "$HOME/new" "$HOME/opened"
exec sleep 60
"""


def process(sid, pid):
    """What the start hook writes down of a session: its process, and when that began."""
    from ww import places

    began = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, env={**os.environ, "LC_ALL": "C"}).stdout
    file = places.folder() / "analytics/sessions" / sid / "process"
    places.mkdir(file.parent)
    file.write_text(f"{pid} {began.strip() or 'Fri Jan  1 10:00:00 2027'}\n")
    return file


@pytest.fixture
def three(tmp_path, tmux_folder, monkeypatch):
    """A checkout `app` with an ended session of each tool, and a tmux server of the test's own."""
    from ww import cli_lead
    from ww.analytics.db import get_db
    from ww.dashboard import resume

    home, shop = tmp_path / "home", tmp_path / "it's an app"
    (shop / ".git").mkdir(parents=True), (tmp_path / "bin").mkdir()
    for name in ("claude", "codex", "opencode"):
        (tmp_path / "bin" / name).write_text(PROGRAM)
        (tmp_path / "bin" / name).chmod(0o755)
    for name in ("TMUX", "TMUX_PANE", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    for name, value in {"HOME": home, "CODEX_HOME": home / "codex", "XDG_DATA_HOME": home / "data", "TMUX_TMPDIR": tmux_folder,
                        "SHELL": "/bin/sh", "PATH": f"{tmp_path / 'bin'}:/usr/local/bin:/usr/bin:/bin"}.items():
        monkeypatch.setenv(name, str(value))
    for file in (home / ".claude/projects" / resume._slug(str(shop)) / f"{SID}.jsonl",
                 home / f"codex/sessions/2027/01/02/rollout-2027-01-02T00-00-00-{IDS['codex']}.jsonl"):
        file.parent.mkdir(parents=True)
        file.write_text("{}\n")
    (home / "data/opencode").mkdir(parents=True)
    with sqlite3.connect(home / "data/opencode/opencode.db") as conn:
        conn.execute("CREATE TABLE session (id)")
        conn.execute("INSERT INTO session VALUES ('ses_main')")
    with get_db() as conn:
        conn.executemany("INSERT INTO sessions (id, ide, cwd, created_at, agent_name) VALUES (?, ?, ?, '2027-01-01T10:00:00Z', ?)",
                         [(sid, ide, str(shop), "issue-7" if ide == "claude-code" else None) for ide, sid in IDS.items()])
    monkeypatch.setattr(cli_lead, "_live", lambda: [])
    monkeypatch.setattr(cli_lead, "_catalog", lambda: [])
    monkeypatch.setattr("ww.dashboard.live.running", lambda now: ({}, False))
    gone = subprocess.Popen(["true"])
    gone.wait()
    for ide in ("codex", "opencode"):
        process(IDS[ide], gone.pid)

    def run(*args):
        (home / "opened").unlink(missing_ok=True)
        out = CliRunner().invoke(__import__("ww.cli").cli.main, ["lead", "reopen", *args])
        until = time.monotonic() + 10
        while out.exit_code == 0 and "--run" in args and not (home / "opened").exists() and time.monotonic() < until:
            time.sleep(0.02)
        return out, (home / "opened").read_text().splitlines() if (home / "opened").exists() else None
    return run, shop, home


@pytest.mark.parametrize("ide", IDS)
@pytest.mark.parametrize("text", ["", "Point 3 of the review's \"list\": $HOME `id`; fix it", "-x is no option", "--yolo", "ends;", "ends\\;", ";",
                                  "in #{pid} %1"])
def test_each_tools_session_opens_in_a_real_tmux(three, ide, text):
    run, shop, _ = three
    out, opened = run(IDS[ide], "--run", *(["--say", text] if text else []))
    assert out.exit_code == 0, out.output
    command = OPENED[ide] + ([] if not text else [f"--prompt={text}"] if ide == "opencode" else ["--", text])
    assert opened == "\n".join([command[0], str(shop), str(len(command) - 1), *command[1:]]).splitlines()
    windows = subprocess.run(["tmux", "list-panes", "-a", "-F", "#{session_name} #{pane_current_path}"], capture_output=True, text=True).stdout
    assert windows == f"it's an app-swarm {shop}\n"
    told = "was given your text" if text else "--say" if ide != "claude-code" else "by that name"
    assert told in out.stdout and ("by that name" in out.stdout) is (ide == "claude-code"), "no message reaches the others"


def test_the_second_gets_a_window_beside_the_first(three):
    run, _, _ = three
    for sid in IDS.values():
        assert run(sid, "--run")[1]
    windows = subprocess.run(["tmux", "list-windows", "-t", "=it's an app-swarm", "-F", "x"], capture_output=True, text=True).stdout
    assert windows == "x\n" * 3


@pytest.mark.parametrize("ide", ["codex", "opencode"])
def test_the_printed_command_is_that_of_the_tool(three, ide):
    run, shop, _ = three
    out, opened = run(IDS[ide])
    assert out.exit_code == 0 and opened is None
    argv = shlex.split(out.stdout)
    assert shlex.split(argv[-1]) == OPENED[ide] and argv[argv.index("-c") + 1] == str(shop)


@pytest.mark.parametrize("ide, name", [("codex", "Codex"), ("opencode", "OpenCode")])
def test_what_codex_and_opencode_cannot_open_is_refused(three, ide, name):
    run, shop, home = three
    shop.rename(shop.with_name("moved"))
    out, opened = run(IDS[ide], "--run")
    assert out.exit_code != 0 and "no longer exists" in out.output and not opened, "tmux would take the home folder instead"
    shop.with_name("moved").rename(shop)
    for store in (home / "codex/sessions", home / "data/opencode"):
        store.rename(store.with_name("gone"))
    out, opened = run(IDS[ide], "--run")
    assert out.exit_code != 0 and f"{name} no longer holds this session" in out.output and not opened


@pytest.mark.parametrize("ide", ["codex", "opencode"])
def test_no_second_one_starts_beside_a_process_that_may_hold_the_session(three, ide):
    run, _, _ = three
    for file in (process(IDS[ide], os.getpid()), None):
        if not file:
            process(IDS[ide], os.getpid()).unlink()
        out, opened = run(IDS[ide], "--run", "--say", "Go on.")
        assert out.exit_code != 0 and "cannot be told" in out.output and not opened
        assert shlex.join(OPENED[ide]) in out.output and run(IDS[ide])[0].exit_code == 0, "the owner can open it by hand"


@pytest.mark.parametrize("ide", IDS)
def test_a_session_that_was_just_opened_is_not_opened_again(three, ide, monkeypatch):
    """Its start hook writes the new process down only later: until then the old one, which has gone, would say that it ended."""
    from ww import lead

    run, _, _ = three
    assert run(IDS[ide], "--run")[1]
    out, opened = run(IDS[ide], "--run")
    assert out.exit_code != 0 and "cannot be told" in out.output and not opened
    assert "has written nothing since" in out.output and shlex.join(OPENED[ide]) in out.output
    gone = subprocess.Popen(["true"])
    gone.wait()
    file = process(IDS[ide], gone.pid)
    os.utime(file, (time.time() + 1,) * 2)
    assert run(IDS[ide], "--run")[1], "the hook wrote, and that process has gone: it ended again"
    monkeypatch.setattr(lead, "OPENED_S", 0)
    file.unlink() if ide == "claude-code" else os.utime(file, (1, 1))
    assert bool(run(IDS[ide], "--run")[1]) is (ide == "claude-code"), "Claude Code has a list; the others have only the hook, which can come late"


@pytest.mark.parametrize("closed", [True, False], ids=["it may not be written", "a file is in its place"])
def test_a_folder_that_cannot_be_written_is_said_in_one_line(started, tmp_path, monkeypatch, closed):
    from ww import lead, places

    monkeypatch.setenv("HOME", str(tmp_path))
    places.mkdir(lead._opened(SID).parent.parent)
    folder = lead._opened(SID).parent
    folder.mkdir(mode=0o500) if closed else folder.touch()
    out = started[0](SID, "--run")
    assert out.exit_code == 1 and isinstance(out.exception, SystemExit) and started[1] == []
    assert f"{folder} cannot be written" in out.output and len(out.output.splitlines()) == 1
    assert "was not started" in out.output, "the words after which a new session may take the work"


def test_a_folder_that_cannot_be_entered_is_said_and_nothing_starts(started, tmp_path, monkeypatch):
    from ww import lead, places

    monkeypatch.setenv("HOME", str(tmp_path))
    places.mkdir(folder := lead._opened(SID).parent)
    folder.chmod(0)
    try:
        for args in ((SID,), (SID, "--run")):
            out = started[0](*args)
            assert f"{folder} cannot be read (Permission denied)" in out.output and "cannot be told" in out.output and started[1] == []
            assert out.exit_code == (1 if "--run" in args else 0) and not isinstance(out.exception, OSError)
    finally:
        folder.chmod(0o700)


@pytest.mark.parametrize("silent, opened", [("has-session", False), ("new-session", True)])
def test_a_tmux_that_gives_no_answer(started, monkeypatch, silent, opened):
    """Only what surely opened nothing says "was not started": a new session may take the work after that."""
    from ww import lead

    real = lead._tmux
    monkeypatch.setattr(lead, "_tmux", lambda *args: None if args[0] == silent else real(*args))
    out = started[0](SID, "--run")
    assert out.exit_code == 1 and ("cannot be told" in out.output, "was not started" in out.output) == (opened, not opened)
    assert lead._opened(SID).exists() is opened


def test_of_two_commands_at_once_only_one_opens_the_session(started, monkeypatch):
    """Both asked before either opened it: the note is made under a lock."""
    from ww import lead

    run, calls, _ = started
    monkeypatch.setattr(lead, "still_runs", lambda session, live: False)
    assert run(SID, "--run").exit_code == 0
    out = run(SID, "--run")
    assert out.exit_code != 0 and "another command opened it" in out.output and len(calls) == 2
    assert "cannot be told" in out.output and "was not started" not in out.output


def test_a_window_of_codex_shows_that_the_session_runs(three):
    """Its process had gone, and the session was opened by hand: no hook has written yet, but the title has its id."""
    run, shop, _ = three
    (shop.parent / "bin/codex").write_text(f"#!/bin/bash\nprintf '\\033]2;{IDS['codex']}\\007'\nexec -a codex sleep 60\n")
    subprocess.run(["tmux", "-f", "/dev/null", "new-session", "-d", "-s", "x", str(shop.parent / "bin/codex"), "resume"], check=True)
    until = time.monotonic() + 10
    while IDS["codex"] not in subprocess.run(["tmux", "list-panes", "-a", "-F", "#{pane_title}"], capture_output=True, text=True).stdout:
        assert time.monotonic() < until
        time.sleep(0.02)
    out, opened = run(IDS["codex"], "--run")
    assert out.exit_code != 0 and "runs now" in out.output and not opened
    subprocess.run(["tmux", "new-window", "-d", f"printf '\\033]2;{IDS['codex']}\\007'; sleep 60"], check=True)
    while subprocess.run(["tmux", "list-panes", "-a", "-F", "#{pane_title}"], capture_output=True, text=True).stdout.count(IDS["codex"]) < 2:
        assert time.monotonic() < until
        time.sleep(0.02)
    out, opened = run(IDS["codex"], "--run")
    assert "cannot be told" in out.output and shlex.join(OPENED["codex"]) in out.output and not opened, "any program can set a title"


def test_a_text_is_given_only_to_a_session_that_is_started(three):
    out, _ = three[0](SID, "--say", "Go on.")
    assert out.exit_code != 0 and "--run" in out.output
