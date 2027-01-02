"""One-time migration: pre-rename INITIATIVE markers -> FEATURE markers.

CLAUDE.local.md files written before the initiative->feature rename carry
`<!-- INITIATIVE:x START -->`, `<!-- INITIATIVE:x END -->`, an
`## Active Initiative: x` heading and `<!-- INITIATIVE_PLACEHOLDER -->`. This
rewrites them to the exact form the code writes today (see
adapters/claude.py `_build_feature_block` and templates/local_claude_md.py).

Run by `ww upgrade`. A file without old markers is never written, and a
second run changes nothing. Changed files are backed up first. CLAUDE.md is
never rewritten: walter-worker writes no CLAUDE.md (DSGN-F).

Deprecated, remove after 0.2.0: once the read-side shims for INITIATIVE go
(MARKER_DIALECT and friends), this migration goes with them.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import project_files
from .templates.local_claude_md import FEATURE_PLACEHOLDER

_START_HEADING_RE = re.compile(
    r"(<!--\s*INITIATIVE:(\S+)\s+START\s*-->[ \t]*\r?\n)## Active Initiative:"
)
_MARKER_RE = re.compile(r"<!--\s*INITIATIVE:(\S+)\s+(START|END)\s*-->")
_PLACEHOLDER_RE = re.compile(r"<!--\s*INITIATIVE_PLACEHOLDER\s*-->")


def migrate_text(text: str) -> str:
    """Return text with every INITIATIVE marker in the form written today."""
    # The heading is only rewritten where it opens a marker block, so the
    # user's own prose that mentions an initiative is left alone.
    text = _START_HEADING_RE.sub(r"\1## Active Feature:", text)
    text = _MARKER_RE.sub(r"<!-- FEATURE:\1 \2 -->", text)
    if FEATURE_PLACEHOLDER in text:
        # Two placeholders would make the next activation inject twice.
        text = _PLACEHOLDER_RE.sub("", text)
    else:
        text = _PLACEHOLDER_RE.sub(FEATURE_PLACEHOLDER, text, count=1)
        text = _PLACEHOLDER_RE.sub("", text)
    return text


def known_files() -> list[Path]:
    """The private files, under both names, that walter-worker writes feature blocks into.

    The home folder's, and the one in every checkout (the original and each
    worktree, so feature worktrees too) of every catalog project.
    """
    from .config import load_project_catalog
    from .features.worktree import checkouts

    home = Path.home()
    folders = [home]
    for project in load_project_catalog().projects:
        folders += checkouts(Path(project.local_path).expanduser())
    seen: set[Path] = set()
    files: list[Path] = []
    for folder in folders:
        for path in project_files.private_files(folder):
            key = path.resolve()
            if key not in seen:
                seen.add(key)
                files.append(path)
    return files


def migrate_files(paths: list[Path], dry_run: bool = False, failed: list[str] | None = None) -> list[Path]:
    """Rewrite the files that carry old markers. Returns the ones that (would) change.

    A file that cannot be written is left out, and named with the reason in `failed`.
    """
    from . import backup
    from .config import write_whole

    pending: list[tuple[Path, str]] = []
    for path in paths:
        try:
            content = path.read_bytes().decode("utf-8")  # read_text would drop the \r of a Windows file
        except (OSError, UnicodeDecodeError):
            continue
        updated = migrate_text(content)
        if updated != content:
            pending.append((path, updated))
    if pending and not dry_run:
        backup.snapshot([p for p, _ in pending], "initiative-markers")
        written = []
        for path, updated in pending:
            try:
                write_whole(path, updated)
            except OSError as exc:
                if failed is not None:
                    failed.append(f"{path}: {exc.strerror}")
            else:
                written.append(path)
        return written
    return [p for p, _ in pending]
