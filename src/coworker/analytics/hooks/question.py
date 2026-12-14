"""Print how a session's last reply ends: three lines, each of which can be empty.

Usage: question.py, with the Stop hook's payload on stdin. The first line is
the question the reply ends with, if it ends with one; the second is that
question, or else the paragraph the reply ends with. A list of answers that
follows the question is part of it. The third is what the work is ready for,
when the reply says it is finished: merge, pr, commit, review or done.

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
# A question in the middle of the last paragraph is one for the user when it is put like this.
ASKING = re.compile(r"(?:要我|要不要|可以吗|好吗|want me to|shall I|should I|do you want|would you like)[^?？。]*[?？]"
                    r"|(?:可以吗|好吗)[?？]", re.I)
# What the user is asked to let through, the last step first.
READY_FOR = (
    ("merge", re.compile(r"合并|部署|上线|发布到|\bmerge\b(?! (?:these|those|them|two|the two)\b)|\bdeploy\b|\bpublish\b"
                         r"|\brelease\b(?! notes?\b)", re.I)),
    ("pr", re.compile(r"(?:开|建|提|open|create)[^。.？?]{0,20}(?:\bPRs?\b|pull request)", re.I)),
    ("commit", re.compile(r"提交|推送|\bcommit\b(?! (?:hooks?|messages?)\b)|\bpush\b", re.I)),
    ("review", re.compile(r"\breview\b|评审|审阅|复审", re.I)),
)
NOT_ASKED = re.compile(r"(?:不|没有?|未|别)再?(?:提交|推送|合并|部署)(?:[、，,]?(?:不|也不)?(?:提交|推送|合并|部署))*")
TO_REVIEW = re.compile(r"(?:等你|请你?)\s*(?:来\s*)?(?:review|审阅|过目)|ready for (?:your )?review|please review", re.I)
FINISHED = re.compile(r"完成|做完|做好|写好|改好|修好|建好|整理好|补完|已合并|已修|已提交|已推|已上线|已部署"
                      r"|\b(?:done|finished|completed?|merged|fixed|deployed|shipped)\b", re.I)
GOING_ON = re.compile(r"正在|还在|还没|进行中|没有完成|未完成|\b(?:still|not|running)\b", re.I)
CLOSING = "*_`\"'”’)）」】 \t"  # what may follow the question mark: emphasis, a quote, a bracket


def asks(text: str) -> bool:
    # The user's output style can mark a question for the user with ❓ at its start.
    return text.rstrip(CLOSING).endswith(("?", "？")) or text.lstrip(CLOSING + ">#-").startswith("❓") or bool(ASKING.search(text))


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
    last = last_block(lines)
    # A question can be followed by the answers to choose from, as a list.
    block, offered = list(last), []
    while block and LIST_ITEM.match(block[-1]):
        offered.insert(0, BULLET.sub("", block.pop()).strip())
    if not block and not asks(" ".join(last)):
        block = last_block(lines)
    if offered and asks(" ".join(block)):
        text = one_line(block) + " — " + one_line([" / ".join(offered)], end=False)
        return text, text
    return (one_line(last),) * 2 if asks(" ".join(last)) else ("", one_line(last))


def ready(reply) -> str:
    """What a reply says the work is ready for, or nothing when it does not say the work is finished.

    A question that asks to merge, to open a pull request, to commit or to
    review is the last step of a piece of work. Any other question comes
    before the end of it. With no question, the work is finished when the
    reply says so: with 🎉, which the user's output style keeps for that, or in
    a first line marked 🟢.
    """
    if not isinstance(reply, str):
        return ""
    asked, last = ending(reply)
    if asked:
        asked = NOT_ASKED.sub("", asked)  # “不提交、不推送” says what will not be done
        return next((step for step, words in READY_FOR if words.search(asked)), "")
    # A first line in a quote is the user's own prompt, said again.
    first = next((line for line in reply.splitlines() if line.strip() and not line.lstrip().startswith(">")), "")
    if TO_REVIEW.search(first) or TO_REVIEW.search(last):
        return "review"
    if "🎉" in reply or ("🟢" in first and FINISHED.search(first) and not GOING_ON.search(first)):
        return "done"
    return ""


if __name__ == "__main__":
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        payload = {}
    message = payload.get("last_assistant_message") if isinstance(payload, dict) else None
    print(*ending(message), ready(message), sep="\n")
