"""What the rest of a typed text could be. It stands dim behind the cursor, and → takes it, as in Claude Code."""
from __future__ import annotations

import re
from collections import Counter

from textual.suggester import Suggester

from ..dashboard import queries_v2
from .source import clean

WORD = re.compile(r"[A-Za-z][\w-]{3,}")


class Known:
    """What the user wrote before. Read once, when the program starts; what is sent or searched from here is added."""

    def __init__(self):
        self.prompts: list[tuple[str, str]] = []  # text and project, newest first
        self.words: list[str] = []  # most used first
        self.searches: list[str] = []

    def load(self) -> None:
        rows = clean(queries_v2.earlier_prompts())
        count = Counter(word for r in rows for word in {w.casefold() for w in WORD.findall(r["text"])})
        self.prompts += [(r["text"], r["project"] or "") for r in rows]
        self.words = [word for word, _ in count.most_common()]


def _rest(typed: str, texts) -> str | None:
    return next((t for t in texts if len(t) > len(typed) and t.casefold().startswith(typed)), None)


class PromptHints(Suggester):
    """For a session's line: what Claude Code suggests there, then the user's prompts in the same project, then the others."""

    def __init__(self, known: Known, project: str, suggested):
        super().__init__(use_cache=False)
        self.known, self.project, self.suggested = known, project, suggested

    async def get_suggestion(self, value: str) -> str | None:
        if not value.strip():
            return None
        prompts = self.known.prompts
        return _rest(value, filter(None, [self.suggested()])) or _rest(value, (t for t, of in prompts if of == self.project)) or _rest(value, (t for t, _ in prompts))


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
        last = re.search(r"[A-Za-z][\w-]+$", value)
        if last and (word := _rest(last[0].casefold(), self.known.words)):
            return value + word[len(last[0]):]
        return _rest(typed, (t for t, _ in self.known.prompts if len(t) <= 24))
