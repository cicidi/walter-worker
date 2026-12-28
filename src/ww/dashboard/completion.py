"""What the rest of a typed text could be: the rules of the terminal dashboard's design, "The rest of a typed text", for both dashboards."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from .. import migrate
from ..tui.fmt import clean
from . import queries_v2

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
    """What the user wrote before. The terminal reads it once, when it starts, and adds what is sent or searched from there."""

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


def rest_of(typed: str, texts) -> str | None:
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


def complete(known: Known, project: str, suggested: str | None, value: str, agent: str = "claude-code") -> str | None:
    """The whole text for what is typed in a session's line, or None. What Claude Code suggests there comes first, then the
    user's prompts in the same project, then the others: a whole prompt that begins so, else the word being typed. After `/`
    at the start the commands and skills come before the prompts. They are Claude Code's, and so are the earlier prompts that
    begin with `/` or `!`, so Codex is offered none of them."""
    typed = value.casefold()
    if not typed.strip() or (agent == "codex" and typed.lstrip().startswith(("/", "!"))):
        return None
    first = [suggested] if suggested else []
    here, everywhere = [t for t, of in known.prompts if of == project], [t for t, _ in known.prompts]
    command = re.fullmatch(r"/\S*", typed)
    if whole := rest_of(typed, first) or (command and rest_of(typed, known.commands)) or rest_of(typed, here) or rest_of(typed, everywhere):
        return whole
    if command:
        return None  # a word would make a command that does not exist
    return _word(value, first, shortest=2, least=1) or _word(value, here) or _word(value, everywhere)
