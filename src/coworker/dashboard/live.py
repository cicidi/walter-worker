"""Live session states for the Sessions page (analytics-dashboard DSGN-J).

The hook scripts replace one small record per session at every Claude Code
event (analytics/hooks/common.sh, record_state). This module reads those
records and adds the database's totals, so the page can show which sessions
are working right now and how far they have got.
"""

from __future__ import annotations

import time
from pathlib import Path

from . import queries_v2

RECENT_S = 24 * 3600  # a record with no event for this long is no longer listed
STALE_S = 30 * 60  # working or waiting, and silent for this long: the state is unknown


def live_dir() -> Path:
    return Path.home() / ".coworker" / "analytics" / "live"


def _read(path: Path) -> dict[str, str]:
    record = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        key, sep, value = line.partition("=")
        if sep:
            record[key] = value
    return record


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def live_sessions(now: float | None = None) -> dict:
    """Every session with an event in the last day: its state and its totals so far.

    A record counts the prompts and tool calls since the last Stop, and the
    database holds everything up to that Stop, so the two are added. Active
    time grows with the turn that is running.
    """
    now = time.time() if now is None else now
    try:
        paths = [p for p in live_dir().iterdir() if not p.name.startswith(".")]
    except OSError:
        paths = []  # no hook has written a record yet
    records = {}
    for path in paths:
        try:
            record = _read(path)
        except OSError:
            continue  # replaced or removed while it was being read
        if record.get("state") and now - _int(record.get("last")) <= RECENT_S:
            records[path.name] = record
    totals = queries_v2.session_totals(list(records))
    sessions = []
    for sid, record in records.items():
        state, last = record["state"], _int(record.get("last"))
        since = _int(record.get("since")) or last
        if state in ("working", "waiting") and now - last > STALE_S:
            # No event fires when a terminal is killed, so a silent record is not trusted.
            state, since = "unknown", last
        db = totals.get(sid, {})
        active = db.get("duration_min")
        turn = _int(record.get("turn"))
        if state == "working" and turn:
            active = (active or 0) + (now - turn) / 60
        sessions.append({
            "id": sid,
            "state": state,
            "since": since,
            "last": last,
            "tmux": record.get("tmux") or None,
            "project": db.get("project") or Path(record.get("cwd") or "").name or None,
            "prompts": (db.get("prompts") or 0) + _int(record.get("prompts")),
            "tool_count": (db.get("tool_count") or 0) + _int(record.get("tools")),
            "active_min": active,
        })
    return {"now": now, "sessions": sessions}
