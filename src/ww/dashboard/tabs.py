"""The names of the terminal program's tabs, by the terminal (tty) that runs in each (ui DSGN-G).

WezTerm is asked with its own command, iTerm2 with AppleScript. Another
terminal program gives nothing, and neither does a tab on another machine.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from collections.abc import Callable

KEEP_S = 5  # the programs are asked at most this often
REST_S = 300  # iTerm2 gave nothing: macOS may be asking the user whether it may be read, so it is left alone for a while

ITERM = """tell application "iTerm2"
  set found to ""
  repeat with w in windows
    repeat with t in tabs of w
      repeat with s in sessions of t
        set found to found & (tty of s) & tab & (name of s) & linefeed
      end repeat
    end repeat
  end repeat
  return found
end tell"""

_kept: dict = {"at": 0.0, "names": {}, "rest": 0.0}


def _wezterm(run: Callable[..., str]) -> dict[str, str]:
    """A tab the user has given no name shows the title of what runs in it."""
    if not shutil.which("wezterm"):
        return {}
    try:
        return {p["tty_name"].removeprefix("/dev/"): p.get("tab_title") or p.get("title") or ""
                for p in json.loads(run("wezterm", "cli", "--no-auto-start", "list", "--format", "json")) if p.get("tty_name")}
    except (ValueError, TypeError, AttributeError):
        return {}


def _iterm(run: Callable[..., str], now: float) -> dict[str, str]:
    if sys.platform != "darwin" or now < _kept["rest"] or not run("pgrep", "-x", "iTerm2").strip():
        return {}
    rows = [line.split("\t", 1) for line in run("osascript", "-e", ITERM).splitlines() if "\t" in line]
    if not rows:
        _kept["rest"] = now + REST_S
    return {tty.removeprefix("/dev/"): name.strip() for tty, name in rows}


def names(run: Callable[..., str]) -> dict[str, str]:
    """`run` gives what a command prints, and nothing when it fails."""
    now = time.time()
    if now - _kept["at"] >= KEEP_S:
        _kept.update(at=now, names=_wezterm(run) | _iterm(run, now))
    return _kept["names"]
