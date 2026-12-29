"""A call that is gone without having said its end (walter-worker-swarm PRD-BH; TST-EA to TST-EC, TST-EV)."""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

from test_ask_run import alive, wait_until
from test_asks_import import conn, rows  # noqa: F401
from ww import asks


def shown(world):
    """What the readers make of the files: for each seat its state and why."""
    return {seat["seat"]: (seat["state"], seat["reason"]) for record in asks.look() for seat in record["seats"]}


@pytest.fixture
def killed(world):
    """A call with two seats that was ended with KILL. Its two programs run on."""
    world.hold("codex")
    world.hold("claude")
    call = world.start("ask", "astra", "opus", "--input", "q.md", "--out", "out")
    wait_until(lambda: len(world.record()) == 2)
    assert shown(world) == {"astra": ("running", None), "opus": ("running", None)}
    call.kill()
    call.wait()
    started = [s["pid"] for s in world.record()]
    yield started
    for tool in ("codex", "claude"):
        world.let_go(tool)
    call.communicate(timeout=30)


BOTH = {"astra": ("failed", "broken off"), "opus": ("failed", "broken off")}


def test_a_killed_call_is_shown_as_broken_off(world, killed):
    assert shown(world) == BOTH and all(alive(pid) for pid in killed)


def test_showing_writes_nothing(world, killed):
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in world.asks.iterdir()}
    assert shown(world) == shown(world) == BOTH
    assert {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in world.asks.iterdir()} == before


def test_a_process_with_the_old_number_is_not_the_call(world, killed, monkeypatch):
    monkeypatch.setattr(os, "kill", lambda *args: None)  # every number belongs to a living process
    assert shown(world) == BOTH


def test_a_call_whose_last_writing_failed_looks_broken_off(world, monkeypatch):
    real, written = asks._put, []

    def once(file, data):
        if written:
            raise OSError(28, "No space left on device")
        written.append(real(file, data))

    monkeypatch.setattr(asks, "_put", once)
    assert world.ask("opus").code == 0 and world.facts()["seats"][0]["ok"]
    assert shown(world) == {"opus": ("failed", "broken off")}


def test_the_import_writes_when_it_was_found(world, killed, conn):  # noqa: F811
    later = datetime.now(timezone.utc) + timedelta(days=3)
    asks.take_in(conn, later - timedelta(hours=26))  # 46 hours after the beginning: the file stays
    first = world.kept()[0]["seats"]
    asks.take_in(conn, later)
    assert {(s["state"], s["reason"], s["ended"], s["seconds"]) for s in first} == {("failed", "broken off", None, None)}
    assert {r["found"] for r in rows(conn).values()} == {s["found"] for s in first} == {(later - timedelta(hours=26)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    assert world.kept() == []


def test_no_end_and_no_seconds_for_a_broken_off_seat(world, killed):
    said = world.ww("session", "asked")
    data = world.ww("session", "asked", "--json").json
    assert [(s["state"], s["reason"], s["ended"], s["seconds"]) for s in data] == [("failed", "broken off", None, None)] * 2
    assert all(s["found"] for s in data) and said.out.count(f"found on {data[0]['found']}") == 2


def test_a_living_call_is_never_broken_off(world, conn):  # noqa: F811
    from ww.analytics.db import get_db

    world.hold("codex")
    call = world.start("ask", "astra", "--input", "q.md", "--out", "out")
    wait_until(lambda: world.record("codex"))
    (file,) = world.asks.glob("[!.]*.json")
    before = file.read_bytes()

    def one_more():
        own = get_db()
        asks.take_in(own)
        own.close()

    for n in range(20):
        assert shown(world) == {"astra": ("running", None)}
        if n % 4 == 0:
            beside = [threading.Thread(target=one_more) for _ in range(1 if n in (8, 16) else 0)]
            for thread in beside:
                thread.start()
            asks.take_in(conn)
            for thread in beside:
                thread.join()
            assert [r["state"] for r in rows(conn).values()] == ["running"] and file.read_bytes() == before
        time.sleep(0.25)
    world.let_go("codex")
    call.communicate(timeout=30)
    asks.take_in(conn)
    assert shown(world) == {"astra": ("done", None)} and [r["state"] for r in rows(conn).values()] == ["done"]
    assert json.loads(file.read_text())["seats"][0]["state"] == "done"
