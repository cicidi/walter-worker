"""The roster: which session belonged to which team (walter-worker-swarm DSGN-G).

Claude Code names a team ``session-`` followed by the first eight characters of
its lead's session id, and writes the team and the member's name on the lines
of each teammate's transcript. The lead's own transcript carries neither, but it
has the answer to each start of a teammate, with the member's name and its team.
After /clear a lead has a new session id and keeps its team, so that answer says
who leads a teammate, and the team's name only when no such answer was read.
"""
from __future__ import annotations

import sqlite3

from .. import places

PREFIX = "session-"


def lead_prefix(team: str | None) -> str | None:
    """The start of the lead's session id that a team's name holds. None for a name of another shape."""
    if not team or not team.startswith(PREFIX) or len(team) == len(PREFIX):
        return None
    return team[len(PREFIX):]


def marked(sid: str) -> bool:
    """Whether the session used a skill of a lead, `worktree-lead` or `lead-watch`: the hooks then leave a mark."""
    return bool(sid) and (places.folder() / "analytics" / "sessions" / sid / "lead").is_file()


def leads(sid: str, name: str = "") -> bool:
    """Whether the session is a lead: by the mark, by the name `ww lead start` gives, or because a teammate is stored for it."""
    if marked(sid) or name.endswith("-lead"):
        return True
    from .db import _default_db_path

    path = _default_db_path()
    if not sid or not path.is_file():
        return False
    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=0.2)
    try:
        return conn.execute("SELECT 1 FROM sessions WHERE lead_session = ? OR lead_session IS NULL AND team = ? LIMIT 1",
                            (sid, PREFIX + sid[:8])).fetchone() is not None
    except sqlite3.Error:  # busy, or a store from before the teams: it is asked again in five seconds
        return False
    finally:
        conn.close()


def link(conn: sqlite3.Connection, sid: str, team: str | None) -> None:
    """Join a session and its team, whichever of the two was stored first.

    A teammate gets its lead's session once that session is known. A session
    that turns out to lead a team is written into the members stored before it.
    A lead that is known already stays: `started` may have named it.
    """
    if prefix := lead_prefix(team):
        lead = conn.execute(
            "SELECT id FROM sessions WHERE id LIKE ? AND id != ? ORDER BY created_at LIMIT 1",
            (prefix + "%", sid)).fetchone()
        conn.execute("UPDATE sessions SET lead_session = ? WHERE id = ? AND lead_session IS NULL", (lead[0] if lead else None, sid))
    conn.execute("UPDATE sessions SET lead_session = ? WHERE team = ? AND id != ? AND lead_session IS NULL", (sid, PREFIX + sid[:8], sid))


def started(conn: sqlite3.Connection, sid: str, team: str, name: str, ts: str) -> None:
    """Session `sid` started the teammate `name` at `ts`: the first session of that name that began since is led by it."""
    mate = conn.execute("SELECT id FROM sessions WHERE team = ? AND agent_name = ? AND created_at >= ? AND id != ? "
                        "ORDER BY created_at LIMIT 1", (team, name, ts, sid)).fetchone()
    if mate:
        conn.execute("UPDATE sessions SET lead_session = ? WHERE id = ?", (sid, mate[0]))
        conn.execute("DELETE FROM session_relations WHERE kind = 'parent' AND known_by = 'roster' AND other_id = ? AND session_id != ?",
                     (mate[0], sid))


def members(conn: sqlite3.Connection, team: str) -> dict:
    """A team's lead and its members, the oldest member first. The lead is None while its session is not stored.

    Of a lead that used /clear it is the session that started the newest member.
    """
    prefix = lead_prefix(team)
    lead = conn.execute(
        "SELECT id, name, cwd, created_at, closed_at FROM sessions WHERE id = "
        "(SELECT lead_session FROM sessions WHERE team = ? AND lead_session IS NOT NULL ORDER BY created_at DESC LIMIT 1)",
        (team,)).fetchone() or conn.execute(
        "SELECT id, name, cwd, created_at, closed_at FROM sessions WHERE id LIKE ? AND (team IS NULL OR team != ?) "
        "ORDER BY created_at LIMIT 1", (prefix + "%", team)).fetchone() if prefix else None
    rows = conn.execute(
        "SELECT id, agent_name, name, cwd, created_at, closed_at FROM sessions WHERE team = ? ORDER BY created_at, id",
        (team,)).fetchall()
    keys = ("id", "agent_name", "name", "cwd", "created_at", "closed_at")
    return {
        "team": team,
        "lead": dict(zip(("id", "name", "cwd", "created_at", "closed_at"), lead)) if lead else None,
        "members": [dict(zip(keys, row)) for row in rows],
    }


def in_checkout(conn: sqlite3.Connection, cwd: str) -> list[dict]:
    """The sessions that ran in one folder, the newest first, each with its team and its name there."""
    rows = conn.execute(
        "SELECT id, name, team, agent_name, lead_session, created_at, closed_at FROM sessions "
        "WHERE cwd = ? ORDER BY COALESCE(closed_at, created_at) DESC, id", (cwd,)).fetchall()
    keys = ("id", "name", "team", "agent_name", "lead_session", "created_at", "closed_at")
    return [dict(zip(keys, row)) for row in rows]
