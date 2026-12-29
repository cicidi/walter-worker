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
SECTION = "[tui]  # added by walter-worker\n"  # when the file has none
SHOWN = 29  # characters of an id that Codex 0.154.0 and 0.180.0 write into a title, and then three points


TURNS = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"  # Codex 0.154.0 shows one of them behind the id when a turn begins


def titles(sid: str) -> set[str]:
    """What the title of a window is while it shows this session."""
    return {name + end for name in (sid, sid[:SHOWN] + "...") for end in ("", *(f" {sign}" for sign in TURNS))}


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


def read() -> str:
    """The file as it is, with its own line ends; "" when there is none."""
    path = config()
    return path.read_bytes().decode("utf-8") if path.exists() else ""


def with_line(text: str) -> str | None:
    """The file with the line in it. None when the user has a title of their own there, or the line has no sure place."""
    before = tomllib.loads(text)
    if _title(text) is not None:
        return None
    end = "\r\n" if "\r\n" in text else "\n"
    ours, section = OURS.replace("\n", end), SECTION.replace("\n", end)
    whole = text if not text or text.endswith("\n") else text + end
    added = re.sub(r"(?m)^[ \t]*\[tui\][ \t]*(#.*)?\r?\n", lambda m: m[0] + ours, whole, count=1)
    if added == whole:
        added = whole + (end if whole else "") + section + ours
    try:
        after = tomllib.loads(added)
    except ValueError:
        return None
    return added if after == {**before, "tui": {**before.get("tui", {}), "terminal_title": ["thread-id"]}} else None


def without_line(text: str) -> str:
    """The file without our line, and without the section when that is ours too and holds nothing else."""
    ours, section = (re.escape(part[:-1]) + r"\r?\n" for part in (OURS, SECTION))
    return re.sub(ours, "", re.sub(rf"(?:^\r?\n)?^{section}{ours}(?=\s*(?:\[|\Z))", "", text, flags=re.M))


def write(text: str) -> None:
    path = config()
    backup.snapshot([path], "setup")
    write_atomic(path, text.encode("utf-8"), 0o600)
