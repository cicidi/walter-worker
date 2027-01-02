"""Files that are never sent to a model, whatever name they are given (walter-worker-swarm PRD-BQ, DSGN-AM).

They are the ones that can hold keys: a .env file, the secrets, walter-worker's settings files in both folders and the
one that WW_CONFIG names, the files that the settings name as a key's own, walter-worker's coworker.yaml and
mcp-managed.json, the tools' own logins, and the backups, drafts and .bak copies of these.
"""
from __future__ import annotations

import fcntl
import glob
import json
import os
import re
import stat
import sys
from pathlib import Path

from . import places, settings
from .analytics import codex
from .ask import DRAFT_END

WHY = "this file is never sent, because it can hold keys"
WRITERS = "this file is never sent, because it says who wrote a blind copy"
#: The key of a set of blind copies and the file with its choice, also as the draft of a command that was killed.
SET_FILE = re.compile(rf"\.?blind-\d+(\.chosen)?\.json({DRAFT_END})?")
#: walter-worker's own files beside its settings that can hold keys: the servers of coworker.yaml have `env`.
OWN = (settings.FILE_NAME, "coworker.yaml", "mcp-managed.json")


def logins(codex_home: Path) -> list[Path]:
    """The files in which Claude Code, OpenCode and Codex keep their logins."""
    env, home = os.environ.get, Path.home()
    claude, data = env("CLAUDE_CONFIG_DIR"), Path(env("XDG_DATA_HOME") or home / ".local/share")
    return [Path(claude or home / ".claude", ".credentials.json"), Path(claude or home, ".claude.json"), data / "opencode/auth.json",
            Path(codex_home, "auth.json")]


def _is_env(name: str) -> bool:
    return name.lower() == ".env" or name.lower().startswith(".env.")


def _tops() -> list[Path]:
    return list(dict.fromkeys([places.folder(), *(Path.home() / name for name in places.FOLDERS)]))


def _folders() -> list[Path]:
    """Folders of which no file is sent."""
    return [top / sub for top in _tops() for sub in ("secrets", "backups")]


def _files() -> list[Path]:
    """The files, after their links, with what a write of one left beside it (config.write_whole, and Claude Code's own
    `.claude.json.tmp.*`) and its .bak copies."""
    found = [Path(os.path.realpath(file)) for file in (*(top / name for top in _tops() for name in OWN), settings.user_file(),
                                                        *logins(codex.folder()), *settings.key_files())]
    beside = [other for file in found for like in (".{}.*.tmp", "{}.tmp.*", "{}.bak*") for other in file.parent.glob(like.format(glob.escape(file.name)))]
    return [*found, *beside]


def _walk(folder: Path):
    for at, _, names in os.walk(folder):
        for name in names:
            yield Path(at, name)


def _is_one(real: Path | None, found: os.stat_result) -> bool:
    """`real` is None when the path of the file is not known; then every file of the folders is compared."""
    folders, files = _folders(), _files()
    if real and any(real.is_relative_to(os.path.realpath(folder)) for folder in folders):
        return True

    def same(file: Path) -> bool:
        try:
            return os.path.samestat(found, file.stat())
        except OSError:
            return False

    if any(same(file) for file in (*files, *folders)):  # a folder can be a file: ~/.ww/secrets
        return True
    return (real is None or found.st_nlink > 1) and any(same(file) for folder in folders for file in _walk(folder))


def holds(path: Path) -> bool:
    """Whether the file at `path` is one that is never sent: judged by the file behind every link, and also by another name
    of it (a hard link)."""
    real = Path(os.path.realpath(path))
    if any(_is_env(name) or SET_FILE.fullmatch(name) for name in (path.name, real.name)):
        return True
    try:
        found = real.stat()
    except OSError:
        return False
    return _is_one(real, found)


def place_of(fd: int) -> Path:
    """Where an opened file lies, with every link followed. Raises OSError."""
    if sys.platform == "darwin":
        return Path(os.fsdecode(fcntl.fcntl(fd, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0")))
    return Path(os.readlink(f"/proc/self/fd/{fd}"))


def holds_input() -> bool:
    """Whether the standard input is a file that is never sent: judged like a named one, and never sent when its place cannot
    be read. A pipe cannot be judged, and is not."""
    try:
        fd = sys.stdin.fileno()
        found = os.fstat(fd)
    except (OSError, ValueError, AttributeError):  # no file behind it, as in a test's runner
        return False
    if not stat.S_ISREG(found.st_mode):
        return False
    try:
        real = place_of(fd)
    except OSError:
        return True
    return _is_env(real.name) or bool(SET_FILE.fullmatch(real.name)) or _is_one(real, found)


#: How a key and a choice begin, as `team_run.as_json` writes them, for a draft that a kill cut off: a key as far as `copies`
#: (cut before, it names nobody), a choice as far as its letter. Only for a text that is no whole JSON.
_BEGINS = re.compile(rb'\A\s*\{\s*("session"\s*:\s*\{[^{}]*\}\s*,\s*"made"\s*:\s*"[^"]*"\s*,\s*"copies"\s*:|"chosen"\s*:\s*"([A-Z]|none)")')


def tells_writers(data: bytes) -> bool:
    """Whether a text is the key of a set of blind copies or the file with its choice, whole or cut off, under whatever name (PRD-BQ).
    Whole JSON counts by its structure alone, so other JSON that begins alike goes on."""
    if not data.lstrip().startswith(b"{"):
        return False
    try:
        held = json.loads(data)
    except (ValueError, RecursionError):
        return bool(_BEGINS.match(data))
    if not isinstance(held, dict):
        return False
    copies, session = held.get("copies"), held.get("session")
    return (isinstance(copies, dict) and any(isinstance(copy, dict) and {"step", "seat", "file", "call"} <= copy.keys() for copy in copies.values())
            or held.keys() == {"chosen", "at", "session"} and isinstance(held["chosen"], str) and isinstance(held["at"], str)
            and isinstance(session, dict) and {"tool", "model", "model_from"} <= session.keys())
