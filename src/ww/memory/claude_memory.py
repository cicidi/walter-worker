"""Claude Code's own memory, searched along with walter-worker's (memory-platform DSGN-C, PRD-AJ).

Claude Code keeps notes of its own, one markdown file per note, in
<its folder>/projects/<project>/memory/. They are read here at the moment of the
search and never written, copied or sent anywhere. The search goes by words, not
by meaning: it needs no model, and it can tell that nothing fits (ARD-Z).
"""
from __future__ import annotations

import contextlib
import functools
import json
import math
import os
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
MOST = 50_000  # characters of a file that are read; one file must not fill the memory or an answer
IN_BODY = 0.7  # a word in the text counts this much of one in the note's name or description

_WORD = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+")
_HOME = re.compile(r"(-home|-Users|[A-Za-z]--Users|-mnt-[a-z]-Users)-[^-]+|-root")  # of whichever user
_FRONT = re.compile(r"\A---\n(.*?)\n---\n?", re.S)
_LINK = re.compile(r"\]\([^)]+\.md\)")
_ODD = {word: word for word in ("news its his ios gas bus lens bias alias atlas canvas focus "  # an s of their own
                                "setting").split()}  # not a form of set
_ODD |= {"settings": "setting", "gases": "gas", "buses": "bus", "freed": "fre", "agreed": "agre"}
_PLURAL = re.compile(r"((?<=[nprt]u)ses|(?<!s)s)$")  # statuses, files; not process
_SHORT = re.compile(r"[^aeiou]*((?<=[gqs])u)?[aeiouy][^aeiouwxy]")  # such a word keeps its e: file is not fil, quite not quit
_DOUBLED = re.compile(r"(?<=.[aeiouy])([bdgkmnprtv])\1$")  # stopp(ed); call, pass and add double it themselves


@functools.lru_cache(maxsize=50_000)
def _stem(word: str) -> str:
    """What a word has in common with its plural and with its forms in -ed and -ing; not always a word itself."""
    if len(word) < 3 or not word.isalpha() or word in _ODD:
        return _ODD.get(word, word)
    word = _PLURAL.sub("", word)
    cut = re.sub(r"(ing|(?<!e)ed)$", "", word)
    if cut != word and re.search("[aeiouy]", cut):  # string has no ending
        word = cut + "e" if _SHORT.fullmatch(cut) else _DOUBLED.sub(r"\1", cut)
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


def _on_disk(slug: str, listed: dict, folder: str = "/") -> list[str]:
    """The names of the folders whose path Claude Code can have written as `slug`: old-site and old/site give the same.
    `listed` keeps what each folder holds, so that none is listed twice."""
    if folder not in listed:
        listed[folder] = {}
        with contextlib.suppress(OSError):
            for name in sorted(os.listdir(folder)):
                listed[folder].setdefault(_dashes(name), []).append(name)
    found = []
    for end in [dash.start() for dash in re.finditer("-|$", slug)][1:] if slug.startswith("-") else ():
        for name in listed[folder].get(slug[1:end], ()):
            path = os.path.join(folder, name)
            if os.path.isdir(path):
                last = "home" if folder in ("/home", "/Users") else name
                found += _on_disk(slug[end:], listed, path) if slug[end:] else [last]
    return found


def _name(slug: str, asked: str | None, listed: dict) -> str:
    """The project of a memory folder: the last part of its path. Where only the slug is left, what follows its last
    dash, or the name `asked` for when the slug ends in it."""
    name = project_from_slug(slug)
    if name != slug.lstrip("-"):  # below ~/project/, or the home folder
        return name
    if _HOME.fullmatch(slug):
        return "home"
    there = _on_disk(slug, listed)
    if asked and (asked in there or not there and slug.endswith("-" + _dashes(asked))):
        return asked
    return " or ".join(sorted(set(there))) or slug.rsplit("-", 1)[-1] or "unknown"


def _belongs(slug: str, project: str, listed: dict) -> bool:
    ends = tuple("-" + _dashes(name) for name in project.split(" or ")) + ("-",)  # only these can have that name
    if not f"-{slug}".endswith(ends) and project != "home" and "-project-" not in slug:
        return False
    return _name(slug, project, listed) in (project, _dashes(project))


def _folders(project: str | None, listed: dict) -> list[tuple[Path, str | None]]:
    """The memory folders; with `project`, only those of it. The name of the project is still to be looked up (None),
    which is worth it only for a note that is shown; that of a folder moved by a setting is known."""
    found = [(path, None) for path in sorted(claude_dir(Path.home()).glob("projects/*/memory"))]
    if project:
        found = [(path, name) for path, name in found if _belongs(path.parent.name, project, listed)]
    return found + [(path, name) for path, name in _moved() if not project or name in ("", project)]


def _plain(value) -> str:
    """Text that can be sent: half a character (\\ud800, a file name that is not UTF-8) breaks what prints it. No text: ""."""
    return value.encode("utf-16", "surrogatepass").decode("utf-16", "replace") if isinstance(value, str) else ""


def _read(path: Path, project: str | None) -> dict | None:
    with path.open(encoding="utf-8", errors="replace") as file:
        text = file.read(MOST + 1)
    cut, text = len(text) > MOST, text[:MOST]
    if path.name == INDEX:  # one line for each note, which is read itself; what else is there is a note too
        text = "\n".join(line for line in text.splitlines() if not _LINK.search(line) and not line.startswith("#")).strip()
        if not text:
            return None
    front = _FRONT.match(text)
    try:
        head = yaml.load(front[1], yaml.BaseLoader) if front else {}  # all of it as text: a date need not exist
    except (yaml.YAMLError, RecursionError):
        head = {}
    head = head if isinstance(head, dict) else {}
    meta = head.get("metadata") if isinstance(head.get("metadata"), dict) else {}
    body = text[front.end():].strip() if front else text.strip()
    name = _plain(head.get("name")) or _plain(path.stem)
    says = _plain(head.get("description")) or body[:300]
    changed = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).astimezone()
    return {"name": name, "memory": says, "type": _plain(meta.get("type")) or _plain(head.get("type")), "project": project,
            "changed": changed, "file": _plain(str(path)), "_body": body, "_cut": cut, "_text": text,
            "_session": _plain(meta.get("originSessionId"))}


def _notes(project: str | None, listed: dict, links: bool = True) -> tuple[list[dict], list[str]]:
    """The notes, and the files that were not read: those that cannot be, and without `links` those that are a link to
    a file outside the memory folders."""
    notes, unread, inside = {}, [], None
    for folder, name in _folders(project, listed):
        for path in sorted(folder.rglob("*.md")):
            real = os.path.realpath(path)
            if not links and path.is_symlink():
                inside = inside or tuple(os.path.realpath(f) + os.sep for f, _ in _folders(None, listed))
                if not real.startswith(inside):
                    unread.append(_plain(str(path)))
                    continue
            try:
                note = _read(path, name)
            except OSError:
                unread.append(_plain(str(path)))
                continue
            if note:
                notes[real] = {**note, "_slug": folder.parent.name}
    return list(notes.values()), unread


def _fitting(question: str, notes: list[dict]) -> list[dict]:
    """Those that hold enough of the question, the best first, each with its score."""
    heads = [_words(f"{note['name']} {note['memory']}") for note in notes]
    alls = [_words(f"{note['name']} {note['_text']}") for note in notes]
    holding = Counter(word for words in alls for word in words)
    weight = {word: math.log(1 + len(notes) / (holding[word] or 0.5)) for word in _words(question)}
    whole = sum(weight.values())
    found = []
    for note, head, everything in zip(notes, heads, alls):
        held = sum(w * (1 if word in head else IN_BODY) for word, w in weight.items() if word in everything)
        if whole and held / whole >= ENOUGH:
            found.append({**note, "score": round(held / whole, 2)})
    return sorted(found, key=lambda note: -note["score"])


def _shown(note: dict, asked: str | None, listed: dict, **more) -> dict:
    name = _name(note["_slug"], asked, listed) if note["project"] is None else note["project"]
    return {**{k: v for k, v in note.items() if not k.startswith("_")}, "project": name,
            "changed": note["changed"].strftime("%Y-%m-%d"), **more}


def find(question: str, project: str | None = None, days: int | None = None, limit: int = SHOWN) -> tuple[list[dict], list[str]]:
    """The notes that fit, the best first, and the files that could not be read."""
    listed: dict = {}
    notes, unread = _notes(project, listed)
    since = datetime.now(timezone.utc) - timedelta(days=days) if days else None
    found = [note for note in _fitting(question, notes) if since is None or note["changed"] >= since]
    return [_shown(note, project, listed, source="claude") for note in found[:limit]], unread


def browse(question: str = "", project: str | None = None) -> tuple[list[dict], list[str]]:
    """For the dashboard: what `find` finds, or without a question every note, the last changed first; each with its
    text and the session that wrote it. The page can be open on another device, so a link does not decide what it shows."""
    listed: dict = {}
    notes, unread = _notes(project, listed, links=False)
    found = _fitting(question, notes) if question.strip() else sorted(notes, key=lambda note: note["changed"], reverse=True)
    return [_shown(note, project, listed, text=note["_body"], cut=note["_cut"], session=note["_session"]) for note in found], unread


def without_notes(projects: set[str]) -> set[str]:
    """Those of the projects of which `browse` has no note; the notes are read once, however many projects it is."""
    listed: dict = {}
    kept = {(note["_slug"], note["project"]) for note in _notes(None, listed, links=False)[0]}
    return {project for project in projects
            if not any(name in ("", project) if name is not None else _belongs(slug, project, listed) for slug, name in kept)}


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
