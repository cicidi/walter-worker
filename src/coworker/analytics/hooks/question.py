"""Print how a session's last reply ends: two lines, each of which can be empty.

Usage: question.py, with the Stop hook's payload on stdin. The first line is
the question the reply ends with; the second is the paragraph it ends with
when that is no question.

Claude Code calls a session idle once its reply is finished, whether the reply
reports a result or asks the user something. The Sessions page shows the second
kind as waiting for the user, with the question, and the first with what
Claude said last (common.sh, record_state).
"""
import json
import re
import sys

LIMIT = 300  # characters kept; a longer paragraph keeps its end, where the question is
LIST_ITEM = re.compile(r"\s*(?:[-*•]|\d+[.)])\s")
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


def one_line(block: list[str]) -> str:
    text = " ".join(" ".join(block).split())
    return text if len(text) <= LIMIT else "…" + text[1 - LIMIT:]


def ending(reply) -> tuple[str, str]:
    """The question a reply ends with, and the paragraph it ends with when that asks nothing."""
    if not isinstance(reply, str):
        return "", ""
    lines = reply.splitlines()
    last = block = last_block(lines)
    if not asks(" ".join(block)):
        # A question can be followed by the answers to choose from, as a list.
        block = list(block)
        while block and LIST_ITEM.match(block[-1]):
            block.pop()
        block = block or last_block(lines)
    return (one_line(block), "") if asks(" ".join(block)) else ("", one_line(last))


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
