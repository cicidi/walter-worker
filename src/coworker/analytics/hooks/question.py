"""Print the question a session's last reply ends with, on one line.

Usage: question.py, with the Stop hook's payload on stdin. Prints nothing when
the reply does not end with a question.

Claude Code calls a session idle once its reply is finished, whether the reply
reports a result or asks the user something. The Sessions page shows the second
kind as waiting for the user, with the question (common.sh, record_state).
"""
import json
import re
import sys

LIMIT = 300  # characters kept; a longer paragraph keeps its end, where the question is
LIST_ITEM = re.compile(r"\s*(?:[-*•]|\d+[.)])\s")
CLOSING = "*_`\"'”’)）」】 \t"  # what may follow the question mark: emphasis, a quote, a bracket


def asks(text: str) -> bool:
    return text.rstrip(CLOSING).endswith(("?", "？"))


def last_block(lines: list[str]) -> list[str]:
    """Takes the last paragraph off the lines."""
    while lines and not lines[-1].strip():
        lines.pop()
    block = []
    while lines and lines[-1].strip():
        block.insert(0, lines.pop())
    return block


def question(reply) -> str:
    """The paragraph a reply ends with, when it asks something."""
    if not isinstance(reply, str):
        return ""
    lines = reply.splitlines()
    block = last_block(lines)
    if not asks(" ".join(block)):
        # A question can be followed by the answers to choose from, as a list.
        while block and LIST_ITEM.match(block[-1]):
            block.pop()
        block = block or last_block(lines)
    text = " ".join(" ".join(block).split())
    if not asks(text):
        return ""
    return text if len(text) <= LIMIT else "…" + text[1 - LIMIT:]


if __name__ == "__main__":
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    if isinstance(payload, dict):
        print(question(payload.get("last_assistant_message")))
