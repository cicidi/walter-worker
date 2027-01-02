"""CLAUDE.local.md context injection — frozen snapshot at session start.

Reads relevant mem0 entries at session start and injects them into
CLAUDE.local.md between marker comments.  The snapshot is frozen —
mid-session mem0 writes do not refresh it.
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .. import places, settings
from ..config import write_whole

logger = logging.getLogger(__name__)

MARKER_START = "<!-- MEMORY:{project} START -->"
MARKER_END = "<!-- MEMORY:{project} END -->"


def build_snapshot(mem0_client, project: str | None = None, top_k: int = 10) -> str:
    """Build a memory snapshot block for injection into CLAUDE.local.md.

    Args:
        mem0_client: Mem0Client instance.
        project: Project name to filter memories.
        top_k: Max entries to include.

    Returns:
        Markdown-formatted snapshot string with markers.
    """
    # The project the session is in, which is what capture tags memories with.
    # This defaulted to the literal "walter-worker" — the tool's own name — so
    # on any other project the filter matched nothing capture had stored, and
    # every snapshot was labelled with someone else's project name.
    project = project or Path.cwd().name

    try:
        results = mem0_client.search(
            query="project context knowledge convention preference",
            filters={"project": project, "state": "active"},
            top_k=top_k,
        )
    except Exception as exc:
        logger.warning("mem0 search failed during snapshot build: %s", exc)
        results = []

    if not results:
        return f"{MARKER_START.format(project=project)}\n<!-- No stored memories yet -->\n{MARKER_END.format(project=project)}"

    lines = [MARKER_START.format(project=project), "## Memory Snapshot (frozen at session start)"]

    for entry in results:
        memory_text = entry.get("memory", "")
        meta = entry.get("metadata", {})
        entry_type = meta.get("type", "lesson")
        prefix = {"lesson": "🔧", "convention": "📋", "preference": "⚙️", "state": "📌"}.get(entry_type, "📝")
        lines.append(f"- {prefix} {memory_text}")

    lines.append(MARKER_END.format(project=project))
    return "\n".join(lines)


def inject_into_local_md(local_md_path: str, snapshot: str, project: str | None = None) -> bool:
    project = project or Path.cwd().name
    """Inject (or replace) a memory snapshot block in CLAUDE.local.md.

    Args:
        local_md_path: Path to CLAUDE.local.md.
        snapshot: The snapshot string (including markers) to inject.
        project: Project name (used in markers).

    Returns:
        True if the file was modified, False otherwise.
    """
    path = Path(local_md_path)
    if not path.exists():
        logger.info("CLAUDE.local.md not found at %s; creating with snapshot.", local_md_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_whole(path, snapshot + "\n")
        return True

    content = path.read_text(encoding="utf-8")
    start_marker = MARKER_START.format(project=project)
    end_marker = MARKER_END.format(project=project)

    # Replace existing block if present
    if start_marker in content and end_marker in content:
        start_idx = content.index(start_marker)
        end_idx = content.index(end_marker) + len(end_marker)
        new_content = content[:start_idx] + snapshot + content[end_idx:]
        if new_content != content:
            write_whole(path, new_content)
            logger.info("Updated memory snapshot in %s", local_md_path)
            return True
        return False

    # Append if no existing block
    write_whole(path, content.rstrip() + "\n\n" + snapshot + "\n")

    # Verify the injection actually worked (R-1, C-10)
    try:
        verify = path.read_text(encoding="utf-8")
        if start_marker in verify and end_marker in verify:
            logger.info("Appended memory snapshot to %s (verified)", local_md_path)
        else:
            logger.error("Snapshot injection verification FAILED for %s", local_md_path)
            return False
    except Exception:
        logger.warning("Could not verify snapshot injection in %s", local_md_path)

    return True


def remove_snapshot(local_md_path: str, project: str | None = None) -> bool:
    project = project or Path.cwd().name
    """Remove the memory snapshot block from CLAUDE.local.md.

    Returns True if the block was found and removed.
    """
    path = Path(local_md_path)
    if not path.exists():
        return False

    content = path.read_text(encoding="utf-8")
    start_marker = MARKER_START.format(project=project)
    end_marker = MARKER_END.format(project=project)

    if start_marker in content and end_marker in content:
        start_idx = content.index(start_marker)
        end_idx = content.index(end_marker) + len(end_marker)
        # Remove leading newlines before the block
        while start_idx > 0 and content[start_idx - 1] == "\n":
            start_idx -= 1
        new_content = content[:start_idx] + content[end_idx:]
        write_whole(path, new_content)
        return True
    return False


# ── notes for a feature ──────────────────────────────────────────────────────

#: Few and short: the block is read in every session of the project, as text
#: the model tends to follow. Ten notes were 2.5-3.2 KB against a 2.2 KB file.
FEATURE_NOTES = 5
NOTE_CHARS = 160


def feature_query(name: str, description: str = "", goal: str = "", approach: str = "",
                  context: str = "") -> str:
    """What a feature is about, as one search text."""
    return " ".join(" ".join(p.split()) for p in (name, description, goal, approach, context) if p)


#: How capture opens a note it took to be a rule of the user's. The opening
#: tells such a note from a fact about one file; the `type` field does not (a
#: "convention" can be a line about which session ran when). It is the note's
#: own claim, not proof: only since 2026-12-05 does the capture prompt allow
#: these openings solely for what the user said in their own words
#: (capture.LESSON_RULES). An older note may name the user for something the
#: assistant chose.
_USER_SAID = re.compile(
    r"^\s*(?:the\s+)?user(?:'s|\s+(?:requires?|prefers?|decided|wants?|confirmed|rule))\b(?!\s+(?:repository|session))"
    r"|^\s*用户(?:要求|规定|指出|偏好|决定|确认|的规则)",
    re.IGNORECASE,
)
#: File names, commands, IDs: the same in a note stored once in Chinese and
#: once in English, where no ordinary word is shared.
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./-]{3,}")


def states_a_user_rule(note: dict) -> bool:
    """A preference, or a note that opens by saying what the user said."""
    meta = note.get("metadata") or {}
    return meta.get("type") == "preference" or bool(_USER_SAID.search(note.get("memory") or ""))


def _names(text: str) -> set[str]:
    return {t.strip(".").lower() for t in _NAME.findall(text) if re.search(r"[_./-]|\d", t.strip("."))}


def _repeats(text: str, earlier: list[str]) -> bool:
    """Most words shared, or (two languages) most of the names shared."""
    words, names = set(text.lower().split()), _names(text)
    for other in earlier:
        other_words, other_names = set(other.lower().split()), _names(other)
        if len(words & other_words) / len(words | other_words) > 0.6:
            return True
        if len(names) >= 2 and len(other_names) >= 2 and \
                len(names & other_names) / min(len(names), len(other_names)) >= 0.6:
            return True
    return False


def pick_for_feature(mem0_client, query: str, projects: list[str],
                     limit: int = FEATURE_NOTES, rules_only: bool = True) -> list[dict]:
    """The stored notes closest to `query`, among the feature's projects only.

    Ranked by the search score and cut at `limit`: the scores of one query sit
    in a narrow band (0.81-0.89 for the top 30 when this was measured), so a
    minimum score separates nothing. A note that repeats one already picked is
    skipped. The search does not count as a use: a block that is rebuilt every
    day would otherwise keep its own notes from ever going stale.

    With `rules_only`, only what the user said is kept. The first preview
    without it put facts about single files ahead of the user's rules.
    """
    found: dict[str, dict] = {}
    for project in projects:
        for r in mem0_client.search(query=query, filters={"project": project, "state": "active"},
                                    top_k=limit * 8, track_use=False):
            found.setdefault(r.get("id") or r.get("memory", ""), r)
    picked: list[dict] = []
    for r in sorted(found.values(), key=lambda r: r.get("score") or 0, reverse=True):
        text = r.get("memory") or ""
        if not text.split() or (rules_only and not states_a_user_rule(r)):
            continue
        if _repeats(text, [p.get("memory") or "" for p in picked]):
            continue
        picked.append(r)
        if len(picked) == limit:
            break
    return picked


def feature_block(feature: str, notes: list[dict]) -> str:
    """The notes as a marked block. Says plainly that a note can be out of date."""
    lines = [
        f"<!-- MEMORY:{feature} START -->",
        f"## Notes from earlier sessions on {feature}",
        "Written by earlier sessions and possibly outdated. Check a note before relying on it.",
    ]
    for r in notes:
        meta = r.get("metadata") or {}
        text = " ".join((r.get("memory") or "").split())
        if len(text) > NOTE_CHARS:
            text = text[:NOTE_CHARS - 1].rstrip() + "…"
        when = (r.get("created_at") or "")[:10]
        label = " · ".join(p for p in (meta.get("type", "note"), meta.get("project", ""), when) if p)
        lines.append(f"- [{label}] {text}")
    if not notes:
        lines.append("<!-- no stored note matches this feature -->")
    lines.append(f"<!-- MEMORY:{feature} END -->")
    return "\n".join(lines)


# ── the notes file the SessionStart hook reads ───────────────────────────────

def notes_dir() -> Path:
    return places.folder() / "memory" / "feature-notes"


def notes_switched_off() -> bool:
    """Whether the setting memory.feature_notes is off.

    When no settings file names it, an empty file named `off` in the notes folder
    turns the notes off (the setting's older place, ww/settings.py).
    """
    return not settings.get("memory.feature_notes")


def notes_file(feature: str) -> Path:
    from ww.config import FEATURE_NAME_RE  # the one rule for what a feature may be called

    if not FEATURE_NAME_RE.match(feature):
        raise ValueError(f"feature name {feature!r} cannot be used as a file name")
    return notes_dir() / f"{feature}.md"


def write_feature_notes(feature: str, block: str) -> Path:
    """Put the block in the feature's own file, replaced in one step.

    Its own file, not CLAUDE.local.md: every writer of that file reads it,
    changes it and writes all of it back without a lock, so a write from a
    background process could undo one made in between.
    """
    path = notes_file(feature)
    places.mkdir(path.parent)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(block + "\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return path


def refresh_argv(feature: str) -> list[str]:
    """The command line of the background refresh.

    `-P` keeps the folder the command is started in off the import path. With
    `-c` alone that folder comes first, so a `types.py` in the user's project
    would be imported, and run, in place of the standard module.
    """
    return [sys.executable, "-P", "-c", "import sys; from ww.cli import main; sys.exit(main())",
            "memory", "feature-notes", feature, "--write"]


def refresh_in_background(feature: str) -> bool:
    """Start `ww memory feature-notes FEATURE --write` and do not wait.

    The search loads an embedding model (over a second), and activating a
    feature should not wait for it. Output goes to a log, because nobody is
    watching the process; the line written first says when and for which
    feature, so an error below it can be placed. Returns whether a process was
    started.
    """
    from ww.config import FEATURE_NAME_RE

    if notes_switched_off() or not FEATURE_NAME_RE.match(feature):
        return False
    log = places.folder() / "logs" / "feature-notes.log"
    try:
        places.mkdir(log.parent)
        with open(log, "a", encoding="utf-8") as out:
            out.write(f"[{time.strftime('%Y-%m-%d %H:%M')}] {feature}: looking up notes\n")
            out.flush()
            subprocess.Popen(refresh_argv(feature), stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                             start_new_session=True)
    except OSError as exc:
        logger.warning("could not start the notes refresh for %s: %s", feature, exc)
        return False
    return True
