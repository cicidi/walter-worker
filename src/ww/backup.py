"""Backup layer — the mechanical safety net for every user-file mutation.

snapshot(paths, label) copies files/dirs into ~/.ww/backups/<ts>-<label>/
mirroring their absolute paths, so restore() knows exactly where they go back.
Modeled on the intuit port's setup/lib/backup.py; stdlib only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
import uuid
from contextlib import nullcontext
from datetime import datetime, timedelta
from pathlib import Path

from . import places

BACKUP_ROOT = places.folder() / "backups"


def _safe_label(label: str) -> str:
    label = (label or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", label):
        raise ValueError(f"Invalid backup label (use [A-Za-z0-9_.-]): {label!r}")
    return label


def _mirror(p: Path) -> Path:
    """Absolute path -> its in-backup mirror (drop leading '/')."""
    return Path(str(p.resolve()).lstrip("/"))


_STAMP, _STAMP_LEN = "%Y%m%d-%H%M%S", 15
RUN_S = 5  # copies of one label that this program makes this close together belong to one run
_made: dict[str, tuple[str, float]] = {}  # label -> the stamp of the folder this program used last, and when


def _labelled(label: str) -> list[Path]:
    """The snapshot folders with exactly this label, the newest last."""
    return sorted(d for d in BACKUP_ROOT.glob("*") if d.is_dir() and is_snapshot(d) and d.name[_STAMP_LEN + 1:] == label)


def snapshot(paths, label: str, *, trim: bool = True, quiet: bool = False) -> Path:
    """Copy each existing path into a fresh timestamped backup dir.

    Nonexistent paths are skipped silently (snapshot what IS there).
    Returns the backup directory; prints a restore hint. `trim=False` skips
    the pruning of older backups: restore() uses it so that the copy it takes
    first can never delete the backup it is about to read. `quiet` prints
    nothing, for a caller whose output a program reads.
    """
    label = _safe_label(label or "snapshot")
    found = [p for p in (Path(p).expanduser() for p in paths) if p.exists()]
    # Snapshots of one label and run share a folder, so a run that changes several files
    # is restored as one, also when the second changes under it. A copy already there is the older state, the one the
    # user wants back: it is never written over, a folder one second later is made.
    # Never one before the label's newest: prune() would take it for the oldest.
    now = time.time()
    newest = max((d.name[:_STAMP_LEN] for d in _labelled(label)), default="")
    last, at = _made.get(label, ("", 0.0))
    stamp = newest if newest and newest == last and now - at < RUN_S else max(time.strftime(_STAMP, time.localtime(now)), newest)
    dest = BACKUP_ROOT / f"{stamp}-{label}"
    if any(os.path.lexists(dest / _mirror(p)) for p in found):
        stamp = (datetime.strptime(stamp, _STAMP) + timedelta(seconds=1)).strftime(_STAMP)
        dest = BACKUP_ROOT / f"{stamp}-{label}"
    places.mkdir(dest)
    _made[label] = stamp, now

    n = 0
    for p in found:
        target = dest / _mirror(p)
        target.parent.mkdir(parents=True, exist_ok=True)
        if p.is_dir():
            shutil.copytree(p, target, dirs_exist_ok=True)
        else:
            shutil.copy2(p, target)
        n += 1

    # A runnable command, not an internal function name. The old hint told
    # users to call backup.restore(...) from a Python prompt, and there was no
    # CLI entry point for it at all.
    hint = f"backup: {n} path(s) -> {dest}  (restore: ww restore {dest.name})"
    if not quiet:
        print(hint)

    # Self-maintaining: every snapshot trims what has accumulated, so the
    # directory stays bounded without anyone remembering to run a cleanup.
    # The directory just written is the newest of its label and is kept.
    dropped = prune() if trim else []
    if dropped and not quiet:
        print(f"  pruned {len(dropped)} older backup(s)")

    return dest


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
        m = re.match(r"^\d{8}-\d{6}-(.+)$", entry.name)
        if m and entry.is_dir():
            by_label.setdefault(m.group(1), []).append(entry)

    removed: list[Path] = []
    for label, dirs in by_label.items():
        if label in KEEP_ALL or len(dirs) <= keep_per_label:
            continue
        for old in sorted(dirs, key=lambda p: p.name)[:-keep_per_label]:
            try:
                shutil.rmtree(old)
                removed.append(old)
            except OSError:
                pass  # in use or permission issue — leave it
    return removed


#: What snapshot() names its folders: <date>-<time>-<label>. Only those hold
#: files at their mirrored absolute paths.
_SNAPSHOT_NAME = re.compile(r"^\d{8}-\d{6}-.+$")


def is_snapshot(backup_dir: Path) -> bool:
    """True for a folder snapshot() made, going by its name."""
    return bool(_SNAPSHOT_NAME.match(Path(backup_dir).name))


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

    # mirror back: prepend '/' to the path relative to the backup dir
    pairs = [(f, Path("/") / f.relative_to(bd)) for f in bd.rglob("*") if not f.is_dir()]
    from . import settings

    own = settings.user_file().resolve()  # no change of a setting may fall between the copy below and the old file
    with settings.alone() if any(orig == own for _, orig in pairs) else nullcontext():
        return _put_back(bd, pairs, own)


def _put_back(bd: Path, pairs: list[tuple[Path, Path]], own: Path) -> list[Path]:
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
            whole = orig.with_name(f".{orig.name}.{uuid.uuid4().hex[:8]}.tmp")
            shutil.copy2(f, whole)
            os.replace(whole, orig)
        else:
            shutil.copy2(f, orig)
        restored.append(orig)

    print(f"restore: {len(restored)} path(s) from {bd}")
    return restored
