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

Codex draws its prompts in another way. `read_codex` reads them to the same
result, so everything behind it is the same for both (cicidi/walter-worker#275).
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
import unicodedata

from .. import codex_title
from ..analytics import codex as codex_files

TEXT_LIMIT = 2000  # characters of free text
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]")  # in a text they could end the paste and press keys
# Why a pane takes no key now, by the word `_look` gets from tmux.
HELD = {"copy": "the pane is in copy mode, where a key scrolls. Leave that mode first (q)",
        "sync": "synchronize-panes is on there, so the key would go to every pane of the window"}
RULE = re.compile(r"^\s*─{8,}\s*$")  # the line above a dialog and around the prompt
TOP = re.compile(r"^\s*─{8,}(?: \S.* ─+)?\s*$")  # the line above the prompt: a teammate's or a named session's has its name in it
NAMED = re.compile(r"^─{8,} \S.* ─$")  # the line a session with a name draws below its dialog
BOX = re.compile(r"^\s*╌{8,}\s*$")  # the lines around a permission prompt's command
# A row that can pass for a border: nothing but line signs, after a bar, a line number or a - or +; or a run of 8 in it.
LINES = "[─━┄┅┈┉╌╍═╴╶╸╺╼╾—―⎯]"
BORDER_LIKE = re.compile(rf"^[\s│\d+-]*(?:{LINES}\s*)+$|(?:{LINES}\s?){{8}}")
# Signs a terminal does not show as they are, or that turn the reading direction round.
UNSEEN = re.compile(r"[\x00-\x1f\x7f-\x9f\u00ad\u0378\u061c\u180e\u200b\u200d\u200e\u200f\u2028-\u202e\u2060-\u2069\u2800\u3164\ufe00\ufeff\ufffa\ue000\U000e0000-\U000e007f]")
# What Codex refuses: the signs that can act on the terminal or turn the reading round. Codex names the other signs
# that are not seen, such as a joiner in an emoji, in its text as <U+200D> and takes the answer.
CODEX_UNSEEN = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b\u200e\u200f\u2028-\u202e\u2060-\u2069\ufeff]")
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


# Direction classes with which a terminal may draw words in the other order.
_ROUND = {"R", "AL", "RLE", "RLO", "RLI", "LRE", "LRO", "LRI", "FSI", "PDI", "PDF"}


def turned_round(text: str | None) -> bool:
    """Whether a terminal may draw this text in another order than it is written (right to left)."""
    return any(unicodedata.bidirectional(ch) in _ROUND for ch in (text or ""))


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
    return {**{k: v for k, v in ask.items() if k != "request"}, "answers": answers, "command": None, "mark": None}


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


# ---- the screen of Codex -------------------------------------------------------------------------
#
# As Codex 0.154.0 draws it. A prompt has no border, but every row of a command, a reason or a file's text has two
# spaces before it, so nothing in them can stand at the left edge or pass for the marked answer.

CODEX_RUN = "Would you like to run the following command?"
CODEX_EDIT = "Would you like to make the following edits?"
CODEX_TITLE = re.compile(r"  (Would you like to .+\?)$")
CODEX_FOOT = "  Press enter to confirm or esc to cancel"
CODEX_NO = "No, and tell Codex what to do differently"  # always the last answer; without it, some are cut off
CODEX_EMPTY = "› Ask Codex to do anything"
CODEX_OPTION = re.compile(r"[› ] (\d{1,2})\. (\S.*)$")
CODEX_KEY = re.compile(r" \((?:esc|[a-z])\)$")  # the letter that gives the same answer
CODEX_CUT = re.compile(r"  \[… \d+ lines?\]")
CODEX_SAYS = {CODEX_RUN: re.compile(r"  (?:Environment|Reason|Permission rule): "), CODEX_EDIT: re.compile(r"  (?:Description|Destination): ")}
CODEX_BLANK = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")  # not seen, though Unicode calls them letters or marks
CODEX_RUNS = re.compile(r"[•◦] .*\([^()]*esc to interrupt\)$")
CODEX_FILE = re.compile(r"(?m)^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+)$")  # in a patch; a line of a file has a sign before it
STYLES = {"1": "bold", "2": "dim", "3": "italic"}
CODEX_ROWS = 3000  # of a pane, from its end; a prompt that begins above them is taken as cut
FORGED = "it holds a line that looks like a prompt of Codex"
CODEX_RULE = re.compile(r"─{20,}$")  # since 0.180.0 the line to type on stands between two of them
UNSURE = "it is not certain what it asks for"
TYPED = "a text stands on its line already"
NO_PANE = "no tmux window shows it now; one that was open before the title was set has to be opened again"
TWO_PANES = "more than one tmux window shows it"
UNTITLED = (f"its window is not known. To answer here, add {codex_title.LINE} under [tui] in ~/.codex/config.toml, "
            "or let ww setup do it, and open Codex again")


def _styled(screen: str) -> tuple[list[str], list[list[frozenset]]]:
    """The rows of a screen without their colors, and how each sign of them is drawn: bold, dim, italic, color."""
    rows, styles, now = [], [], set()
    for line in _rows(screen)[-CODEX_ROWS:]:
        text, drawn, at = "", [], 0
        for code in [*ANSI.finditer(line), None]:
            part = line[at:code.start() if code else None]
            text, drawn = text + part, drawn + [frozenset(now)] * len(part)
            if code:
                at = code.end()
                if code.group().startswith("\x1b[") and code.group().endswith("m"):
                    _restyle(now, code.group()[2:-1].split(";"))
        rows.append(text.rstrip())
        styles.append(drawn)
    return rows, styles


def _restyle(now: set, codes: list[str]) -> None:
    codes = iter(codes)
    for code in codes:
        if code in ("", "0"):
            now.clear()
        elif code in STYLES:
            now.add(STYLES[code])
        elif code == "22":
            now -= {"bold", "dim"}
        elif code == "23":
            now.discard("italic")
        elif code == "39":
            now.discard("color")
        elif code in ("38", "48"):  # a color by its number, or by three
            for _ in range({"5": 1, "2": 3}.get(next(codes, ""), 0)):
                next(codes, None)
            if code == "38":
                now.add("color")
        elif re.fullmatch(r"[39][0-7]", code):
            now.add("color")


def _drawn(row: str, style: list[frozenset]) -> set[frozenset]:
    return {how for sign, how in zip(row, style) if sign != " "}


def _codex_line(rows: list[str], styles: list[list[frozenset]]) -> tuple[int, bool] | None:
    """The row where the line to type on begins, and whether it is empty. None when the screen does not end with it."""
    left = [i for i in range(len(rows)) if rows[i] and rows[i][0] != " "][-3:]
    ruled = len(left) == 3 and CODEX_RULE.match(rows[left[2]]) and rows[left[0]] == rows[left[2]]
    at = left[1] if ruled else left[-1] if left else None
    if at is None or rows[at][0] != "›" or styles[at][0] != {"bold"}:  # a sent prompt has it dim, a dialog's answer in color
        return None
    if not ruled and CODEX_OPTION.match(rows[at]) and any(CODEX_OPTION.match(row) for row in (rows[at - 1], *rows[at + 1:at + 2])):
        return None  # the marked answer of a dialog: Enter would take it
    empty = rows[at] == CODEX_EMPTY and _drawn(rows[at][1:], styles[at][1:]) == {frozenset({"dim"})}
    return (left[0], empty and left[2] - at == 1) if ruled else (at, empty)


def read_codex_screen(screen: str, question: str | None, waiting: bool, sid: str) -> dict | None:
    """What a session of Codex waits on, from its screen. None when it asks nothing: a turn runs, or it is idle and shows no line.

    A session that waits and whose screen is not surely read gets a flag and no answers, and so does a line that is not empty.
    """
    rows, styles = _styled(screen)
    last = next((i for i in range(len(rows) - 1, -1, -1) if rows[i]), None)
    if last is not None and rows[last] == CODEX_FOOT:
        return _codex_approval(rows, styles, last, sid)
    line = _codex_line(rows, styles)
    if line:
        above = next((row for row in reversed(rows[:line[0]]) if row), "")
        if CODEX_RUNS.match(above):
            return None
        if line[1]:
            ask = ask_from_text(question) if question else {
                "kind": "prompt", "question": "", "answers": [], "free": "", "mark": mark("prompt", "", [])}
            return {**ask, "suggestion": None, "agent": "codex"}
    return codex_flagged(TYPED if line else UNKNOWN, question, waiting=waiting) if waiting or line else None


def codex_flagged(flag: str, question: str | None = None, seen: str = "", waiting: bool = True) -> dict:
    """What a session of Codex shows that takes no answer from here, with the reason."""
    kind, question = ("text", question) if question else ("permission", seen or "Codex waits for you") if waiting else ("prompt", "")
    return {"kind": kind, "question": question, "answers": [], "free": None, "command": None,
            "flag": flag, "mark": mark(kind, question, [], flag), "agent": "codex"}


def _codex_approval(rows: list[str], styles: list[list[frozenset]], foot: int, sid: str) -> dict:
    """An approval prompt with its command or its edit, or flagged."""
    end = next((i for i in range(foot - 1, -1, -1) if rows[i]), -1)
    first = next((i for i in range(end, -1, -1) if not rows[i]), -1) + 1  # the answers stand together, with an empty row above
    start = next((i for i in range(first - 1, -1, -1) if rows[i] and not rows[i].startswith("  ")), -1) + 1
    titles = [i for i in range(start, first) if CODEX_TITLE.match(rows[i])] if start else []  # else a part above is missing
    title = rows[titles[0]].strip() if titles else ""
    answers = []
    for i in range(first, end + 1):
        option = CODEX_OPTION.match(rows[i])
        if option:
            answers.append({"key": option.group(1), "label": option.group(2), "hint": None, "recommended": False})
        elif answers and rows[i].startswith(" " * 5):  # what it allows from now on is part of what the owner agrees to
            answers[-1]["label"] += " " + rows[i].strip()
        else:
            return codex_flagged(UNKNOWN)
    if not answers:
        return codex_flagged(UNKNOWN)
    for answer in answers:
        answer["label"] = CODEX_KEY.sub("", answer["label"])
    said, command, flag = [], None, None
    if len(titles) > 1:
        flag = FORGED
    elif not titles or any(CODEX_CUT.match(row) for row in rows[start:first]) or answers[-1]["label"] != CODEX_NO:
        flag = CUT if not titles or title in CODEX_SAYS else NO_BOX
    elif (title not in CODEX_SAYS or _drawn(rows[titles[0]], styles[titles[0]]) != {frozenset({"bold"})}
          or [a["key"] for a in answers] != [str(n + 1) for n in range(len(answers))]
          or sum(row.startswith("›") for row in rows[first:end + 1]) != 1
          or any(CODEX_UNSEEN.search(row) for row in rows[start:end + 1])):
        flag = UNKNOWN
    if not flag:
        top = titles[0] + 1
        if title == CODEX_RUN:
            box = next((i for i in range(top, first) if rows[i].startswith("  $ ") and not rows[i - 1] and not styles[i][2]), None)
            command = box and "\n".join([rows[box][4:], *(row[2:] for row in rows[box + 1:first])]).rstrip("\n")
            top, first = (top, box or first)
        said = _codex_said(rows[top:first], CODEX_SAYS[title])
        if title == CODEX_RUN:
            command, where = _codex_command(sid, command) if command else (None, [])
            said = [*where, *said] if said is not None and box else None
        if title == CODEX_EDIT and said:
            command = _codex_edit(sid, [row.partition(": ")[2] for row in said if row.startswith("Destination: ")])
        flag = UNKNOWN if said is None else None if command else UNSURE
    if flag:
        return codex_flagged(flag, seen=title if len(titles) == 1 else "")
    question = " · ".join([*said, title])
    return {"kind": "permission", "question": question, "answers": answers, "free": answers[-1]["key"], "command": command,
            "flag": None, "mark": mark("permission", question, answers, command), "agent": "codex"}


def _codex_said(rows: list[str], known: re.Pattern) -> list[str] | None:
    """What stands between the title and the command, one text for each name. None when a row there has no known name."""
    said, before = [], ""
    for row in rows:
        if known.match(row):
            said.append(row.strip())
        elif row and before:  # the rest of a long one
            said[-1] += " " + row.strip()
        elif row:
            return None
        before = row
    return said


def _codex_shown(text: str) -> str:
    """A text of the model with a name in the place of each sign that is not seen."""
    return "".join(f"<U+{ord(c):04X}>" if c not in "\n\t" and (unicodedata.category(c)[0] == "C" or CODEX_BLANK.match(c)) else c for c in text)


def _codex_command(sid: str, drawn: str) -> tuple[str | None, list[str]]:
    """The command of a prompt as the model wrote it, and the folder and the shell the call names. None for one of two that are drawn alike.

    Codex draws no tab and no sign that is not seen. A command that is not in the session's own file stays as it is drawn.
    """
    def bare(text: str) -> str:
        return "".join(c for c in text if not c.isspace() and unicodedata.category(c)[0] != "C")

    found = {(call["text"], str(call.get("workdir") or ""), str(call.get("shell") or ""))
             for call in codex_files.open_calls(sid) if isinstance(call["text"], str) and bare(call["text"]) == bare(drawn)}
    if not found:
        return drawn, []
    if len(found) > 1:
        return None, []
    text, folder, shell = found.pop()
    return _codex_shown(text), [f"{name}: {_codex_shown(value)}" for name, value in (("Folder", folder), ("Shell", shell)) if value]


def _codex_edit(sid: str, files: list[str]) -> str | None:
    """The edit an approval asks for, as the model gave it. None when it is not certain that it is this one.

    The prompt names only the files. Codex draws the edit above it, but there it can be cut, scrolled away or be another
    one of the same files. So the text is taken from the session's own file, while one call and no other has no result.
    """
    calls = codex_files.open_calls(sid)
    text = calls[0]["text"] if len(calls) == 1 and isinstance(calls[0]["text"], str) else ""
    named = CODEX_FILE.findall(text)
    same = [[file == name or file.endswith("/" + name) for name in named] for file in files]
    if len(named) != len(files) or not all(map(any, same)) or not all(map(any, zip(*same))) or CODEX_UNSEEN.search(re.sub(r"[\n\t]", "", text)):
        return None
    return _codex_shown(text)


# ---- tmux --------------------------------------------------------------------------------------


def _tmux(*args: str, data: bytes | None = None) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["tmux", *args], input=data, capture_output=True, timeout=5,
                              stdin=None if data is not None else subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None


def screen(pane: str, codex: str | None = None) -> tuple[str, int | None, int | None] | None:
    """A pane's text now, earlier lines first, with its colors; its width and height. None when tmux cannot read it."""
    found = _look(pane, codex)
    return found and found[:3]


def _look(pane: str, codex: str | None = None) -> tuple[str, int | None, int | None, str] | None:
    """`screen`, and why the pane takes no key now, or nothing.

    One call to tmux gives all of it, so the size is that of the text. For a session of Codex it gives the title too:
    a pane that does not show this session at this moment cannot be read.
    """
    done = _tmux("capture-pane", "-p", "-e", "-S", "-", "-t", pane, ";",
                 "display-message", "-p", "-t", pane, "#{pane_width} #{pane_height} #{alternate_on}"
                 "#{?pane_in_mode, copy,#{?pane_synchronized, sync,}}" + (" #{pane_title}" if codex else ""))
    if not done or done.returncode != 0:
        return None
    *lines, size = _rows(done.stdout.decode("utf-8", "replace"))
    parts = re.fullmatch(r"(\d+) (\d+) ([01])(?: (copy|sync))?(?: (.*))?", size)
    if not parts or codex and parts[5] not in codex_title.titles(codex):
        return None
    width, height, second = map(int, parts.group(1, 2, 3))
    if second:  # a fullscreen program: the lines above its screen are not its own
        lines = lines[-height:]
    return "\n".join(lines) + "\n", width, height, HELD.get(parts[4], "")


def read(pane: str, question: str | None) -> dict | None:
    """What the session in a pane waits on: the dialog on its screen, or the question its reply ended with.

    `held` is in it only while the pane takes no key.
    """
    found = _look(pane)
    if found is None:
        return None
    text, width, height, held = found
    held = {"held": held} if held else {}
    dialog = read_dialog(plain(text), width, height)
    if dialog:
        return {**dialog, **held}
    shown = "\n".join(_rows(text)[-height:])
    if prompt_is_empty(shown):
        ask = ask_from_text(question) if question else {
            "kind": "prompt", "question": "", "answers": [], "free": "", "mark": mark("prompt", "", [])}
        return {**ask, "suggestion": suggestion(shown), **held}
    return None


def read_codex(pane: str, question: str | None, waiting: bool, sid: str) -> dict | None:
    """What the session of Codex in a pane waits on, as `read` for Claude Code."""
    found = _look(pane, sid)
    ask = read_codex_screen(found[0], question, waiting, sid) if found else codex_flagged(NO_PANE, question) if waiting else None
    return ask and {**ask, "session": sid, **({"held": found[3]} if found and found[3] else {})}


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
    found = _look(pane, ask.get("session"))
    if found is None or found[3]:
        return False
    if ask.get("agent") == "codex":
        line = _codex_line(*_styled(found[0]))
        return line is not None and (line[1] or not empty)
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


def _codex_kept(pane: str, sid: str) -> str:
    """What to say when the text still stands on the line after Enter, which took something from a list that had opened."""
    for _ in range(10):
        time.sleep(0.1)
        found = screen(pane, sid)
        line = found and _codex_line(*_styled(found[0]))
        if not line or line[1]:
            return ""
    return "The text stands on the session's line, but it was not sent: Enter did something else. Look in the terminal."


def send(pane: str, ask: dict, key: str | None, text: str | None) -> str:
    """Presses the keys of one answer in a pane. Returns what went wrong, or nothing."""
    if ask.get("flag") or ask["kind"] == "permission" and not ask["command"]:
        return f"This {'permission prompt' if ask['kind'] == 'permission' else 'question'} is answered in its terminal: {ask['flag'] or NO_BOX}."
    keys = {a["key"] for a in ask["answers"]}
    codex = ask.get("agent") == "codex"
    if codex and ask["kind"] == "text" and key in keys:
        key, text = None, key  # Codex takes an Enter right after typed letters for a new line of the text
    if text is not None and CONTROL.search(text):
        return "The text holds control characters, which could press keys in the terminal. Nothing was sent."
    if codex and text is not None and text.lstrip().startswith("!"):
        return "Codex would run a text that begins with ! as a command, without asking. Type it in the terminal."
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
        return _codex_kept(pane, ask["session"]) if codex else ""
    if key not in keys:
        return "The question has no such answer."
    if not _keys(pane, key):
        return "tmux could not reach the session's pane."
    if ask["kind"] == "text" and not _keys(pane, "Enter", literal=False):
        return "tmux could not reach the session's pane."
    return ""
