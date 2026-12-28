"""What the rest of a typed text could be. It stands dim behind the cursor, and → or Tab takes it, as in Claude Code."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from textual.suggester import Suggester

from .. import migrate
from ..dashboard import queries_v2
from .source import clean

WORD = re.compile(r"[A-Za-z][\w-]{3,}", re.A)  # in Latin letters: a Chinese word can follow without a space
LAST_WORD = re.compile(r"(?<![\w-])[A-Za-z][\w-]+$", re.A)
HAN = "\u3400-\u4dbf\u4e00-\u9fff"
LAST_HAN = re.compile(f"[{HAN}]+$")
HAN_REST = 6  # the most Chinese characters that are added at once


def _names(folder: Path) -> set[str]:
    return {p.parent.name for p in folder.glob("skills/*/SKILL.md")} | {p.stem for p in folder.glob("commands/*.md")}


def _listed(home: Path, key: str) -> list[str] | None:
    """The skill folders a marketplace names for a plugin (`name@marketplace`); None when it names none."""
    name, _, market = key.partition("@")
    at = migrate.claude_dir(home) / "plugins" / "marketplaces" / market / ".claude-plugin" / "marketplace.json"
    try:
        entry = next(p for p in json.loads(at.read_text(encoding="utf-8"))["plugins"] if p["name"] == name)
        return [entry["skills"]] if isinstance(entry.get("skills"), str) else entry.get("skills")
    except (OSError, ValueError, LookupError, TypeError, AttributeError, StopIteration):
        return None


def _top(folder: Path, listed: list[str] | None) -> set[str]:
    """The skills that stand outside skills/. Several plugins can share one folder, and then each lists its own."""
    if listed is None:
        return {p.parent.name for p in folder.glob("*/SKILL.md")}
    found = [folder / str(at) for at in listed]
    return {p.parent.resolve().name for at in found for p in (*at.glob("SKILL.md"), *at.glob("*/SKILL.md"))}


def commands() -> list[str]:
    """The user's own commands and skills and those of the plugins that are switched on, by their names on the disk.

    Claude Code takes a plugin's skill by its bare name too: /research runs /the-super-lab:research.
    """
    home = Path.home()
    found = _names(migrate.claude_dir(home))
    try:
        plugins = json.loads(migrate.settings_path(home).read_text(encoding="utf-8"))["enabledPlugins"]
        on = {key for key, value in plugins.items() if value}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        on = set()
    for key in on:
        plugin, listed = key.split("@")[0], _listed(home, key)
        for folder in migrate.installed_paths(home, plugin):
            names = _names(folder) | _top(folder, listed)
            found |= names | {f"{plugin}:{name}" for name in names}
    return clean(sorted("/" + name for name in found))


class Known:
    """What the user wrote before. Read once, when the program starts; what is sent or searched from here is added."""

    def __init__(self):
        self.prompts: list[tuple[str, str]] = []  # text and project, newest first
        self.words: list[str] = []  # most used first
        self.searches: list[str] = []
        self.commands: list[str] = []

    def load(self) -> None:
        self.commands = commands()
        rows = clean(queries_v2.earlier_prompts())
        count = Counter(word for r in rows for word in {w.casefold() for w in WORD.findall(r["text"])})
        self.prompts += [(r["text"], r["project"] or "") for r in rows]
        self.words = [word for word, _ in count.most_common()]


def _rest(typed: str, texts) -> str | None:
    return next((t for t in texts if len(t) > len(typed) and t.casefold().startswith(typed)), None)


def _latin(last: str, text: str) -> str:
    """The rest of the word of `text` that begins with `last` and is used most; "" when `last` is that word."""
    found = Counter(word.casefold() for word in re.findall(rf"(?<![\w-]){re.escape(last)}[\w-]*", text, re.A | re.I))
    rest = max(found, key=lambda word: (found[word], len(word) > len(last)))[len(last):] if found else ""
    return rest.upper() if last.isupper() else rest


def _han(last: str, text: str, shortest: int, least: int) -> str:
    """The characters that mostly follow the end of `last` in `text`.

    Chinese has no spaces, so a word ends here where what follows is no longer the same more than half of the time.
    The end that is looked for is as long as possible: what comes after 测 depends on what stands before it.
    """
    for start in range(max(0, len(last) - 8), len(last) - shortest + 1):
        after = re.findall(f"{last[start:]}([{HAN}]{{0,{HAN_REST}}})", text)
        if len(after) >= least:
            break
    else:
        return ""
    rest = ""
    while following := Counter(a[len(rest)] for a in after if len(a) > len(rest)).most_common(1):
        sign, times = following[0]
        if times < least or times * 2 <= len(after):
            break
        rest += sign
        after = [a for a in after if a.startswith(rest)]
    return rest


def _word(typed: str, texts, shortest: int = 1, least: int = 2) -> str | None:
    """`typed` with the word being typed made whole. For Chinese: from how many characters on, and how often they were followed so."""
    text, rest = "\n".join(texts), ""
    if last := LAST_WORD.search(typed):
        rest = _latin(last[0], text)
    elif last := LAST_HAN.search(typed):
        rest = _han(last[0], text, shortest, least)
    return typed + rest if rest else None


class PromptHints(Suggester):
    """For a session's line. What Claude Code suggests there comes first, then the user's prompts in the same project, then the others:
    a whole prompt that begins so, else the word being typed. After `/` at the start the commands and skills come before the prompts."""

    def __init__(self, known: Known, project: str, suggested):
        super().__init__(use_cache=False, case_sensitive=True)  # what stands before the word being typed stays as it is
        self.known, self.project, self.suggested = known, project, suggested

    async def get_suggestion(self, value: str) -> str | None:
        typed = value.casefold()
        if not typed.strip():
            return None
        suggested = [s for s in [self.suggested()] if s]
        here, everywhere = [t for t, of in self.known.prompts if of == self.project], [t for t, _ in self.known.prompts]
        command = re.fullmatch(r"/\S*", typed)
        if whole := _rest(typed, suggested) or (command and _rest(typed, self.known.commands)) or _rest(typed, here) or _rest(typed, everywhere):
            return whole
        if command:
            return None  # a word would make a command that does not exist
        return _word(value, suggested, shortest=2, least=1) or _word(value, here) or _word(value, everywhere)


class SearchHints(Suggester):
    """For the search line: an earlier search, else the word being typed, else a short prompt."""

    def __init__(self, known: Known):
        super().__init__(use_cache=False, case_sensitive=True)  # what was typed before the last word stays as it is
        self.known = known

    async def get_suggestion(self, value: str) -> str | None:
        typed = value.casefold()
        if not typed.strip():
            return None
        if found := _rest(typed, self.known.searches):
            return found
        last = LAST_WORD.search(value)
        if last and (word := _rest(last[0].casefold(), self.known.words)):
            return value + word[len(last[0]):]
        return _rest(typed, (t for t, _ in self.known.prompts if len(t) <= 24))
