"""What a waiting session of OpenCode asks, for its card on the Live page (web dashboard DSGN-EK)."""

from __future__ import annotations

from . import answers

QUESTION = "a question is answered in its window"
PERMISSION = "a permission of OpenCode is given in its window"


def read(question: str | None) -> dict:
    """What the card of a waiting session shows. `question` is the text of what the agent asks, or none for a permission."""
    return flagged(QUESTION, question) if question else flagged(PERMISSION)


def flagged(why: str, question: str | None = None) -> dict:
    """What takes no answer from here, with the reason."""
    kind, question = ("text", question) if question else ("permission", "OpenCode asks for a permission")
    return {"kind": kind, "question": question, "answers": [], "free": None, "command": None, "flag": why,
            "mark": answers.mark(kind, question, [], why)}
