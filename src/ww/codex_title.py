"""The setting by which a session of Codex shows its id in the title of its window (web-dashboard DSGN-EG).

It is one line in Codex's own config.toml. `ww setup` offers to write it; the Live page only looks whether it is there.
"""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

from . import backup
from .analytics import codex
from .tmux_block import write_atomic

LINE = 'terminal_title = ["thread-id"]'
OURS = LINE + "  # walter-worker: the Live page finds the window of a session by this\n"
SHOWN = 29  # characters of an id that Codex 0.154.0 and 0.180.0 write into a title, and then three points


def titles(sid: str) -> set[str]:
    """What the title of a window is while it shows this session."""
    return {sid, sid[:SHOWN] + "..."}


def config() -> Path:
    return codex.folder() / "config.toml"


def _title(text: str) -> object:
    """The setting in a config.toml, None when there is none. A file that cannot be read raises ValueError."""
    tui = tomllib.loads(text).get("tui", {})
    return tui.get("terminal_title") if isinstance(tui, dict) else ""


def is_set() -> bool:
    try:
        return _title(config().read_text(encoding="utf-8")) == ["thread-id"]
    except (OSError, ValueError):
        return False


def with_line(text: str) -> str | None:
    """The file with the line in it. None when the user has a title of their own there, or the line has no sure place."""
    before = tomllib.loads(text)
    if _title(text) is not None:
        return None
    added = re.sub(r"(?m)^[ \t]*\[tui\][ \t]*(#.*)?(\n|\Z)", lambda m: m[0].rstrip("\n") + "\n" + OURS, text, count=1)
    if added == text:
        added = text.rstrip("\n") + ("\n\n" if text.strip() else "") + "[tui]\n" + OURS
    try:
        after = tomllib.loads(added)
    except ValueError:
        return None
    return added if after == {**before, "tui": {**before.get("tui", {}), "terminal_title": ["thread-id"]}} else None


def write(text: str) -> None:
    path = config()
    backup.snapshot([path], "setup")
    write_atomic(path, text.encode("utf-8"), 0o600)
