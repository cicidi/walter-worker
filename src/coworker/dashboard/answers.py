"""What a waiting session asks, and how an answer from the page reaches it (analytics-dashboard DSGN-DE to DSGN-DJ).

A session in a tmux pane that waits on the owner shows one of two things at
the foot of its screen: a dialog of numbered answers (a choice, or a
permission to run a tool), or its prompt line after a reply that asked
something. `read` turns the screen into the question, its answers and a mark
of both; `send` presses the keys of an answer in that pane, but only while the
screen still shows the question with the same mark.

Only the dialog is taken from the screen. Of a permission prompt the command
in its box is left out: it can hold a secret. Text the owner types is pasted
through tmux's buffer, never through a shell, and is not kept anywhere.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import time

TEXT_LIMIT = 2000  # characters of free text
RULE = re.compile(r"^\s*─{8,}\s*$")  # the line above a dialog and around the prompt
BOX = re.compile(r"^\s*╌{8,}\s*$")  # the lines around a permission prompt's command
OPTION = re.compile(r"^\s*(?:❯\s*)?(\d{1,2})\.\s+(.+?)\s*$")
CANCEL = "esc to cancel"
TYPE_ELSE = "Type something else"
RECOMMENDED = re.compile(r"\(recommended\)|推荐|建议|★", re.I)
# "I recommend B", "建议选 B", "推荐 2"
RECOMMENDS = re.compile(r"(?:\brecommend(?:ed)?(?: option)?|建议(?:选|用)?|推荐(?:选|用)?)\s*[:：]?\s*[*_`]*([A-H]|\d{1,2})\b", re.I)
# An answer in a reply: "A. text", "2) text", "B: text", "**A.** text", or a table row "| A | text |".
LABEL = re.compile(r"(?:(?<=\s)|^|(?<=—))[*_`]*([A-H]|\d{1,2})[*_`]*[.):：][*_`]*\s+|\|\s*([A-H]|\d{1,2})\s*\|\s*")
# The words a reply ends with to send the owner back: "Reply with A or B."
TAIL = re.compile(r"\s*(?:[—/|]\s*)*(?:reply|answer|pick|choose|回复|回我|选)\b.*$|\s+—\s.*$|\s*[/|—]+\s*$", re.I)


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
DIM = re.compile(r"\x1b\[2m[^\x1b]*(?:\x1b\[(?:0|22)?m|$)")  # dim text, up to where it ends


def plain(screen: str) -> str:
    """A screen without its colors."""
    return ANSI.sub("", screen)


def mark(kind: str, question: str, answers: list[dict]) -> str:
    """A short fingerprint of what the owner saw: it changes when the question or an answer does."""
    text = "\n".join([kind, question, *(f"{a['key']}={a['label']}" for a in answers)])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _dialog_lines(lines: list[str]) -> tuple[list[str], str] | None:
    """The lines of the dialog at the foot of a screen, and its footer. None when no dialog is open."""
    foot = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].strip()), None)
    if foot is None or CANCEL not in lines[foot]:
        return None
    top = next((i for i in range(foot - 1, -1, -1) if RULE.match(lines[i])), None)
    return (lines[top + 1:foot] if top is not None else lines[:foot]), lines[foot]


def read_dialog(screen: str) -> dict | None:
    """The dialog a screen ends with: kind, question, numbered answers. None when there is none to answer from here.

    A dialog with no numbers (the question whether to trust a folder) and a
    line being typed into ("enter to submit") are left to the terminal.
    """
    found = _dialog_lines(screen.splitlines())
    if not found:
        return None
    lines, footer = found
    if "enter to submit" in footer:
        return None  # someone is typing in the terminal
    asked, answers, boxed = [], [], False
    for line in lines:
        if BOX.match(line):
            boxed = not boxed
            continue
        if boxed or not line.strip():
            continue  # the command of a permission prompt
        option = OPTION.match(line)
        if option:
            answers.append({"key": option.group(1), "label": option.group(2), "hint": None})
        elif answers:
            hint = line.strip()
            answers[-1]["hint"] = f"{answers[-1]['hint']} {hint}" if answers[-1]["hint"] else hint
        else:
            asked.append(" ".join(line.split()))
    if not answers:
        return None
    permission = any(line == "Do you want to proceed?" for line in asked) or "amend" in footer
    header = asked[0] if asked and asked[0].startswith("Ask") else None
    several = bool(header) and "Submit" in header  # tabs of several questions: one at a time
    question = " · ".join(line for line in asked if line != header)
    typed = next((a["key"] for a in answers if a["label"] == TYPE_ELSE), None)
    if permission:
        typed = next((a["key"] for a in answers if a["label"] == "No"), None)
    shown = [a for a in answers if a["label"] != TYPE_ELSE]
    for answer in shown:
        answer["recommended"] = bool(RECOMMENDED.search(answer["label"]))
    kind = "permission" if permission else "choice"
    return {"kind": kind, "question": question, "answers": shown,
            "free": typed if not several else None, "mark": mark(kind, question, shown)}


def prompt_is_empty(screen: str) -> bool:
    """Whether a screen ends with the session's prompt line, and nothing is typed in it.

    Claude Code may show a suggested prompt there, drawn dim; it is not typed text.
    """
    lines = [line for line in plain(DIM.sub("", screen)).splitlines() if line.strip()]
    rules = [i for i, line in enumerate(lines) if RULE.match(line)]
    if len(rules) < 2:
        return False
    inside = lines[rules[-2] + 1:rules[-1]]
    return len(inside) == 1 and inside[0].strip() == "❯"


def suggestion(screen: str) -> str | None:
    """The prompt Claude Code suggests at an empty prompt line, drawn dim; → takes it in the terminal (DSGN-DK)."""
    lines = [line for line in screen.splitlines() if plain(line).strip()]
    rules = [i for i, line in enumerate(lines) if RULE.match(plain(line))]
    if len(rules) < 2 or rules[-1] - rules[-2] != 2:
        return None
    line = lines[rules[-2] + 1]
    dim = DIM.search(line)
    if not dim or plain(line[:dim.start()]).strip() != "❯":
        return None
    return " ".join(plain(dim.group()).split()) or None


def text_answers(question: str) -> list[dict]:
    """The answers a reply offers in its own words, in order: "A. …", "1) …", or table rows.

    Only a run that starts at A or 1 and goes up by one is taken, so a
    number in a sentence is not read as an answer.
    """
    found = [(m.start(), m.end(), m.group(1) or m.group(2)) for m in LABEL.finditer(question)]
    run = []
    for start, end, key in found:
        first = key in ("A", "1")
        follows = run and key == _next(run[-1][2])
        if first and not follows:
            run = [(start, end, key)]
        elif follows:
            run.append((start, end, key))
    if len(run) < 2:
        return []
    answers = []
    for i, (_, end, key) in enumerate(run):
        stop = run[i + 1][0] if i + 1 < len(run) else len(question)
        label = question[end:stop]
        if i + 1 == len(run):  # the last answer ends where the reply goes on to ask or recommend
            named = RECOMMENDS.search(label)
            label = TAIL.sub("", label[:named.start()] if named else label)
        label = label.split(" | ")[0] if "|" in label else label
        label = label.strip(" |/—*_`.。;；?？")
        answers.append({"key": key, "label": label, "hint": None, "recommended": bool(RECOMMENDED.search(label))})
    named = RECOMMENDS.search(question)
    if named and not any(a["recommended"] for a in answers):
        for answer in answers:
            answer["recommended"] = answer["key"] == named.group(1).upper()
    return answers


def _next(key: str) -> str:
    return str(int(key) + 1) if key.isdigit() else chr(ord(key) + 1)


def ask_from_text(question: str) -> dict:
    """What a session asks when its reply ended with a question and its prompt waits."""
    answers = text_answers(question)
    return {"kind": "text", "question": question, "answers": answers, "free": "",
            "mark": mark("text", question, answers)}


# ---- tmux --------------------------------------------------------------------------------------


def _tmux(*args: str, data: bytes | None = None) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["tmux", *args], input=data, capture_output=True, timeout=5,
                              stdin=None if data is not None else subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None


def screen(pane: str) -> str | None:
    """The text on a pane's screen now, with its colors. None when tmux cannot read it."""
    done = _tmux("capture-pane", "-p", "-e", "-t", pane)
    return done.stdout.decode("utf-8", "replace") if done and done.returncode == 0 else None


def read(pane: str, question: str | None) -> dict | None:
    """What the session in a pane waits on: the dialog on its screen, or the question its reply ended with."""
    shown = screen(pane)
    if shown is None:
        return None
    dialog = read_dialog(plain(shown))
    if dialog:
        return dialog
    if prompt_is_empty(shown):
        ask = ask_from_text(question) if question else {
            "kind": "prompt", "question": "", "answers": [], "free": "", "mark": mark("prompt", "", [])}
        return {**ask, "suggestion": suggestion(shown)}
    return None


def _keys(pane: str, *keys: str, literal: bool = True) -> bool:
    done = _tmux("send-keys", "-t", pane, *(["-l"] if literal else []), *keys)
    return bool(done) and done.returncode == 0


def _paste(pane: str, text: str) -> bool:
    """Pastes text as one block, so its new lines stay part of it (bracketed paste)."""
    buffer = f"coworker-answer-{time.monotonic_ns()}"
    loaded = _tmux("load-buffer", "-b", buffer, "-", data=text.encode())
    if not loaded or loaded.returncode != 0:
        return False
    pasted = _tmux("paste-buffer", "-p", "-d", "-b", buffer, "-t", pane)
    return bool(pasted) and pasted.returncode == 0


def send(pane: str, ask: dict, key: str | None, text: str | None) -> str:
    """Presses the keys of one answer in a pane. Returns what went wrong, or nothing."""
    keys = {a["key"] for a in ask["answers"]}
    if text is not None:
        if ask["free"] is None:
            return "This question takes no typed answer here."
        if ask["free"]:  # first the answer that opens a line to type on
            if not _keys(pane, ask["free"]):
                return "tmux could not reach the session's pane."
            time.sleep(0.3)
        if not _paste(pane, text) or not _keys(pane, "Enter", literal=False):
            return "tmux could not reach the session's pane."
        return ""
    if key not in keys:
        return "The question has no such answer."
    if not _keys(pane, key):
        return "tmux could not reach the session's pane."
    if ask["kind"] == "text" and not _keys(pane, "Enter", literal=False):
        return "tmux could not reach the session's pane."
    return ""
