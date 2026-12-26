"""Recent notes first in `coworker memory search` (walter-worker-swarm TST-D)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from click.testing import CliRunner


def _note(text: str, days_ago: float, session: str) -> dict:
    when = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return {"id": text, "memory": text, "created_at": when.isoformat(),
            "metadata": {"topic": text, "source_session": session}}


@pytest.fixture
def search(monkeypatch, temp_coworker_dir):
    from coworker.cli import main
    from coworker.memory.mem0_client import Mem0Client

    class Store:
        notes: list[dict] = []
        used: list[str] = []
        asked: dict = {}

        def list_entries(self, filters=None, top_k=1000, user_id="default"):
            return self.notes

        def search(self, query, filters=None, top_k=10, track_use=True):
            self.asked = {"top_k": top_k, "track_use": track_use}
            return self.notes[:top_k]

        def mark_used(self, entries):
            self.used = [n["memory"] for n in entries]

    store = Store()
    monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls: store))
    return store, lambda *args: CliRunner().invoke(main, ["memory", "search", "ranking", *args]).output


def test_a_note_of_5_days_ago_comes_with_the_10_day_period(search):
    store, run = search
    store.notes = [_note("old rule", 20, "s-old"), _note("new rule", 5, "s-new")]
    said = run()
    assert "Notes of the last 10 days:" in said and "new rule" in said and "old rule" not in said
    assert store.used == ["new rule"], "only the notes shown count as used"
    assert store.asked == {"top_k": 50, "track_use": False}


def test_a_match_of_20_days_ago_widens_to_30_days_and_says_so(search):
    store, run = search
    store.notes = [_note("old rule", 20, "s-old"), _note("ancient rule", 200, "s-ancient")]
    said = run()
    assert "Nothing in the last 10 days; notes of the last 30 days:" in said
    assert "old rule" in said and "ancient rule" not in said


def test_only_old_notes_widen_to_all_time(search):
    store, run = search
    store.notes = [_note("ancient rule", 200, "s-ancient")]
    said = run()
    assert "Nothing in the last 10 days or the last 30 days; notes of all time:" in said and "ancient rule" in said


def test_results_of_two_sessions_come_newest_session_first(search):
    store, run = search
    store.notes = [_note("b-first", 6, "s-b"), _note("a-only", 2, "s-a"), _note("b-second", 1, "s-b")]
    said = run()
    assert said.index("b-first") < said.index("b-second") < said.index("a-only"), said


def test_days_and_all_skip_the_widening(search):
    store, run = search
    store.notes = [_note("old rule", 20, "s-old")]
    assert "No matching memories in the last 5 days" in run("--days", "5")
    assert "Notes of the last 25 days:" in run("--days", "25")
    said = run("--all", "--limit", "3")
    assert "Notes of all time:" in said and "old rule" in said and store.asked["top_k"] == 3
