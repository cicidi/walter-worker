"""The records of asked models in the database (walter-worker-swarm PRD-BJ; TST-DV, TST-DX to TST-DZ)."""
from __future__ import annotations

import json
import multiprocessing
import os
import sqlite3
from datetime import datetime, timezone

import pytest

from test_ask_run import wait_until
from ww import asks
from ww.analytics.db import get_db

SESSION = "11111111-0000-4000-8000-000000000001"


@pytest.fixture
def conn(world):
    made = get_db()
    yield made
    made.close()


def rows(conn):
    return {(r["call"], r["seat"]): dict(r) for r in conn.execute("SELECT * FROM asks")}


def states(conn):
    return {key: (row["state"], row["reason"]) for key, row in rows(conn).items()}


# ── TST-DV ──────────────────────────────────────────────────────────────────


def test_each_seat_is_one_row(world, conn):
    conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES (?, 'claude-code', '2026-12-01T10:00:00.000Z')", (SESSION,))
    kept = [world.keep(3, ("done", "switched off"), agent="claude-code", session=SESSION, role="critic"),
            world.keep(2, agent="codex", session="not-stored"), world.keep(1)]
    asks.take_in(conn)
    found = rows(conn)
    assert set(found) == {(r["call"], s["seat"]) for r in kept for s in r["seats"]} and len(found) == 4
    first = found[kept[0]["call"], "astra"]
    head = {k: v for k, v in kept[0].items() if k != "seats"}
    assert first == {**head, **kept[0]["seats"][0], "points": None, "accepted": None, "chosen": None}


def test_a_second_import_and_a_repair_change_nothing(world, conn):
    from ww.analytics.repair import repair

    world.keep(3, ("done", "not logged in"), agent="claude-code", session=SESSION)
    asks.take_in(conn)
    before = rows(conn)
    asks.take_in(conn)
    assert rows(conn) == before
    repair(None)
    assert rows(conn) == before


def test_an_older_database_gets_the_table(world, conn):
    world.keep()
    conn.execute("DROP TABLE asks")
    conn.commit()
    again = get_db()
    asks.take_in(again)
    again.close()
    assert len(rows(conn)) == 1


@pytest.mark.parametrize("how", ["after a reply", "once"])
def test_the_imports_take_the_records_in(world, conn, how):
    transcript = world.top / f"{SESSION}.jsonl"
    transcript.write_text(json.dumps({"type": "assistant", "timestamp": "2026-12-01T10:00:00.000Z", "cwd": "/x",
                                      "message": {"role": "assistant", "id": "m", "content": [{"type": "text", "text": "x"}]}}))
    world.keep()
    if how == "once":
        said = world.ww("analytics", "once")
    else:
        said = world.ww("analytics", "import-session", input=json.dumps({"session_id": SESSION, "transcript_path": str(transcript)}))
    assert said.code == 0 and len(rows(conn)) == 1


# ── TST-DX ──────────────────────────────────────────────────────────────────


def test_a_file_goes_after_48_hours_when_it_is_stored(world, conn):
    old, young = world.keep(49), world.keep(47)
    (world.asks / f"{old['call']}.lock").touch()
    asks.take_in(conn)
    assert [p.name for p in world.asks.iterdir()] == [f"{young['call']}.json"] and len(rows(conn)) == 2


def test_a_running_call_keeps_its_file(world, conn):
    old = world.keep(49, ("running",))
    with world.alive(old):
        asks.take_in(conn)
        assert len(list(world.asks.iterdir())) == 2 and [s for s, _ in states(conn).values()] == ["running"]


def test_what_cannot_be_read_stops_no_import(world, conn):
    kept = [world.keep(hours) for hours in (49, 47, 48.5, 47.5, 48.6, 47.6)]
    old, young = kept[0]["call"], kept[1]["call"]
    for call in (old, young):
        (world.asks / f"{call}.json").write_bytes(os.urandom(300))
        (world.asks / f".{call}.json.abc123").write_text("{")
    (world.asks / f"{kept[2]['call']}.json").write_text('{"call": 1, "seats": [3]}')
    (world.asks / f"{kept[3]['call']}.json").write_text("[]")
    (world.asks / f"{kept[4]['call']}.json").write_text(json.dumps(kept[4]).replace('"astra"', '"\\ud800"'))
    (world.asks / "20200101T000000Z-aaaaaa.lock").touch()
    (world.asks / "somebody's own.txt").touch()
    asks.take_in(conn)
    assert {p.name for p in world.asks.iterdir()} == {f"{young}.json", f".{young}.json.abc123", f"{kept[3]['call']}.json",
                                                     f"{kept[5]['call']}.json", "somebody's own.txt"}
    assert set(rows(conn)) == {(kept[5]["call"], "astra")}


# ── TST-DY ──────────────────────────────────────────────────────────────────


def test_an_older_state_does_not_undo_a_newer_one(world, conn):
    record = world.keep(1, ("running",))
    with world.alive(record):
        asks.take_in(conn)
        done = {**record["seats"][0], "state": "done", "ended": "2026-12-28T14:15:02Z", "seconds": 12}
        world.put({**record, "seats": [done]})
        asks.take_in(conn)
        world.put(record)
        asks.take_in(conn)
    (row,) = rows(conn).values()
    assert (row["state"], row["ended"], row["seconds"]) == ("done", "2026-12-28T14:15:02Z", 12)


def _import(go):
    conn = get_db()
    go.wait()
    asks.take_in(conn)
    conn.close()


def test_two_imports_at_once(world, conn):
    context = multiprocessing.get_context("fork")
    for n in range(10):
        kept = [world.keep(n + 0.01 * k, ("done", "running")) for k in range(20)]
        go = context.Event()
        both = [context.Process(target=_import, args=(go,)) for _ in range(2)]
        for one in both:
            one.start()
        go.set()
        for one in both:
            one.join(60)
        assert [one.exitcode for one in both] == [0, 0]
        found = states(conn)
        for record in kept:
            held = json.loads((world.asks / f"{record['call']}.json").read_text())
            assert {found[record["call"], s["seat"]] for s in held["seats"]} == {("done", None), ("failed", "broken off")}


# ── TST-DZ ──────────────────────────────────────────────────────────────────


def test_a_running_row_without_a_file_is_broken_off(world, conn):
    world.hold("codex")
    calls = [world.start("ask", "astra", "--input", "q.md", "--out", f"out{n}") for n in range(2)]
    try:
        wait_until(lambda: len(world.kept()) == 2)
        asks.take_in(conn)
        first, second = [json.loads((world.work / f"out{n}/facts.json").read_text())["call"] for n in range(2)]
        assert set(states(conn).values()) == {("running", None)}
        calls[0].kill()
        calls[0].wait()
        (world.asks / f"{first}.json").unlink()
        asks.take_in(conn)
        assert states(conn) == {(first, "astra"): ("failed", "broken off"), (second, "astra"): ("running", None)}
        assert rows(conn)[first, "astra"]["found"] and rows(conn)[first, "astra"]["ended"] is None
    finally:
        world.let_go("codex")
        calls[1].communicate(timeout=30)
        calls[0].communicate(timeout=30)


def test_a_call_that_began_after_the_list(world, conn, monkeypatch):
    """Another import stored it while this one went through its list."""
    real, held = asks._store, []

    def store(conn, record):
        real(conn, record)
        if not held:
            held.append(world.keep(0, ("running",)))
            real(conn, held[0])

    world.keep(1)
    monkeypatch.setattr(asks, "_store", store)
    asks.take_in(conn)
    assert states(conn)[held[0]["call"], "astra"] == ("running", None)


def test_the_clock_of_the_import(world, conn):
    record = world.keep(1, ("running",))
    asks.take_in(conn, datetime(2026, 12, 28, 14, 15, 2, tzinfo=timezone.utc))
    assert rows(conn)[record["call"], "astra"]["found"] == "2026-12-28T14:15:02Z"


def test_a_database_that_is_locked_loses_nothing(world, conn, monkeypatch):
    world.keep(49)
    other = sqlite3.connect(conn.execute("PRAGMA database_list").fetchone()["file"])
    other.execute("BEGIN IMMEDIATE")
    conn.execute("PRAGMA busy_timeout=50")
    with pytest.raises(sqlite3.OperationalError):
        asks.take_in(conn)
    other.rollback()
    other.close()
    conn.rollback()
    assert len(world.kept()) == 1
    asks.take_in(conn)
    assert world.kept() == [] and len(rows(conn)) == 1
