"""Nothing of the record ends or delays a call (walter-worker-swarm PRD-BI; TST-DP, TST-DQ, TST-DS)."""
from __future__ import annotations

import json
import os
import re
import signal
import sqlite3
import threading
import time

import pytest

from ww import asks

SEATS = ("opus", "astra", "glm")


def result(world, said):
    """What a call gave, without what changes from call to call."""
    facts = world.facts()
    for name in ("call", "started", "ended", "pid"):
        assert facts.pop(name)
    for seat in facts["seats"]:
        seat.pop("seconds")
    files = {p.name: p.read_bytes() for p in (world.work / "out").iterdir() if p.name != "facts.json"}
    return said.code, sorted(re.sub(r"after \d+ s", "after", line) for line in said.out.splitlines()), files, facts


def reference(world):
    """The same call while nothing is wrong. Its record goes, so that the next one is the only one."""
    said = world.ask(*SEATS)
    assert said.code == 0 and said.err == ""
    found = result(world, said)
    world.forget()
    for file in world.asks.iterdir():
        file.unlink()
    return found


def after_the_trouble(world):
    """The seat `glm` answers only when the trouble has happened."""
    world.hold("opencode")
    return lambda: world.let_go("opencode")


def failing(error, happened):
    def fail(*args, **more):
        happened()
        raise error
    return fail


def read_only(world, patch, happened):
    world.asks.chmod(0o500)
    happened()


def a_file(world, patch, happened):
    world.asks.rmdir()
    world.asks.touch()
    happened()


def everybody(world, patch, happened):
    patch.setattr(asks.fcntl, "flock", lambda *args: happened())


TROUBLE = {
    "read-only": (read_only, "Permission denied"),
    "a file": (a_file, "File exists"),
    "disk full": (lambda w, p, h: p.setattr(asks, "_put", failing(OSError(28, "No space left on device"), h)), "No space left on device"),
    "another error": (lambda w, p, h: p.setattr(asks, "_put", failing(RuntimeError("something else"), h)), "something else"),
    "a letter that cannot be written": (lambda w, p, h: p.setattr(asks, "_seat", failing(UnicodeEncodeError("utf-8", "\ud800", 0, 1, "no"), h)), "utf-8"),
    "no lock": (lambda w, p, h: p.setattr(asks.fcntl, "flock", failing(OSError(37, "No locks available"), h)), "No locks available"),
    "a lock for everybody": (everybody, "lock"),
    "no thread": (lambda w, p, h: p.setattr(asks.Record, "_start", failing(RuntimeError("can't start new thread"), h)), "can't start new thread"),
}


@pytest.mark.parametrize("what", TROUBLE)
def test_a_record_that_cannot_be_written_changes_nothing(world, monkeypatch, what):
    if what == "read-only" and os.getuid() == 0:
        pytest.skip("root may write everywhere")
    before, (trouble, words) = reference(world), TROUBLE[what]
    trouble(world, monkeypatch, after_the_trouble(world))
    said = world.ask(*SEATS)
    if what == "read-only":
        world.asks.chmod(0o700)
    assert result(world, said) == before
    assert re.fullmatch(r"this call is not recorded: [^\n]+\n", said.err) and words in said.err
    assert not world.asks.is_dir() or list(world.asks.iterdir()) == []


def test_an_error_of_another_kind_stops_no_seat(world):
    """The name of the model that answers holds half a pair of characters while another seat still runs."""
    happened = after_the_trouble(world)
    world.plan("codex", reply={"model": "gpt-6.3-astra\ud800"})
    timer = threading.Timer(1, happened)
    timer.start()
    said = world.ask(*SEATS)
    timer.join()
    seats = {s["seat"]: s["state"] for s in world.kept()[0]["seats"]}
    assert seats["glm"] == "done" and world.facts()["ended"] and "not recorded" not in said.err and (world.work / "out/glm.md").exists()


@pytest.mark.parametrize("what", ["locked", "broken"])
def test_the_call_never_needs_the_database(world, what):
    before, file = reference(world), world.home / ".ww/analytics/analytics.db"
    if what == "locked":
        other = sqlite3.connect(file)
        other.execute("CREATE TABLE x (y)")
        other.execute("BEGIN EXCLUSIVE")
    else:
        file.write_bytes(os.urandom(5000))
    said = world.ask(*SEATS)
    assert result(world, said) == before and said.err == "" and len(world.kept()) == 1


# ── TST-DQ ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("ended", [False, True], ids=["", "with TERM in the last second"])
def test_a_record_that_hangs_holds_nothing_up(world, monkeypatch, ended):
    def timed():
        began = time.time()
        said = world.ask("opus", "astra")
        ready = max(p.stat().st_mtime for p in (world.work / "out").iterdir())
        return said, ready - began, time.time() - began

    free, first_ready, first_ended = timed()
    world.forget()
    hang = threading.Event()
    monkeypatch.setattr(asks, "_put", lambda *args: hang.wait(60))
    if ended:
        real = asks.Record.finish

        def finish(self, say):
            threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM)).start()
            real(self, say)

        monkeypatch.setattr(asks.Record, "finish", finish)
    said, ready, whole = timed()
    hang.set()
    assert (said.code, sorted(said.out.splitlines())) == (free.code, sorted(free.out.splitlines()))
    assert world.facts()["ended"] and ready <= first_ready + 0.5 and whole <= first_ended + 1.5
    assert said.err.startswith("this call is not recorded: ") and said.err.count("\n") == 1


# ── TST-DS ──────────────────────────────────────────────────────────────────


def test_a_later_writing_that_fails_leaves_the_last_state(world, monkeypatch):
    real, written = asks._put, []

    def once(file, data):
        if written:
            raise OSError(28, "No space left on device")
        written.append(file)
        real(file, data)

    monkeypatch.setattr(asks, "_put", once)
    said = world.ask("opus", "astra")
    assert said.code == 0 and said.err.count("this call is not recorded") == 1 and said.err.count("\n") == 1
    assert [s["ok"] for s in world.facts()["seats"]] == [True, True]
    assert [s["state"] for s in world.kept()[0]["seats"]] == ["running", "running"]


def test_a_trouble_that_passes_leaves_no_gap(world, monkeypatch):
    real, tried = asks._put, []

    def not_at_first(file, data):
        tried.append(json.loads(data))
        if len(tried) == 1:
            raise OSError(28, "No space left on device")
        real(file, data)

    monkeypatch.setattr(asks, "_put", not_at_first)
    said = world.ask("opus", "astra")
    assert said.err == "" and [s["state"] for s in world.kept()[0]["seats"]] == ["done", "done"]
