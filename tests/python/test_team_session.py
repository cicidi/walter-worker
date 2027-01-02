"""The model of the session, and its comparison with the table (walter-worker-swarm PRD-BN; TST-JF to TST-JL, TST-JV, TST-JW)."""
from __future__ import annotations

import functools
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from ask_world import LEVELS, real_list
from ask_world import model as listed_model
from ww.analytics.model_now import LATEST, SOONEST
from team_world import ASTRA, FABLE, IDS, NO_CLAUDE, OPUS, OWN, RESULT, Session, answer, marks, user

TOOLS = ("claude", "codex", "opencode")
PLACE = {"claude": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME", "opencode": "XDG_DATA_HOME"}
DATABASE = ".ww/analytics/analytics.db"


def session_of(team, run="run"):
    return team.table(run)["session"]


def waits(team):
    """The wait for the running answer, five times as short as it is."""
    team.patch.setattr("ww.analytics.model_now.SOONEST", SOONEST / 5)
    team.patch.setattr("ww.analytics.model_now.LATEST", LATEST / 5)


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
    waits(team)
    team.opus.add(line)
    began = time.monotonic()
    team.begin()
    assert session_of(team)["model"] == OPUS and time.monotonic() - began < 1.5


def test_a_synthetic_line_alone_is_no_answer(team):
    give_up_at_once(team)
    team.opus.add(user(), answer("<synthetic>"))
    team.refused(team.begin(good=False), "not known", "--session-model")


# ── TST-JH, the start ───────────────────────────────────────────────────────


def test_how_long_it_waits():
    assert (SOONEST, LATEST) == (1, 10)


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
def test_a_line_that_comes_a_little_late(team, before, after):
    waits(team)
    team.opus.says(before)
    said, took = late(team, (0.1, [answer(after)]))
    assert (said.code == 0) == (after == OPUS) and after in said.out + said.err and took >= 0.2


@pytest.mark.parametrize("before, after", [(OPUS, FABLE), (FABLE, OPUS)])
def test_a_line_that_comes_very_late_behind_a_new_message(team, before, after):
    waits(team)
    team.opus.says(before)
    said, took = late(team, (0.1, [user()]), (0.6, [answer(after)]))
    assert (said.code == 0) == (after == OPUS) and after in said.out + said.err and 0.6 <= took < 1.8


def test_it_gives_up_in_the_end(team):
    waits(team)
    team.opus.add(user())
    said, took = late(team, (2.5, [answer(OPUS)]))
    team.refused(said, "not known", "--session-model")
    assert 2 <= took <= 2.5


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
    team.patch.setattr("ww.analytics.model_now.sqlite3.connect", functools.partial(sqlite3.connect, timeout=0.3))  # and not five seconds
    held.execute("BEGIN EXCLUSIVE")
    try:
        began = time.monotonic()
        team.refused(team.begin(good=False, env=session.env), "not known", "locked")
        assert time.monotonic() - began < 2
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


# ── the same at a step: TST-JF, TST-JH, TST-JJ, TST-JL ──────────────────────


def of_step(team, step, run="run"):
    return json.loads((team.work / run / step / "session.json").read_text())


@pytest.mark.parametrize("tool", TOOLS)
def test_a_step_keeps_what_was_compared(team, tool):
    team.own(tool)
    session = Session(team, tool, OWN[tool][0])
    team.begin(env=session.env)
    assert team.step("critic", env=session.env).code == 0
    assert of_step(team, "01-critic") == {"tool": tool, "model": OWN[tool][0], "model_from": "found"}


@pytest.mark.parametrize("before, after, seconds", [(OPUS, FABLE, 0.1), (FABLE, OPUS, 0.1), (OPUS, FABLE, 0.6)])
def test_a_line_that_comes_late_at_a_step(team, before, after, seconds):
    team.begin()
    waits(team)
    team.opus.says(before)
    if seconds > 0.2:
        team.opus.add(user())
    timer = threading.Timer(seconds, team.opus.add, [answer(after)])
    timer.start()
    said = team.step("critic")
    timer.join()
    assert (said.code == 0) == (after == OPUS) and after in said.err + json.dumps(of_step(team, "01-critic") if not said.code else "")


@pytest.mark.parametrize("tool", TOOLS)
def test_an_unknown_model_stops_a_step(team, tool):
    team.own(tool)
    author, critic = OWN[tool]
    session = Session(team, tool, author)
    team.begin(env=session.env)
    give_up_at_once(team)
    session.file.unlink()
    said = team.step("critic", env=session.env)
    assert said.code == 2 and "not known" in said.err and "--session-model" in said.err and team.steps() == []
    assert critic in team.step("critic", "--session-model", critic, env=session.env).err
    assert team.step("critic", "--session-model", author, env=session.env).code == 0
    assert of_step(team, "01-critic") == {"tool": tool, "model": author, "model_from": "named"}
    said = team.step("critic", "--session-model", author, file=team.write("n.md", "Another"), env=session.env)
    assert said.code == 0 and "named by the session, not found" in said.out.splitlines()[2], said.out


@pytest.mark.parametrize("tool", ["codex", "opencode"])
def test_the_newest_turn_without_a_model_is_not_known(team, tool):
    """The newest turn counts alone: one that names no model does not take the model of the turn before."""
    team.own(tool)
    session = Session(team, tool, OWN[tool][0])
    team.begin(env=session.env)
    session.says(None)
    said = team.step("critic", env=session.env)
    assert said.code == 2 and "not known" in said.err and "--session-model" in said.err and team.steps() == [], said.out + said.err


def test_a_step_from_a_plain_terminal(team):
    team.begin()
    said = team.step("critic", env=NO_CLAUDE)
    assert said.code == 0 and "no session was compared" in said.out.splitlines()[2], said.out
    assert of_step(team, "01-critic") == {"tool": None, "model": None, "model_from": None}


# ── TST-JV ──────────────────────────────────────────────────────────────────


@pytest.fixture
def begun(team):
    """A run of `three` whose author, a session of Opus, has made one step."""
    team.begin("--team", "three")
    assert team.step("critic").code == 0
    team.write("q.md", "Another question")
    team.world.forget()
    return team


@pytest.mark.parametrize("state", ["new", "stored as the author", "a late line", "no file", "named as the author", "no id"])
def test_the_critics_model_cannot_go_on_with_a_run(begun, state):
    fable = Session(begun, "claude", OPUS if state == "a late line" else FABLE, sid="fable-session")
    env, args = fable.env, []
    if state == "stored as the author":
        stored(begun, fable, OPUS)
    elif state == "no file":
        fable.file.unlink()
    elif state == "named as the author":
        args = ["--session-model", OPUS]
    elif state == "no id":
        env = {**env, "CLAUDE_CODE_SESSION_ID": None}
    if state in ("no file", "no id"):
        give_up_at_once(begun)
    for role in ("critic", "test-plan"):
        if state == "a late line":
            waits(begun)
            fable.says(OPUS)
            threading.Timer(0.1, fable.add, [answer(FABLE)]).start()
        said = begun.step(role, *args, env=env)
        assert said.code == 2 and "No such command" not in said.err
        if state in ("no file", "no id"):
            assert "--session-model" in said.err
        else:
            assert FABLE in said.err and "--role" not in said.err and (args or "new run" in said.err)
    assert begun.record(asked=None) == [] and begun.steps() == ["01-critic"]


def test_another_session_of_the_author_goes_on(begun):
    said = begun.step("critic", env=Session(begun, "codex", ASTRA).env)
    assert said.code == 2 and "Codex" in said.err and "new run" in said.err and begun.record(asked=None) == []
    assert begun.step("critic", env=Session(begun, "claude", OPUS, sid="other-opus").env).code == 0
    assert begun.steps() == ["01-critic", "02-critic"]


# ── TST-JW ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("tool", TOOLS)
def test_the_model_is_compared_at_each_step(team, tool):
    team.own(tool)
    author, critic = OWN[tool]
    session = Session(team, tool, author)
    team.begin(env=session.env)
    table = (team.run / "team.json").read_bytes()
    for n, model in enumerate((author, critic, "a-third-model", author)):
        session.says(model)
        said = team.step("critic", file=team.write("t.md", f"text {n}"), env=session.env)
        assert (said.code == 0) == (model == author) and (said.code == 0 or model in said.err)
    assert team.steps() == ["01-critic", "02-critic"] and (team.run / "team.json").read_bytes() == table
    assert all(of_step(team, step)["model"] == author for step in team.steps())


def test_a_named_model_is_named_at_each_step(team):
    give_up_at_once(team)
    team.opus.file.unlink()
    team.begin("--session-model", OPUS)
    said = team.step("critic")
    assert said.code == 2 and "--session-model" in said.err and team.steps() == []


# ── TST-LP ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("tool", TOOLS)
def test_who_may_copy_and_choose(team, tool, gone):
    team.own(tool)
    author, critic = OWN[tool]
    writers = {"claude": ["fable", "opus2"], "codex": ["luna", "astra2"], "opencode": ["deepseek", "glm2"]}[tool]
    copies = {"opus2": "claude:claude-haiku-5@low", "astra2": "codex:gpt-6-nova@low", "glm2": "opencode:deepseek/deepseek-v4-flash@low"}
    settings = json.loads(team.settings_file.read_text())
    settings["ask"]["seats"] = {**settings["ask"]["seats"], **copies}
    settings["ask"]["teams"]["own"]["test-plan"] = writers
    team.settings(settings)
    listed = real_list()
    for provider, name in (("anthropic", "claude-haiku-5"), ("openai", "gpt-6-nova"), ("deepseek", "deepseek-v4-flash")):
        listed[provider]["models"][name] = listed_model("x", "2026-12-01")
    team.models(listed, days=1)
    team.plan("codex", models={**team.plans["codex"]["models"], "gpt-6-nova": LEVELS})
    team.plan("opencode", models={**team.plans["opencode"]["models"], "deepseek/deepseek-v4-flash": LEVELS})
    session = Session(team, tool, author)
    team.begin(env=session.env)
    assert team.step("test-plan", env=session.env).code == 0, team.by_seat("01-test-plan")
    writer = {"claude": "claude-haiku-5", "codex": "gpt-6-nova", "opencode": "deepseek/deepseek-v4-flash"}[tool]
    unknown = Session(team, tool, sid="nobody-knows")  # a session without any answer
    give_up_at_once(team)
    late = Session(team, tool, critic, sid="late")  # its stored answer came from the author's model, its running one from the critic's
    stored(team, late, author)
    terminal = {**NO_CLAUDE, **({"OPENCODE": None, "OPENCODE_PID": None, "WW_OPENCODE_SESSION": None} if tool == "opencode" else {})}
    terminal = {**terminal, "CODEX_SESSION_ID": None, "CODEX_THREAD_ID": None, "CODEX_TOOL_CALL_ID": None}
    cases = [("author", session.env, [], True), ("critic", Session(team, tool, critic, sid="critic").env, [], False),
             ("a writer", Session(team, tool, writer, sid="writer").env, [], False),
             ("unknown", unknown.env, [], False), ("unknown, named", unknown.env, ["--session-model", author], True), ("terminal", terminal, [], True)]
    cases.insert(2, ("late", late.env, [], False))
    for name, env, args, good in cases:
        said = team.world.ww("team", "blind", "run/01-test-plan", *args, env=env)
        assert (said.code == 0) == good, (name, said.err)
        if good:
            assert team.key()["session"]["model_from"] in ("found", "named", None)
            shutil.rmtree(team.run / "blind-1")
            (team.run / "blind-1.json").unlink()
    team.blind("01-test-plan", env=session.env)
    for name, env, args, good in cases:
        said = team.world.ww("team", "reveal", "run/blind-1", "--chosen", "A", *args, env=env)
        assert (said.code == 0) == good, (name, said.err)
        if not good:
            assert not any(seat in said.out for seat in writers) and (good or not (team.run / "blind-1.chosen.json").exists())
        else:
            (team.run / "blind-1.chosen.json").unlink()


def test_nobody_judges_their_own_answer(team):
    team.settings({"ask": {"teams": {"mixed": {"main": "opus", "critic": "fable", "test-plan": ["opus", "astra"]}}}})
    team.begin("--team", "mixed")
    assert team.step("test-plan").code == 0
    said = team.blind("01-test-plan", good=False)
    assert said.code == 2 and "opus" in said.err and "owner can read" in said.err and not (team.run / "blind-1").exists()
    team.blind("01-test-plan", env=NO_CLAUDE)
    assert team.key()["session"] == {"tool": None, "model": None, "model_from": None}
    said = team.reveal("A", good=False)
    assert said.code == 2 and "opus" in said.err and not (team.run / "blind-1.chosen.json").exists()
    team.reveal("A", env=NO_CLAUDE)
    assert json.loads((team.run / "blind-1.chosen.json").read_text())["session"]["tool"] is None
