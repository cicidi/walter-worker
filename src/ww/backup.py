"""Backup layer — the mechanical safety net for every user-file mutation.

snapshot(paths, label) copies files/dirs into ~/.ww/backups/<ts>-<label>/
mirroring their absolute paths, so restore() knows exactly where they go back.
Modeled on the intuit port's setup/lib/backup.py; stdlib only.
"""
from __future__ import annotations

import errno
import fcntl
import json
import os
import re
import shutil
import tempfile
import time
import uuid
from contextlib import suppress
from pathlib import Path

from . import folder_move, places

BACKUP_ROOT = places.folder() / "backups"


def _safe_label(label: str) -> str:
    label = (label or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", label):
        raise ValueError(f"Invalid backup label (use [A-Za-z0-9_.-]): {label!r}")
    return label


def _mirror(p: Path) -> Path:
    """Absolute path -> its in-backup mirror (drop leading '/')."""
    return Path(str(p.resolve()).lstrip("/"))


_STAMP = "%Y%m%d-%H%M%S"
#: What snapshot() names its folders: <date>-<time>-<label>, and <date>-<time>.<number>-<label> for a further copy of the same
#: file in one second or after a clock rollback. The timestamp and numeric suffix give the order of publication.
#: Only these folders hold files at their mirrored absolute paths.
_NAME = re.compile(r"(\d{8}-\d{6}(?:\.\d{3,})?)-(.+)")
RUN_S = 5  # copies of one label that this program makes this close together belong to one run
_made: dict[str, tuple[str, float]] = {}  # label -> the stamp of the folder this program used last, and when


def _snapshot_order(folder: Path) -> tuple[str, int]:
    second, _, number = _NAME.fullmatch(folder.name)[1].partition(".")
    return second, int(number or 0)


def _labelled(label: str) -> list[Path]:
    """The snapshot folders with exactly this label, the newest last."""
    matches = (d for d in BACKUP_ROOT.glob("*") if (m := _NAME.fullmatch(d.name)) and m[2] == label and d.is_dir())
    return sorted(matches, key=_snapshot_order)


def _runs(pid: str) -> bool:
    try:
        os.kill(int(pid), 0)
    except (ProcessLookupError, ValueError):
        return False
    except PermissionError:
        pass
    return True


def _merge_snapshot(making: Path, dest: Path) -> None:
    """Build the merged snapshot under a private name, then exchange the directories."""
    if dest.is_symlink():
        raise OSError(errno.ELOOP, "Cannot merge a backup through a symbolic link", dest)
    merged = Path(tempfile.mkdtemp(dir=BACKUP_ROOT, prefix=f".{os.getpid()}.", suffix=".tmp"))
    try:
        shutil.copytree(dest, merged, symlinks=True, dirs_exist_ok=True)
        for made in sorted(making.rglob("*")):
            target = merged / made.relative_to(making)
            if made.is_dir() and not made.is_symlink():
                if target.is_symlink():
                    raise OSError(errno.ELOOP, "Cannot merge a backup through a symbolic link", target)
                target.mkdir(exist_ok=True)
            else:
                os.replace(made, target)
        try:
            folder_move._swap(merged, dest)
        except (AttributeError, ImportError) as error:
            raise OSError(errno.ENOSYS, "Atomic directory exchange is unavailable", dest) from error
    finally:
        shutil.rmtree(merged, ignore_errors=True)


def _publish(making: Path, mirrors: list[Path], label: str, now: float, trim: bool) -> tuple[Path, list[Path]]:
    labelled = _labelled(label)
    newest = _NAME.fullmatch(labelled[-1].name)[1] if labelled else ""
    newest_second, _, newest_number = newest.partition(".")
    last, at = _made.get(label, ("", 0.0))
    second = time.strftime(_STAMP, time.localtime(now))
    # Disjoint paths from one run share a folder even when the second changes.
    same_run = newest and newest == last and 0 <= now - at < RUN_S
    if same_run or second == newest_second:
        stamp = newest
    elif second < newest_second:
        stamp = f"{newest_second}.{int(newest_number or 0) + 1:03}"
    else:
        stamp = second
    dest = BACKUP_ROOT / f"{stamp}-{label}"
    while any(os.path.lexists(dest / mirror) for mirror in mirrors):
        second, _, number = stamp.partition(".")
        stamp = f"{second}.{int(number or 0) + 1:03}"
        dest = BACKUP_ROOT / f"{stamp}-{label}"
    if not os.path.lexists(dest):
        making.rename(dest)
    elif mirrors:
        _merge_snapshot(making, dest)
    _made[label] = stamp, now
    return dest, prune() if trim else []


def snapshot(paths, label: str, *, trim: bool = True, quiet: bool = False) -> Path:
    """Copy each existing path into a fresh timestamped backup dir.

    Nonexistent paths are skipped silently (snapshot what IS there).
    Returns the backup directory; prints a restore hint. `trim=False` skips
    the pruning of older backups: restore() uses it so that the copy it takes
    first can never delete the backup it is about to read. `quiet` prints
    nothing, for a caller whose output a program reads.
    """
    label = _safe_label(label or "snapshot")
    from . import settings

    own = settings.target()
    places.mkdir(BACKUP_ROOT)
    # Take the timestamp and the copy under the same lock so that a delayed
    # writer cannot displace a newer copy in the order used by restore and prune.
    with BACKUP_ROOT.with_name(f".{BACKUP_ROOT.name}.lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = time.time()
        found = [p for p in (Path(p).expanduser() for p in paths) if p.exists()]
        mirrors = [_mirror(p) for p in found]
        # Stage copies so an interrupted write does not become a backup.
        for left in BACKUP_ROOT.glob(".*.tmp"):
            if not _runs(left.name.split(".")[1]):
                shutil.rmtree(left, ignore_errors=True)
        making = BACKUP_ROOT / f".{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
        try:
            places.mkdir(making)
            for p, mirror in zip(found, mirrors, strict=True):
                target = making / mirror
                places.mkdir(target.parent)
                if p.is_dir():
                    shutil.copytree(p, target, dirs_exist_ok=True)
                elif p.resolve() == own:
                    _copy_settings(p, target)
                else:
                    shutil.copy2(p, target)
            dest, dropped = _publish(making, mirrors, label, now, trim)
        finally:
            shutil.rmtree(making, ignore_errors=True)
    n = len(found)

    # A runnable command, not an internal function name. The old hint told
    # users to call backup.restore(...) from a Python prompt, and there was no
    # CLI entry point for it at all.
    hint = f"backup: {n} path(s) -> {dest}  (restore: ww restore {dest.name})"
    if not quiet:
        print(hint)

    if dropped and not quiet:
        print(f"  pruned {len(dropped)} older backup(s)")

    return dest


def _copy_settings(file: Path, copy: Path) -> None:
    """The copy of the settings file holds no key that the file holds (core-cli DSGN-AB): it is written without one
    from the start, mode 600. A file that is no JSON is copied as it is, also mode 600."""
    from . import settings

    data = file.read_bytes()
    with suppress(ValueError, RecursionError):
        held = json.loads(data)
        if isinstance(held, dict) and (clean := settings.without_keys(held)) != held:
            data = (json.dumps(clean, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    with open(os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        out.write(data)


#: Timestamped backups kept per label. Only labels that exceed this are
#: trimmed, so a deliberate one-off snapshot survives however many runs happen.
KEEP_PER_LABEL = 20
#: Never trimmed: what `ww migrate` did not take over of a file typed by hand is only there.
KEEP_ALL = ("old-layout",)


def prune(keep_per_label: int = KEEP_PER_LABEL) -> list[Path]:
    """Delete older timestamped backups, keeping the newest per label.

    Nothing pruned this directory, so it grew without bound: 1623 directories
    and 137MB on the development machine, 894 of them `json-sync` and 714
    `upgrade` — one per changed write, over months. The rest are deliberate
    snapshots with one or two directories each.

    A label with no more than `keep_per_label` directories is left entirely
    alone, which is what separates the two: mechanical churn accumulates and
    gets trimmed, a considered snapshot does not. `pristine`, which uninstall
    restores from, carries no timestamp and is never a candidate.
    """
    if not BACKUP_ROOT.is_dir():
        return []

    by_label: dict[str, list[Path]] = {}
    for entry in BACKUP_ROOT.iterdir():
        m = _NAME.fullmatch(entry.name)
        if m and entry.is_dir():
            by_label.setdefault(m[2], []).append(entry)

    removed: list[Path] = []
    for label, dirs in by_label.items():
        if label in KEEP_ALL or len(dirs) <= keep_per_label:
            continue
        for old in sorted(dirs, key=_snapshot_order)[:-keep_per_label]:
            try:
                shutil.rmtree(old)
                removed.append(old)
            except OSError:
                pass  # in use or permission issue — leave it
    return removed


def is_snapshot(backup_dir: Path) -> bool:
    """True for a folder snapshot() made, going by its name."""
    return bool(_NAME.fullmatch(Path(backup_dir).name))


def is_claude_state(orig: Path) -> bool:
    """True for ~/.claude.json, the state file Claude Code keeps for itself."""
    return Path(orig) == (Path.home() / ".claude.json").resolve()


def _restore_claude_state(snap: Path, live: Path) -> bool:
    """Put back `mcpServers` only; return False when the live file was left alone.

    ~/.claude.json is Claude Code's own state file: projects, usage counters,
    onboarding marks, rewritten about once a minute. coworker writes one key
    of it, `mcpServers`. Copying a snapshot over the whole file, as restore did,
    threw away everything Claude Code had written since the snapshot to undo a
    change to that one key.

    A live file that does not parse is most likely being written right now, so
    it is read a second time and then left alone, as sync leaves it alone.
    """
    if not live.exists():
        shutil.copy2(snap, live)
        return True
    snap_doc = json.loads(snap.read_text(encoding="utf-8"))
    servers = snap_doc.get("mcpServers") if isinstance(snap_doc, dict) else None
    doc = None
    for attempt in range(2):
        try:
            doc = json.loads(live.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            doc = None
        if isinstance(doc, dict):
            break
        if attempt == 0:
            time.sleep(0.5)
    if not isinstance(doc, dict):
        print(f"restore: {live} does not hold a JSON object right now; left untouched")
        return False
    if servers is None:
        doc.pop("mcpServers", None)
    else:
        doc["mcpServers"] = servers
    fd, tmp = tempfile.mkstemp(dir=live.parent, prefix=live.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(doc, indent=2))
        os.chmod(tmp, live.stat().st_mode & 0o777)
        os.replace(tmp, live)
    except BaseException:
        os.unlink(tmp)
        raise
    return True


def find(name: str | Path) -> Path:
    """The backup folder that a folder name, a label (its newest one) or a path means. Only one under BACKUP_ROOT."""
    given = Path(name).expanduser()
    if not given.is_absolute():
        if given.name == str(given) and (BACKUP_ROOT / given).is_dir():
            return BACKUP_ROOT / given
        if labelled := _labelled(str(name)):
            return labelled[-1]
    if given.is_dir():
        if given.resolve().parent != BACKUP_ROOT.resolve():
            raise ValueError(f"{given} is not a folder in {BACKUP_ROOT}, so it is not restored")
        return given.resolve()
    if given.is_absolute():
        raise FileNotFoundError(f"Backup dir not found: {given}")
    raise FileNotFoundError(f"No backup matching label {str(name)!r} under {BACKUP_ROOT}")


def restore(backup_dir) -> list[Path]:
    """Restore every file under backup_dir to its mirrored absolute path.

    Accepts either an absolute backup dir path or a bare label (newest match).
    Returns the list of restored paths.

    Only a folder that snapshot() made is accepted. `ww restore` used to
    take any folder under the backup root; a hand-made one such as `pristine`
    holds its files at the top level, so they were "restored" to `/CLAUDE.md`.

    The files about to be overwritten are copied first, to a snapshot labelled
    `pre-restore`, so a restore can itself be undone. ~/.claude.json gets only
    its `mcpServers` key back; see _restore_claude_state.
    """
    bd = find(backup_dir)

    if not is_snapshot(bd):
        raise ValueError(
            f"{bd} was not made by a coworker snapshot (its name is not "
            "<date>-<time>-<label>); copy the files you need from it by hand"
        )

    from . import settings

    own = settings.target()  # no change of a setting may fall between the copy below and the old file
    if (bd / str(own).lstrip("/")).exists() or not bd.is_dir():
        with settings.alone():  # and none may trim the copy away meanwhile: of a label, the newest is looked for again
            return _put_back(find(backup_dir), own)
    return _put_back(bd, own)


def _is_settings(file: Path) -> bool:
    try:
        return isinstance(json.loads(file.read_text(encoding="utf-8")), dict)
    except (OSError, ValueError, RecursionError):
        return False


def _settings_back(copy: Path, now: Path) -> None:
    """Put the copy of the settings file back in one step, with the keys that the file holds now (core-cli DSGN-AB).
    The file keeps its mode; a new one is mode 600."""
    from . import config, settings

    text = copy.read_text(encoding="utf-8")  # _put_back checked that it is a whole settings file
    try:
        held = json.loads(now.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        held = {}
    back, kept = settings.keeping_keys(json.loads(text), held if isinstance(held, dict) else {})
    if back != json.loads(text):
        text = json.dumps(back, indent=2, ensure_ascii=False) + "\n"
    config.write_whole(now, text, new_mode=0o600)
    for name in kept:
        print(f"restore: {name} stays as {now} holds it now: a copy holds no key")


def _put_back(bd: Path, own: Path) -> list[Path]:
    # mirror back: prepend '/' to the path relative to the backup dir
    pairs = [(f, Path("/") / f.relative_to(bd)) for f in bd.rglob("*") if not f.is_dir()]
    if broken := next((f for f, orig in pairs if orig == own and not _is_settings(f)), None):
        raise ValueError(f"{broken} is not a whole settings file, so it is not put back")
    if any(orig.exists() for _, orig in pairs):
        snapshot([orig for _, orig in pairs], "pre-restore", trim=False)

    restored: list[Path] = []
    for f, orig in pairs:
        if is_claude_state(orig):
            if _restore_claude_state(f, orig):
                restored.append(orig)
            continue
        places.mkdir(orig.parent)
        if orig == own:  # in one step: a hook that reads half a file would take every default
            _settings_back(f, orig)
        else:
            shutil.copy2(f, orig)
        restored.append(orig)

    print(f"restore: {len(restored)} path(s) from {bd}")
    return restored
