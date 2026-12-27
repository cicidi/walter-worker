"""Recent notes first (walter-worker-swarm DSGN-C).

A search looks at the notes of the last 10 days. When none of them fits it
looks at the last 30 days, and then at all of them. What it returns is listed
by the session each note came from, the newest session first.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

STEPS = (10, 30, None)  # days; None is all time
WIDER = 5  # this many times the asked number is fetched, so that a period has notes to choose from


def _when(note: dict) -> str:
    return str(note.get("created_at") or "")[:19]


def by_session(notes: list[dict]) -> list[dict]:
    """The notes grouped by their session, the session with the newest note first; a session's notes keep their order."""
    newest: dict[str, str] = {}
    for note in notes:
        session = (note.get("metadata") or {}).get("source_session") or note.get("id") or ""
        newest[session] = max(newest.get(session, ""), _when(note))
    order = sorted(newest, key=lambda s: newest[s], reverse=True)
    rank = {session: place for place, session in enumerate(order)}
    return sorted(notes, key=lambda n: rank[(n.get("metadata") or {}).get("source_session") or n.get("id") or ""])


def pick(notes: list[dict], limit: int, steps: tuple = STEPS, now: datetime | None = None) -> tuple[list[dict], int | None]:
    """The notes of the first period that has any, and that period in days (None: all time)."""
    now = now or datetime.now(timezone.utc)
    for days in steps:
        since = (now - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S") if days is not None else ""
        found = [n for n in notes if days is None or _when(n) >= since]
        if found:
            return by_session(found)[:limit], days
    return [], steps[-1] if steps else None


def said(days: int | None, steps: tuple = STEPS) -> str:
    """One line that names the period the notes came from, and the periods that had none."""
    name = f"the last {days} days" if days is not None else "all time"
    empty = [f"the last {d} days" for d in steps[: steps.index(days)] if d is not None]
    return (f"Nothing in {' or '.join(empty)}; notes of {name}:" if empty else f"Notes of {name}:")
