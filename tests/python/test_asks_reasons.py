"""The phrase for each way a seat fails (walter-worker-swarm PRD-BH; TST-DL)."""
from __future__ import annotations

import signal

import pytest

from ask_world import model, real_list
from test_ask_run import wait_until
from ww import ask as ask_module
from ww import ask_run, ask_tool


def gone(world, tool):
    (world.bin / tool).unlink()


def in_a_project(world, tool):
    world.stand_in(world.project / "bin" / tool)
    world.patch.setenv("PATH", f"{world.project}/bin:/usr/bin:/bin")


def not_startable(world, tool):
    (world.bin / tool).write_text("#!/nowhere/at/all\n")


def old_codex(world, tool):
    world.plan("codex", models={})


CHECK = {
    "in ask.off": ("astra", lambda w: w.settings({"ask": {"off": ["openai"]}}), "switched off"),
    "provider off": ("astra", lambda w: w.settings({"llm": {"provider": "off"}}), "switched off"),
    "claude without login": ("opus", lambda w: w.plan("claude", login=False), "not logged in"),
    "codex without login": ("astra", lambda w: w.plan("codex", login=False), "not logged in"),
    "opencode without login": ("glm", lambda w: w.plan("opencode", login=[]), "not logged in"),
    "no program": ("astra", lambda w: gone(w, "codex"), "tool missing"),
    "in a project": ("astra", lambda w: in_a_project(w, "codex"), "tool missing"),
    "not startable": ("astra", lambda w: not_startable(w, "codex"), "tool missing"),
    "unknown model": ("codex:gpt-none", lambda w: None, "no such model"),
    "unknown model of OpenCode": ("deepseek/none", lambda w: None, "no such model"),
    "gone from the list": ("opus", lambda w: w.gone_from({**real_list(), "anthropic": {"env": [], "models": {"claude-opus-6": model("claude-opus", "2026-12-27")}}}), "no such model"),
    "unknown level": ("codex:gpt-6.3-astra@none", lambda w: None, "no such model"),
    "a level that is refused": ("codex:gpt-6.3-astra@ultra", lambda w: None, "no such model"),
    "old version": ("astra", lambda w: old_codex(w, "codex"), "no such model"),
    "another point": ("astra", lambda w: w.plan("codex", unknown="zirbel: unknown setting"), "not ready"),
    "a question without an answer": ("astra", lambda w: w.plan("codex", mute="zirbel"), "not ready"),
}


@pytest.mark.parametrize("what", CHECK)
def test_each_failure_of_the_check_has_its_phrase(world, what):
    seat, change, phrase = CHECK[what]
    change(world)
    said = world.ask(seat)
    assert said.code == 2 and len(said.out) > len(f"{seat}: not asked, ") + 10
    assert [(s["state"], s["reason"]) for s in world.kept()[0]["seats"]] == [("failed", phrase)], said.out
    assert "zirbel" not in (world.asks / f"{world.kept()[0]['call']}.json").read_text()


ASKING = {
    "full account": ({"error": "zirbel: you have hit your usage limit"}, "no complete answer"),
    "cut off": ({"pieces": ["a part"], "cut": True}, "no complete answer"),
    "no end": ({"end": False, "stderr": "zirbel"}, "no complete answer"),
    "code 3": ({"code": 3, "stderr": "zirbel"}, "no complete answer"),
    "empty": ({"pieces": []}, "no complete answer"),
    "another model": ({"model": "zirbel"}, "another model answered"),
}


@pytest.mark.parametrize("what", ASKING)
def test_each_failure_while_asking_has_its_phrase(world, what):
    reply, phrase = ASKING[what]
    world.plan("codex", reply=reply)
    assert world.ask("astra").code == 1
    (seat,), (fact,) = world.kept()[0]["seats"], world.facts()["seats"]
    assert (seat["state"], seat["reason"]) == ("failed", phrase) and len(fact["reason"]) > len(phrase)
    assert seat["seconds"] == fact["seconds"]


def test_a_time_limit_that_ends(world, monkeypatch):
    monkeypatch.setattr(ask_tool, "MINUTE", 1)
    world.hold("codex")
    assert world.ww("ask", "astra", "--input", "q.md", "--out", "out", "--minutes", "1").code == 1
    assert world.kept()[0]["seats"][0]["reason"] == "time was up"


def test_parts_of_more_than_one_model(world):
    world.plan("claude", reply={"pieces": ["one", "two"], "models": ["claude-opus-5-6", "claude-fable-5-2"]})
    assert world.ask("opus").code == 1 and world.kept()[0]["seats"][0]["reason"] == "another model answered"


def test_a_call_that_is_ended_from_outside(world):
    world.hold("codex")
    call = world.start("ask", "opus", "astra", "--input", "q.md", "--out", "out")
    wait_until((world.work / "out/opus.md").exists)
    call.send_signal(signal.SIGTERM)
    call.communicate(timeout=20)
    assert call.returncode == 130
    (record,) = world.kept()
    assert [(s["state"], s["reason"]) for s in record["seats"]] == [("done", None), ("failed", "stopped")]
    assert record["seats"][1]["ended"] and [p.suffix for p in world.asks.iterdir()] == [".json"]


def test_an_answer_that_cannot_be_written(world, monkeypatch):
    def full(*args):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ask_module, "save_answer", full)
    assert world.ask("astra").code == 1 and world.kept()[0]["seats"][0]["reason"] == "answer not saved"


def test_a_program_that_is_gone_after_the_check(world, monkeypatch):
    real = ask_run.Programs.run

    def run(self, argv, env, folder, seconds, text=""):
        if text:
            (world.bin / "codex").unlink()
        return real(self, argv, env, folder, seconds, text)

    monkeypatch.setattr(ask_run.Programs, "run", run)
    assert world.ask("astra").code == 1 and world.kept()[0]["seats"][0]["reason"] == "tool missing"
