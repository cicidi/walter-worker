"""`ww session asked` and `ww session asked-note` (walter-worker-swarm PRD-BK, PRD-BL; TST-ED to TST-EH)."""
from __future__ import annotations

import os
import re

import pytest

from ww import asks, places
from ww.analytics.db import get_db

ONE, OTHER = "11111111-0000-4000-8000-000000000001", "22222222-0000-4000-8000-000000000002"
FIELDS = ["call", "session", "agent", "role", "team", "about", "characters", "seat", "tool", "provider", "model_asked", "model_answered", "level", "started",
          "ended", "found", "state", "reason", "seconds", "tokens_in", "tokens_out", "points", "accepted", "chosen"]


def asked(world, *args):
    said = world.ww("session", "asked", *args, "--json")
    assert said.code == 0, said.err
    return said.json


def note(world, *args):
    return world.ww("session", "asked-note", *args)


# ── TST-ED ──────────────────────────────────────────────────────────────────


@pytest.fixture
def calls(world):
    kept = [world.keep(5, ("done", "not logged in"), agent="claude-code", session=ONE, role="critic", team="big", about="plan.md"),
            world.keep(4, agent="claude-code", session=ONE, role="tests"), world.keep(3, agent="codex", session=OTHER), world.keep(2),
            world.keep(1, ("running",), agent="codex", session=OTHER)]
    with world.alive(kept[-1]):
        yield [k["call"] for k in kept]


def test_every_asked_seat_is_printed(world, calls):
    first, second, third, nobody, running = calls
    assert [s["call"] for s in asked(world)] == [running, nobody, third, second, first, first]
    said = world.ww("session", "asked")
    lines = said.out.splitlines()
    assert said.code == 0 and len(lines) == 6 and "running" in lines[0]
    assert all(word in lines[4] for word in ("critic", "gpt-6.3-astra", "3m 05s", "11", "7", first)) and "not logged in" in lines[5]


def test_the_calls_of_one_session(world, calls):
    for name in (ONE, ONE[:8]):
        assert [s["call"] for s in asked(world, name)] == [calls[1], calls[0], calls[0]]


def test_the_fields_of_the_data(world, calls):
    data = asked(world)
    assert all(list(seat) == FIELDS for seat in data)
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", seat["started"]) for seat in data)
    assert {seat["state"] for seat in data} == {"running", "done", "failed"}
    assert (data[0]["ended"], data[1]["session"], data[1]["role"], data[4]["about"]) == (None, None, None, "plan.md")


# ── TST-EE ──────────────────────────────────────────────────────────────────


def test_nothing_to_print(world):
    said = world.ww("session", "asked")
    assert said.code == 0 and "asked" in said.out and asked(world) == []
    conn = get_db()
    conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES (?, 'claude-code', '2026-12-01T10:00:00.000Z')", (ONE,))
    conn.commit()
    conn.close()
    assert world.ww("session", "asked", ONE).code == 0 and asked(world, ONE[:8]) == []


@pytest.mark.parametrize("name", [OTHER, OTHER[:8], ONE[:7], "11111111"])
def test_an_unknown_session_is_refused(world, name):
    world.keep(session=ONE, agent="codex")
    world.keep(session=ONE[:-1] + "2", agent="codex")
    said = world.ww("session", "asked", name)
    assert said.code == 2 and said.out == "" and name in said.err


def test_a_session_that_is_not_stored_yet(world):
    call = world.keep(session=ONE, agent="codex")["call"]
    assert [s["call"] for s in asked(world, ONE)] == [call]


@pytest.mark.parametrize("command", [["asked"], ["asked-note", "20261228T141502Z-3fa9c1", "astra", "--points", "3"]], ids=["asked", "note"])
def test_a_database_that_cannot_be_used(world, command):
    file = places.folder() / "analytics/analytics.db"
    world.patch.setenv("WW_ANALYTICS_DB", str(file))
    places.mkdir(file.parent)
    file.write_bytes(os.urandom(5000))
    said = world.ww("session", *command)
    assert said.code == 1 and "database" in said.err and said.out == ""


# ── TST-EF ──────────────────────────────────────────────────────────────────


def test_a_note_replaces_one_value_and_keeps_the_others(world):
    call = world.keep()["call"]
    for args, want in ((["--points", "7"], (7, None, None)), (["--accepted", "3"], (7, 3, None)), (["--chosen"], (7, 3, True)),
                       (["--points", "9"], (9, 3, True)), (["--not-chosen"], (9, 3, False)), (["--not-chosen", "--chosen"], (9, 3, True))):
        said = note(world, call, "astra", *args)
        assert said.code == 0, said.err
        (seat,) = asked(world)
        assert (seat["points"], seat["accepted"], seat["chosen"]) == want
    text = world.ww("session", "asked").out
    assert all(word in text for word in ("9 points", "3 accepted", "chosen"))


def test_notes_stay_after_import_and_repair(world):
    from ww.analytics.repair import repair

    call = world.keep()["call"]
    assert note(world, call, "astra", "--points", "7", "--accepted", "3", "--not-chosen").code == 0
    conn = get_db()
    asks.take_in(conn)
    conn.close()
    repair(None)
    (seat,) = asked(world)
    assert (seat["points"], seat["accepted"], seat["chosen"]) == (7, 3, False)


def test_a_broken_off_seat_takes_a_note(world):
    call = world.keep(1, ("running",))["call"]
    assert note(world, call, "astra", "--points", "2").code == 0
    (seat,) = asked(world)
    assert (seat["reason"], seat["points"]) == ("broken off", 2)


# ── TST-EG ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("args", [
    ["20200101T000000Z-aaaaaa", "astra", "--points", "3"], ["LAST SIX", "astra", "--points", "3"], ["CALL", "fable", "--points", "3"],
    ["CALL", "opus", "--points", "3"], ["CALL", "glm", "--points", "3"], ["CALL", "astra", "--points", "-1"],
    ["CALL", "astra", "--points", "4", "--accepted", "5"], ["CALL", "astra", "--points", str(10**20)], ["CALL", "astra", "--accepted", "6"], ["CALL", "astra", "--points", "1"], ["CALL", "astra"],
], ids=["unknown call", "a part of the id", "another seat", "running", "failed", "negative", "more accepted", "too large", "accepted alone", "points alone", "no option"])
def test_each_refusal_stores_nothing(world, args):
    record = world.keep(1, ("done", "not logged in", "running"))
    call = record["call"]
    with world.alive(record):
        assert note(world, call, "astra", "--points", "5", "--accepted", "2").code == 0
        before = asked(world)
        said = note(world, *[{"CALL": call, "LAST SIX": call[-6:]}.get(a, a) for a in args])
        assert said.code == 2 and said.err and asked(world) == before


# ── TST-EH ──────────────────────────────────────────────────────────────────


@pytest.mark.skipif(os.getuid() == 0, reason="root may write everywhere")
def test_both_commands_need_to_write(world):
    call = world.keep()["call"]
    folder = places.folder() / "analytics"
    world.patch.setenv("WW_ANALYTICS_DB", str(folder / "analytics.db"))
    assert asked(world)
    files = [folder, *folder.iterdir()]
    for path in files:
        path.chmod(0o500 if path.is_dir() else 0o400)
    try:
        for command in (["asked"], ["asked-note", call, "astra", "--points", "1"]):
            said = world.ww("session", *command)
            assert said.code == 1 and said.err and said.out == "", command
    finally:
        for path in files:
            path.chmod(0o700)
