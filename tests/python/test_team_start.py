"""`ww team start`: the table of a run and the check before it (walter-worker-swarm PRD-BM, PRD-BN; TST-JA to TST-JE, TST-JM, TST-JP)."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from pathlib import Path

import pytest

from team_world import ASTRA, FABLE, NO_CLAUDE, OPUS, THREE, Session, at_once
from ww.ask import _draft


def names(table):
    return {role: [seat["seat"] for seat in seats] for role, seats in table["roles"].items()}


# ── TST-JA ──────────────────────────────────────────────────────────────────


def test_the_team_of_a_run(team):
    team.settings({"ask": {"team": "claude-codex"}})
    file = str(team.project_settings(team.project, {"ask": {"team": "big-group"}}))
    for run, args, here, name, chosen_by in (
            ("r1", [], team.project, "big-group", file), ("r4", ["--team", "claude"], team.project, "claude", "command line"),
            ("r5", [], team.work, "claude-codex", str(team.settings_file))):
        team.begin(*args, run=run, cwd=here)
        table = json.loads((here / run / "team.json").read_text())
        assert (table["team"], table["chosen_by"]) == (name, chosen_by)
        shown = team.ww("team", "show", *args[1:], cwd=here).json
        assert {key: table[key] for key in shown} == shown
        assert (table["changed"], table["minutes"], table["texts"]) == ([], 20, 12) and table["started"].endswith("Z")
        assert table["session"] == {"tool": "claude", "model": OPUS, "model_from": "found"}
    team.settings({})
    team.begin(run="r6")
    assert (team.table("r6")["team"], team.table("r6")["chosen_by"]) == ("claude", "walter-worker")
    assert team.record() == []


def test_a_role_changed_for_one_run_only(team):
    team.begin("--team", "big-group", "--role", "critic=glm", "--role", "judge=astra,deepseek", run="r2")
    assert names(team.table("r2")) == {"main": ["opus"], "critic": ["glm"], "test-plan": ["glm", "deepseek", "astra"], "judge": ["astra", "deepseek"]}
    assert team.table("r2")["changed"] == ["critic", "judge"]
    team.begin("--team", "big-group", run="r3")
    assert names(team.table("r3"))["critic"] == ["astra"]


# ── TST-JB ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("args, word", [
    (["--team", "nobody"], "no team"), (["--role", "critic"], "ROLE=SEAT"), (["--role", "critic=glm,glm"], "different"), (["--role", "=glm"], "none for a team or a role"),
    (["--role", "x" * 41 + "=glm"], "none for a team or a role"), (["--role", "a\nb=glm"], "none for a team or a role"), (["--role", "critic=nobody"], "no seat"),
    (["--role", "critic=astra", "--role", "critic=glm"], "twice"),
    *[(["--texts", n], "--texts") for n in ("0", "101", "-1", "1.5", "abc")], *[(["--minutes", n], "--minutes") for n in ("0", "abc")],
])
def test_a_wrong_start_leaves_nothing(team, args, word):
    team.refused(team.begin(*args, good=False), word)


def state(path):
    if path.is_symlink() or path.is_file():
        return os.readlink(path) if path.is_symlink() else path.read_bytes()
    return oct(path.stat().st_mode), {p.name: state(p) for p in path.iterdir()}


@pytest.mark.parametrize("make", [
    lambda run: (run.mkdir(), run.chmod(0o755)), lambda run: (run.mkdir(mode=0o700), (run / "x").touch()), lambda run: run.write_text("x"),
    lambda run: run.symlink_to(run.parent), lambda run: run.symlink_to("nowhere"),
], ids=["an open folder", "a folder with a file", "a file", "a link", "a dead link"])
def test_what_is_in_the_place_of_a_run_stays(team, make):
    make(team.run)
    before = state(team.run)
    said = team.begin(good=False)
    assert said.code == 2 and "is there already" in said.err and state(team.run) == before and team.record(asked=None) == []


def test_a_run_needs_a_folder_above_it(team):
    team.refused(team.ww("team", "start"), "RUN")
    team.refused(team.begin(run="no/run", good=False), "no folder", run="no")
    (team.work / "locked").mkdir(mode=0o500)
    team.refused(team.begin(run="locked/run", good=False), "read-only", run="locked/run")


def test_a_second_start_names_ww_team_ask(team):
    team.begin()
    before = state(team.run)
    said = team.begin(good=False)
    assert said.code == 2 and "goes on with `ww team ask" in said.err and state(team.run) == before


@pytest.mark.parametrize("model", ["codex:gpt-6.3-astra@high", "deepseek/deepseek-v4-pro"])
def test_a_model_named_directly_is_refused(team, model):
    team.refused(team.begin("--role", f"critic={model}", good=False), model, "a name in the setting ask.seats")


# ── TST-JC, the start ───────────────────────────────────────────────────────


@pytest.fixture
def checkout(team):
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(team.work)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "q.md"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
    return lambda *args: subprocess.run([*git, *args], check=True, capture_output=True, text=True).stdout


def test_only_the_user_opens_a_run(team):
    before = os.umask(0)
    try:
        team.begin()
    finally:
        os.umask(before)
    assert team.run.stat().st_mode & 0o777 == 0o700


def test_git_never_sees_a_run(team, checkout):
    before = os.umask(0)
    try:
        team.begin("--team", "three")
        assert checkout("status", "--porcelain") == ""
        assert team.step("test-plan").code == 0 and checkout("status", "--porcelain") == ""
        team.blind("01-test-plan")
        assert checkout("status", "--porcelain") == ""
        team.reveal("A")
        assert checkout("status", "--porcelain") == ""
    finally:
        os.umask(before)
    assert team.run.stat().st_mode & 0o777 == 0o700 and (team.run / "blind-1").stat().st_mode & 0o777 == 0o700
    checkout("add", "-A")
    assert checkout("diff", "--cached", "--name-only") == ""


# ── TST-JD ──────────────────────────────────────────────────────────────────

ROWS = [("main", "opus, fable", "--role main=SEAT"), ("opus", "one model", OPUS), ("not known", "--session-model"),
        ("Claude Code", FABLE, OPUS, "--role main=SEAT", "another team"), ("astra: ", "switched off", "glm: ", "no login", "deepseek: ", "no such model")]


def spoil(team, row):
    """Make this row of the table wrong, and give the options that belong to it."""
    if row == 2:
        team.opus.file.unlink()
        team.patch.setattr("ww.analytics.model_now.LATEST", 0)
    elif row == 3:
        team.opus.file.unlink(missing_ok=True)
        Session(team, "claude", FABLE)
    elif row == 4:
        team.plan("opencode", login=["deepseek"])
        team.settings({"ask": {"off": [ASTRA], "seats": {"deepseek": "opencode:deepseek/none"}, "teams": {"three": THREE}}})
    return {0: ["--role", "main=opus,fable"], 1: ["--role", "critic=opus"]}.get(row, [])


@pytest.mark.parametrize("row", range(5))
def test_each_point_has_its_message(team, row):
    args = spoil(team, row)
    if row == 3:
        args = ["--role", "critic=glm"]
    team.refused(team.begin("--team", "three", *args, good=False), *ROWS[row])


def test_a_session_of_another_tool_names_both(team):
    team.refused(team.begin(good=False, env=Session(team, "codex", ASTRA).env), "Codex", ASTRA, "Claude Code", OPUS, "--role main=SEAT")


def test_a_team_without_main_names_the_way_out(team):
    team.settings({"ask": {"teams": {"x": {"critic": "fable"}}}})
    team.refused(team.begin("--team", "x", good=False), "no main", "--role main=SEAT")


@pytest.mark.parametrize("first", range(5))
def test_the_first_wrong_point_ends_the_command(team, first):
    args = [part for row in range(4, first - 1, -1) for part in spoil(team, row)]
    said = team.begin("--team", "three", *args, good=False)
    team.refused(said, *ROWS[first])
    for later in ("one model", "not known", "another team", "glm: ")[first:]:
        assert later not in said.err


# ── TST-JE ──────────────────────────────────────────────────────────────────

ONE = [("claude:claude-opus-5-6@low", True), ("claude:claude-opus-5-6-20261101", True), ("opencode:openrouter/anthropic/claude-opus-5.6", True),
       ("claude:claude-opus-5-5", False), ("claude:claude-fable-5-2", False)]


@pytest.mark.parametrize("critic, same", ONE, ids=[c for c, _ in ONE])
def test_what_counts_as_one_model(team, critic, same):
    from ww import seats

    model = seats.read(critic).model
    team.settings({"ask": {"seats": {"other": critic}}})
    for given in ("critic=other", "critic=glm,other"):
        said = team.begin("--role", given, "--role", "test-plan=fable", good=False)
        assert ("one model" in said.err and "other" in said.err) == same and "No such command" not in said.err
    team.opus.says(model)
    said = team.begin("--role", "critic=glm", run="as-session", good=False)
    assert (said.code == 0) == same, said.err
    assert same or model in said.err


# ── TST-JM ──────────────────────────────────────────────────────────────────


def test_a_team_without_main_or_critic(team):
    team.settings({"ask": {"teams": {"c": {"critic": "fable"}, "w": {"writer": "fable"}, "m": {"main": "opus"}}}})
    for model in (FABLE, OPUS):
        team.opus.says(model)
        for name in "cw":
            team.refused(team.begin("--team", name, good=False), "--role main=SEAT")
        said = team.begin("--team", "c", "--role", "main=opus", good=False)
        assert (said.code == 0) == (model == OPUS)
    team.begin("--team", "m", run="only-main")


def test_main_is_not_checked_and_a_third_seat_is(team):
    team.settings({"ask": {"off": [OPUS], "teams": {"three": THREE}}})
    team.begin("--team", "claude", run="main-off")
    team.settings({"ask": {"off": ["deepseek"], "teams": {"three": THREE}}})
    said = team.begin("--team", "three", good=False)
    team.refused(said, "deepseek: ", "switched off")
    assert "glm" not in said.err and "astra" not in said.err


def test_the_output_says_what_was_compared(team):
    line = lambda said: next(line for line in said.out.splitlines() if line.startswith("Compared:"))  # noqa: E731
    with_critic = line(team.begin("--team", "claude", run="a"))
    assert "the model of the session with main and critic" in with_critic and "main with critic" in with_critic
    team.settings({"ask": {"teams": {"m": {"main": "opus", "writer": "glm"}}}})
    without = line(team.begin("--team", "m", run="b"))
    assert "the model of the session with main" in without and "no role critic" in without


# ── TST-JP ──────────────────────────────────────────────────────────────────


def after(call, seconds, number):
    time.sleep(seconds)
    call.send_signal(number)
    return call.communicate(timeout=30)


@pytest.mark.parametrize("when", ["waiting", "checking"])
def test_ctrl_c_leaves_no_run(team, when):
    if when == "checking":
        team.plan("claude", hang="auth", hang_do="open(sys.argv[0] + '.asked', 'w')")
        begun = team.bin / "claude.asked"
    call = team.start("team", "start", "run", patches={"ww.analytics.model_now.SOONEST": 30, "ww.analytics.model_now.LATEST": 30} if when == "waiting" else {})
    if when == "checking":
        until = time.time() + 20
        while not begun.exists() and time.time() < until:
            time.sleep(0.02)
        assert begun.exists()
    after(call, 1.5 if when == "waiting" else 0, signal.SIGINT)
    assert call.returncode == 130 and not team.run.exists()


def test_a_killed_start_leaves_no_half_run(team):
    def timed(n):
        began = time.monotonic()
        assert team.run_of("team", "start", f"timed{n}").code == 0
        return time.monotonic() - began

    def killed(n):
        """Whether a start that got KILL after so long had made the run."""
        name, call = f"r{n}", team.start("team", "start", f"r{n}")
        if n == last:  # surely after the start ended, so that one run is made however busy the machine is
            call.wait(timeout=60)
        after(call, whole * n / 48, signal.SIGKILL)
        made = (team.work / name / "team.json").exists()
        step = team.run_of("team", "ask", "critic", "--run", name, "--input", "q.md")
        assert step.code == 0 if made else step.code == 2 and "is no run" in step.err
        again = team.run_of("team", "start", name)
        assert team.table(name)["roles"]["main"] and ("goes on with `ww team ask" in again.err if made else again.code == 0)
        return made

    whole, last = max(at_once(timed, range(8))), 49  # as many at once as below, because that takes longer than one alone
    made = at_once(killed, range(last + 1))
    assert made[0] is False and made[last] is True  # KILL before the program runs, and after it ended


@pytest.mark.parametrize("left", [[], [".gitignore"], [".gitignore", _draft(Path(), "team.json").name], [_draft(Path(), ".gitignore").name]],
                         ids=["nothing", "gitignore", "a draft", "the first draft"])
def test_the_folder_of_a_killed_start_is_used_again(team, left):
    def make(name, mode=0o700):
        run = team.work / name
        run.mkdir()
        for file in left:
            (run / file).write_text("*\n" if file == ".gitignore" else '{"te')
        run.chmod(mode)
        return run

    make("run")
    team.begin()
    more = make("more")
    (more / "note.md").write_text("mine")
    others = make("others", 0o755)
    for run in (more, others):
        before = state(run)
        said = team.begin(run=run.name, good=False)
        assert said.code == 2 and "is there already" in said.err and state(run) == before


def test_a_start_that_cannot_write_leaves_nothing(team):
    from ww import ask

    save = ask.save_answer

    def full(folder, name, text):
        if name == "team.json":
            raise OSError(28, "No space left on device")
        save(folder, name, text)

    team.patch.setattr("ww.team_run.save_answer", full, raising=False)
    team.refused(team.begin(good=False), "No space left")


def test_a_plain_terminal_that_starts_a_run(team):
    team.begin(env=NO_CLAUDE)
    assert team.table()["session"] == {"tool": None, "model": None, "model_from": None}
