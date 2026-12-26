"""Backup layer — the mechanical safety net for every user-file mutation.

snapshot(paths, label) copies files/dirs into ~/.coworker/backups/<ts>-<label>/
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
from datetime import datetime
from pathlib import Path

BACKUP_ROOT = Path.home() / ".coworker" / "backups"


def _safe_label(label: str) -> str:
    label = (label or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", label):
        raise ValueError(f"Invalid backup label (use [A-Za-z0-9_.-]): {label!r}")
    return label


def _mirror(p: Path) -> Path:
    """Absolute path -> its in-backup mirror (drop leading '/')."""
    return Path(str(p.resolve()).lstrip("/"))


def snapshot(paths, label: str, *, trim: bool = True) -> Path:
    """Copy each existing path into a fresh timestamped backup dir.

    Nonexistent paths are skipped silently (snapshot what IS there).
    Returns the backup directory; prints a restore hint. `trim=False` skips
    the pruning of older backups: restore() uses it so that the copy it takes
    first can never delete the backup it is about to read.
    """
    label = _safe_label(label or "snapshot")
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = BACKUP_ROOT / f"{ts}-{label}"
    dest.mkdir(parents=True, exist_ok=True)

    n = 0
    for p in paths:
        p = Path(p).expanduser()
        if not p.exists():
            continue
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
    hint = f"backup: {n} path(s) -> {dest}  (restore: coworker restore {dest.name})"
    print(hint)

    # Self-maintaining: every snapshot trims what has accumulated, so the
    # directory stays bounded without anyone remembering to run a cleanup.
    # The directory just written is the newest of its label and is kept.
    dropped = prune() if trim else []
    if dropped:
        print(f"  pruned {len(dropped)} older backup(s)")

    return dest


#: Timestamped backups kept per label. Only labels that exceed this are
#: trimmed, so a deliberate one-off snapshot survives however many runs happen.
KEEP_PER_LABEL = 20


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
    for dirs in by_label.values():
        if len(dirs) <= keep_per_label:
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


def restore(backup_dir) -> list[Path]:
    """Restore every file under backup_dir to its mirrored absolute path.

    Accepts either an absolute backup dir path or a bare label (newest match).
    Returns the list of restored paths.

    Only a folder that snapshot() made is accepted. `coworker restore` used to
    take any folder under the backup root; a hand-made one such as `pristine`
    holds its files at the top level, so they were "restored" to `/CLAUDE.md`.

    The files about to be overwritten are copied first, to a snapshot labelled
    `pre-restore`, so a restore can itself be undone. ~/.claude.json gets only
    its `mcpServers` key back; see _restore_claude_state.
    """
    bd = Path(backup_dir).expanduser()
    if not bd.is_absolute() and not (bd.is_dir() and is_snapshot(bd)):
        # bare label, also when a folder of that name is here: pick newest matching *-<label>
        matches = sorted(BACKUP_ROOT.glob(f"*-{bd}"))
        if not matches:
            raise FileNotFoundError(f"No backup matching label {bd!r} under {BACKUP_ROOT}")
        bd = matches[-1]
    if not bd.is_dir():
        raise FileNotFoundError(f"Backup dir not found: {bd}")

    if not is_snapshot(bd):
        raise ValueError(
            f"{bd} was not made by a coworker snapshot (its name is not "
            "<date>-<time>-<label>); copy the files you need from it by hand"
        )

    # mirror back: prepend '/' to the path relative to the backup dir
    pairs = [(f, Path("/") / f.relative_to(bd)) for f in bd.rglob("*") if not f.is_dir()]
    if any(orig.exists() for _, orig in pairs):
        snapshot([orig for _, orig in pairs], "pre-restore", trim=False)

    restored: list[Path] = []
    for f, orig in pairs:
        if is_claude_state(orig):
            if _restore_claude_state(f, orig):
                restored.append(orig)
            continue
        orig.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, orig)
        restored.append(orig)

    print(f"restore: {len(restored)} path(s) from {bd}")
    return restored
