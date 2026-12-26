"""What the status line of a Claude Code session last showed (analytics-dashboard DSGN-CX).

hooks/status_line.py writes one file per session. It stays after the session
ends: a transcript carries no price, so it is the only record of the cost.
"""
from __future__ import annotations

import json
from pathlib import Path


def read(session_id: str) -> dict | None:
    """The last figures, or None when this session's status line handed none over."""
    try:
        found = json.loads((Path.home() / ".coworker" / "analytics" / "status" / f"{session_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def own_cost(session_id: str, origins=()) -> float:
    """What a session cost itself. `origins`: the sessions it goes on from under a new id.

    Claude Code goes on counting from what the first session had cost by then. That was no more than its last figure,
    and no more than the first figure shown for this session. A figure below it is a counter that started again from zero.
    """
    shown = read(session_id) or {}
    cost = shown.get("cost") or 0
    before = [c for c in (shown.get("first"), max(((read(o) or {}).get("cost") or 0 for o in origins), default=0) or None)
              if c is not None] if origins else []
    carried = min(before, default=0)
    return cost - carried if cost >= carried else cost
