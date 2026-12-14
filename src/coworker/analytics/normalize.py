"""Normalization shared by every importer, so all sources land in one shape.

Before this, each importer wrote its own form: OpenCode stored local wall-clock
time without an offset, the hooks wrote ``-0800``, Claude JSONL wrote ``Z``.
Sorting those strings mixed sessions from different days, and one project
showed up under both ``walter-worker`` and ``-home-cicidi-project-walter-worker``.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

#: OpenCode names its built-in tools in lower case; Claude Code capitalises
#: them. Without this, ``Bash`` and ``bash`` were two rows on every tools chart.
_TOOL_NAMES = {
    "bash": "Bash", "read": "Read", "edit": "Edit", "write": "Write",
    "glob": "Glob", "grep": "Grep", "webfetch": "WebFetch",
    "websearch": "WebSearch", "todowrite": "TodoWrite", "task": "Task",
    "skill": "Skill", "question": "Question",
}


def canonical_tool(name: str) -> str:
    return _TOOL_NAMES.get(name, name) if name else name


def utc_iso(ts) -> str:
    """Any timestamp as ``YYYY-MM-DDTHH:MM:SS.mmmZ`` in UTC, or "".

    Accepts ISO strings (``Z``, ``+08:00``, ``-0800`` or naive) and epoch
    milliseconds. A naive string is taken as local time, which is how the old
    OpenCode importer wrote it.
    """
    if ts is None or ts == "":
        return ""
    try:
        if isinstance(ts, (int, float)) or str(ts).isdigit():
            dt = datetime.fromtimestamp(int(ts) / 1000, tz=timezone.utc)
        else:
            dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.astimezone()  # naive → local
    except (ValueError, OSError, OverflowError):
        return ""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


_ALIAS = re.compile(r"^anthropic/claude-ccr-h((?:[0-9a-f]{2})+)$")


def model_name(name: str | None) -> str:
    """A proxy in front of Claude Code names another maker's model ``anthropic/claude-ccr-h<the name in hex>``."""
    name = name or ""
    if alias := _ALIAS.match(name):
        try:
            return bytes.fromhex(alias[1]).decode()
        except UnicodeDecodeError:
            return name
    return re.sub(r"^anthropic/(?=claude-)", "", name, flags=re.IGNORECASE)


# `coworker feature start` keeps the checkouts of one repository side by side in <repo>-worktrees.
_CONTAINER = re.compile(r"(?<=.)-worktrees?$")


def without_container(name: str) -> str:
    """``<repo>-worktrees`` → ``<repo>``: the folder that holds a project's checkouts is not another project."""
    return _CONTAINER.sub("", name)


def project_from_cwd(cwd: str, home: Path | None = None) -> str:
    """``~/project/<repo>/sub`` and ``~/project/<repo>-worktrees/<checkout>`` → ``<repo>``; ``~`` → ``home``;
    else the last path component."""
    cwd = (cwd or "").rstrip("/")
    if not cwd:
        return ""
    home_s = str(home or Path.home()).rstrip("/")
    if cwd == home_s:
        return "home"
    if "/project/" in cwd:
        return without_container(cwd.split("/project/", 1)[1].split("/")[0])
    return cwd.rsplit("/", 1)[-1]


def project_from_slug(slug: str, home: Path | None = None) -> str:
    """Name a project from a Claude Code transcript folder.

    Claude Code stores transcripts under a folder named after the cwd with
    every "/" turned into "-": ``/home/u/project/repo`` → ``-home-u-project-repo``.
    When no cwd is recorded, that folder name is all there is to go on. Used
    raw, one project appears twice: once as ``repo``, once as the slug.
    """
    slug = slug or ""
    if not slug.startswith("-"):
        return slug  # already a name
    if "-project-" in slug:
        return re.split(r"(?<=.)-worktrees?(?:-|$)", slug.split("-project-", 1)[1])[0]
    home_slug = "-" + str(home or Path.home()).strip("/").replace("/", "-")
    if slug == home_slug:
        return "home"
    return slug.lstrip("-")


def minutes_between(start: str, end: str) -> int | None:
    try:
        a = datetime.fromisoformat(start.replace("Z", "+00:00"))
        b = datetime.fromisoformat(end.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    return max(0, int((b - a).total_seconds() // 60))
