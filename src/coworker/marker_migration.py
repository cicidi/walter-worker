"""One-time migration: pre-rename INITIATIVE markers -> WW-FEATURE markers.

CLAUDE.local.md files written before the initiative->feature rename carry
`<!-- INITIATIVE:x START -->`, `<!-- INITIATIVE:x END -->`, an
`## Active Initiative: x` heading and `<!-- INITIATIVE_PLACEHOLDER -->`. This
rewrites them to the exact form the code writes today (see
adapters/claude.py `_build_feature_block` and templates/local_claude_md.py).

Run by `coworker upgrade`. A file without old markers is never written, and a
second run changes nothing. Changed files are backed up first. CLAUDE.md is
never rewritten: walter-worker writes no CLAUDE.md (DSGN-F).

Deprecated, remove after 0.2.0: once the read-side shims for INITIATIVE go
(MARKER_DIALECT and friends), this migration goes with them.
"""
from __future__ import annotations

import re
from pathlib import Path

from .templates.local_claude_md import FEATURE_PLACEHOLDER, OWN_MARKER, active_feature

_START_HEADING_RE = re.compile(
    r"(<!--\s*INITIATIVE:(\S+)\s+START\s*-->[ \t]*\n)## Active Initiative:"
)
_MARKER_RE = re.compile(r"<!--\s*INITIATIVE:(\S+)\s+(START|END)\s*-->")
_PLACEHOLDER_RE = re.compile(r"<!--\s*INITIATIVE_PLACEHOLDER\s*-->")


def migrate_text(text: str) -> str:
    """Return text with every INITIATIVE marker in the form written today."""
    # The heading is only rewritten where it opens a marker block, so the
    # user's own prose that mentions an initiative is left alone.
    text = _START_HEADING_RE.sub(r"\1## Active Feature:", text)
    # WW-FEATURE counts before FEATURE, so a leftover block must not get it while another block is active.
    word = "FEATURE" if active_feature(_MARKER_RE.sub("", text)) else OWN_MARKER
    text = _MARKER_RE.sub(rf"<!-- {word}:\1 \2 -->", text)
    if FEATURE_PLACEHOLDER in text:
        # Two placeholders would make the next activation inject twice.
        text = _PLACEHOLDER_RE.sub("", text)
    else:
        text = _PLACEHOLDER_RE.sub(FEATURE_PLACEHOLDER, text, count=1)
        text = _PLACEHOLDER_RE.sub("", text)
    return text


def known_files() -> list[Path]:
    """The CLAUDE.local.md files walter-worker writes feature blocks into.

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
        path = folder / "CLAUDE.local.md"
        key = path.resolve()
        if key not in seen and path.is_file():
            seen.add(key)
            files.append(path)
    return files


def migrate_files(paths: list[Path], dry_run: bool = False) -> list[Path]:
    """Rewrite the files that carry old markers. Returns the ones that (would) change."""
    from . import backup

    pending: list[tuple[Path, str]] = []
    for path in paths:
        try:
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        updated = migrate_text(content)
        if updated != content:
            pending.append((path, updated))
    if pending and not dry_run:
        backup.snapshot([p for p, _ in pending], "initiative-markers")
        for path, updated in pending:
            path.write_text(updated, encoding="utf-8")
    return [p for p, _ in pending]
