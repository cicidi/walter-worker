"""The command that continues a Claude Code session (analytics-dashboard DSGN-I).

Claude Code looks for a session's transcript under a folder named after the
folder it is started in, with every character but letters and digits turned
into "-". The folder recorded in the database is not always that one: a
checkout moves, and its transcripts are moved along. So the folder is found
from the place of the transcript. The page only shows the command; nothing
here runs it.
"""

from __future__ import annotations

import os
import re
import shlex
from pathlib import Path


def _slug(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def _transcripts() -> dict[str, str]:
    """Session id → the name of the folder its transcript is in; the newest one when there are copies."""
    found: dict[str, tuple[float, str]] = {}
    for path in (Path.home() / ".claude" / "projects").glob("*/*.jsonl"):
        try:
            at = path.stat().st_mtime
        except OSError:  # removed since it was listed
            continue
        if path.stem not in found or at > found[path.stem][0]:
            found[path.stem] = (at, path.parent.name)
    return {sid: name for sid, (_, name) in found.items()}


def _folder(name: str, parent: str = "/") -> str | None:
    """The existing folder that Claude Code writes as `name`. "a-b" can be a/b, a-b or a.b, so the disk is asked."""
    try:
        children = sorted(e.name for e in os.scandir(parent) if e.is_dir())
    except OSError:
        return None
    for child in children:
        slug = "-" + _slug(child)
        if name == slug:
            return os.path.join(parent, child)
        if name.startswith(slug + "-") and (hit := _folder(name[len(slug):], os.path.join(parent, child))):
            return hit
    return None


def commands(sessions: list[dict]) -> dict[str, dict]:
    """For each Claude Code session its command, or the reason there is none. `sessions` hold id, ide and cwd."""
    where, folders, out = _transcripts(), {}, {}
    for s in sessions:
        if s["ide"] != "claude-code":
            continue
        name, cwd = where.get(s["id"]), s["cwd"] or ""
        if name is None:
            out[s["id"]] = {"command": None, "reason": "Its transcript is no longer on this machine, so it cannot be resumed."}
            continue
        if _slug(cwd) == name and os.path.isdir(cwd):
            folder = cwd
        else:
            if name not in folders:
                folders[name] = _folder(name)
            folder = folders[name]
        if folder is None:
            out[s["id"]] = {"command": None, "reason": "The folder it ran in no longer exists, so it cannot be resumed there."}
        else:
            out[s["id"]] = {"command": f"cd {shlex.quote(folder)} && claude --resume {shlex.quote(s['id'])}", "reason": None}
    return out
