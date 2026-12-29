"""The same text is not sent twice (walter-worker-swarm PRD-BP; TST-JZ, TST-KA)."""
from __future__ import annotations

import signal
from datetime import datetime, timedelta

import pytest

from team_world import OPUS, THREE, Session
from test_ask_run import wait_until

ERROR = {"error": "Insufficient balance"}


@pytest.fixture
def three(team):
    team.settings({"ask": {"teams": {"three": {**THREE, "judge": "fable"}}}})
    team.begin("--team", "three", "--texts", "100")
    return team


def refused(team, said, *words):
    before = len(team.record())
    assert said.code == 2 and all(word in said.err for word in words), said.err
    assert len(team.record()) == before


# ── TST-JZ ──────────────────────────────────────────────────────────────────


def test_a_text_that_was_answered_is_refused(three):
    key = "sk-ant-api03-" + "a" * 40
    three.write("q.md", f"A question. The key is {key}\n")
    three.answers(deepseek=ERROR)
    assert three.step("test-plan").code == 1
    three.answers(deepseek={})
    asked = len(three.record())
    three.write("copy.md", (three.work / "q.md").read_text())
    three.write("key.md", (three.work / "q.md").read_text().replace("aaaa", "bbbb"))
    for file in ("q.md", "copy.md", "key.md"):
        refused(three, three.step("test-plan", file=file), "01-test-plan/astra.md", "--seat")
    other = Session(three, "claude", OPUS, sid="another-one")
    refused(three, three.step("test-plan", env=other.env), "01-test-plan/astra.md")
    assert len(three.record()) == asked and three.steps() == ["01-test-plan"]
    assert three.step("test-plan", file=three.write("more.md", (three.work / "q.md").read_text() + "x")).code == 0


def test_a_named_seat_is_asked_again(three):
    three.answers(deepseek=ERROR)
    three.step("test-plan")
    three.answers(deepseek={})
    assert three.step("test-plan", "--seat", "deepseek").code == 0 and set(three.by_seat("02-test-plan")) == {"deepseek"}
    assert three.step("test-plan", "--seat", "astra", "--seat", "astra").code == 0 and set(three.by_seat("03-test-plan")) == {"astra"}


def test_one_seat_in_two_roles(three):
    assert three.step("critic").code == 0
    refused(three, three.step("judge"), "01-critic/fable.md")
    assert three.step("test-plan").code == 0  # other seats, the same text


# ── TST-KA ──────────────────────────────────────────────────────────────────


def held_step(team, *hold):
    """A step in which these tools do not answer yet."""
    for tool in hold:
        team.hold(tool)
    call = team.begin_step("test-plan")
    wait_until(lambda: len(team.record()) == 3)
    return call


def end(call, number):
    call.send_signal(number)
    call.communicate(timeout=30)


def test_the_same_text_while_it_is_answered(three):
    call = held_step(three, "codex", "opencode")
    refused(three, three.step("test-plan"), "01-test-plan", "still")
    three.plan("opencode", reply={})
    assert three.step("test-plan", "--seat", "glm").code == 0
    three.let_go("codex")
    three.let_go("opencode")
    assert call.wait(30) == 0


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGKILL])
def test_after_a_step_that_ended_without_an_answer(three, number):
    end(held_step(three, "codex", "opencode"), number)
    three.replies(codex={}, opencode={})
    assert three.step("test-plan").code == 0 and three.steps() == ["01-test-plan", "02-test-plan"]
    table = three.run / "team.json"
    table.write_text(table.read_text().replace('"texts": 100', '"texts": 6'))
    assert "none is left" in three.step("critic").err


def test_after_a_kill_the_finished_answer_counts(three):
    three.hold("opencode")
    call = three.begin_step("test-plan")
    wait_until(lambda: (three.run / "01-test-plan/astra.md").exists() and len(three.record()) == 3)
    end(call, signal.SIGKILL)
    three.replies(opencode={})
    refused(three, three.step("test-plan"), "01-test-plan/astra.md")
    assert three.step("test-plan", "--seat", "glm").code == 0


class Later(datetime):
    @classmethod
    def now(cls, tz=None):
        return datetime.now(tz) + timedelta(hours=49)


@pytest.mark.parametrize("seat", ["", "glm"])
def test_when_nobody_can_know(three, seat):
    three.asks.parent.mkdir(parents=True, exist_ok=True)
    three.asks.write_text("a file")
    end(held_step(three, "codex", "opencode"), signal.SIGKILL)
    three.replies(codex={}, opencode={})
    refused(three, three.step("test-plan"), "01-test-plan", "cannot be known")
    if seat:
        assert three.step("test-plan", "--seat", seat).code == 0
    else:
        three.patch.setattr("ww.asks.datetime", Later)
        assert three.step("test-plan").code == 0
