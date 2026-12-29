"""The rest of a typed text in Textual's lines. It stands dim behind the cursor, and → or Tab takes it, as in Claude Code."""
from __future__ import annotations

from textual.suggester import Suggester

from ..dashboard.completion import LAST_WORD, Known, commands, complete, rest_of

__all__ = ["Known", "PromptHints", "SearchHints", "commands"]


class PromptHints(Suggester):
    """For a session's line."""

    def __init__(self, known: Known, project: str, suggested, agent: str = "claude-code"):
        super().__init__(use_cache=False, case_sensitive=True)  # what stands before the word being typed stays as it is
        self.known, self.project, self.suggested, self.agent = known, project, suggested, agent

    async def get_suggestion(self, value: str) -> str | None:
        return complete(self.known, self.project, self.suggested(), value, self.agent)


class SearchHints(Suggester):
    """For the search line: an earlier search, else the word being typed, else a short prompt."""

    def __init__(self, known: Known):
        super().__init__(use_cache=False, case_sensitive=True)  # what was typed before the last word stays as it is
        self.known = known

    async def get_suggestion(self, value: str) -> str | None:
        typed = value.casefold()
        if not typed.strip():
            return None
        if found := rest_of(typed, self.known.searches):
            return found
        last = LAST_WORD.search(value)
        if last and (word := rest_of(last[0].casefold(), self.known.words)):
            return value + word[len(last[0]):]
        return rest_of(typed, (t for t, _ in self.known.prompts if len(t) <= 24))
