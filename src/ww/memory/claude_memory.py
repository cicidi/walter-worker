"""Claude Code's own memory, searched along with walter-worker's (memory-platform DSGN-C, PRD-AJ).

Claude Code keeps notes of its own, one markdown file per note, in
<its folder>/projects/<project>/memory/. They are read here at the moment of the
search and never written, copied or sent anywhere. The search goes by words, not
by meaning: it needs no model, and it can tell that nothing fits (ARD-Z).
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from ..analytics.normalize import project_from_cwd, project_from_slug
from ..migrate import claude_dir

INDEX = "MEMORY.md"
SHOWN = 5
ENOUGH = 0.25  # the share of the question's words, rare ones counting more, that a note must hold
IN_BODY = 0.7  # a word in the text counts this much of one in the note's name or description

_WORD = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+")
_FRONT = re.compile(r"\A---\n(.*?)\n---\n?", re.S)
_LINK = re.compile(r"\]\([^)]+\.md\)")
_NO_PLURAL = {"news", "its", "his", "ios"}  # without the s each would be another word
_PLURAL = re.compile(r"((?<=ia)ses|(?<=[nprt]u)ses|(?<!s)s)$")  # aliases, statuses, files; not process
_SHORT = re.compile(r"[^aeiou]*[aeiouy][^aeiouwxy]")  # such a word keeps its e: file is not fil, note is not not


def _stem(word: str) -> str:
    """What a word has in common with its plural and with its forms in -ed and -ing; not always a word itself."""
    if len(word) < 3 or not word.isalpha() or word in _NO_PLURAL:
        return word
    word = _PLURAL.sub("", word)
    cut = re.sub(r"(ing|(?<!e)ed)$", "", word) if len(word) > 4 else word
    if cut != word and re.search("[aeiouy]", cut):  # string has no ending
        word = cut + "e" if _SHORT.fullmatch(cut) else cut
    elif len(word) > 3 and word.endswith("e") and not word.endswith(("ale", "ste")) and not _SHORT.fullmatch(word[:-1]):
        word = word[:-1]  # changed and branches do not tell whether there was an e; locale is not local, paste not past
    return re.sub(r"(?<=[^aeiou])y$", "i", word)  # memory, memori(es)


def _words(text: str) -> set[str]:
    """Lower-case words, each as its stem; Chinese, which has no spaces, in pairs of characters."""
    found = set()
    for word in _WORD.findall(text.lower()):
        if word[0] >= "\u4e00":
            found.update([word[i:i + 2] for i in range(len(word) - 1)] or [word])
        elif len(word) > 1:
            found.add(_stem(word))
    return found


def _moved() -> list[tuple[Path, str]]:
    """The folders that Claude Code's setting autoMemoryDirectory names, each with its project ("" for all)."""
    here = Path.cwd()
    found = []
    # The user's own last: in the home folder it is also the first of the three, and it counts for all projects.
    for settings, project in ((here / ".claude" / "settings.json", project_from_cwd(str(here))),
                              (here / ".claude" / "settings.local.json", project_from_cwd(str(here))),
                              (claude_dir(Path.home()) / "settings.json", "")):
        try:
            named = json.loads(settings.read_text(encoding="utf-8")).get("autoMemoryDirectory")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(named, str) and named.startswith(("/", "~/")):
            found.append((Path(named).expanduser(), project))
    return found


def _dashes(text: str) -> str:
    """Claude Code writes every other character of a path as "-", so its folder names do not tell / from - or a dot."""
    return re.sub(r"[^A-Za-z0-9]", "-", text)


def _on_disk(slug: str, folder: Path = Path("/")) -> str:
    """The name of the folder whose path Claude Code wrote as `slug`; empty when it is not there any more."""
    try:
        names = sorted(p.name for p in folder.iterdir() if (slug + "-").startswith(f"-{_dashes(p.name)}-") and p.is_dir())
    except OSError:
        return ""
    for name in names:
        rest = slug[len(name) + 1:]
        if found := _on_disk(rest, folder / name) if rest else name:
            return found
    return ""


def _name(slug: str, asked: str | None) -> str:
    """The project of a memory folder: the last part of its path. Where only the slug is left, what follows its last
    dash, or the name `asked` for when the slug ends in it."""
    name = project_from_slug(slug)
    if name != slug.lstrip("-"):  # below ~/project/, or the home folder
        return name
    return _on_disk(slug) or (asked if asked and slug.endswith("-" + _dashes(asked)) else slug.rsplit("-", 1)[-1]) or "unknown"


def _folders(project: str | None) -> list[tuple[Path, str]]:
    """The memory folders, each with the name of its project; with `project`, only those of it."""
    found = [(path, _name(path.parent.name, project)) for path in sorted(claude_dir(Path.home()).glob("projects/*/memory"))]
    if project:
        found = [(path, name) for path, name in found if name in (project, _dashes(project))]
    return found + [(path, name) for path, name in _moved() if not project or name in ("", project)]


def _read(path: Path, project: str) -> dict | None:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.name == INDEX:  # one line for each note, which is read itself; what else is there is a note too
        text = "\n".join(line for line in text.splitlines() if not _LINK.search(line) and not line.startswith("#")).strip()
        if not text:
            return None
    front = _FRONT.match(text)
    try:
        head = yaml.safe_load(front[1]) if front else {}
    except yaml.YAMLError:
        head = {}
    head = head if isinstance(head, dict) else {}
    meta = head.get("metadata") if isinstance(head.get("metadata"), dict) else {}
    body = text[front.end():].strip() if front else text.strip()
    name = str(head.get("name") or path.stem)
    says = str(head.get("description") or body[:300])
    changed = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).astimezone()
    return {"name": name, "memory": says, "type": str(meta.get("type") or head.get("type") or ""), "project": project,
            "changed": changed, "file": str(path), "_text": body, "_session": str(meta.get("originSessionId") or ""), "_head": _words(f"{name} {says}"), "_all": _words(f"{name} {text}")}


def _notes(project: str | None) -> tuple[list[dict], list[str]]:
    """The notes, and the files that could not be read."""
    notes, unread = {}, []
    for folder, name in _folders(project):
        for path in sorted(folder.rglob("*.md")):
            try:
                note = _read(path, name)
            except OSError:
                unread.append(str(path))
                continue
            if note:
                notes[path.resolve()] = note
    return list(notes.values()), unread


def _fitting(question: str, notes: list[dict]) -> list[dict]:
    """Those that hold enough of the question, the best first, each with its score."""
    holding = Counter(word for note in notes for word in note["_all"])
    weight = {word: math.log(1 + len(notes) / (holding[word] or 0.5)) for word in _words(question)}
    whole = sum(weight.values())
    found = []
    for note in notes:
        held = sum(w * (1 if word in note["_head"] else IN_BODY) for word, w in weight.items() if word in note["_all"])
        if whole and held / whole >= ENOUGH:
            found.append({**note, "score": round(held / whole, 2)})
    return sorted(found, key=lambda note: -note["score"])


def _shown(note: dict, **more) -> dict:
    return {**{k: v for k, v in note.items() if not k.startswith("_")}, "changed": note["changed"].strftime("%Y-%m-%d"), **more}


def find(question: str, project: str | None = None, days: int | None = None, limit: int = SHOWN) -> tuple[list[dict], list[str]]:
    """The notes that fit, the best first, and the files that could not be read."""
    notes, unread = _notes(project)
    since = datetime.now(timezone.utc) - timedelta(days=days) if days else None
    found = [note for note in _fitting(question, notes) if since is None or note["changed"] >= since]
    return [_shown(note, source="claude") for note in found[:limit]], unread


def browse(question: str = "", project: str | None = None) -> tuple[list[dict], list[str]]:
    """For the dashboard: what `find` finds, or without a question every note, the last changed first; each with its
    whole text and the session that wrote it."""
    notes, unread = _notes(project)
    found = _fitting(question, notes) if question.strip() else sorted(notes, key=lambda note: note["changed"], reverse=True)
    return [_shown(note, text=note["_text"], session=note["_session"]) for note in found], unread


def said(notes: list[dict], unread: list[str]) -> str:
    """The part of an answer that is about Claude's own memory; empty when there is nothing to say."""
    lines = [f"Claude's own memory ({len(notes)}), each note in full in its file:"] if notes else []
    for note in notes:
        about = ", ".join(x for x in (note["project"] or "all projects", note["type"], note["changed"]) if x)
        lines += [f"  {note['name']} ({about})", f"    {' '.join(note['memory'].split())}", f"    {note['file']}"]
    if unread:
        lines.append(f"{len(unread)} file(s) of Claude's own memory could not be read, so this says nothing about them: "
                     + ", ".join(unread[:3]))
    return "\n".join(lines)
