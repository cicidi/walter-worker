"""`ww skill import`: copy skills from a folder on this machine into Claude Code.

The skills land in ~/.claude/skills/coworker/, which Claude Code loads by itself as the
plugin `coworker`, so a skill `deploy` is called as /coworker:deploy and never hides a skill
of the same name. Nothing leaves the machine, and the folder they come from is only read.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from . import backup, migrate, places
from .config import load_project_catalog

SOURCE = "skill-factory"  # the older harness, looked for when no folder is given
RECORD = "imported.json"  # which skill came from where, and what it was when it was copied
PLUGIN = {"name": "coworker", "version": "0.1.0", "description": "Skills imported with `ww skill import`"}
DEPTH = 4  # folders below the given one in which a SKILL.md is looked for
LEFT_OUT = {"node_modules", "__pycache__"}  # made again by whatever needs them
NAME = re.compile(r"[A-Za-z0-9][\w.-]*")


def destination(home: Path, environ=os.environ) -> Path:
    return migrate.claude_dir(home, environ) / "skills" / "coworker"


def find_source(home: Path) -> Path | None:
    """The skill-factory checkout on this machine: the project catalog's, else one in a usual place."""
    try:
        folders = [Path(p.local_path).expanduser() for p in load_project_catalog().projects if p.name == SOURCE]
    except Exception:  # noqa: BLE001 - a catalog that cannot be read names no folder
        folders = []
    folders += [home / "project" / SOURCE, home / "project" / f"{SOURCE}-worktrees" / SOURCE,
                home / "projects" / SOURCE, home / SOURCE, places.folder() / "src" / SOURCE]
    return next((folder for folder in folders if folder.is_dir()), None)


def skills_in(folder: Path) -> dict[str, list[Path]]:
    """Every skill below `folder`, by name: the folders that hold a SKILL.md. Hidden folders are passed over.

    A name with more than one folder is one the user has to choose between. Names that differ
    only in capitals are the same name, because they are the same folder on a Mac.
    """
    found: dict[str, list[Path]] = {}

    def look(here: Path, depth: int) -> None:
        # A repository can have a SKILL.md at its top and its skills in skills/.
        if (here / "SKILL.md").is_file() and not (depth == DEPTH and (here / "skills").is_dir()):
            same = next((name for name in found if name.lower() == here.name.lower()), here.name)
            found.setdefault(same, []).append(here)
            return
        if depth == 0:
            return
        try:
            below = sorted(p for p in here.iterdir() if p.is_dir())
        except OSError:
            return
        for path in below:
            if not path.name.startswith(".") and path.name not in LEFT_OUT:
                look(path, depth - 1)

    look(folder.resolve(), DEPTH)
    return found


def _files(skill: Path) -> dict[str, Path]:
    """The skill's own files. Hidden ones (.git, .env) and links that lead out of the skill are left out."""
    root = skill.resolve()
    files = {}
    for path in sorted(root.rglob("*")):
        inside, real = path.relative_to(root), path.resolve()
        if not path.is_file() or not real.is_relative_to(root):
            continue
        # The file a link leads to counts too: notes.txt can be a link to .env.
        if not any(part.startswith(".") or part in LEFT_OUT for part in inside.parts + real.relative_to(root).parts):
            files[inside.as_posix()] = path
    # A Mac finds a skill.md as SKILL.md; the copy gets the name every system finds.
    other = next((name for name in files if name.lower() == "skill.md"), None)
    if other and "SKILL.md" not in files:
        files["SKILL.md"] = files.pop(other)
    return files


def _everything(copy: Path) -> dict[str, Path]:
    """All files of an imported skill, hidden ones and links included: what a user put there must be noticed."""
    return {path.relative_to(copy).as_posix(): path for path in sorted(copy.rglob("*"))
            if (path.is_symlink() or path.is_file()) and not LEFT_OUT & set(path.relative_to(copy).parts)}


def _digest(files: dict[str, Path]) -> str:
    total = hashlib.sha256()
    for name, path in files.items():
        content = os.readlink(path).encode() if path.is_symlink() and not path.is_file() else path.read_bytes()
        total.update(f"{name}\0{len(content)}\0".encode() + content)
    return total.hexdigest()


def run(folder: Path, home: Path, only=(), dry_run=False, force=False, environ=os.environ) -> list[tuple[str, str]]:
    """Copy the skills of `folder`. Returns (skill, what happened) for each.

    What happened: new, updated, unchanged, changed-here (the copy was edited since, so it is
    kept unless `force`, which backs it up first), provided (an installed plugin has a skill of
    that name, so it is copied only when named in `only`), several (more than one folder has the
    name), name (not a name a skill can be called by) or link (its SKILL.md is not its own file).
    Raises ValueError with a sentence for the user.
    """
    target = destination(home, environ)
    if target.resolve().is_relative_to(folder.resolve()) or folder.resolve().is_relative_to(target.resolve()):
        raise ValueError(f"{folder} holds the imported skills themselves. Name the folder they come from.")
    record_file = target / RECORD
    record: dict = {}
    if target.exists():
        try:
            record = dict(json.loads(record_file.read_text(encoding="utf-8"))["skills"])
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError(f"{target} exists and was not made by this command. Move it away first.") from None
    found = skills_in(folder)
    if missing := [name for name in only if name not in found]:
        raise ValueError(f"No such skill in {folder}: {', '.join(missing)}")
    provided = migrate.plugin_skill_names(home, migrate.plugin_root(home, environ), environ)

    def write(file: Path, content: dict) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        mid = file.with_name(f".{file.name}.{os.getpid()}")
        mid.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8")
        os.replace(mid, file)

    done: list[tuple[str, str]] = []
    for name, sources in found.items():
        if only and name not in only:
            continue
        copy, files = target / "skills" / name, _files(sources[0])
        digest, known = _digest(files), record.get(name)
        kept = known.get("sha256") if isinstance(known, dict) else None
        here = _digest(_everything(copy)) if copy.exists() else None
        if len(sources) > 1:
            state = "several"
        elif not NAME.fullmatch(name):
            state = "name"
        elif "SKILL.md" not in files:
            state = "link"
        elif here is None:
            state = "provided" if name in provided and name not in only else "new"
        elif here == digest:
            state = "unchanged"
        else:
            state = "updated" if here == kept or force else "changed-here"
        done.append((name, state))
        entry = {"from": str(sources[0]), "sha256": digest}
        if dry_run or not (state in ("new", "updated") or state == "unchanged" and kept != digest):
            continue
        # The record comes first, so that a copy that is cut short is still known as ours.
        write(target / ".claude-plugin" / "plugin.json", PLUGIN)
        write(record_file, {"skills": record})
        if state != "unchanged":
            if here is not None and here != kept:
                backup.snapshot([copy], "skill-import")
            part = target / ".part"  # copied beside its place and then moved there whole
            shutil.rmtree(part, ignore_errors=True)
            for inside, path in files.items():
                (part / inside).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, part / inside)
            if copy.exists():
                shutil.rmtree(copy)
            copy.parent.mkdir(parents=True, exist_ok=True)
            os.replace(part, copy)
        record[name] = entry
        write(record_file, {"skills": record})
    return done
