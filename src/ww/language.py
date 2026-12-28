"""The language of what the model writes for the user: summaries, handoffs, the descriptions of skill drafts
(core-cli DSGN-K, setting output.language). No prompt names a language itself; tests/python/test_language.py looks for it."""
from __future__ import annotations

import re

from . import settings

_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
_LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
_CHINESE = re.compile(r"chinese|中文|汉语|漢語|普通话|^zh\b", re.I)


def for_prompt() -> str:
    """What stands in a prompt after "in"."""
    return settings.get("output.language").strip() or "the language most of the user's messages are written in"


def chinese(text: str = "") -> bool:
    """Whether text that no model writes, such as the headings of a handoff, is taken in Chinese; else it is in English.

    With no language set, `text` decides. A Chinese message about code is full of English names, so one
    Chinese character weighs as much as an English word.
    """
    chosen = settings.get("output.language").strip()
    if chosen:
        return bool(_CHINESE.search(chosen))
    return len(_HAN.findall(text)) > len(_LATIN_WORD.findall(text))
