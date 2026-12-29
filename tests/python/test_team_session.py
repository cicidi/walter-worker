"""The model of the session, and its comparison with the table (walter-worker-swarm PRD-BN; TST-JF to TST-JL, TST-JV, TST-JW)."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from team_world import ASTRA, FABLE, IDS, NO_CLAUDE, OPUS, OWN, RESULT, Session, answer, marks, user

TOOLS = ("claude", "codex", "opencode")
PLACE = {"claude": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME", "opencode": "XDG_DATA_HOME"}
DATABASE = ".ww/analytics/analytics.db"


def session_of(team, run="run"):
    return team.table(run)["session"]


def give_up_at_once(team):
    team.patch.setattr("ww.analytics.model_now.LATEST", 0.2)


# ── TST-JF, the start ───────────────────────────────────────────────────────


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("named", [False, True], ids=["the default place", "a place of its own"])
def test_where_the_model_stands_for_each_tool(team, tool, named):
    team.own(tool)
    author, critic = OWN[tool]
    top = team.world.top / "elsewhere" if named else None
    if named:
        Session(team, tool, author, critic)
    session = Session(team, tool, critic, critic, critic, author, top=top)
    team.begin(env={**session.env, **({PLACE[tool]: str(top)} if named else {})})
    assert session_of(team) == {"tool": tool, "model": author, "model_from": "found"}
    assert not (team.home / DATABASE).exists()


def test_which_id_of_codex_counts(team):
    team.own("codex")
    Session(team, "codex", OWN["codex"][0])
    other = "01990000-0000-7000-8000-00000000a9e7"
    Session(team, "codex", OWN["codex"][1], sid=other)
    team.begin(run="both", env={**NO_CLAUDE, **marks("codex"), "CODEX_THREAD_ID": other})
    team.begin(run="thread", env={**NO_CLAUDE, "CODEX_THREAD_ID": IDS["codex"]})


def test_of_two_files_the_one_written_last_counts(team):
    other = Session(team, "claude", FABLE, folder="-other")
    os.utime(other.file, (1000, 1000))
    team.begin(run="a")
    os.utime(team.opus.file, (500, 500))
    team.refused(team.begin(good=False), FABLE)


def test_the_database_of_walter_worker_is_not_asked(team):
    (team.home / DATABASE).parent.mkdir(parents=True)
    held = sqlite3.connect(team.home / DATABASE, isolation_level=None)
    held.execute("CREATE TABLE x (y)")
    held.execute("BEGIN EXCLUSIVE")
    try:
        began = time.monotonic()
        team.begin()
        assert time.monotonic() - began < 4
    finally:
        held.close()


# ── TST-JG ──────────────────────────────────────────────────────────────────

NO_ANSWER = {"synthetic": answer("<synthetic>"), "a subagent": answer(FABLE, isSidechain=True), "a subagent's user": user(isSidechain=True), "a result": RESULT,
             "half a line": json.dumps(answer(FABLE))[:60], "no JSON": "what?\n", "another type": {"type": "progress", "message": {"model": FABLE}},
             "no text for a model": answer(["x"]), "no message": {"type": "assistant", "message": "x"}}


@pytest.mark.parametrize("line", NO_ANSWER.values(), ids=NO_ANSWER)
def test_what_is_no_answer_in_claudes_file(team, line):
    team.patch.setattr("ww.analytics.model_now.SOONEST", 1)
    team.opus.add(line)
    began = time.monotonic()
    team.begin()
    assert session_of(team)["model"] == OPUS and time.monotonic() - began < 2.5


def test_a_synthetic_line_alone_is_no_answer(team):
    give_up_at_once(team)
    team.opus.add(user(), answer("<synthetic>"))
    team.refused(team.begin(good=False), "not known", "--session-model")


# ── TST-JH, the start ───────────────────────────────────────────────────────


def late(team, *when):
    """Start a run, and add lines at these seconds after the command began. How it ended, and after how long."""
    timers = [threading.Timer(seconds, team.opus.add, lines) for seconds, lines in when]
    began = time.monotonic()
    for timer in timers:
        timer.start()
    said = team.begin(good=False)
    took = time.monotonic() - began
    for timer in timers:
        timer.join()
    return said, took


@pytest.mark.parametrize("before, after", [(OPUS, FABLE), (FABLE, OPUS)])
def test_a_line_after_half_a_second(team, before, after):
    team.patch.setattr("ww.analytics.model_now.SOONEST", 1)
    team.opus.says(before)
    said, took = late(team, (0.5, [answer(after)]))
    assert (said.code == 0) == (after == OPUS) and after in said.out + said.err and took >= 1


@pytest.mark.parametrize("before, after", [(OPUS, FABLE), (FABLE, OPUS)])
def test_a_line_after_three_seconds_behind_a_new_message(team, before, after):
    team.patch.setattr("ww.analytics.model_now.SOONEST", 1)
    team.opus.says(before)
    said, took = late(team, (0.5, [user()]), (3, [answer(after)]))
    assert (said.code == 0) == (after == OPUS) and after in said.out + said.err and 3 <= took < 5


def test_it_gives_up_after_ten_seconds(team):
    team.patch.setattr("ww.analytics.model_now.SOONEST", 1)
    team.opus.add(user())
    said, took = late(team, (12.5, [answer(OPUS)]))
    team.refused(said, "not known", "--session-model")
    assert 10 <= took <= 12


# ── TST-JI ──────────────────────────────────────────────────────────────────


def stored(team, session, model):
    """The database of walter-worker says that the last answer of the session came from this model."""
    from ww.analytics import db

    conn = db.get_db(team.home / DATABASE)
    conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, '2026-12-28T10:00:00Z')", (session.sid, session.tool))
    conn.execute("INSERT INTO replies (session_id, reply_id, ts, model) VALUES (?, 'r', '2026-12-28T10:00:00Z', ?)", (session.sid, model))
    conn.commit()
    conn.close()


@pytest.mark.parametrize("tool", TOOLS)
def test_the_critics_model_cannot_be_the_author(team, tool):
    team.own(tool)
    author, critic = OWN[tool]
    names = team.ww("team", "show").json["roles"]["critic"][0]["seat"]
    if tool == "claude":
        team.opus.file.unlink()
    session = Session(team, tool, critic)
    title = {"claude": "Claude Code", "codex": "Codex", "opencode": "OpenCode"}[tool]
    team.refused(team.begin(good=False, env=session.env), title, critic, author, "critic has to be another")
    team.refused(team.begin("--role", f"main={names}", good=False, env=session.env), "one model")
    team.refused(team.begin("--session-model", author, good=False, env=session.env), author, critic)
    stored(team, session, author)
    team.refused(team.begin(good=False, env=session.env), title, critic, author, "critic has to be another")


def test_a_session_that_is_the_author_goes_on_whatever_is_stored(team):
    team.opus.says(FABLE)
    team.begin("--role", "main=fable", "--role", "critic=opus", run="swapped")
    team.opus.says(OPUS)
    stored(team, team.opus, FABLE)
    team.begin()


# ── TST-JJ, the start ───────────────────────────────────────────────────────


def broken(team, tool, how):
    """The session of a tool whose model cannot be found, and its environment."""
    session = Session(team, tool, OWN[tool][1])
    if how == "no file":
        session.file.unlink()
    elif how == "unreadable":
        session.file.chmod(0)
    elif how == "no model":
        session.file.unlink()
        if tool == "opencode":
            session.says(None)
        else:
            session.add({"type": "session_meta", "payload": {"id": session.sid}})
    elif how == "random bytes":
        session.file.write_bytes(os.urandom(5000))
    gone = {"claude": "CLAUDE_CODE_SESSION_ID", "codex": "CODEX_SESSION_ID", "opencode": "WW_OPENCODE_SESSION"}[tool]
    return {**session.env, **({gone: None, "CODEX_THREAD_ID": None} if how == "no id" else {})}


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("how", ["no file", "unreadable", "no model", "no id", "random bytes"])
def test_an_unknown_model_stops_the_command(team, tool, how):
    team.own(tool)
    give_up_at_once(team)
    if tool == "claude":
        team.opus.file.unlink()
    author, critic = OWN[tool]
    env = broken(team, tool, how)
    said = team.begin(good=False, env=env)
    team.refused(said, "not known", "--session-model")
    assert "Traceback" not in said.err
    team.refused(team.begin("--session-model", critic, good=False, env=env), critic, "critic has to be another")
    said = team.begin("--session-model", author, env=env)
    assert session_of(team) == {"tool": tool, "model": author, "model_from": "named"} and "named by the session, not found" in said.out


def test_a_locked_database_of_opencode_is_unknown(team):
    team.own("opencode")
    session = Session(team, "opencode", OWN["opencode"][0])
    held = sqlite3.connect(session.file, isolation_level=None)
    held.execute("BEGIN EXCLUSIVE")
    try:
        began = time.monotonic()
        team.refused(team.begin(good=False, env=session.env), "not known", "locked")
        assert time.monotonic() - began < 12
    finally:
        held.close()


@pytest.mark.parametrize("name, good", [(OPUS, True), ("claude-opus-5-6-20261101", True), ("opus", True), (FABLE, False), ("fable", False)])
def test_a_named_model_is_compared_and_marked(team, name, good):
    give_up_at_once(team)
    team.opus.file.unlink()
    said = team.begin("--session-model", name, good=False)
    if good:
        assert said.code == 0 and session_of(team) == {"tool": "claude", "model": OPUS, "model_from": "named"}
    else:
        team.refused(said, FABLE, "critic has to be another")


@pytest.mark.parametrize("name", ["claude-fable-5-2[1m]", "claude-opus-5-6[1m]", "nobody", ""])
@pytest.mark.parametrize("found", [True, False])
def test_what_a_model_can_be_named(team, name, found):
    give_up_at_once(team)
    if not found:
        team.opus.file.unlink()
    team.refused(team.begin("--session-model", name, good=False), "neither the list of models nor a seat")


def test_a_found_model_beats_a_named_one(team):
    team.refused(team.begin("--session-model", FABLE, good=False), FABLE, OPUS)
    for run, name in (("a", OPUS), ("b", "claude-opus-5-6-20261101")):
        team.begin("--session-model", name, run=run)
        assert session_of(team, run)["model_from"] == "found"


# ── TST-JK ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("tool", TOOLS)
def test_an_id_never_finds_another_session(team, tool):
    team.own(tool)
    give_up_at_once(team)
    team.opus.file.unlink()
    other = Session(team, tool, OWN[tool][0], sid="other1")
    for sid in ("*", "?", "[a-z]*", f"../{other.file.parent.name}/other1", str(other.file.with_suffix("")), "", "x" * 5000, "' OR '1'='1"):
        env = {**other.env, **marks(tool, sid)}
        team.refused(team.begin(good=False, env=env), "not known")


# ── TST-JL, the start ───────────────────────────────────────────────────────


@pytest.fixture
def gone():
    """The number of a process that has ended."""
    child = subprocess.Popen([sys.executable, "-c", ""])
    child.wait()
    return str(child.pid)


def test_a_plain_terminal_is_not_compared(team, gone):
    dead = {"claude": "CLAUDE_PID", "opencode": "OPENCODE_PID"}
    for run, env in {"terminal": NO_CLAUDE, **{tool: {**Session(team, tool, FABLE).env, dead[tool]: gone} for tool in dead}}.items():
        said = team.begin(run=run, env=env)
        assert session_of(team, run) == {"tool": None, "model": None, "model_from": None} and "no session was compared" in said.out
    team.refused(team.begin("--session-model", OPUS, good=False, env=NO_CLAUDE), "no session to name")
    team.settings({"ask": {"teams": {"x": {"critic": "fable"}}}})
    team.refused(team.begin("--team", "x", good=False, env=NO_CLAUDE), "--role main=SEAT")


def test_a_session_of_codex_with_its_own_model_as_author(team):
    session = Session(team, "codex", ASTRA)
    team.refused(team.begin(good=False, env=session.env), "Codex", "--role main=SEAT")
    team.begin("--role", "main=astra", env=session.env)
