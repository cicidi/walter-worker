"""How sessions relate: parent, sibling, adversarial (web-dashboard DSGN-EF, PRD-GC).

A subagent runs inside a session and is none itself.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

PAUSE = timedelta(minutes=30)  # a longer one is idle time, as in the active minutes of a session

Stretch = tuple[datetime, datetime]


def _add(conn: sqlite3.Connection, one: str, other: str, kind: str, ts: str, known_by: str) -> None:
    conn.execute("INSERT OR IGNORE INTO session_relations (session_id, other_id, kind, ts, known_by) VALUES (?, ?, ?, ?, ?)",
                 (one, other, kind, ts, known_by))


def _features(conn: sqlite3.Connection, sid: str) -> set[str]:
    """What a session worked on: the features of the files it changed, from the log of the feature gate, and the one
    the hook importer stored."""
    from ..handoff import read_edits

    logged = read_edits(Path.home() / ".coworker" / "analytics" / "sessions" / sid)
    stored = conn.execute("SELECT feature FROM sessions WHERE id = ?", (sid,)).fetchone()[0]
    return {f for f in (stored, *(row.get("feature") for row in logged if isinstance(row, dict))) if f}


def _at_work(conn: sqlite3.Connection, sid: str) -> list[Stretch]:
    """The stretches of time in which something happened in a session, without its pauses."""
    found: list[Stretch] = []
    for (ts,) in conn.execute("""SELECT ts FROM messages WHERE session_id = ?1 AND ts != ''
                                 UNION SELECT ts FROM tool_calls WHERE session_id = ?1 AND ts != '' ORDER BY 1""", (sid,)):
        try:
            at = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            continue
        if at.tzinfo is None:
            continue
        if found and at - found[-1][1] <= PAUSE:
            found[-1] = (found[-1][0], at)
        else:
            found.append((at, at))
    return found


def _together(some: list[Stretch], others: list[Stretch]) -> datetime | None:
    """When two sessions were first at work at the same time; None when they never were."""
    return min((max(a[0], b[0]) for a in some for b in others if max(a[0], b[0]) <= min(a[1], b[1])), default=None)


def update(conn: sqlite3.Connection, sid: str) -> None:
    """Store what the database and the edit logs tell about one session and the others. The caller commits."""
    for lead, mate, since in conn.execute(
            "SELECT lead_session, id, created_at FROM sessions WHERE lead_session IS NOT NULL AND ? IN (id, lead_session)",
            (sid,)).fetchall():
        _add(conn, lead, mate, "parent", since, "roster")

    near = conn.execute("""
        SELECT o.id, o.team = s.team AS mates, MAX(s.created_at, o.created_at) FROM sessions s JOIN sessions o ON o.id != s.id
        WHERE s.id = ? AND (o.team = s.team OR (o.created_at <= s.closed_at AND s.created_at <= o.closed_at))
          AND COALESCE(s.lead_session, '') != o.id AND COALESCE(o.lead_session, '') != s.id
          AND NOT EXISTS (SELECT 1 FROM session_relations WHERE kind = 'sibling'
                          AND session_id = MIN(s.id, o.id) AND other_id = MAX(s.id, o.id))""", (sid,)).fetchall()
    mine = _features(conn, sid) if any(not mates for _, mates, _ in near) else set()
    worked = None
    for other, mates, since in near:
        if mates:
            _add(conn, *sorted((sid, other)), "sibling", since, "roster")
        elif mine & _features(conn, other):
            worked = worked or _at_work(conn, sid)
            if first := _together(worked, _at_work(conn, other)):
                _add(conn, *sorted((sid, other)), "sibling", first.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z", "feature")


def against(conn: sqlite3.Connection, sid: str, other: str) -> None:
    """Session `sid` was started to argue against `other`. A pair is stored once, whichever of the two says it."""
    if not conn.execute("SELECT 1 FROM session_relations WHERE kind = 'adversarial' AND session_id = ? AND other_id = ?",
                        (other, sid)).fetchone():
        _add(conn, sid, other, "adversarial", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "command")
    conn.commit()
