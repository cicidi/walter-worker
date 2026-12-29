"""A step that is stopped or killed, and two at once (walter-worker-swarm PRD-BP; TST-KE to TST-KG)."""
from __future__ import annotations

import signal
import subprocess
import time

import pytest

from test_ask_run import wait_until
from test_team_twice import end

WRITERS = ("astra", "glm", "deepseek")
#: The stand-in starts a program of its own, and waits.
HELD = {"do": "import subprocess\nsubprocess.Popen(['sleep', '61.279'])\ntime.sleep(60)"}


def runs_on():
    return subprocess.run(["pgrep", "-f", "sleep 61.279"], capture_output=True, text=True).stdout.split()


@pytest.fixture
def three(team):
    team.begin("--team", "three", "--texts", "100")
    return team


# ── TST-KE ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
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


@pytest.mark.parametrize("when", ["waiting", "checking"])
@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_stopped_before_the_step(three, when, number):
    patches = {}
    if when == "waiting":
        patches = {"ww.analytics.model_now.SOONEST": 30}
    else:
        three.plan("claude", hang="auth", hang_do="open(sys.argv[0] + '.asked', 'w')")
    call = three.begin_step("critic", patches=patches)
    if when == "waiting":
        time.sleep(1.5)
    else:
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
    said = team.step("test-plan", run=run)
    if done:
        assert said.code == 2 and any(f"01-test-plan/{seat}.md" in said.err for seat in done), said.err
    elif known:
        assert said.code == 0, said.err
    else:
        assert said.code == 2 and "cannot be known" in said.err
    again = said.code == 0
    assert team.step("test-plan", run=run, file="t.md").code == 0
    said = team.step("critic", run=run)  # the limit is 9, and what was sent counts
    assert said.code == 2 if sent and again else said.code == 0
    return "ended" if ended else len(done) if sent else "nothing sent"


@pytest.fixture
def killed(team):
    team.answers(**{seat: {"pieces": [f"From {seat}"]} for seat in WRITERS})
    team.write("t.md", "Another text")

    def kill(run, wait):
        team.begin("--team", "three", "--texts", "9", run=run)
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

    for n, name in enumerate(("", "facts.json", "session.json", "sent.txt", "astra.md", "glm.md", "deepseek.md")):
        killed(f"r{n}", appears(f"r{n}", name))


def test_a_step_killed_at_any_time(team, killed):
    team.begin("--team", "three", run="timed")
    for _ in range(2):
        began = time.monotonic()
        team.begin_step("test-plan", run="timed", file=team.write("u.md", str(began))).communicate(timeout=60)
        whole = time.monotonic() - began
    seen = [killed(f"r{n}", lambda n=n: time.sleep(whole * n / 48)) for n in range(50)]
    assert "nothing sent" in seen and len(set(seen)) > 2


# ── TST-KG ──────────────────────────────────────────────────────────────────


def test_two_steps_at_the_same_moment(team):
    team.answers(**{seat: {"pieces": [f"From {seat}"]} for seat in (*WRITERS, "fable")})
    team.write("t.md", "Another text")

    for n in range(30):
        run = f"r{n}"
        team.begin("--team", "three", run=run)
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

