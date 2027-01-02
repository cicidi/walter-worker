"""The names of tools, makers and models, replaced in a blind copy (walter-worker-swarm PRD-BR, DSGN-AN)."""
from __future__ import annotations

import random
import re
from collections.abc import Iterable

from . import model_list, seats

#: Tools, makers and families of models, which a model may call itself or the others.
FIXED = ("Claude Code", "Codex", "OpenCode", "Anthropic", "OpenAI", "DeepSeek", "Zhipu", "Z.AI", "Moonshot", "Alibaba", "Mistral", "xAI",
         "MiniMax", "Claude", "Opus", "Sonnet", "Haiku", "Fable", "ChatGPT", "GPT", "Astra", "GLM", "Gemini", "Gemma", "Grok", "Kimi",
         "Qwen", "Llama", "OpenRouter", "Google", "智谱", "深度求索", "月之暗面", "通义千问", "千问")
#: What may join the parts of a name: a space, -, _ or nothing.
JOIN = "[ _-]?"


def key(name: str) -> str:
    """One name however it is written: capital letters and what joins its parts do not count."""
    return re.sub(r"[ _-]", "", name).casefold()


def _model_names(model: str) -> set[str]:
    """A model with and without what stands before its last / and after @ or :."""
    short = model.rpartition("/")[2]
    return {name for whole in (model, short) for name in (whole, re.split("[@:]", whole)[0])}


def of_seats(held: Iterable[dict], answered: Iterable[str | None]) -> list[str]:
    """The names of these seats, as `seat`, `tool`, `provider` and `model` of a table, and of the models that answered."""
    listed = model_list.load()
    names: set[str] = set()
    for seat in held:
        row = listed.row(seat["provider"], seat["model"]) or {}
        names |= {seat["seat"], seat["provider"], *_model_names(seat["model"])}
        names |= {text for text in (row.get("name"), row.get("maker")) if isinstance(text, str)}
    for model in answered:
        if model and model != "unknown":
            names |= _model_names(model.split()[0])
    return sorted(name for name in names if key(name))


def configured() -> list[dict]:
    """Every seat of the setting ask.seats in the form of a table."""
    return [{"seat": name, "tool": seat.tool, "provider": seat.provider, "model": seat.model} for name, seat in seats.configured().items()]


class Names:
    """What a set replaces: each name that is found has one number in all copies, given out by chance."""

    def __init__(self, own: Iterable[str]) -> None:
        self.shown: dict[str, str] = {}  # the key of a name, and how it is written in FIXED or the table
        fixed = set()
        for name in (*FIXED, *own):
            self.shown.setdefault(key(name), name)
            fixed |= {key(name)} if name in FIXED else set()
        ways = []
        for found, name in sorted(self.shown.items(), key=lambda item: -len(item[0])):  # the longest first: gpt-6.3-astra is one name
            parts = [re.escape(part) for part in re.split(r"[ _-]+", name) if part]
            after = "(?![A-Za-z])" if found in fixed else "(?![A-Za-z0-9])"  # GPT5 is GPT and a 5
            ways.append(f"{JOIN.join(parts)}{after}")
        self.rule = re.compile(rf"(?<![A-Za-z0-9])(?:{'|'.join(ways)})", re.IGNORECASE)
        self.numbers: dict[str, int] = {}
        self.places = 0

    def number(self, texts: Iterable[str]) -> None:
        """Give each name that stands in these texts its number, in an order that chance decides."""
        found = list(dict.fromkeys(key(hit[0]) for text in texts for hit in self.rule.finditer(text)))
        random.SystemRandom().shuffle(found)
        self.numbers = {name: at for at, name in enumerate(found, 1)}

    def replace(self, text: str) -> str:
        def one(hit: re.Match) -> str:
            self.places += 1
            return f"[name {self.numbers[key(hit[0])]}]"

        return self.rule.sub(one, text)

    @property
    def replaced(self) -> list[str]:
        """The names that were replaced, in the order of the alphabet and without their numbers."""
        return sorted((self.shown[name] for name in self.numbers), key=str.casefold)
