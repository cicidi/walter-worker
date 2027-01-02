"""The names of a set come back after the choice, and the choice goes into the record (walter-worker-swarm PRD-BS; TST-LB to TST-LF)."""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import sqlite3
import time

import pytest

from team_world import THREE
from test_team_blind import FIXED, written

WRITERS = ("astra", "glm", "deepseek")
SHOWN = (*WRITERS, "gpt-6.3-astra", "glm-5.4", "deepseek-v4-pro", "codex", "opencode")


@pytest.fixture
def three(team):
    team.begin("--team", "three", "--texts", "100")
    step = written(team, **{seat: (f"The plan of {seat}", model) for seat, model in
                            (("astra", "gpt-6.3-astra"), ("glm", "glm-5.4"), ("deepseek", None))})
    team.blind(step)
    return team


def no_name(said):
    shown = (said.out + said.err).lower()
    assert not any(word in shown for word in SHOWN), said.out + said.err


def asked(team):
    """What `ww session asked` says of the seats of the first step."""
    said = team.world.ww("session", "asked", "--json")
    assert said.code == 0, said.err
    return {row["seat"]: row["chosen"] for row in json.loads(said.out) if row["role"] == "test-plan"}


# ── TST-LC ──────────────────────────────────────────────────────────────────


def test_no_name_before_a_choice(three):
    key = three.run / "blind-1.json"
    for chosen in ("D", "b", "AB", ""):
        said = three.reveal(chosen, good=False)
        assert said.code == 2 and "A, B, C" in said.err
        no_name(said)
    said = three.world.ww("team", "reveal", "run/blind-1")
    assert said.code == 2 and "--chosen" in said.err
    no_name(said)
    for folder in ("run/01-test-plan", "run", "run/nothing"):
        said = three.world.ww("team", "reveal", folder, "--chosen", "A")
        assert said.code == 2 and "no set" in said.err
        no_name(said)
    kept = key.read_bytes()
    without = json.loads(kept)
    del without["copies"]["A"]["model_answered"]
    blank = json.loads(kept)
    blank["copies"]["A"]["model_answered"] = " "
    for broken in (b"", b"{", json.dumps({"copies": {"a": {}}}).encode(), json.dumps(without).encode(), json.dumps(blank).encode()):
        key.write_bytes(broken)
        said = three.reveal("A", good=False)
        assert said.code == 2
        no_name(said)
    key.unlink()
    no_name(three.reveal("A", good=False))
    key.write_bytes(kept)
    three.run.chmod(0o500)
    try:
        said = three.reveal("A", good=False)
    finally:
        three.run.chmod(0o700)
    assert said.code == 1 and "cannot be kept" in said.err
    no_name(said)
    assert not (three.run / "blind-1.chosen.json").exists()


def test_the_names_come_back_right(three):
    said = three.reveal("B")
    key = three.key()
    lines = {line[0]: line for line in said.out.splitlines() if re.match(r"[A-C]: ", line)}
    assert sorted(lines) == ["A", "B", "C"]
    for letter, copy in key["copies"].items():
        assert all(word in lines[letter] for word in (copy["seat"], copy["model_asked"], copy["file"]))
        assert (copy["model_answered"] or "unknown") in lines[letter]
    assert "final" in said.out and "ww session asked-note" in said.out
    written(three, file="t.md", **{seat: (f"Second {seat}", None) for seat in WRITERS})
    three.blind("02-test-plan")
    assert "Chosen: none" in three.reveal("none", "blind-2").out


# ── TST-LD ──────────────────────────────────────────────────────────────────


def test_a_choice_is_final(three):
    first = three.reveal("A").out
    assert three.reveal("A").out == first
    for other in ("B", "none"):
        said = three.reveal(other, good=False)
        assert said.code == 2 and "final" in said.err
        no_name(said)
    assert json.loads((three.run / "blind-1.chosen.json").read_text())["chosen"] == "A"
    assert sorted(asked(three).values()) == [False, False, True]


def test_two_sets_with_one_answer_have_one_choice(three):
    three.answers(deepseek={"error": "Insufficient balance"})
    three.step("test-plan", file=three.write("t.md", "Another"))
    three.answers(deepseek={"pieces": ["late"]})
    three.step("test-plan", "--seat", "deepseek", file="t.md")
    three.blind("02-test-plan")  # a set of two: blind-2
    three.blind("02-test-plan", "03-test-plan")  # the same answers and one more: blind-3
    three.reveal("A", "blind-2")
    said = three.reveal("A", "blind-3", good=False)
    assert said.code == 2 and "names are known" in said.err
    no_name(said)
    said = three.blind("02-test-plan", "03-test-plan", good=False)  # the set that is there already is not given out again
    assert said.code == 2 and "names are known" in said.err and "blind-3" not in said.out
    for n in range(10):
        run = f"r{n}"
        three.begin("--team", "three", run=run)
        three.answers(deepseek={"error": "Insufficient balance"})
        three.step("test-plan", run=run)
        three.answers(deepseek={"pieces": ["late"]})
        three.step("test-plan", "--seat", "deepseek", run=run)
        three.blind("01-test-plan", run=run)
        three.blind("01-test-plan", "02-test-plan", run=run)
        calls = [three.start("team", "reveal", f"{run}/{blind}", "--chosen", "A") for blind in ("blind-1", "blind-2")]
        ended = [(call.communicate(timeout=60), call.returncode) for call in calls]
        assert sorted(code for _, code in ended) == [0, 2]
        assert [os.path.exists(three.work / run / f"{blind}.chosen.json") for blind in ("blind-1", "blind-2")].count(True) == 1
        for (out, err), code in ended:
            assert ("Chosen: A" in out) == (code == 0)


# ── TST-LE ──────────────────────────────────────────────────────────────────


def test_the_choice_goes_into_the_record(three):
    said = three.reveal("B")
    chosen = three.key()["copies"]["B"]["seat"]
    assert asked(three) == {seat: seat == chosen for seat in WRITERS}
    other = next(seat for seat in WRITERS if seat != chosen)
    line = next(line.strip() for line in said.out.splitlines() if f" {other} --chosen" in line).split("   ")[0]
    assert three.world.ww(*line.split()[1:]).code == 0
    assert asked(three)[other] is True and json.loads((three.run / "blind-1.chosen.json").read_text())["chosen"] == "B"
    assert three.world.ww("session", "asked-note", three.key()["copies"]["B"]["call"], chosen, "--not-chosen").code == 0
    three.reveal("B")  # the same choice again: the owner's corrections stay
    assert asked(three) == {seat: seat == other for seat in WRITERS}
    written(three, file="t.md", **{seat: (f"Again {seat}", None) for seat in WRITERS})
    three.blind("02-test-plan")
    three.reveal("none", "blind-2")
    rows = json.loads(three.world.ww("session", "asked", "--json").out)
    assert [row["chosen"] for row in rows if row["call"] == three.key("blind-2")["copies"]["A"]["call"]] == [False] * 3


def test_a_locked_database_costs_only_the_record(three):
    from ww.analytics import db

    conn = db.get_db()
    conn.execute("BEGIN EXCLUSIVE")
    connect = sqlite3.connect
    three.patch.setattr("ww.analytics.db.sqlite3.connect", lambda *a, **k: connect(*a, **{**k, "timeout": 0.2}))
    try:
        said = three.reveal("A", good=False)
    finally:
        conn.rollback()
        conn.close()
    assert said.code == 1 and "not stored" in said.err and all(f"{letter}: " in said.out for letter in "ABC")
    assert three.reveal("A").code == 0 and sorted(asked(three).values()) == [False, False, True]


def test_a_call_without_a_record(three):
    call = three.key()["copies"]["A"]["call"]
    for file in three.asks.glob(f"{call}.*"):
        file.unlink()
    three.patch.setattr("ww.asks.take_in", lambda conn, at=None: None)
    said = three.reveal("A", good=False)
    assert said.code == 1 and said.err.count("not stored") == 3 and all(f"{letter}: " in said.out for letter in "ABC")


# ── TST-LB ──────────────────────────────────────────────────────────────────


def test_no_name_without_a_kept_choice(three):
    for n in range(60):  # until a killed call has kept its choice; on a busy machine that takes longer
        call = three.start("team", "reveal", "run/blind-1", "--chosen", "A")
        time.sleep(min(n * 0.02, 2))
        call.send_signal(signal.SIGKILL)
        out, _ = call.communicate(timeout=30)
        kept = (three.run / "blind-1.chosen.json").exists()
        assert kept or not any(word in out for word in WRITERS)
        if kept:
            break
    said = three.reveal("B", good=False)
    assert said.code == (2 if kept else 0), said.out + said.err
    again = three.reveal("A" if kept else "B", good=False)
    assert again.code == 0, again.out + again.err
    assert sorted(asked(three).values()) == [False, False, True]


def test_a_choice_that_holds_no_choice_names_nobody(three):
    for held in ("[]", '"A"', "{}", '{"chosen": 1}'):
        (three.run / "blind-1.chosen.json").write_text(held)
        said = three.reveal("A", good=False)
        assert said.code == 2 and "holds no choice" in said.err and "Traceback" not in said.err, said.out + said.err
        no_name(said)


def test_a_correction_while_the_choice_is_stored_again_stays(three, monkeypatch):
    """The owner corrects a seat between the moment a repeated reveal looks at it and the moment it writes."""
    from ww import asks
    from ww.analytics import db

    three.reveal("B")
    copy = three.key()["copies"]["B"]
    real = db.get_db
    with contextlib.closing(real()) as conn:  # as when the first reveal could not store this seat
        conn.execute("UPDATE asks SET chosen = NULL WHERE call = ? AND seat = ?", (copy["call"], copy["seat"]))
        conn.commit()

    class Looking:
        def __init__(self, conn):
            self.conn = conn

        def __getattr__(self, name):
            return getattr(self.conn, name)

        def execute(self, sql, params=()):
            found = self.conn.execute(sql, params)
            if sql.startswith("SELECT * FROM asks") and copy["seat"] in params:
                row = found.fetchone()
                with contextlib.closing(real()) as owner:
                    asks.note(owner, copy["call"], copy["seat"], chosen=False)
                return type("Looked", (), {"fetchone": lambda _: row})()
            return found

    monkeypatch.setattr(db, "get_db", lambda *a, **k: Looking(real(*a, **k)))
    three.reveal("B")
    assert asked(three)[copy["seat"]] is False


def test_a_record_of_asked_is_no_choice(three):
    """A row of `ww session asked --json` has `chosen` and `session` too, and is an ordinary text; so is whole JSON that only
    begins like a choice."""
    three.reveal("A")
    rows = json.loads(three.world.ww("session", "asked", "--json").out)
    for data in (rows, rows[0], {**rows[0], "chosen": None, "session": None}, {"chosen": "blue", "at": 1}, {"chosen": "A", "at": "noon"}):
        three.world.forget()
        three.write("row.md", json.dumps(data, indent=2))
        said = three.world.ww("ask", "fable", "--input", "row.md", "--out", "out")
        assert said.code == 0, said.err


def test_a_run_that_was_moved_keeps_its_set(three):
    three.reveal("A")
    shutil.move(three.run, three.work / "moved")
    said = three.blind("01-test-plan", run="moved")
    assert "blind-1" in said.out and "made before" in said.out and not (three.work / "moved/blind-2").exists()
    said = three.reveal("A", run="moved")
    assert str(three.work / "moved/01-test-plan") in said.out and f"{three.work}/run/" not in said.out
    assert three.reveal("B", run="moved", good=False).code == 2


def test_a_folder_without_a_key_names_nobody(three):
    shutil.copytree(three.run / "blind-1", three.run / "blind-2")
    said = three.reveal("A", "blind-2", good=False)
    assert said.code == 2 and "no set" in said.err
    no_name(said)


# ── TST-LF ──────────────────────────────────────────────────────────────────


def test_a_judge_gets_no_name(team):
    team.settings({"ask": {"teams": {"three": {**THREE, "judge": "fable"}}}})
    team.begin("--team", "three", "--texts", "100")
    plan = "I am {seat}, a plan by Codex, OpenCode and Claude Code, as the material 01-critic fable said."
    step = written(team, **{seat: (plan.format(seat=seat), None) for seat in WRITERS})
    team.blind(step)
    team.answers(fable={"pieces": ["B"]})
    team.world.forget()
    said = team.step("judge", "--with", "run/blind-1/A.md", "--with", "run/blind-1/B.md", "--with", "run/blind-1/C.md", file=team.write("j.md", "Which is best?"))
    assert said.code == 0, said.err
    (start,) = team.record()
    got = json.dumps({key: value.decode() if isinstance(value, bytes) else value for key, value in start.items()}, ensure_ascii=False).lower()
    names = [name.lower() for name in (*FIXED, *WRITERS, "gpt-6.3-astra", "glm-5.4", "deepseek-v4-pro") if name.lower() not in ("claude",)]
    text = start["text"].decode().lower()
    assert not [name for name in names if re.search(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z])", text)]
    assert "01-test-plan" not in got and "blind-1.json" not in got
    assert all(f"blind-1 {letter}" in start["text"].decode() for letter in "ABC")
    team.reveal("B")
    rows = json.loads(team.world.ww("session", "asked", "--json").out)
    assert {row["role"] for row in rows} == {"test-plan", "judge"} and sorted(row["chosen"] for row in rows if row["role"] == "test-plan") == [False, False, True]


def test_the_database_is_written_only_by_reveal(three):
    """ww team blind writes into the run and nowhere else."""
    before = {p: p.stat().st_mtime_ns for p in three.home.rglob("*") if p.is_file()}
    written(three, file="t.md", **{seat: (f"More {seat}", None) for seat in WRITERS})
    after_step = {p: p.stat().st_mtime_ns for p in three.home.rglob("*") if p.is_file()}
    three.blind("02-test-plan")
    assert {p: p.stat().st_mtime_ns for p in three.home.rglob("*") if p.is_file()} == after_step and before
