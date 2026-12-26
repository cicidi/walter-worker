"""`coworker skill import`: copy skills from a folder on this machine into Claude Code.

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

from . import migrate
from .config import load_project_catalog

SOURCE = "skill-factory"  # the older harness, looked for when no folder is given
RECORD = "imported.json"  # which skill came from where, and what it was when it was copied
PLUGIN = {"name": "coworker", "version": "0.1.0", "description": "Skills imported with `coworker skill import`"}
DEPTH = 4  # folders below the given one in which a SKILL.md is looked for
LEFT_OUT = {"node_modules", "__pycache__"}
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
                home / "projects" / SOURCE, home / SOURCE, home / ".coworker" / "src" / SOURCE]
    return next((folder for folder in folders if folder.is_dir()), None)


def skills_in(folder: Path) -> dict[str, Path]:
    """Every skill below `folder`, by name: a folder that holds a SKILL.md. Hidden folders are passed over."""
    found: dict[str, Path] = {}

    def look(here: Path, depth: int) -> None:
        if (here / "SKILL.md").is_file():
            if NAME.fullmatch(here.name):
                found.setdefault(here.name, here)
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
        inside = path.relative_to(root)
        if any(part.startswith(".") or part in LEFT_OUT for part in inside.parts):
            continue
        if path.is_file() and path.resolve().is_relative_to(root):
            files[inside.as_posix()] = path
    return files


def _digest(skill: Path) -> str:
    total = hashlib.sha256()
    for name, path in _files(skill).items():
        content = path.read_bytes()
        total.update(f"{name}\0{len(content)}\0".encode() + content)
    return total.hexdigest()


def run(folder: Path, home: Path, only=(), dry_run=False, force=False, environ=os.environ) -> list[tuple[str, str]]:
    """Copy the skills of `folder`. Returns (skill, what happened) for each.

    What happened: new, updated, unchanged, changed-here (the copy was edited since, so it is
    kept unless `force`), or provided (an installed plugin has a skill of that name, so it is
    copied only when named in `only`). Raises ValueError with a sentence for the user.
    """
    target = destination(home, environ)
    if target.resolve().is_relative_to(folder.resolve()) or folder.resolve().is_relative_to(target.resolve()):
        raise ValueError(f"{folder} holds the imported skills themselves. Name the folder they come from.")
    record_file = target / RECORD
    record: dict = {}
    if target.exists():
        try:
            record = json.loads(record_file.read_text(encoding="utf-8"))["skills"]
        except (OSError, ValueError, KeyError, TypeError):
            raise ValueError(f"{target} exists and was not made by this command. Move it away first.") from None
    found = skills_in(folder)
    if missing := [name for name in only if name not in found]:
        raise ValueError(f"No such skill in {folder}: {', '.join(missing)}")
    provided = migrate.plugin_skill_names(home, migrate.plugin_root(home, environ), environ)

    done: list[tuple[str, str]] = []
    for name, source in found.items():
        if only and name not in only:
            continue
        copy, digest = target / "skills" / name, _digest(source)
        if copy.exists():
            here = _digest(copy)
            if here == digest:
                state = "unchanged"
            elif here != record.get(name, {}).get("sha256") and not force:
                state = "changed-here"
            else:
                state = "updated"
        else:
            state = "provided" if name in provided and name not in only else "new"
        done.append((name, state))
        if dry_run or state not in ("new", "updated"):
            continue
        if copy.exists():
            shutil.rmtree(copy)
        for inside, path in _files(source).items():
            (copy / inside).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, copy / inside)
        record[name] = {"from": str(source), "sha256": digest}
        # Written after each skill, so a copy that is cut short is still known as ours.
        (target / ".claude-plugin").mkdir(parents=True, exist_ok=True)
        (target / ".claude-plugin" / "plugin.json").write_text(json.dumps(PLUGIN, indent=2) + "\n", encoding="utf-8")
        record_file.write_text(json.dumps({"skills": record}, indent=2) + "\n", encoding="utf-8")
    return done
