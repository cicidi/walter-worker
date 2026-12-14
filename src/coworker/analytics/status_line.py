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
