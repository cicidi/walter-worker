"""The roster: a teammate's team, its name there and its lead (walter-worker-swarm TST-E, TST-F)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

LEAD = "f4016f24-db52-4767-bd06-fd63f6f321cc"
MATE = "30ac9916-feb1-43aa-b1b4-c0f6edd5b32a"
TEAM = "session-f4016f24"


@pytest.fixture
def db():
    from coworker.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    yield conn
    conn.close()


def _transcript(folder: Path, sid: str, minute: int, **marks) -> Path:
    """A transcript of one prompt and one reply. `marks` go on both lines, as Claude Code writes a teammate's."""
    lines = [
        {"type": "user", "timestamp": f"2026-12-25T10:{minute:02d}:00.000Z", "cwd": "/home/u/project/app",
         "sessionId": sid, "message": {"role": "user", "content": "Reply READY."}, **marks},
        {"type": "assistant", "timestamp": f"2026-12-25T10:{minute:02d}:05.000Z", "cwd": "/home/u/project/app",
         "sessionId": sid, "message": {"role": "assistant", "id": f"msg_{sid[:4]}", "model": "claude-haiku-5-5",
                                       "content": [{"type": "text", "text": "READY"}]}, **marks},
    ]
    path = folder / f"{sid}.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in lines))
    return path


def _row(conn, sid):
    return conn.execute("SELECT team, agent_name, lead_session FROM sessions WHERE id = ?", (sid,)).fetchone()


def test_import_fills_team_and_name(db, tmp_path):
    """TST-E: a teammate's transcript gives its team and its name; one without them leaves both empty."""
    from coworker.analytics.auto_import import import_claude_jsonl

    import_claude_jsonl(_transcript(tmp_path, MATE, 1, teamName=TEAM, agentName="impl-1"), db)
    import_claude_jsonl(_transcript(tmp_path, LEAD, 0, agentName="app-lead"), db)

    assert _row(db, MATE)[:2] == (TEAM, "impl-1")
    # A session named with `claude -n` has an agentName and no team: it is in no team.
    assert _row(db, LEAD)[:2] == (None, None)


@pytest.mark.parametrize("lead_first", [True, False])
def test_lead_and_members(db, tmp_path, lead_first):
    """TST-F: the lead is the session whose id the team's name starts, whichever was stored first."""
    from coworker.analytics import roster
    from coworker.analytics.auto_import import import_claude_jsonl

    lead = _transcript(tmp_path, LEAD, 0)
    mate = _transcript(tmp_path, MATE, 1, teamName=TEAM, agentName="impl-1")
    for path in ((lead, mate) if lead_first else (mate, lead)):
        import_claude_jsonl(path, db)

    assert _row(db, MATE)[2] == LEAD
    team = roster.members(db, TEAM)
    assert team["lead"]["id"] == LEAD
    assert [(m["id"], m["agent_name"]) for m in team["members"]] == [(MATE, "impl-1")]
    # The roster outlives the sessions: both are closed, and the team is still listed.
    assert team["lead"]["closed_at"] and team["members"][0]["closed_at"]
    assert [s["id"] for s in roster.in_checkout(db, "/home/u/project/app")] == [MATE, LEAD]


def test_team_name_of_another_shape_has_no_lead():
    from coworker.analytics import roster

    assert roster.lead_prefix("session-f4016f24") == "f4016f24"
    assert roster.lead_prefix("my-team") is None
    assert roster.lead_prefix(None) is None


def test_old_database_gets_the_columns(tmp_path):
    """The migration adds the three columns to a database made before them and keeps its rows."""
    from coworker.analytics.db import get_db

    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY, ide TEXT NOT NULL, project TEXT, cwd TEXT, "
                "model TEXT, feature TEXT, branch TEXT, created_at TEXT NOT NULL, closed_at TEXT)")
    old.execute("INSERT INTO sessions (id, ide, created_at) VALUES ('s1', 'claude-code', '2026-12-01T00:00:00Z')")
    old.commit()
    old.close()

    conn = get_db(path)
    assert conn.execute("SELECT team, agent_name, lead_session FROM sessions WHERE id = 's1'").fetchone()[:] == (None, None, None)
    conn.close()
