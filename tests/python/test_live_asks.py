"""The asked models in what the Live page gets (walter-worker-swarm PRD-BG, DSGN-AG; TST-EI)."""
from __future__ import annotations

import json
import os
import time

import pytest

from test_ask_run import wait_until
from test_asks_caller import CLAUDE
from ww import asks, places
from ww.dashboard import live

ONE, TWO = CLAUDE["CLAUDE_CODE_SESSION_ID"], "0c11a0de-0000-4000-8000-000000000002"
NONE = {"folded": {"own": [], "last": ""}, "open": {"own": [], "last": ""}}


@pytest.fixture
def cards(world, monkeypatch):
    """Two sessions with a card, the second one waiting for the owner. What the page gets of them."""
    monkeypatch.setenv("WW_ANALYTICS_DB", str(world.top / "a.db"))
    monkeypatch.setattr(live, "running", lambda now: ({ONE: {"status": "busy"}, TWO: {"status": "waiting"}}, True))
    places.mkdir(live.live_dir())
    now = int(time.time())
    for sid, state in ((ONE, "working"), (TWO, "waiting")):
        (live.live_dir() / sid).write_text(f"state={state}\nsince={now - 60}\nlast={now - 5}\ncwd={world.work}\n")
    return lambda **how: {s["id"]: s for s in live.live_sessions(**how)["sessions"]}


@pytest.fixture
def records(world):
    world.keep(1, ("done", "not logged in"), session=ONE, role="critic", about="MARKER")
    world.keep(1, session=None)
    world.keep(1, session="a-session-without-a-card")
    world.keep(49, session=ONE)


def test_the_seats_stand_with_their_caller(cards, records):
    found = cards()
    assert set(found) == {ONE, TWO} and found[TWO]["asks"] == NONE
    failed, done = found[ONE]["asks"]["open"]["own"]
    assert (done["tool"], done["model"], done["role"], done["state"], done["seconds"]) == ("codex", "gpt-6.3-astra", "critic", "done", 185)
    assert (failed["tool"], failed["state"], failed["reason"]) == ("opencode", "failed", "not logged in")
    assert found[ONE]["asks"]["open"]["last"] == "" and abs(time.time() - 3600 - done["started"]) < 30
    assert "asks" not in cards(quick=True)[ONE]


def test_about_never_reaches_the_page(cards, records):
    assert "MARKER" not in json.dumps(live.live_sessions())


def test_the_record_changes_no_state(world, cards, records):
    states = {sid: s["state"] for sid, s in cards().items()}
    for file in world.asks.iterdir():
        file.unlink()
    assert {sid: s["state"] for sid, s in cards().items()} == states == {ONE: "working", TWO: "waiting"}
    assert cards()[ONE]["asks"] == NONE


def test_a_seat_is_there_within_two_seconds(world, cards):
    def state():
        return [(seat["state"], seat["reason"]) for seat in cards()[ONE]["asks"]["open"]["own"]]
    world.hold("codex")
    call = world.start("ask", "astra", "--input", "q.md", "--out", "out", env=CLAUDE)
    wait_until(lambda: world.record("codex"))
    wait_until(lambda: state() == [("running", "")], seconds=2)
    world.let_go("codex")
    call.wait(timeout=30)
    call.communicate()
    wait_until(lambda: state() == [("done", "")], seconds=2)


def test_a_call_that_no_seat_passes_is_there(world, cards):
    said = world.ww("ask", "astra", "--input", "q.md", "--out", "out", env={**CLAUDE, "PATH": "/nowhere"})
    assert said.code != 0
    assert [(seat["state"], seat["reason"]) for seat in cards()[ONE]["asks"]["open"]["own"]] == [("failed", "tool missing")]


def test_a_broken_off_seat_keeps_the_moment_it_was_first_seen_so(world, cards, monkeypatch):
    record = world.keep(1, ("running",), session=ONE)
    with world.alive(record):
        assert [seat["state"] for seat in asks.on_cards(time.time())[ONE]] == ["running"]
    now = time.time()
    first, later = (asks.on_cards(now + more)[ONE][0] for more in (0, 50))
    assert (first["state"], first["reason"], first["found"], later["found"]) == ("failed", "broken off", now, now)


def test_a_file_is_read_again_only_when_it_is_another_one(world, cards, monkeypatch):
    record = world.keep(1, session=ONE)
    read, real = [], asks._read
    monkeypatch.setattr(asks, "_read", lambda file: read.append(file) or real(file))
    cards(), cards()
    assert len(read) == 1
    file = asks.folder() / f"{record['call']}.json"
    stat = file.stat()
    record["seats"][0]["seconds"] = 186
    asks._put(file, json.dumps(record).encode())  # another file with the same size and time
    assert file.stat().st_size == stat.st_size
    os.utime(file, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert cards()[ONE]["asks"]["open"]["own"][0]["seconds"] == 186 and len(read) == 2


def test_a_card_gets_only_what_it_shows(world, cards):
    """However many models a session asked, the page gets the lines and the numbers."""
    for n in range(30):
        world.keep(5 + n / 100, ("done", "not ready", "not ready", "running"), session=ONE)
    got = cards()[ONE]["asks"]
    assert {where: (len(lines["own"]), lines["last"]) for where, lines in got.items()} == {
        "folded": (3, "asked models: 27 more failed"), "open": (12, "asked models: 78 more failed, 30 done")}
    assert len(json.dumps(got)) < 3000
