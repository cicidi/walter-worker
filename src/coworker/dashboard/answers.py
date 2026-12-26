"""What a waiting session asks, and how an answer from the page reaches it (analytics-dashboard DSGN-DE to DSGN-DJ).

A session in a tmux pane that waits on the owner shows one of two things at
the foot of its screen: a dialog of numbered answers (a choice, or a
permission to run a tool), or its prompt line after a reply that asked
something. `read` turns the screen into the question, its answers and a mark
of both; `send` presses the keys of an answer in that pane, but only while the
screen still shows the question with the same mark.

Only the dialog is taken from the screen. A permission prompt is read with the
command in its box, from the pane's earlier lines too, and is flagged when it
is not certain that all of it was read; a flagged prompt takes no answer from
here (walter-worker-swarm DSGN-N). The command can hold a secret: it is kept
nowhere, and `for_another_machine` takes it out. Text the owner types is
pasted through tmux's buffer, never through a shell, and is not kept either.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time

TEXT_LIMIT = 2000  # characters of free text
RULE = re.compile(r"^\s*─{8,}\s*$")  # the line above a dialog and around the prompt
TOP = re.compile(r"^\s*─{8,}(?: \S.* ─+)?\s*$")  # the line above the prompt: a teammate's or a named session's has its name in it
NAMED = re.compile(r"^─{8,} \S.* ─$")  # the line a session with a name draws below its dialog
BOX = re.compile(r"^\s*╌{8,}\s*$")  # the lines around a permission prompt's command
# A row that can pass for a border: nothing but line signs, after a bar, a line number or a - or +; or a run of 8 in it.
LINES = "[─━┄┅┈┉╌╍═╴╶╸╺╼╾—―⎯]"
BORDER_LIKE = re.compile(rf"^[\s│\d+-]*(?:{LINES}\s*)+$|(?:{LINES}\s?){{8}}")
# Signs a terminal does not show as they are, or that turn the reading direction round.
UNSEEN = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b\u200e\u200f\u2028-\u202e\u2060-\u2069\ufeff]")
SHORTENED = re.compile(r"(?:…|\.\.\.)\s*\+?\d+\s+(?:more\s+)?lines?\b")  # "… +12 lines"
ABOVE = re.compile(r"^\s*↑ (\d+) more lines?\s*$")  # how many rows of a dialog are above the screen
SCROLLED = re.compile(r"[↑↓]\s*\d+ more")
# Why a permission prompt is not answered from here.
CUT = "not all of it could be read"
BORDER = "it holds a line that looks like a border"
NO_BOX = "it shows no command"
UNKNOWN = "it is drawn in a way that is not known here"
OPTION = re.compile(r"^\s*(?:❯\s*)?(\d{1,2})\.\s+(.+?)\s*$")
CANCEL = "esc to cancel"
REPORT = re.compile(r"\s{3,}ctrl\+x r to report unwanted prompt$")  # stands beside the title of some prompts
TYPE_ELSE = "Type something else"
RECOMMENDED = re.compile(r"\(recommended\)|推荐|建议|★", re.I)
# "I recommend B", "建议选 B", "推荐 2"
RECOMMENDS = re.compile(r"(?:\brecommend(?:ed)?(?: option)?|建议(?:选|用)?|推荐(?:选|用)?)\s*[:：]?\s*[*_`]*([A-H]|\d{1,2})\b", re.I)
# An answer in a reply: "A. text", "2) text", "B: text", "**A.** text", or a table row "| A | text |".
LABEL = re.compile(r"(?:(?<=\s)|^|(?<=—))[*_`]*([A-H]|\d{1,2})[*_`]*[.):：][*_`]*\s+|\|\s*([A-H]|\d{1,2})\s*\|\s*")
# The words a reply ends with to send the owner back: "Reply with A or B."
TAIL = re.compile(r"\s*(?:[—/|]\s*)*(?:reply|answer|pick|choose|回复|回我|选)\b.*$|\s+—\s.*$|\s*[/|—]+\s*$", re.I)


ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\]8;[^\x07\x1b]*(?:\x07|\x1b\\)")  # colors, and the ends of a link
DIM = re.compile(r"\x1b\[2m[^\x1b]*(?:\x1b\[(?:0|22)?m|$)")  # dim text, up to where it ends


def plain(screen: str) -> str:
    """A screen without its colors and links."""
    return ANSI.sub("", screen)


def mark(kind: str, question: str, answers: list[dict], command: str | None = None) -> str:
    """A short fingerprint of what the owner saw: it changes when the question, an answer or the command does."""
    seen = json.dumps([kind, question, [[a["key"], a["label"]] for a in answers], command])
    return hashlib.sha256(seen.encode()).hexdigest()[:16]


def _rows(screen: str) -> list[str]:
    """The rows of a screen, each of which ends in a new line. splitlines would also cut at signs a command can hold."""
    return screen.removesuffix("\n").split("\n")


def _unnamed(lines: list[str]) -> list[str]:
    """The rows without the session's name below a dialog: it is no part of it, and nothing can stand below that."""
    end = [i for i in range(len(lines)) if lines[i].strip()][-2:]
    if len(end) == 2 and CANCEL in lines[end[0]] and NAMED.match(lines[end[1]].rstrip()):
        lines = [*lines[:end[1]], "", *lines[end[1] + 1:]]
    return lines


def _footer(lines: list[str]) -> tuple[int, bool] | None:
    """The row of a dialog's footer, and whether a hint stands below it. None when no dialog is open."""
    last = [i for i in range(len(lines)) if lines[i].strip()][-3:]
    foot = next((i for i in reversed(last) if CANCEL in lines[i]), None)
    if foot is None or any(RULE.match(line) for line in lines[foot + 1:]):
        return None
    return foot, foot != last[-1]


def read_dialog(screen: str, width: int | None = None, height: int | None = None) -> dict | None:
    """The dialog a screen ends with: kind, question, numbered answers. None when there is none to answer from here.

    `screen` may begin with the pane's earlier lines; its last `height` lines
    are what the pane shows. A dialog with no numbers (the question whether to
    trust a folder) and a line being typed into ("enter to submit") are left
    to the terminal.

    Only a dialog that is surely Claude's own question is a choice. Every
    other one is a permission prompt, which also has `command`, the text of
    its box, and `flag`: None, or why it takes no answer from here.
    """
    lines = _unnamed(_rows(screen))
    found = _footer(lines)
    if not found or "enter to submit" in lines[found[0]]:
        return None
    foot, below = found
    shown = max(0, len(lines) - height) if height else 0  # the first line on the screen
    # A real border begins at column 0 and is as wide as the pane; without the size none is certain.
    rules = [i for i in range(foot) if width and height and lines[i].rstrip() == "─" * width]
    top = rules[-1] if rules else None
    inside = lines[shown if top is None else top + 1:foot]
    if top is None:
        asks = "enter to select" in lines[foot]
    else:
        title = [line.strip() for line in inside if line.strip()][:2]
        if title and title[0].startswith("Planning: "):  # in plan mode the plan's file stands above the question
            title.pop(0)
        asks = bool(title) and re.match(r"Ask(\s|$)", title[0]) is not None
    if asks and "amend" not in lines[foot] and not any(BOX.match(line) for line in inside):
        return None if below else _choice(lines[shown:foot])
    return _permission(lines, top, foot, shown, width, below)


def _choice(lines: list[str]) -> dict | None:
    """A question of Claude's, from the rows on the screen above its footer. None when a part of it is scrolled away."""
    if any(ABOVE.match(line) for line in lines):
        return None
    top = next((i for i in range(len(lines) - 1, -1, -1) if RULE.match(lines[i])), -1)
    asked, answers = [], []
    for line in lines[top + 1:]:
        if not line.strip():
            continue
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
    header = asked[0] if asked and asked[0].startswith("Ask") else None
    several = bool(header) and "Submit" in header  # tabs of several questions: one at a time
    question = " · ".join(line for line in asked if line != header)
    typed = next((a["key"] for a in answers if a["label"] == TYPE_ELSE), None)
    shown = [a for a in answers if a["label"] != TYPE_ELSE]
    for answer in shown:
        answer["recommended"] = bool(RECOMMENDED.search(answer["label"]))
    return {"kind": "choice", "question": question, "answers": shown,
            "free": typed if not several else None, "mark": mark("choice", question, shown)}


def _permission(lines: list[str], top: int | None, foot: int, shown: int, width: int | None, below: bool) -> dict | None:
    """A permission prompt with its command, or flagged: no command, no answers, and why."""
    start = shown if top is None else top + 1
    first = next((i for i in range(foot - 1, start - 1, -1) if (m := OPTION.match(lines[i])) and m.group(1) == "1"), None)
    if first is None:
        return None  # no numbers: answered in the terminal
    edges = [i for i in range(start, first) if width and lines[i].rstrip() == "╌" * width]
    answers, above, scrolled = [], 0, False
    for line in lines[first:foot]:
        option = OPTION.match(line)
        if SCROLLED.search(line):
            scrolled = True
            above = int(m.group(1)) if (m := ABOVE.match(line)) else -1
        elif option:
            answers.append({"key": option.group(1), "label": option.group(2), "hint": None, "recommended": False})
        elif line.strip():  # the rest of a long answer: what it allows is part of what the owner agrees to
            answers[-1]["label"] += " " + line.strip()
    whole = top is not None and above == max(0, shown - top) and scrolled == (above != 0)
    second = top is not None and any(line.rstrip() in ("─" * width, "╌" * width) for line in lines[:top])
    drawn = [i for i in range(start, foot) if i not in edges and BORDER_LIKE.search(lines[i])]
    box = lines[edges[0] + 1:edges[1]] if len(edges) == 2 else []
    if top is None:
        flag = CUT
    elif second or drawn or len(edges) > 2:
        flag = BORDER
    elif not whole or any(SHORTENED.search(line) for line in box):
        flag = CUT
    elif not edges or (len(edges) == 2 and not any(line.strip() for line in box)):
        flag = NO_BOX
    elif (len(edges) != 2 or below or any(UNSEEN.search(line) for line in lines[start:foot])
          or [a["key"] for a in answers] != [str(n + 1) for n in range(len(answers))]
          or not any(line.strip() for line in lines[start:edges[0]]) or not lines[first - 1].strip().endswith("?")):
        flag = UNKNOWN
    else:
        flag = None

    def text(rows: list[str]) -> list[str]:
        return [" ".join(REPORT.sub("", row).split()) for row in rows if row.strip()]
    if flag is None:
        question = " · ".join(text(lines[start:edges[0]]) + text(lines[edges[1] + 1:first]))
        command = "\n".join(row.removeprefix(" ").rstrip() for row in box).strip("\n")
        free = next((a["key"] for a in answers if re.match(r"No\b", a["label"])), None)
        return {"kind": "permission", "question": question, "answers": answers, "free": free, "command": command,
                "flag": None, "mark": mark("permission", question, answers, command)}
    # Of a flagged prompt only what is certain is named: its title when its top is, and the line that asks, below the box.
    title = text(lines[start:first])[:1] if whole and not second and len(edges) <= 2 and start not in drawn else []
    after = max([*edges, *(drawn if top is not None else [])], default=start - 1 if top is not None else first)
    asked = [row for row in text(lines[after + 1:first]) if row.endswith("?")][-1:]
    question = " · ".join(dict.fromkeys(title + asked))
    return {"kind": "permission", "question": question, "answers": [], "free": None, "command": None,
            "flag": flag, "mark": mark("permission", question, answers, "\n".join(lines[start:first]))}


def for_another_machine(ask: dict) -> dict:
    """What a browser on another machine gets: of a permission prompt neither the command nor a mark to test a guess with."""
    if ask["kind"] != "permission":
        return ask
    # "Yes, and don't ask again for echo one *": the rest of that answer names the command.
    answers = [{**a, "label": re.sub(r"(ask again)\b.*", r"\1 …", a["label"])} for a in ask["answers"]]
    return {**ask, "answers": answers, "command": None, "mark": None}


def prompt_box(lines: list[str]) -> tuple[int, int] | None:
    """The lines above and below the prompt line in the plain lines of a screen. None when it shows no prompt."""
    low = next((i for i in range(len(lines) - 1, -1, -1) if RULE.match(lines[i])), 0)
    top = next((i for i in range(low - 1, -1, -1) if TOP.match(lines[i])), None)
    return None if top is None else (top, low)


def prompt_is_empty(screen: str) -> bool:
    """Whether a screen ends with the session's prompt line, and nothing is typed in it.

    Claude Code may show a suggested prompt there, drawn dim; it is not typed text.
    """
    lines = [line for line in plain(DIM.sub("", screen)).splitlines() if line.strip()]
    box = prompt_box(lines)
    if not box:
        return False
    inside = lines[box[0] + 1:box[1]]
    return len(inside) == 1 and inside[0].strip() == "❯"


def suggestion(screen: str) -> str | None:
    """The prompt Claude Code suggests at an empty prompt line, drawn dim; → takes it in the terminal (DSGN-DK)."""
    lines = [line for line in screen.splitlines() if plain(line).strip()]
    box = prompt_box([plain(line) for line in lines])
    if not box or box[1] - box[0] != 2:
        return None
    line = lines[box[0] + 1]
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


def screen(pane: str) -> tuple[str, int | None, int | None] | None:
    """A pane's text now, earlier lines first, with its colors; its width and height. None when tmux cannot read it.

    One call to tmux gives all three, so the size is that of the text.
    """
    done = _tmux("capture-pane", "-p", "-e", "-S", "-", "-t", pane, ";",
                 "display-message", "-p", "-t", pane, "#{pane_width} #{pane_height} #{alternate_on}")
    if not done or done.returncode != 0:
        return None
    *lines, size = _rows(done.stdout.decode("utf-8", "replace"))
    if not re.fullmatch(r"\d+ \d+ [01]", size):
        return None
    width, height, second = map(int, size.split())
    if second:  # a fullscreen program: the lines above its screen are not its own
        lines = lines[-height:]
    return "\n".join(lines) + "\n", width, height


def read(pane: str, question: str | None) -> dict | None:
    """What the session in a pane waits on: the dialog on its screen, or the question its reply ended with."""
    found = screen(pane)
    if found is None:
        return None
    text, width, height = found
    dialog = read_dialog(plain(text), width, height)
    if dialog:
        return dialog
    shown = "\n".join(_rows(text)[-height:])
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


def _takes_text(pane: str, ask: dict, empty: bool = True) -> bool:
    """Whether the pane surely shows the line a text for this question goes to.

    "Type something else" opens a line in the dialog itself, whose footer then says "enter to submit". "No" closes a
    permission prompt and leaves the session at its prompt line. Anything else on the screen is no such line.
    """
    found = screen(pane)
    if found is None:
        return False
    shown = "\n".join(_rows(found[0])[-found[2]:])
    lines = _rows(plain(shown))
    if ask["kind"] == "choice":
        foot = _footer(_unnamed(lines))
        at = [m.group(1) for line in lines if line.strip().startswith("❯") and (m := OPTION.match(line))]
        return bool(foot) and "enter to submit" in lines[foot[0]] and at[-1:] == [ask["free"]]
    if _footer(_unnamed(lines)):
        return False
    return prompt_is_empty(shown) if empty else prompt_box([line for line in lines if line.strip()]) is not None


def _opens(pane: str, ask: dict) -> bool:
    """Waits a moment for that line, and sees it twice, because the next dialog may be drawn a little later."""
    seen = 0
    for _ in range(12):
        time.sleep(0.2)
        seen = seen + 1 if _takes_text(pane, ask) else 0
        if seen == 2:
            return True
    return False


def send(pane: str, ask: dict, key: str | None, text: str | None) -> str:
    """Presses the keys of one answer in a pane. Returns what went wrong, or nothing."""
    if ask["kind"] == "permission" and (ask["flag"] or not ask["command"]):
        return f"This permission prompt is answered in its terminal: {ask['flag'] or NO_BOX}."
    keys = {a["key"] for a in ask["answers"]}
    if text is not None:
        if ask["free"] is None:
            return "This question takes no typed answer here."
        if ask["free"]:  # first the answer that opens a line to type on
            if not _keys(pane, ask["free"]):
                return "tmux could not reach the session's pane."
            if not _opens(pane, ask):
                return ("The prompt was refused" if ask["kind"] == "permission" else "The line to type on was chosen") + (
                    ", but the text was not sent: no open line for it was seen in the pane.")
        if not _paste(pane, text):
            return "tmux could not reach the session's pane."
        time.sleep(0.1)
        if not _takes_text(pane, ask, empty=False):  # Enter would take the highlighted answer of a dialog that came up
            return "The text was put into the pane, but Enter was not pressed: the pane shows something else by now."
        if not _keys(pane, "Enter", literal=False):
            return "tmux could not reach the session's pane."
        return ""
    if key not in keys:
        return "The question has no such answer."
    if not _keys(pane, key):
        return "tmux could not reach the session's pane."
    if ask["kind"] == "text" and not _keys(pane, "Enter", literal=False):
        return "tmux could not reach the session's pane."
    return ""
