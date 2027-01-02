"""The record that `ww ask` leaves of each call (walter-worker-swarm PRD-BD, PRD-BF, PRD-BI; TST-DE to TST-DG, TST-DO, TST-DR)."""
from __future__ import annotations

import json
import re
import signal
import subprocess
import sys
from contextlib import contextmanager

import pytest
from test_ask_run import wait_until
from ww import ask_check, asks

SEATS = ("opus", "astra", "glm")


def states(record):
    return {seat["seat"]: seat["state"] for seat in record["seats"]}


def running(world):
    return any("running" in states(record).values() for record in world.kept())


# ── TST-DE ──────────────────────────────────────────────────────────────────


def test_a_call_with_three_seats_has_one_record(world):
    world.settings({"ask": {"off": ["zai-coding-plan"]}})
    world.plan("claude", reply={"end": False, "pieces": ["a part"]})
    world.plan("codex", reply={"tokens": [11, 5, 7, 2]})
    assert world.ask(*SEATS).code == 1
    (record,), facts = world.kept(), world.facts()
    assert re.fullmatch(r"\d{8}T\d{6}Z-[0-9a-f]{6}", record["call"]) and facts["call"] == record["call"]
    assert [p.name for p in world.asks.iterdir()] == [record["call"] + ".json"]  # neither the lock nor a draft stays
    assert record["started"] == facts["started"] and record["characters"] == len("What is a good name for a boat?")
    assert list(record) == ["call", "agent", "session", "role", "team", "about", "characters", "started", "seats"]
    opus, astra, glm = record["seats"]
    assert states(record) == {"opus": "failed", "astra": "done", "glm": "failed"}
    assert (opus["reason"], astra["reason"], glm["reason"]) == ("no complete answer", None, "switched off")
    seat = facts["seats"][1]
    assert astra == {"seat": "astra", "tool": "codex", "provider": "openai", "model_asked": "gpt-6.3-astra", "model_answered": None, "level": "high",
                     "state": "done", "reason": None, "ended": astra["ended"], "found": None, "seconds": seat["seconds"],
                     "tokens_in": seat["tokens_in"], "tokens_out": seat["tokens_out"]}
    assert seat["model_answered"] == "unknown" and all(record["started"] <= s["ended"] <= facts["ended"] for s in record["seats"])
    assert glm["seconds"] is glm["tokens_in"] is glm["model_answered"] is None


def test_the_record_changes_when_a_seat_ends(world):
    world.settings({"ask": {"off": ["zai-coding-plan"]}})
    world.hold("codex")
    world.plan("claude", reply={"error": "no complete answer today"})
    call = world.start("ask", *SEATS, "--input", "q.md", "--out", "out")
    wait_until(lambda: any(states(r)["opus"] == "failed" for r in world.kept()))
    assert [states(r) for r in world.kept()] == [{"opus": "failed", "astra": "running", "glm": "failed"}]
    astra = world.kept()[0]["seats"][1]
    assert astra["ended"] is astra["reason"] is astra["model_answered"] is astra["seconds"] is astra["tokens_in"] is None
    world.let_go("codex")
    call.communicate(timeout=30)
    assert [states(r) for r in world.kept()] == [{"opus": "failed", "astra": "done", "glm": "failed"}]


# ── TST-DF ──────────────────────────────────────────────────────────────────


def test_a_call_without_a_good_seat_has_a_record(world):
    world.settings({"ask": {"off": ["openai"]}})
    world.plan("opencode", login=[])
    assert world.ask("astra", "glm").code == 2 and not (world.work / "out").exists()
    (record,) = world.kept()
    assert [(s["seat"], s["state"], s["reason"]) for s in record["seats"]] == [("astra", "failed", "switched off"), ("glm", "failed", "not logged in")]


# ── TST-DG ──────────────────────────────────────────────────────────────────


def test_what_asks_nothing_leaves_no_record(world, monkeypatch):
    assert world.ww("ask", "astra", "--input", "q.md", "--out", "out", "--wrong").code == 2
    assert world.ww("ask", "astra", "--input", "q.md").code == 2
    assert world.ww("ask", "--check", "astra").code == 0
    monkeypatch.setattr("ww.ask.check_folder", lambda *args: None)  # the second call got past it before the first took the folder
    (world.work / "taken").mkdir()
    (world.work / "taken/facts.json").write_text("{}")
    assert world.ask("astra", out="taken").code == 2
    world.forget()
    world.plan("codex", hang="login status")
    call = world.start("ask", "astra", "--input", "q.md", "--out", "out")
    wait_until(lambda: any("login" in start["args"] for start in world.record("codex", asked=None)))
    call.send_signal(signal.SIGTERM)
    call.communicate(timeout=20)
    assert call.returncode == 130
    monkeypatch.setenv("CODEX_SANDBOX_NETWORK_DISABLED", "1")
    monkeypatch.setattr(ask_check, "way_outside", lambda: False)
    assert world.ask("astra").code == 2
    assert not world.asks.exists() or list(world.asks.iterdir()) == []


# ── TST-DO ──────────────────────────────────────────────────────────────────


def test_calls_at_once_are_separate_records(world):
    world.hold("codex")
    calls = [world.start("ask", "astra", "--input", "q.md", "--out", f"out{n}", env={"CODEX_SESSION_ID": "one-session"}) for n in range(3)]
    wait_until(lambda: len(world.kept()) == 3)
    first = {r["call"]: (r["agent"], r["session"]) for r in world.kept()}
    world.let_go("codex")
    for call in calls:
        call.communicate(timeout=30)
    assert {r["call"]: (r["agent"], r["session"]) for r in world.kept()} == first
    assert len(first) == 3 and set(first.values()) == {("codex", "one-session")} and not running(world)


# ── TST-DR ──────────────────────────────────────────────────────────────────

READER = """
import json, sys
from pathlib import Path
seen = 0
while seen < 2000:
    for file in Path(sys.argv[1]).glob("[!.]*.json"):
        assert len(json.loads(file.read_bytes())["seats"]) == 5
        seen += 1
"""


def test_nobody_sees_half_a_record(world):
    for n, tool in enumerate(world.plans):
        world.plan(tool, reply={"do": f"time.sleep(0.{n + 1})"})
    reader = subprocess.Popen([sys.executable, "-c", READER, str(world.asks)], stderr=subprocess.PIPE, text=True)
    try:
        assert world.ask("opus", "fable", "astra", "deepseek", "glm").code == 0
        assert reader.communicate(timeout=60)[1] == "" and reader.returncode == 0
    finally:
        reader.kill()


def test_a_conflicting_writer_leaves_the_first_draft(tmp_path, monkeypatch):
    record = tmp_path / "call.json"
    draft = tmp_path / ".call.json.abcdef"
    before_replace = asks.os.replace
    monkeypatch.setattr(asks.secrets, "token_hex", lambda _: "abcdef")

    def replace(source, target):
        assert source == draft
        with pytest.raises(FileExistsError, match=draft.name):
            asks._put(record, b"second writer")
        assert draft.read_bytes() == b"first writer"
        before_replace(source, target)

    monkeypatch.setattr(asks.os, "replace", replace)
    asks._put(record, b"first writer")
    assert record.read_bytes() == b"first writer"
    assert not draft.exists()


def test_a_failed_write_removes_its_own_draft(tmp_path, monkeypatch):
    record = tmp_path / "call.json"
    record.write_bytes(b"last complete record")

    @contextmanager
    def fail_write(fd, mode):
        with open(fd, mode) as held:
            yield held
            raise OSError("write failed")

    monkeypatch.setattr(asks, "open", fail_write, raising=False)
    with pytest.raises(OSError, match="write failed"):
        asks._put(record, b"next record")
    assert record.read_bytes() == b"last complete record"
    assert not list(tmp_path.glob(".call.json.*"))


def test_the_id_stands_in_the_facts_from_the_beginning(world):
    world.hold("codex")
    call = world.start("ask", "astra", "--input", "q.md", "--out", "out")
    wait_until(lambda: world.kept() and (world.work / "out/facts.json").exists())
    assert json.loads((world.work / "out/facts.json").read_text())["call"] == world.kept()[0]["call"]
    world.let_go("codex")
    call.communicate(timeout=30)
    assert list(world.facts())[0] == "call"
