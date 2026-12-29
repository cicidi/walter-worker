"""`facts.json` (walter-worker-swarm PRD-AR; TST-BY and TST-BZ)."""
from __future__ import annotations

import json
import os
import re
import time

import pytest


def test_the_facts_hold_every_field(world):  # TST-BY
    world.plan("codex", reply={"model": "gpt-6.3-astra", "tokens": [100, 900, 50, 200]})
    world.plan("opencode", login=["deepseek"], reply={"error": "Insufficient balance"})
    names = ["astra", "deepseek/deepseek-v4-pro", "glm"]
    assert world.ask(*names).code == 1
    facts = world.facts()
    assert list(facts) == ["call", "started", "ended", "pid", "replaced", "seats"]
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", facts[k]) for k in ("started", "ended")) and facts["ended"] >= facts["started"]
    assert facts["pid"] == os.getpid() and facts["replaced"] == []
    good, failed, unasked = facts["seats"]
    assert [s["seat"] for s in facts["seats"]] == names
    assert type(good.pop("seconds")) is int
    assert good == {"seat": "astra", "tool": "codex", "provider": "openai", "model_asked": "gpt-6.3-astra", "model_answered": "gpt-6.3-astra",
                    "level_asked": "high", "ok": True, "reason": "", "tokens_in": 1000, "tokens_out": 250, "file": "astra.md", "limits": []}
    assert failed["ok"] is False and "Insufficient balance" in failed["reason"] and type(failed["seconds"]) is int and failed["file"] is None
    assert unasked["ok"] is False and "no login" in unasked["reason"]
    assert [unasked[k] for k in ("seconds", "model_answered", "tokens_in", "tokens_out", "file")] == [None] * 5


def test_what_a_tool_does_not_tell_is_unknown(world):  # TST-BY
    for tool, seat in {"claude": "claude-opus-5-6", "codex": "gpt-6.3-astra", "opencode": "deepseek/deepseek-v4-pro"}.items():
        world.plan(tool, reply={"tokens": None})
        assert world.ask(seat, out=tool).code == 0
        (facts,) = world.facts(tool)["seats"]
        assert [facts[k] for k in ("model_answered", "tokens_in", "tokens_out", "level_asked")] == ["unknown", "unknown", "unknown", None]


def test_the_facts_while_the_seats_are_asked_and_after_a_kill(world):  # TST-BZ
    file, go = world.work / "out/facts.json", world.top / "go"
    world.plan("claude", reply={"do": f"note(b'', facts=os.path.exists({str(file)!r}))"})
    world.plan("codex", reply={"do": f"note(b'', facts=os.path.exists({str(file)!r}))\nwhile not os.path.exists({str(go)!r}): time.sleep(0.02)"})
    call = world.start("ask", "opus", "astra", "--input", "q.md", "--out", "out")
    readings, until = [], time.time() + 20
    try:
        while not (world.work / "out/opus.md").exists() or len(world.record("codex")) == 0:
            assert time.time() < until and call.poll() is None
            if file.exists():
                readings.append(json.loads(file.read_text()))
        time.sleep(0.2)
        readings.append(json.loads(file.read_text()))
        call.kill()
        call.wait()
        after = json.loads(file.read_text())
    finally:
        go.touch()
        call.kill()
        call.communicate()
        for start in world.record("codex"):  # nobody ends it after the kill, so it ends itself; its folder goes with the test
            while os.path.exists(f"/proc/{start['pid']}"):
                time.sleep(0.02)
    for facts in (*readings, after):
        assert facts["ended"] is None and facts["seats"][1]["ok"] is None and facts["seats"][1]["seconds"] is None
    assert after["pid"] == call.pid and not os.path.exists(f"/proc/{call.pid}")
    assert (world.work / "out/opus.md").read_text() == "OK"
    assert [r["facts"] for r in world.record(asked=None) if "facts" in r] == [True, True]


# ── What the service says of itself never costs an answer (TST-HW) ──────────

SAID = {
    "a broken pair of characters": ({"model": "gpt-\ud800-x"}, "gpt- -x"),
    "a word for the terminal": ({"model": "gpt\x1b[31m-x\n\x07y"}, "gpt-x y"),
    "a text without end": ({"model": "x" * 5000}, "x" * 97 + "..."),
    "no text": ({"model": ["a"]}, "unknown"),
}


@pytest.mark.parametrize("what", SAID)
def test_the_model_that_answered_is_cleaned_and_cut(world, what):
    """Another name than the asked one is a failure, and a name that is none is unknown."""
    reply, name = SAID[what]
    world.plan("codex", reply=reply)
    said = world.ask("opus", "astra")
    opus, astra = world.facts()["seats"]
    assert world.facts()["ended"] and opus["ok"] and astra["model_answered"] == name
    assert said.code == (0 if name == "unknown" else 1) and astra["ok"] is (name == "unknown")
    assert len(max(said.out.splitlines(), key=len)) < 400 and "\x1b" not in said.out + said.err


@pytest.mark.parametrize("tool, seat", {"claude": "opus", "codex": "astra", "opencode": "deepseek"}.items())
@pytest.mark.parametrize("tokens", [["11", "x", [1], {}], [-1, 0, -7, 0], [10 ** 300, 0, 10 ** 300, 0], [1.5, 0, 2.5, 0]])
def test_numbers_that_are_none_are_unknown(world, tool, seat, tokens):
    world.plan(tool, reply={"tokens": tokens})
    if tokens[0] == "11":  # the stand-in adds them up itself, so it says them as they are
        world.plan(tool, reply={"tokens": ["11", "", "7", ""]})
    assert world.ask(seat).code == 0
    (facts,) = world.facts()["seats"]
    assert facts["ok"] and (facts["tokens_in"], facts["tokens_out"]) == ("unknown", "unknown")


def test_a_seat_whose_name_is_not_utf_8_is_refused_before_anything_is_sent(world):
    call = world.start("ask", "opus", os.fsdecode(b"deepseek/deepseek-\xff"), "--input", "q.md", "--out", "out")
    err = call.communicate(timeout=30)[1]
    assert call.returncode == 2 and "Traceback" not in err and len(err.splitlines()) == 1
    assert world.record(asked=None) == [] and not (world.work / "out").exists()


def test_a_folder_whose_name_is_not_utf_8_costs_no_answer(world):
    out = os.fsdecode(b"out-\xff")
    call = world.start("ask", "opus", "astra", "--input", "q.md", "--out", out)
    err = call.communicate(timeout=30)[1]
    assert call.returncode == 0 and "Traceback" not in err
    assert world.facts(out)["ended"] and all(seat["ok"] for seat in world.facts(out)["seats"])
