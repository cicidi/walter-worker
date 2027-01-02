"""Several seats at once, how a seat fails, and what is left running (walter-worker-swarm PRD-AN; TST-BJ to TST-BL)."""
from __future__ import annotations

import json
import os
import pty
import signal
import time

import pytest

from ww import ask, ask_run, ask_tool

TOOLS = {"claude": "opus", "codex": "astra", "opencode": "deepseek"}


def seats_of(world, out="out"):
    return {seat["seat"]: seat for seat in world.facts(out)["seats"]}


# ── TST-BJ ──────────────────────────────────────────────────────────────────


def wait_for(world, *others):
    """The stand-in answers only when these have the text too."""
    logs = [str(world.bin / f"{tool}.log") for tool in others]
    return {"do": f"until = time.time() + 20\nwhile time.time() < until and not all(os.path.exists(f) and '\"asking\": true' in open(f).read() "
                  f"for f in {logs!r}): time.sleep(0.02)\nif time.time() > until: sys.exit(7)"}


def test_all_seats_are_asked_at_the_same_time(world):
    world.replies(**{tool: wait_for(world, *TOOLS) for tool in TOOLS})
    said = world.ask(*TOOLS.values())
    assert said.code == 0 and sorted(p.name for p in (world.work / "out").iterdir()) == ["astra.md", "deepseek.md", "facts.json", "opus.md"]


def test_a_seat_that_fails_the_check_stops_no_other(world):
    world.plan("opencode", login=[])
    world.replies(**{tool: wait_for(world, "claude", "codex") for tool in ("claude", "codex")})
    call = world.start("ask", *TOOLS.values(), "--input", "q.md", "--out", "out")
    first = call.stdout.readline()
    said = first + call.communicate(timeout=30)[0]
    assert first.startswith("deepseek: not asked, ") and "no login" in first and len(said.splitlines()) == 3
    assert call.returncode == 1 and world.record("opencode") == []
    assert sorted(p.name for p in (world.work / "out").iterdir()) == ["astra.md", "facts.json", "opus.md"]


def test_a_seat_that_fails_the_check_is_named_before_any_text_is_sent(world, monkeypatch):
    lines = []
    monkeypatch.setattr("ww.cli_ask._say", lambda line: lines.append((line.partition(":")[0], len(world.record()))))
    world.plan("opencode", login=[])
    assert world.ask(*TOOLS.values()).code == 1
    assert lines[0] == ("deepseek", 0) and {name for name, _ in lines[1:]} == {"opus", "astra"} and len(world.record()) == 2


def test_a_seat_that_fails_later_is_not_tried_again(world):
    world.plan("opencode", reply={"error": "Insufficient balance"})
    said = world.ask(*TOOLS.values())
    assert said.code == 1 and len(world.record("opencode")) == 1
    assert "Insufficient balance" in seats_of(world)["deepseek"]["reason"]
    assert sorted(p.name for p in (world.work / "out").iterdir()) == ["astra.md", "facts.json", "opus.md"]


def test_a_call_of_only_broken_seats_leaves_nothing(world):
    world.plan("claude", login=False)
    world.plan("codex", login=False)
    world.plan("opencode", login=[])
    said = world.ask(*TOOLS.values())
    assert said.code == 2 and world.record() == [] and not (world.work / "out").exists()
    assert [line.split(":")[0] for line in said.out.splitlines()] == list(TOOLS.values())


# ── TST-BK ──────────────────────────────────────────────────────────────────

FAILURES = {
    "refused login": ({"pieces": [], "error": "Invalid API key"}, ["Invalid API key"]),
    "full account": ({"error": "You have hit your usage limit"}, ["You have hit your usage limit"]),
    "no answer": ({"pieces": []}, ["empty", "code 0"]),
    "only spaces": ({"pieces": [" \n", "\t\n"]}, ["empty", "code 0"]),
    "code 3": ({"pieces": ["good text"], "code": 3}, ["code 3"]),
    "no end": ({"pieces": ["good text"], "end": False}, ["code 0"]),
    "cut off": ({"pieces": ["a part"], "cut": True}, ["not complete"]),
    "error last": ({"pieces": ["good text"], "error": "stream closed"}, ["stream closed"]),
}


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("what", FAILURES)
def test_each_way_a_seat_fails(world, tool, what):
    reply, words = FAILURES[what]
    world.plan(tool, reply=reply)
    said, seat = world.ask(TOOLS[tool]), seats_of(world)[TOOLS[tool]]
    assert said.code == 1 and seat["ok"] is False and seat["file"] is None
    assert all(word in seat["reason"] for word in words), seat["reason"]
    assert sorted(p.name for p in (world.work / "out").iterdir()) == ["facts.json"]


@pytest.mark.parametrize("parts", [["claude-fable-5-2", "claude-opus-5-6"], ["claude-opus-5-6", "claude-fable-5-2"]])
def test_an_answer_of_which_a_part_is_of_another_model(world, parts):
    """Claude Code names the model at each part; not only the last one counts."""
    world.plan("claude", reply={"pieces": ["one", "two"], "models": parts})
    assert world.ask("opus").code == 1
    assert "claude-fable-5-2" in seats_of(world)["opus"]["reason"] and not (world.work / "out/opus.md").exists()


@pytest.mark.parametrize("tool", TOOLS)
def test_a_program_that_is_gone_after_the_check(world, tool, monkeypatch):
    real = ask_tool.Tool.ask

    def gone(self, *args):
        self.program.unlink()
        return real(self, *args)

    monkeypatch.setattr(ask_tool.Tool, "ask", gone)
    assert world.ask(TOOLS[tool]).code == 1
    assert "No such file" in seats_of(world)[TOOLS[tool]]["reason"]


@pytest.mark.parametrize("tool", TOOLS)
def test_an_error_that_the_tool_gets_over_and_an_answer_in_pieces(world, tool):
    world.plan(tool, reply={"over": "connection reset", "pieces": ["one, ", "two, ", "three\n"]})
    assert world.ask(TOOLS[tool]).code == 0
    assert (world.work / f"out/{TOOLS[tool]}.md").read_text() == "one, two, three\n"
    assert seats_of(world)[TOOLS[tool]]["ok"] is True


# ── TST-BL ──────────────────────────────────────────────────────────────────

#: Starts a child that ignores TERM, which starts one in a session of its own; each writes its number.
STUBBORN = """
import subprocess
inner = "import os,signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); open({file!r} + str(os.getpid()), 'w').close(); time.sleep(600)"
outer = "import subprocess,sys;" + inner.replace("time.sleep(600)", "subprocess.Popen([sys.executable, '-S', '-c', sys.argv[1]], start_new_session=True); time.sleep(600)")
subprocess.Popen([sys.executable, "-S", "-c", outer, inner])
open({file!r} + str(os.getpid()), "w").close()
time.sleep(600)
"""


def running(world):
    """The processes that wrote their number and are still there after a moment."""
    until = time.time() + 5
    while (left := [int(p.name) for p in (world.top / "pids").iterdir() if alive(int(p.name))]) and time.time() < until:
        time.sleep(0.02)
    return left


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


@pytest.fixture
def stubborn(world):
    (world.top / "pids").mkdir()
    yield STUBBORN.format(file=str(world.top / "pids") + "/")
    for pid in running(world):
        os.kill(pid, signal.SIGKILL)
        pytest.fail(f"the process {pid} was left running")


def wait_until(what, seconds=20):
    until = time.time() + seconds
    while not what():
        assert time.time() < until, "it did not come to that"
        time.sleep(0.02)


@pytest.mark.parametrize("args, minute, minutes", [([], 0.15, 20), (["--minutes", "1"], 2.5, 1)])
def test_a_time_limit_leaves_nothing_running(world, stubborn, monkeypatch, args, minute, minutes):
    monkeypatch.setattr(ask_tool, "MINUTE", minute)
    world.plan("codex", reply={"do": stubborn})
    assert world.ask("opus", "astra", *args).code == 1
    seat = seats_of(world)["astra"]
    assert f"{minutes} minute" in seat["reason"] and "stopped" in seat["reason"] and seat["seconds"] in (2, 3, 4)
    assert (world.work / "out/opus.md").read_text() == "OK" and len(list((world.top / "pids").iterdir())) == 3
    assert running(world) == []


@pytest.mark.parametrize("minutes", ["0", "1441", "99999999999999999999"])
def test_a_time_limit_that_makes_no_sense(world, minutes):
    said = world.ask("opus", "--minutes", minutes)
    assert said.code == 2 and "--minutes" in said.err and "1440" in said.err and world.record("claude", asked=None) == []


#: Starts a helper that keeps the output open, in the group of the tool or in a session of its own, and lets the tool end.
LEFT_BEHIND = """
import subprocess
subprocess.Popen([sys.executable, "-S", "-c", "import os,time; open({file!r} + str(os.getpid()), 'w').close(); time.sleep(600)"], start_new_session={own})
until = time.time() + 20
while not os.listdir({file!r}) and time.time() < until: time.sleep(0.02)
"""


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("own", [False, True])
def test_a_program_that_is_left_behind_costs_no_answer_and_is_ended(world, stubborn, monkeypatch, tool, own):
    monkeypatch.setattr(ask_tool, "MINUTE", 10)
    world.plan(tool, reply={"do": LEFT_BEHIND.format(file=str(world.top / "pids") + "/", own=own)})
    started = time.monotonic()
    assert world.ask(TOOLS[tool], "--minutes", "1").code == 0, seats_of(world)
    assert time.monotonic() - started < 9 and (world.work / f"out/{TOOLS[tool]}.md").read_text() == "OK"
    assert len(list((world.top / "pids").iterdir())) == 1 and running(world) == []


def test_a_question_of_the_check_leaves_nothing_behind_either(world, stubborn):
    left = LEFT_BEHIND.format(file=str(world.top / "pids") + "/", own=True)
    world.plan("codex", hang="login status", hang_do=left + "end('Logged in', 0, sys.stderr)")
    assert world.ask("astra").code == 0
    assert len(list((world.top / "pids").iterdir())) == 1 and running(world) == []


def test_a_question_of_the_check_has_a_time_limit_too(world, stubborn, monkeypatch):
    monkeypatch.setattr(ask_tool, "CHECK_SECONDS", 2)
    world.plan("codex", hang="login status", hang_do=stubborn)
    said = world.ask("opus", "astra")
    assert said.code == 1 and "did not answer within 2 seconds" in seats_of(world)["astra"]["reason"] and world.record("codex") == []
    assert (world.work / "out/opus.md").exists() and running(world) == []
    monkeypatch.undo()
    assert ask_tool.CHECK_SECONDS == 60 and ask_tool.MINUTE == 60


@pytest.mark.parametrize("how", ["ctrl-c", "term", "terminal"])
@pytest.mark.parametrize("when", ["check", "asking", "--check"])
def test_a_call_that_is_ended_from_outside_leaves_nothing_running(world, stubborn, how, when):
    if when == "asking":
        world.plan("codex", reply={"do": stubborn})
    else:
        world.plan("codex", hang="login status", hang_do=stubborn)
    args = ["ask", "opus", "astra", "--input", "q.md", "--out", "out", *(["--check"] if when == "--check" else [])]
    if how == "terminal":
        leader, follower = pty.openpty()

        def own_terminal():
            os.setsid()
            import fcntl
            import termios

            fcntl.ioctl(follower, termios.TIOCSCTTY, 0)

        call = world.start(*args, preexec_fn=own_terminal, pass_fds=[follower])
        os.close(follower)
    else:
        call = world.start(*args)
    wait_until(lambda: len(list((world.top / "pids").iterdir())) == 3)
    if when == "asking":
        wait_until((world.work / "out/opus.md").exists)
    if how == "terminal":
        os.close(leader)
    else:
        call.send_signal({"ctrl-c": signal.SIGINT, "term": signal.SIGTERM}[how])
    out, err = call.communicate(timeout=20)
    assert call.returncode == 130, err
    assert "Traceback" not in err and running(world) == []
    if when != "asking":
        assert not (world.work / "out").exists()
        return
    facts = json.loads((world.work / "out/facts.json").read_text())
    opus, astra = facts["seats"]
    assert facts["ended"] and opus["ok"] and (world.work / "out/opus.md").read_text() == "OK"
    assert astra["ok"] is False and "stopped" in astra["reason"] and astra["file"] is None
    assert list(world.tmp.iterdir()) == []


def test_a_second_signal_while_cleaning_up_changes_nothing(world):
    with pytest.raises(ask_run.Ended), ask_run.ended_from_outside():
        try:
            os.kill(os.getpid(), signal.SIGTERM)
        except ask_run.Ended:
            os.kill(os.getpid(), signal.SIGTERM)
            os.kill(os.getpid(), signal.SIGINT)
            raise
    assert signal.getsignal(signal.SIGTERM) == signal.SIG_DFL


def with_a_signal(real, before=False):
    def then(*args, **more):
        if before:
            os.kill(os.getpid(), signal.SIGTERM)
        result = real(*args, **more)
        os.kill(os.getpid(), signal.SIGTERM)
        return result
    return then


@pytest.mark.parametrize("where", ["the folder is taken", "a line is printed", "the facts are written", "after the facts"])
def test_the_facts_are_complete_wherever_the_signal_comes(world, monkeypatch, where):
    """From the moment that facts.json is there it gets its `ended`, and a seat without an answer its reason."""
    world.plan("opencode", login=[])
    if where == "the folder is taken":
        monkeypatch.setattr(ask.os, "link", with_a_signal(os.link))
    elif where == "a line is printed":
        monkeypatch.setattr("ww.cli_ask._say", with_a_signal(lambda line: None))
    elif where == "the facts are written":
        monkeypatch.setattr(ask.os, "replace", with_a_signal(os.replace, before=True))
    else:
        monkeypatch.setattr(ask, "replace_facts", with_a_signal(ask.replace_facts))
    assert world.ask("opus", "deepseek").code == 130
    monkeypatch.undo()
    facts = json.loads((world.work / "out/facts.json").read_text())
    assert facts["ended"] and all(seat["ok"] is not None and (seat["ok"] or seat["reason"]) for seat in facts["seats"])
    assert sorted(p.name for p in (world.work / "out").iterdir()) == sorted(["facts.json", *[s["file"] for s in facts["seats"] if s["ok"]]])


def test_a_signal_while_another_call_has_the_folder_leaves_its_facts_alone(world, monkeypatch):
    def taken(*args, **how):
        (world.work / "out/facts.json").write_text('{"pid": 1}')
        os.kill(os.getpid(), signal.SIGTERM)
        raise FileExistsError

    monkeypatch.setattr(ask.os, "link", taken)
    assert world.ask("opus").code == 130 and world.facts() == {"pid": 1}


def test_an_output_that_nobody_reads_any_more_costs_no_answer(world):
    world.plan("opencode", login=[])
    call = world.start("ask", "opus", "deepseek", "astra", "--input", "q.md", "--out", "out")
    call.stdout.close()
    err = call.stderr.read()
    call.wait(timeout=30)
    assert "Traceback" not in err and world.facts()["ended"]
    assert [seat["ok"] for seat in world.facts()["seats"]] == [True, False, True]


def test_a_signal_right_after_a_program_was_started(world, monkeypatch):
    """The program is ended too, although its number was not yet written down."""
    real, started = ask_run.subprocess.Popen, []

    def then_a_signal(*args, **more):
        child = real(*args, **more)
        if args[0][0] == "/bin/sleep":
            started.append(child)
            os.kill(os.getpid(), signal.SIGTERM)
        return child

    monkeypatch.setattr(ask_run.subprocess, "Popen", then_a_signal)
    try:
        with pytest.raises(ask_run.Ended), ask_run.ended_from_outside():
            ask_run.Programs().run(["/bin/sleep", "600"], dict(os.environ), world.top, 30)
        assert started[0].wait(timeout=5) == -signal.SIGKILL
    finally:
        started[0].kill()


def test_a_signal_while_the_seats_are_being_started(world, stubborn, monkeypatch):
    """The places of the text are printed after the folder is taken and before the first answer; here the signal comes there, and at the first line."""
    from ww import ask

    world.plan("codex", reply={"do": stubborn})
    for n, name in enumerate(("say_places", "_send")):
        real = getattr(ask.Call, name)

        def then_a_signal(self, *args, real=real, name=name):
            if name == "say_places":
                os.kill(os.getpid(), signal.SIGTERM)
            say, self.out = self.out, lambda line: (say(line), os.kill(os.getpid(), signal.SIGTERM))
            return real(self, *args)

        monkeypatch.setattr(ask.Call, name, then_a_signal)
        started = time.monotonic()
        assert world.ask("opus", "astra", out=f"out{n}").code == 130
        assert time.monotonic() - started < 20
        facts = world.facts(f"out{n}")
        assert facts["ended"] and all(s["ok"] is not None for s in facts["seats"]) and "stopped" in facts["seats"][1]["reason"]
        monkeypatch.setattr(ask.Call, name, real)
    assert running(world) == []
