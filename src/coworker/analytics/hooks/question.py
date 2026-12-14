"""Print how a session's last reply ends: two lines, each of which can be empty.

Usage: question.py, with the Stop hook's payload on stdin. The first line is
the question the reply ends with, if it ends with one; the second is that
question, or else the paragraph the reply ends with. A list of answers that
follows the question is part of it.

Claude Code calls a session idle once its reply is finished, whether the reply
reports a result or asks the user something. The Sessions page shows the second
kind as waiting for the user, and for both what Claude said last (common.sh,
record_state).
"""
import json
import re
import sys

LIMIT = 300  # characters kept; a longer paragraph keeps its end, where the question is
LIST_ITEM = re.compile(r"\s*(?:[-*•]|\d+[.)])\s")
BULLET = re.compile(r"\s*[-*•]\s+")  # a number is kept: the user can answer with it
CLOSING = "*_`\"'”’)）」】 \t"  # what may follow the question mark: emphasis, a quote, a bracket


def asks(text: str) -> bool:
    # The user's output style can mark a question for the user with ❓ at its start.
    return text.rstrip(CLOSING).endswith(("?", "？")) or text.lstrip(CLOSING + ">#-").startswith("❓")


def last_block(lines: list[str]) -> list[str]:
    """Takes the last paragraph off the lines."""
    while lines and not lines[-1].strip():
        lines.pop()
    block = []
    while lines and lines[-1].strip():
        block.insert(0, lines.pop())
    return block


def one_line(block: list[str], end: bool = True) -> str:
    text = " ".join(" ".join(block).split())
    if len(text) <= LIMIT:
        return text
    return "…" + text[1 - LIMIT:] if end else text[:LIMIT - 1] + "…"


def ending(reply) -> tuple[str, str]:
    """The question a reply ends with, if any, and what it ends with: that question or its last paragraph."""
    if not isinstance(reply, str):
        return "", ""
    lines = reply.splitlines()
    last = block = last_block(lines)
    if not asks(" ".join(block)):
        # A question can be followed by the answers to choose from, as a list.
        block, offered = list(block), []
        while block and LIST_ITEM.match(block[-1]):
            offered.insert(0, BULLET.sub("", block.pop()).strip())
        block = block or last_block(lines)
        if offered and asks(" ".join(block)):
            text = one_line(block) + " — " + one_line([" / ".join(offered)], end=False)
            return text, text
    return (one_line(block),) * 2 if asks(" ".join(block)) else ("", one_line(last))


def question(reply) -> str:
    return ending(reply)[0]


if __name__ == "__main__":
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    asked, said = ending(payload.get("last_assistant_message") if isinstance(payload, dict) else None)
    print(asked)
    print(said)
