"""The command that continues a session of Claude Code, Codex or OpenCode (analytics-dashboard DSGN-I).

Claude Code looks for a session's transcript under a folder named after the
folder it is started in, with every character but letters and digits turned
into "-". The folder recorded in the database is not always that one: a
checkout moves, and its transcripts are moved along. So the folder is found
from the place of the transcript. OpenCode keeps its sessions in one database,
Codex keeps each in a file, and both open them from any folder. The page only shows the command; nothing here
runs it. `ww lead reopen` asks here too.
"""

from __future__ import annotations

import os
import re
import shlex
import sqlite3
from pathlib import Path

from ..analytics import codex
from ..migrate import claude_dir

OPENS = {"claude-code": ["claude", "--resume"], "codex": ["codex", "resume"], "opencode": ["opencode", "-s"]}


def _slug(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def _transcripts() -> dict[str, str]:
    """Session id → the name of the folder its transcript is in; the newest one when there are copies."""
    found: dict[str, tuple[float, str]] = {}
    for path in (claude_dir(Path.home()) / "projects").glob("*/*.jsonl"):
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


def _in_opencode() -> set[str]:
    """The ids of the sessions OpenCode still holds."""
    path = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "opencode" / "opencode.db"
    try:
        conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
        try:
            return {sid for (sid,) in conn.execute("SELECT id FROM session")}
        finally:
            conn.close()
    except sqlite3.Error:  # OpenCode is not installed, or its database is another one by now
        return set()


def _by_id(name: str, command: str, sid: str, cwd: str, held: set[str]) -> dict:
    """For an agent that finds a session by its id, whatever folder it is started in."""
    if sid not in held:
        return {"command": None, "reason": f"{name} no longer holds this session, so it cannot be resumed."}
    command = f"{command} {shlex.quote(sid)}"
    if os.path.isdir(cwd):
        return {"command": f"cd {shlex.quote(cwd)} && {command}", "reason": None}
    return {"command": command, "reason": "The folder it ran in no longer exists. The chat opens all the same."}


def place(sid: str, cwd: str, where: dict[str, str] | None = None, folders: dict | None = None) -> tuple[str | None, str]:
    """The folder to resume a session of Claude Code in, or None and the reason there is none.

    `where` is what _transcripts gives, and `folders` keeps what was looked up, for a caller with many sessions.
    """
    name = (_transcripts() if where is None else where).get(sid)
    if name is None:
        return None, "Its transcript is no longer on this machine, so it cannot be resumed."
    if _slug(cwd) == name and os.path.isdir(cwd):
        return cwd, ""
    folders = {} if folders is None else folders
    if name not in folders:
        folders[name] = _folder(name)
    return folders[name], "" if folders[name] else "The folder it ran in no longer exists, so it cannot be resumed there."


def _in_codex() -> set[str]:
    return {f.stem[-36:] for f in codex.files()}  # a file ends with the id of its session: rollout-<time>-<id>.jsonl


def argv(ide: str, sid: str, say: str = "") -> list[str]:
    """The program that opens a session again, with its first message when there is one."""
    text = ([f"--prompt={say}"] if ide == "opencode" else ["--", say]) if say else []
    return [*OPENS[ide], sid, *text]


def opens_in(ide: str, sid: str, cwd: str) -> tuple[str | None, str]:
    """The folder to open a session in with tmux, or None and the reason there is none. Without its folder tmux takes the home folder."""
    if ide == "claude-code":
        return place(sid, cwd)
    name, held = ("OpenCode", _in_opencode()) if ide == "opencode" else ("Codex", _in_codex())
    found = _by_id(name, "", sid, cwd, held)
    if not found["command"]:
        return None, found["reason"]
    return (cwd, "") if os.path.isdir(cwd) else (None, "The folder it ran in no longer exists. Make it again first.")


def commands(sessions: list[dict]) -> dict[str, dict]:
    """For each session of Claude Code, Codex and OpenCode its command, or the reason there is none.

    `sessions` hold id, ide and cwd.
    """
    where, folders, out = _transcripts(), {}, {}
    held = _in_opencode() if any(s["ide"] == "opencode" for s in sessions) else set()
    files = _in_codex() if any(s["ide"] == "codex" for s in sessions) else set()
    for s in sessions:
        if s["ide"] == "opencode":
            out[s["id"]] = _by_id("OpenCode", "opencode -s", s["id"], s["cwd"] or "", held)
        if s["ide"] == "codex":
            out[s["id"]] = _by_id("Codex", "codex resume", s["id"], s["cwd"] or "", files)
        if s["ide"] != "claude-code":
            continue
        folder, reason = place(s["id"], s["cwd"] or "", where, folders)
        if folder is None:
            out[s["id"]] = {"command": None, "reason": reason}
        else:
            out[s["id"]] = {"command": f"cd {shlex.quote(folder)} && claude --resume {shlex.quote(s['id'])}", "reason": None}
    return out
