"""What the status line showed, kept for the dashboard (analytics-dashboard DSGN-CX)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from coworker.analytics import auto_import, status_line
from coworker.analytics.db import get_db
from coworker.dashboard import live

HOOK = Path(auto_import.__file__).parent / "hooks" / "status_line.py"
GIVEN = {"session_id": "s1", "model": {"display_name": "Opus 5.5"}, "effort": {"level": "high"},
         "cost": {"total_cost_usd": 99.0, "total_lines_added": 12, "total_lines_removed": 3,
                  "total_duration_ms": 2_700_000, "total_api_duration_ms": 20_000},
         "context_window": {"total_input_tokens": 50_000, "context_window_size": 200_000}}


@pytest.fixture
def show(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))

    def run(given, *args):
        text = given if isinstance(given, str) else json.dumps(given)
        done = subprocess.run([sys.executable, str(HOOK), *args], input=text, capture_output=True, text=True,
                              env={**os.environ, "HOME": str(tmp_path)})
        assert (done.returncode, done.stdout, done.stderr) == (0, "", "")  # what it prints would stand in the status line
        return status_line.read("s1")

    return run


def test_the_figures_of_the_script_come_before_those_of_claude_code(show):
    kept = show(GIVEN, "cost=2.5", "window=1000000")
    assert kept["at"] > 0
    assert {key: kept[key] for key in ("model", "effort", "cost", "tokens", "window", "added", "removed")} == {"model": "Opus 5.5", "effort": "high", "cost": 2.5, "tokens": 50_000, "window": 1_000_000, "added": 12, "removed": 3}
    assert (kept["elapsed"], kept["api"]) == (2_700_000, 20_000)  # how long it ran, and how long it waited on the model


def test_without_the_figures_of_the_script_those_of_claude_code_stand(show):
    assert show(GIVEN, "cost=", "window=?")["cost"] == 99.0


def test_what_is_not_known_is_not_a_zero(show):
    kept = show({"session_id": "s1"})
    assert all(kept[key] is None for key in ("model", "effort", "cost", "tokens", "window", "added", "removed"))


@pytest.mark.parametrize("given", ["", "no json", "[]", {}, {"session_id": "../s1"}, {"session_id": "?"}])
def test_it_never_fails_and_never_leaves_its_folder(show, tmp_path, given):
    assert show(given) is None
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_the_cost_of_a_session_comes_from_the_status_line(show, tmp_path, monkeypatch):
    monkeypatch.setenv("COWORKER_ANALYTICS_DB", str(tmp_path / "a.db"))
    path = tmp_path / "s1.jsonl"
    path.write_text(json.dumps({"type": "user", "timestamp": "2026-12-01T00:00:00Z", "cwd": "/p/a",
                                "message": {"role": "user", "content": "Do it"}}) + "\n")

    def stored():
        conn = get_db()
        auto_import.import_claude_jsonl(path, conn)
        cost = conn.execute("SELECT cost FROM session_stats WHERE session_id = 's1'").fetchone()[0]
        conn.close()
        return cost

    assert stored() == 0
    show(GIVEN, "cost=2.5")
    assert stored() == 2.5


@pytest.fixture
def draw(show, tmp_path):
    """One drawing of the status line in a run of the session: the run's process, its cost and added lines."""
    process = tmp_path / ".coworker/analytics/sessions/s1/process"
    process.parent.mkdir(parents=True)

    def once(run, cost, added=0, whole=None):
        process.write_text(f"{run} Mon Dec 14 10:00:00 2026\n")
        kept = show({"session_id": "s1", "cost": {"total_cost_usd": cost, "total_lines_added": added}},
                    f"cost={cost if whole is None else whole}")
        return kept["cost"], kept["added"]

    return once


def test_a_resumed_session_keeps_what_its_earlier_runs_cost(draw):
    assert draw(1, 60.0, 100) == (60.0, 100)
    assert draw(2, 0.5, 2) == (60.5, 102)  # the counter starts again
    assert draw(2, 2.0, 5) == (62.0, 105)
    assert draw(3, 0.0, 0) == (62.0, 105)
    assert draw(3, 1.0, 1) == (63.0, 106)


def test_the_times_of_earlier_runs_are_kept(show, tmp_path):
    """TST-EQ: a resumed run whose times start again from zero keeps those of the run before; the cost that went on is not added twice."""
    process = tmp_path / ".coworker/analytics/sessions/s1/process"
    process.parent.mkdir(parents=True)

    def once(run, cost, elapsed, api):
        process.write_text(f"{run} Mon Dec 14 10:00:00 2026\n")
        kept = show({"session_id": "s1", "cost": {"total_cost_usd": cost, "total_duration_ms": elapsed, "total_api_duration_ms": api}})
        return kept["cost"], kept["elapsed"], kept["api"]

    assert once(1, 5.0, 600_000, 60_000) == (5.0, 600_000, 60_000)
    assert once(2, 5.5, 1_000, 500) == (5.5, 601_000, 60_500)  # the cost went on, the times started again
    assert once(2, 6.0, 2_000, 900) == (6.0, 602_000, 60_900)


def test_a_counter_that_goes_on_after_a_resume_is_not_added_twice(draw):
    draw(1, 60.0, 100)
    assert draw(2, 60.0, 100) == (60.0, 100)
    assert draw(2, 61.0, 101) == (61.0, 101)


def test_a_drawing_that_comes_late_changes_no_total(draw):
    draw(1, 60.0, 100)
    assert draw(1, 59.9, 99) == (60.0, 100)
    assert draw(1, 0.5, 1) == (60.0, 100)  # a new run, before its process is recorded
    assert draw(2, 0.6, 2) == (60.6, 102)


def test_a_cost_worked_out_from_the_whole_transcript_is_not_added(draw):
    draw(1, 60.0, 100, whole=4.0)
    assert draw(2, 0.5, 2, whole=4.1) == (4.1, 102)
    draw(3, 5.0)  # Claude's own figure, then the session turns to a model the script prices
    assert draw(3, 6.0, whole=1.5)[0] == 1.5


def test_the_board_takes_the_window_of_the_status_line(show):
    assert live._shown("s1", {"tokens": 10, "percent": 7}) == (None, {"tokens": 10, "percent": 7})
    show(GIVEN, "cost=2.5", "window=500000")
    status, context = live._shown("s1", {"tokens": 100_000, "percent": None})
    assert context == {"tokens": 100_000, "percent": 20} and status["cost"] == 2.5
    assert live._shown("s1", None)[1] == {"tokens": 50_000, "percent": 10}  # the transcript tells nothing yet
    assert live._shown("s1", {"tokens": None, "compacted": 9})[1] == {"tokens": None, "compacted": 9}


def test_the_first_figure_of_a_session_is_kept(draw, tmp_path):
    """TST-HF: a session that goes on from another under a new id starts with the cost of that one."""
    draw(1, 3.0)
    draw(1, 3.5)
    draw(2, 0.5)
    assert status_line.read("s1")["first"] == 3.0
    path = tmp_path / ".coworker/analytics/status/s1.json"
    path.write_text(json.dumps({"cost": 4.0}))  # written before the figure was kept: the first one is not known any more
    draw(2, 5.0)
    assert status_line.read("s1")["first"] is None
