"""One bad file in the folder of the records costs only itself, in every reader (walter-worker-swarm DSGN-AE to DSGN-AH; TST-EX)."""
from __future__ import annotations

import json
import os
import signal
import stat
import time
from pathlib import Path

import pytest

from ask_world import World
from test_asks_import import conn, rows, states  # noqa: F401
from test_live_asks import ONE, cards  # noqa: F401
from ww import asks
from ww.analytics import auto_import

OLD, YOUNG = 49, 2


@pytest.fixture(autouse=True)
def limit():
    """A reader that hangs fails its test."""
    def late(*_):
        raise AssertionError("it hangs")
    before = signal.signal(signal.SIGALRM, late)
    signal.alarm(20)
    yield
    signal.alarm(0)
    signal.signal(signal.SIGALRM, before)


def name_without_a_date(world, hours):
    world.asks.mkdir(parents=True)
    for kind in ("lock", "json"):
        (world.asks / f"20261301T000000Z-aaaaaa.{kind}").touch()


def value(**wrong):
    def write(world, hours):
        record = world.keep(hours, session=ONE)
        for name, bad in wrong.items():
            (record if name in record else record["seats"][0])[name] = bad
        world.put(record)
    return write


def no_file(make):
    def write(world, hours):
        file = world.asks / f"{world.keep(hours, session=ONE)['call']}.json"
        file.unlink()
        make(file)
    return write


def lock_that_is(make):
    def write(world, hours):
        call = world.keep(hours, ("running",), session=ONE)["call"]
        make(world.asks / f"{call}.lock")
        return call
    return write


BAD ={"a name without a date": name_without_a_date, "a folder": no_file(os.mkdir), "a pipe": no_file(os.mkfifo),
       "a link to nothing": no_file(lambda file: file.symlink_to("/nowhere")),
       "a number too large": value(tokens_in=2**63), "too many characters": value(characters=2**70), "a number below 0": value(tokens_out=-1),
       "seconds as text": value(seconds="abc"), "tokens as text": value(tokens_in="x"), "true for a number": value(seconds=True),
       "a number for a text": value(role=5), "a number for the session": value(session=7), "an end that is no time": value(ended="soon"),
       "a beginning that is no time": value(started="yesterday"), "no beginning": value(started=None)}
LOCKS = {"a folder": lock_that_is(os.mkdir), "a pipe": lock_that_is(os.mkfifo),
         "a link to nothing": lock_that_is(lambda file: file.symlink_to(file.parents[3] / "made-through-the-link"))}


def test_analytics_once_leaves_the_outer_home_alone(tmp_path, monkeypatch):
    outer = tmp_path / "outer-home"
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", outer / ".claude/projects")
    monkeypatch.setattr(auto_import, "SESSIONS", outer / ".ww/analytics/sessions")
    monkeypatch.setattr(auto_import, "OPCODE_DB", outer / ".local/share/opencode/opencode.db")
    isolated = World(tmp_path / "ask-world", monkeypatch)
    (isolated.home / ".ww/coworker.yaml").write_text("opencode:\n  enabled: true\n")
    stat_path = Path.stat

    def stat_inside_world(path, *args, **kwargs):
        assert not path.is_relative_to(outer), "analytics looked in the outer home"
        return stat_path(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat_inside_world)
    said = isolated.ww("analytics", "once")
    assert said.code == 0, said.err


@pytest.mark.parametrize("hours", [YOUNG, OLD], ids=["young", "old"])
@pytest.mark.parametrize("bad", BAD.values(), ids=BAD)
def test_a_bad_file_costs_only_itself(world, cards, conn, bad, hours):  # noqa: F811
    bad(world, hours)
    good, gone = world.keep(1, session=ONE)["call"], world.keep(50)["call"]
    assert [seat["call"] for seat in asks.on_cards(time.time())[ONE]] == [good]
    assert set(cards()) and [record["call"] for record in asks.look()] == [good]
    asks.take_in(conn)
    assert {call for call, _ in rows(conn)} == {good, gone} and not (world.asks / f"{gone}.json").exists()
    said = world.ww("session", "asked")
    assert said.code == 0 and len(said.out.splitlines()) == 2
    assert world.ww("analytics", "once").code == 0


@pytest.mark.parametrize("hours", [YOUNG, OLD], ids=["young", "old"])
@pytest.mark.parametrize("bad", LOCKS.values(), ids=LOCKS)
def test_a_lock_that_is_no_file_costs_only_itself(world, cards, conn, bad, hours):  # noqa: F811
    broken = bad(world, hours)
    good, gone = world.keep(1, session=ONE)["call"], world.keep(50)["call"]
    states_ = {seat["call"]: seat["state"] for seat in asks.on_cards(time.time())[ONE]}
    assert states_.pop(good) == "done" and set(states_.values()) <= {"failed"}
    asks.take_in(conn)
    assert {good, gone} <= {call for call, _ in rows(conn)} and not (world.asks / f"{gone}.json").exists()
    # Nobody can hold a lock there, so the call is gone: the import closes it, and it is running nowhere any more.
    assert {state for (call, _), state in states(conn).items() if call == broken} == {("failed", "broken off")}
    assert (world.asks / f"{broken}.json").exists() == (hours == YOUNG)
    assert not (world.home / "made-through-the-link").exists()
    data = world.ww("session", "asked", "--json").json
    assert "running" not in {seat["state"] for seat in data}


def test_a_link_that_comes_after_the_look_is_not_followed(world, monkeypatch):
    call = world.keep(1, ("running",), session=ONE)["call"]
    (world.home / "elsewhere").touch()
    (world.asks / f"{call}.lock").symlink_to(world.home / "elsewhere")
    monkeypatch.setattr(asks, "_no_lock_file", lambda lock: False)  # it was a plain file a moment before
    followed = []
    monkeypatch.setattr(asks.fcntl, "flock", lambda *args: followed.append(args))
    assert asks._lives(world.asks / f"{call}.json") and not followed


def test_a_lock_that_cannot_be_looked_at_costs_only_itself(world, cards, conn, monkeypatch):  # noqa: F811
    unseen = world.keep(1, ("running",), session=ONE)["call"]
    good = world.keep(1, session=ONE)["call"]
    real = os.lstat

    def lstat(path, *args, **more):
        if str(path).endswith(f"{unseen}.lock"):
            raise PermissionError(13, "Permission denied")
        return real(path, *args, **more)

    monkeypatch.setattr(os, "lstat", lstat)
    # Nobody can say that the call is gone, so it runs on, as with any lock that cannot be opened.
    assert {seat["call"]: seat["state"] for seat in asks.on_cards(time.time())[ONE]} == {unseen: "running", good: "done"}
    assert set(cards()) and {record["call"] for record in asks.look()} == {good, unseen}
    asks.take_in(conn)
    assert {call: state for (call, _), state in states(conn).items()} == {unseen: ("running", None), good: ("done", None)}


def test_no_text_of_a_record_steers_the_terminal(world):
    world.keep(1, role="a\x1b[31mb", about="c\x9b2Jd\ne")
    for more in ([], ["--json"]):
        said = world.ww("session", "asked", *more)
        assert said.code == 0 and not set(said.out) & {"\x1b", "\x9b"} and "a [31mb" in said.out and "c 2Jd e" in said.out


def test_a_number_that_no_table_holds_is_never_written(world):
    world.plan("claude", reply={"between": "", "tokens": [2**63, 0, 1, 0]})
    assert world.ask("opus").code == 0
    assert world.kept()[0]["seats"][0]["tokens_in"] is None


def test_the_folder_becomes_the_users_own(world):
    world.asks.mkdir(parents=True)
    world.asks.chmod(0o755)
    assert world.ask("astra").code == 0
    assert stat.S_IMODE(world.asks.stat().st_mode) == 0o700


# ── a call that writes its end just when somebody looks ─────────────────────


@pytest.fixture
def ends(world, monkeypatch):
    """A call that writes its end and lets go of its lock after a reader read its record and before it looked at the lock."""
    record = world.keep(1, ("running",), session=ONE)

    def done(file):
        record["seats"][0] |= {"state": "done", "ended": record["started"], "seconds": 0}
        world.put(record)
        return False
    monkeypatch.setattr(asks, "_lives", done)
    return record


def test_an_end_written_meanwhile_is_shown(ends):
    assert [seat["state"] for record in asks.look() for seat in record["seats"]] == ["done"]


def test_an_end_written_meanwhile_is_on_the_card(ends):
    (seat,) = asks.on_cards(time.time())[ONE]
    assert (seat["state"], seat["reason"], seat["found"]) == ("done", "", None)


def test_an_end_written_meanwhile_is_imported(world, ends, conn):  # noqa: F811
    asks.take_in(conn)
    assert list(states(conn).values()) == [("done", None)] and world.kept() == [ends]


def test_an_end_written_while_another_import_closes_it_is_imported(world, ends, conn):  # noqa: F811
    with world.alive(ends):  # somebody holds the lock again
        asks.take_in(conn)
    assert list(states(conn).values()) == [("done", None)] and json.dumps(world.kept()[0]) == json.dumps(ends)
