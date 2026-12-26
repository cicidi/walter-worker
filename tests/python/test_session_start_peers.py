"""A new session is told which sessions run in its checkout (walter-worker-swarm TST-I)."""
from __future__ import annotations

HERE, THERE = "/home/u/project/app-worktrees/search", "/home/u/project/app-worktrees/app"
LIVE = [
    {"id": "aaaaaaaa-1", "state": "working", "cwd": HERE, "name": "search-lead", "prompt": "Split the plan into tasks"},
    {"id": "bbbbbbbb-2", "state": "idle", "cwd": HERE, "name": "Ranking", "team": "session-aaaaaaaa", "agent_name": "impl-1", "prompt": ""},
    {"id": "cccccccc-3", "state": "working", "cwd": THERE, "name": "elsewhere", "prompt": "Fix the build"},
    {"id": "dddddddd-4", "state": "ended", "cwd": HERE, "name": "finished", "prompt": "Old work"},
    {"id": "eeeeeeee-5", "state": "working", "cwd": HERE, "name": "me", "prompt": "Hello"},
]


def _facts(monkeypatch, tmp_path, live, root=HERE):
    from coworker import facts
    from coworker.dashboard import live as live_module

    monkeypatch.setattr(live_module, "live_sessions", lambda: {"now": 0, "sessions": live})
    monkeypatch.setattr(facts, "load_feature", lambda name: None)
    monkeypatch.setattr(facts, "checkout", lambda root: [f"- This checkout: {root}"])
    monkeypatch.setattr(facts, "other_checkouts", lambda feature, root: [])
    monkeypatch.setattr(facts, "docs_folder", lambda feature, root: None)
    monkeypatch.setattr(facts, "state_notes", lambda root: [])
    return facts.facts("search", root, "eeeeeeee-5")


def test_names_the_two_in_its_checkout_and_not_the_third(monkeypatch, tmp_path):
    text = _facts(monkeypatch, tmp_path, LIVE)
    assert "Other sessions running now in this checkout" in text
    assert "search-lead (working, id aaaaaaaa), last asked: Split the plan into tasks" in text
    assert "Ranking (idle, impl-1 in team session-aaaaaaaa, id bbbbbbbb)" in text
    for absent in ("elsewhere", "finished", "me (working"):
        assert absent not in text


def test_with_none_it_adds_nothing(monkeypatch, tmp_path):
    text = _facts(monkeypatch, tmp_path, [LIVE[2], LIVE[4]])
    assert "Other sessions" not in text and text.splitlines()[1] == f"- This checkout: {HERE}"
