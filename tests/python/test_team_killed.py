"""A step that is stopped or killed, and two at once (walter-worker-swarm PRD-BP; TST-KE to TST-KG)."""
from __future__ import annotations

import os
import signal
import subprocess
import time

import pytest

from team_world import at_once
from test_ask_run import wait_until
from test_team_twice import end

WRITERS = ("astra", "glm", "deepseek")
NUMBERS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
#: The stand-in starts a program of its own, and waits.
HELD = {"do": "import subprocess\nsubprocess.Popen(['sleep', '61.279'])\ntime.sleep(60)"}


def runs_on():
    return subprocess.run(["pgrep", "-f", "sleep 61.279"], capture_output=True, text=True).stdout.split()


@pytest.fixture
def three(team):
    team.begin("--team", "three", "--texts", "100")
    return team


# ── TST-KE ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("number", NUMBERS)
def test_a_stopped_step(three, number):
    three.answers(glm=HELD, deepseek=HELD, astra={"pieces": ["finished"]})
    call = three.begin_step("test-plan")
    wait_until(lambda: (three.run / "01-test-plan/astra.md").exists() and len(runs_on()) == 2)
    end(call, number)
    assert call.returncode == 130 and runs_on() == []
    seats = three.by_seat("01-test-plan")
    assert seats["astra"]["ok"] and all("stopped" in seats[name]["reason"] for name in ("glm", "deepseek"))
    assert (three.run / "01-test-plan/astra.md").read_text() == "finished"
    assert three.step("critic").code == 0 and three.steps() == ["01-test-plan", "02-critic"]
    table = three.run / "team.json"
    table.write_text(table.read_text().replace('"texts": 100', '"texts": 4'))
    assert "none is left" in three.step("critic", file=three.write("t.md", "more")).err


def test_stopped_while_it_waits_for_the_model(three):
    calls = [three.begin_step("critic", patches={"ww.analytics.model_now.SOONEST": 30}) for _ in NUMBERS]
    time.sleep(1.5)
    for call, number in zip(calls, NUMBERS):
        end(call, number)
    assert [call.returncode for call in calls] == [130] * 3 and three.steps() == [] and three.record() == []
    assert three.step("critic").code == 0


@pytest.mark.parametrize("number", NUMBERS)
def test_stopped_while_it_checks(three, number):
    three.plan("claude", hang="auth", hang_do="open(sys.argv[0] + '.asked', 'w')")
    call = three.begin_step("critic")
    wait_until((three.bin / "claude.asked").exists)
    end(call, number)
    assert call.returncode == 130 and three.steps() == [] and three.record() == []
    three.world.plans["claude"].pop("hang", None)
    three.plan("claude")
    assert three.step("critic").code == 0


# ── TST-KF ──────────────────────────────────────────────────────────────────


def after_a_kill(team, run):
    """What holds in a run after its first step got KILL, whenever that was."""
    folder = team.work / run / "01-test-plan"
    done = {seat for seat in WRITERS if (folder / f"{seat}.md").exists()}
    assert all((folder / f"{seat}.md").read_text() == f"From {seat}" for seat in done)
    sent = (folder / "sent.txt").exists()
    ended = folder.exists() and (folder / "facts.json").exists() and team.facts(f"{run}/01-test-plan")["ended"]
    known = not sent or (team.asks / f"{team.facts(f'{run}/01-test-plan')['call']}.json").exists()
    again = lambda role, file="q.md": team.run_of("team", "ask", role, "--run", run, "--input", file)  # noqa: E731
    said = again("test-plan")
    assert "Traceback" not in said.err
    if done:
        assert said.code == 2 and any(f"01-test-plan/{seat}.md" in said.err for seat in done), said.err
    elif known:
        assert said.code == 0, said.err
    else:
        assert said.code == 2 and "cannot be known" in said.err
    both = sent and said.code == 0
    assert again("test-plan", "t.md").code == 0
    assert again("critic").code == (2 if both else 0)  # the limit is 9, and what was sent counts
    if sent:
        copied = team.run_of("team", "blind", f"{run}/01-test-plan")
        assert "Traceback" not in copied.err and copied.code == (0 if len(done) >= 2 and known else 2), copied.err
        if copied.code == 0:
            assert sorted(os.listdir(team.work / run / "blind-1")) == [f"{letter}.md" for letter in "ABC"[:len(done)]]
    return "ended" if ended else len(done) if sent else "nothing sent"


@pytest.fixture
def killed(team):
    team.answers(**{seat: {"pieces": [f"From {seat}"]} for seat in WRITERS})
    team.write("t.md", "Another text")

    def kill(run, wait):
        assert team.run_of("team", "start", run, "--team", "three", "--texts", "9").code == 0
        call = team.begin_step("test-plan", run=run)
        wait()
        end(call, signal.SIGKILL)
        return after_a_kill(team, run)

    return kill


def test_a_step_killed_after_each_file(team, killed):
    def appears(run, name):
        def wait():
            until = time.monotonic() + 30
            while not (team.work / run / "01-test-plan" / name).exists() and time.monotonic() < until:
                time.sleep(0.0005)
        return wait

    names = ("", "facts.json", "session.json", "sent.txt", "astra.md", "glm.md", "deepseek.md")
    at_once(lambda n: killed(f"r{n}", appears(f"r{n}", names[n])), range(len(names)))


def test_a_step_killed_at_any_time(team, killed):
    team.begin("--team", "three", run="timed")

    def timed(n):
        began = time.monotonic()
        assert team.run_of("team", "ask", "test-plan", "--run", "timed", "--input", team.write(f"u{n}.md", f"text {n}")).code in (0, 2)
        return time.monotonic() - began

    whole = max(at_once(timed, range(8)))  # as many at once as below, because that takes longer than one alone
    seen = at_once(lambda n: killed(f"r{n}", lambda: time.sleep(whole * n / 48)), range(50))
    assert "nothing sent" in seen and len(set(seen)) > 2


# ── TST-KG ──────────────────────────────────────────────────────────────────


def test_two_steps_at_the_same_moment(team):
    team.answers(**{seat: {"pieces": [f"From {seat}"]} for seat in (*WRITERS, "fable")})
    team.write("t.md", "Another text")

    def pair(n):
        run = f"r{n}"
        assert team.run_of("team", "start", run, "--team", "three").code == 0
        other = ("critic", "q.md") if n % 2 else ("test-plan", "t.md")
        calls = [team.begin_step(role, run=run, file=file) for role, file in (("test-plan", "q.md"), other)]
        ended = [(call.communicate(timeout=60), call.returncode) for call in calls]
        codes = [code for _, code in ended]
        steps = team.steps(run)
        assert codes == [0, 0] or n % 2 == 0 and sorted(codes) == [0, 2], ended
        assert len(steps) == codes.count(0)
        for step in steps:
            files = {p.name for p in (team.work / run / step).iterdir()}
            seats = {"fable"} if step.endswith("critic") else set(WRITERS)
            assert files == {f"{seat}.md" for seat in seats} | {"facts.json", "sent.txt", "session.json"}

    at_once(pair, range(30))
