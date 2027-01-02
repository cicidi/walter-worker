"""The move of our folder from its older name to ~/.ww, with a link left at that name (walter-worker DSGN-L).

Only `ww migrate names --folder` runs it, and only the owner runs that. Sessions, hooks and open databases go on
meanwhile, so the two names are exchanged in one call: ~/.ww is first made as a link to itself, and after the
exchange that link has the older name. Where the system or the disk has no such call the folder is renamed and the
link is made after it, and what a hook wrote in between is moved in.

A run that was stopped at any point is finished by the next one. A run that fails leaves all as it was.
"""
from __future__ import annotations

import errno
import fcntl
import os
import re
import shutil
import sys
import time
from contextlib import contextmanager, suppress
from datetime import datetime
from itertools import count
from pathlib import Path

from . import places
from .places import FOLDER, MARKER, OLD_FOLDER, _leads_to_new

#: How long the link is tried, in seconds, while hooks keep making the old folder again. 100 tries were over in 0.1 s.
PATIENCE = 10


class MoveError(Exception):
    """One line that says why the folder was not moved."""


def move(dry_run: bool = False) -> list[str]:
    """Move the folder. Returns a line for each thing done; none when nothing had to change. A dry run only says them."""
    new, old = Path.home() / FOLDER, Path.home() / OLD_FOLDER
    with _alone(old, new):
        if _leads_to_new(old):
            if (new / MARKER).is_file():
                return []
            if not dry_run:
                places.make_folder()  # making it was stopped halfway
            return [f"{new} is walter-worker's folder now"]
        if (new / MARKER).is_file():
            return _finish(new, old, dry_run)
        if os.path.lexists(new) and not _leads_to_new(new):
            raise MoveError(f"{new} is there and has no file {MARKER}, so it is not walter-worker's. Move it away and "
                            "run this again. Nothing was changed.")
        if not os.path.lexists(old):
            return []
        if not old.is_dir():
            raise MoveError(f"{old} is no folder, or a link to one that is not there. Nothing was changed.")
        return [_moved(new, old)] if dry_run else _move(new, old)


def _moved(new: Path, old: Path) -> str:
    return f"folder {new}; {old} is a link to it"


def _move(new: Path, old: Path) -> list[str]:
    marked = (old / MARKER).exists()
    try:
        (old / MARKER).touch()
        if not _leads_to_new(new):
            new.symlink_to(FOLDER)
        try:
            _swap(new, old)
            kept = []
        except (OSError, AttributeError, ImportError):  # no such call here
            kept = _rename_then_link(new, old)
    except OSError as error:
        with suppress(OSError):
            if _leads_to_new(new):
                new.unlink()
        if not marked:
            with suppress(OSError):
                (old / MARKER).unlink()
        raise MoveError(f"{old} could not be moved: {error.strerror or error}. Nothing was changed.") from None
    return [_moved(new, old), *kept]


def _swap(one: Path, other: Path) -> None:
    """Exchange two names in one call, so that nobody finds one of them missing."""
    _rename_with_flags(one, other, 2, 2)  # Linux RENAME_EXCHANGE, macOS RENAME_SWAP


def rename_noreplace(source: Path, target: Path) -> None:
    """Publish a prepared file atomically. An existing file or symlink keeps its name."""
    try:
        _rename_with_flags(source, target, 1, 4)  # Linux RENAME_NOREPLACE, macOS RENAME_EXCL
    except (AttributeError, ImportError) as exc:
        raise OSError(errno.ENOSYS, "cannot publish atomically: exclusive rename is unavailable", target) from exc
    except OSError as exc:
        raise OSError(exc.errno, f"cannot publish atomically: {exc.strerror}", target) from exc


def _rename_with_flags(source: Path, target: Path, linux_flags: int, mac_flags: int) -> None:
    import ctypes

    libc = ctypes.CDLL(None, use_errno=True)
    old, new = os.fsencode(source), os.fsencode(target)
    if sys.platform == "darwin":
        failed = libc.renamex_np(old, new, ctypes.c_uint(mac_flags))
    elif sys.platform.startswith("linux"):
        here = -100  # AT_FDCWD
        failed = libc.renameat2(here, old, here, new, ctypes.c_uint(linux_flags))
    else:
        raise OSError(errno.ENOSYS, os.strerror(errno.ENOSYS))
    if failed:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def _rename_then_link(new: Path, old: Path) -> list[str]:
    new.unlink()
    os.rename(old, new)
    try:
        return _link(new, old)
    except OSError as error:
        try:
            os.rename(new, old)
        except OSError:
            raise MoveError(f"The folder is {new} now, but {old} could not be made a link to it: "
                            f"{error.strerror or error}. Run this again to finish it.") from None
        raise


def _finish(new: Path, old: Path, dry_run: bool) -> list[str]:
    """The new folder is ours and the older name is no link to it: an earlier run was stopped, or something made the folder again."""
    if os.path.lexists(old) and (old.is_symlink() or not old.is_dir()):
        raise MoveError(f"{new} is used, and {old} is there too and is no folder of its own. Move it away and run this "
                        "again. Nothing was changed.")
    done = f"link {old} to {new}"
    if dry_run:
        return [done, *([f"what is in {old} is moved into {new}"] if old.is_dir() else [])]
    try:
        return [done, *_link(new, old)]
    except OSError as error:
        raise MoveError(f"{new} is used, but {old} could not be made a link to it: {error.strerror or error}. "
                        "Run this again to finish it.") from None


def _link(new: Path, old: Path) -> list[str]:
    """Make the older name the link. A folder that a hook made there is moved in first."""
    kept: list[str] = []
    end = time.monotonic() + PATIENCE
    while time.monotonic() < end:
        try:
            old.symlink_to(FOLDER)
            return kept
        except FileExistsError:
            if _leads_to_new(old):
                return kept
        try:
            _move_in(old, new, _backup_folder(new), kept)
        except OSError as error:
            if error.errno not in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOENT):  # these: a hook was writing just then
                raise
    raise OSError(errno.EBUSY, "something keeps making the folder again")


def _backup_folder(new: Path) -> Path:
    """A folder of its own, named as backup.snapshot() names them, so that `ww restore` takes it."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    names = (f"{stamp}-folder-move{f'-{n}' if n > 1 else ''}" for n in count(1))
    return next(at for name in names if not (at := new / "backups" / name).exists())


def _of(name: str) -> str:
    """The database a file belongs to; any other file is its own. A log beside another database would damage it."""
    return re.sub(r"-(?:wal|shm|journal)$", "", name)


def _put(one: Path, there: Path) -> bool:
    """Move `one` to a free name; False when the name is taken. The new folder is in use, so a name can be taken at any
    moment, and a rename would replace that file without a word. A link does not."""
    try:
        if one.is_dir() and not one.is_symlink():
            os.rename(one, there)  # fails when a folder is there that holds something; the next round goes into it
        else:
            os.link(one, there, follow_symlinks=False)
            one.unlink()
    except OSError as error:
        if error.errno in (errno.ENOENT, errno.ENOTEMPTY):
            raise
        if os.path.lexists(there):
            return False
        shutil.move(one, there)  # a disk without hard links, or another disk
    return True


def _move_in(source: Path, target: Path, backups: Path, kept: list[str]) -> None:
    """Move what is in `source` into `target`, then delete `source`. What is in both goes to `backups`."""
    taken = {_of(name) for name in os.listdir(target)}
    for name in sorted(os.listdir(source)):
        one, there = source / name, target / name
        if name == MARKER:
            one.unlink()
        elif one.is_dir() and not one.is_symlink() and there.is_dir():
            _move_in(one, there, backups, kept)
        elif _of(name) in taken or not _put(one, there):
            taken.add(_of(name))
            at = backups / str(one).lstrip("/")
            at.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(one, at)
            kept.append(f"{one} was in both folders; that of {source} is kept as {at}")
    source.rmdir()


@contextmanager
def _alone(*folders: Path):
    """One move at a time. A disk that knows no locks gets none."""
    for at in folders:
        with suppress(OSError):
            held = os.open(at, os.O_RDONLY)
            break
    else:
        held = None
    try:
        if held is not None:
            with suppress(OSError):
                fcntl.flock(held, fcntl.LOCK_EX)
        yield
    finally:
        if held is not None:
            os.close(held)
