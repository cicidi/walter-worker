"""Files that are never sent to a model, whatever name they are given (walter-worker-swarm PRD-BQ, DSGN-AM).

They are the ones that can hold keys: a .env file, the secrets, walter-worker's settings files in both folders and the
one that WW_CONFIG names, their backups and drafts, and the files that the settings name as a key's own.
"""
from __future__ import annotations

import glob
import os
from pathlib import Path

from . import places, settings

WHY = "this file is never sent, because it can hold keys"


def _is_env(name: str) -> bool:
    return name.lower() == ".env" or name.lower().startswith(".env.")


def _tops() -> list[Path]:
    return list(dict.fromkeys([places.folder(), *(Path.home() / name for name in places.FOLDERS)]))


def _folders() -> list[Path]:
    """Folders of which no file is sent."""
    return [top / sub for top in _tops() for sub in ("secrets", "backups")]


def _files() -> list[Path]:
    """The settings files, the drafts that a write of one left beside it (config.write_whole), and the keys' own files."""
    found = [Path(os.path.realpath(file)) for file in (*(top / settings.FILE_NAME for top in _tops()), settings.user_file())]
    drafts = [draft for file in found for draft in file.parent.glob(f".{glob.escape(file.name)}.*.tmp")]
    return [*found, *drafts, *settings.key_files()]


def _walk(folder: Path):
    for at, _, names in os.walk(folder):
        for name in names:
            yield Path(at, name)


def holds(path: Path) -> bool:
    """Whether the file at `path` is one that is never sent: judged by the file behind every link, and also by another name
    of it (a hard link)."""
    real = Path(os.path.realpath(path))
    if _is_env(path.name) or _is_env(real.name):
        return True
    try:
        found = real.stat()
    except OSError:
        return False
    folders, files = _folders(), _files()
    if any(real.is_relative_to(os.path.realpath(folder)) for folder in folders):
        return True

    def same(file: Path) -> bool:
        try:
            return os.path.samestat(found, file.stat())
        except OSError:
            return False

    if any(same(file) for file in (*files, *folders)):  # a folder can be a file: ~/.ww/secrets
        return True
    return found.st_nlink > 1 and any(same(file) for folder in folders for file in _walk(folder))
