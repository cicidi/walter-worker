"""`ww lead inbox` — the questions that sessions wait on, one tab each, answered by a key (walter-worker-swarm DSGN-N).

`Window` holds what is shown and decides what a key does. It knows no terminal:
`update` takes a reading of the sessions, `rows` gives the rows to draw and
`feed` takes keys and returns what is to be done. `run` is the part with the
terminal. One thread reads the sessions and sends the answers, one job after
the other, so that a key is always met by the screen the owner sees.

The question is read by the Live page's code and the answer goes through the
Live page's entry (`live.answer`), which reads the pane again before a key.
What is shown was written by a session, a command that can hold a secret
included: it is kept nowhere, and no control sign of it gets to the terminal.
"""

from __future__ import annotations

import codecs
import os
import queue
import re
import select
import shlex
import shutil
import sys
import threading
import time
import unicodedata
from pathlib import Path

import click
from rich.cells import cell_len

READ_S = 2  # how often the sessions are read; Claude Code's list of them is asked no more often either
NEW_S = 1.5  # a question that changed on the screen takes no key for this long, as on the page
DRAWN_S = 0.5  # nor does a tab for this long after it was opened
REPEAT_S = 0.7  # a sign this soon after another is a held key, or text typed or pasted without `i`
TAKEN_S = 5  # the pane still shows the question this long after an answer: not taken
SMALL = (30, 8)  # below this size nothing can be shown

# ---- text -----------------------------------------------------------------------------------------

INVISIBLE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\ufe00-\ufe0f\uffa0\U000e0100-\U000e01ef]")
NOISE = re.compile("[\u200b-\u200d\ufe00-\ufe0f]")  # part of emoji and of some scripts; nothing is lost without them


def clean(text: object, exact: bool = False) -> str:
    """Text that is safe to draw: a sign the terminal would act on or not show is written out, as <U+001B>.

    `exact` is for a command, where every sign counts; elsewhere spaces of other kinds become plain ones.
    """
    text = str(text or "")
    if not exact:
        text = " ".join(NOISE.sub("", text).split())
    return "".join(c if c.isprintable() and not INVISIBLE.match(c) else f"<U+{ord(c):04X}>" for c in text)


def wrap(text: str, width: int, words: bool = True) -> list[str]:
    """Text in rows of at most `width` cells; between words where it can, or sign by sign with nothing left out."""
    rows, row, used = [], "", 0
    for sign in text:
        size = cell_len(sign)
        if used + size > width:
            at = row.rfind(" ") if words and sign != " " else -1
            rows.append(row[:at] if at > 0 else row)
            row = row[at + 1:] if at > 0 else ""
            used = cell_len(row)
        if words and not row and sign == " ":
            continue
        row, used = row + sign, used + size
    return [*rows, row] if row or not rows else rows


def cut(text: str, width: int) -> str:
    """Text in one row, with … where it is cut."""
    if cell_len(text) <= width:
        return text
    return (wrap(text, width - 1, words=False)[0] if width > 1 else "") + "…"


def ago(seconds: float) -> str:
    minutes = max(0, int(seconds // 60))
    return f"{minutes}m" if minutes < 60 else f"{minutes // 60}h" if minutes < 48 * 60 else f"{minutes // 1440}d"


# ---- the sessions ---------------------------------------------------------------------------------


def project_of(folder: str, catalog: list[dict]) -> str:
    """The project whose sessions a window opened in this folder shows; "" for every project."""
    from . import lead
    return lead.project_at(folder, catalog)


def reading(project: str, catalog: list[dict]) -> list[dict]:
    """The waiting sessions of a project, each with the id of its pane, the one that waits longest first."""
    from . import lead
    from .dashboard import live

    sessions = [s for s in live.live_sessions()["sessions"] if s["state"] == "waiting"]
    if project:
        sessions = [s for s in sessions if (lead.project_at(s["cwd"], catalog) if s["cwd"] else s["project"]) == project]
    alive = live.running(time.time())[0] or {}
    sessions.sort(key=lambda s: s["since"] or 0)
    return [{**s, "pane": (alive.get(s["id"]) or {}).get("pane")} for s in sessions]


def send(sid: str, seen: str, key: str | None, text: str | None) -> str:
    """Gives an answer through the Live page's entry. Returns what stopped it, or nothing.

    Two things are asked of the pane before: in copy mode a key scrolls, and
    with synchronize-panes it goes to every pane of the window (DSGN-N).
    """
    from .dashboard import answers, live

    pane = ((live.running(time.time())[0] or {}).get(sid) or {}).get("pane")
    if pane:
        done = answers._tmux("display-message", "-p", "-t", pane, "#{pane_in_mode} #{pane_synchronized}")
        modes = done.stdout.split() if done and done.returncode == 0 else []
        if len(modes) != 2:
            return "Nothing was sent: tmux could not reach the session's pane."
        if modes[0] != b"0":
            return "Nothing was sent: the pane is in copy mode, where a key scrolls. Leave that mode first (Enter, then q)."
        if modes[1] != b"0":
            return "Nothing was sent: synchronize-panes is on there, so the key would go to every pane of the window."
    stopped = live.answer(sid, seen, key, text)[1]
    return f"Nothing was sent. {stopped}" if stopped.startswith("The session ") else stopped


def jump(pane: str, client: str = "") -> str:
    """Shows a session's pane in the terminal `client`. Returns what stopped it, or nothing."""
    from . import lead
    from .dashboard import answers

    if not lead.in_tmux():
        return "This window runs outside tmux and cannot go to a pane. Its place stands above."
    if not client:
        # A pop-up runs in no pane, so tmux cannot tell whose terminal it is: the one used last is taken.
        done = answers._tmux("list-clients", "-F", "#{client_activity} #{client_name}")
        clients = [line.split(" ", 1) for line in done.stdout.decode().splitlines()] if done and done.returncode == 0 else []
        client = max(clients, key=lambda c: int(c[0]))[1] if clients else ""
    done = answers._tmux("switch-client", "-c", client, "-t", pane) if client else None
    return "" if done and done.returncode == 0 else "tmux could not go to the session's pane."


# ---- what is shown, and what a key does -------------------------------------------------------------


def lasting(ask: dict, answer: dict) -> bool:
    """Whether an answer to a permission prompt may allow something from now on: every one but a plain Yes and a No."""
    return ask["kind"] == "permission" and answer["label"] != "Yes" and not re.match(r"No\b", answer["label"])


def _asked(ask: dict | None) -> dict | None:
    """What a pane shows, made safe to draw. The keys and the mark stay as they are."""
    if not ask:
        return None
    command = ask.get("command")
    return {**ask, "question": clean(ask["question"]), "flag": clean(ask["flag"]) if ask.get("flag") else None,
            "command": [clean(line, exact=True) for line in command.split("\n")] if command else None,
            "answers": [{**a, "label": clean(a["label"]), "hint": clean(a["hint"])} for a in ask["answers"]]}


class Window:
    def __init__(self, project: str, width: int, height: int):
        self.project = clean(project)
        self.width, self.height = width, height
        self.tabs: list[dict] = []  # in the order they came; none is ever taken away
        self.at = 0
        self.scroll = 0
        self.line: dict | None = None  # the open line: its text, and the mark of the question it was opened for
        self.loaded = False
        self.trouble = ""  # why the last reading failed; the next good one ends it
        self.sending = False
        self.armed = None  # the answer that needs its key a second time
        self.pressed = 0.0  # when the last sign was typed
        self.page = 1  # rows the body had when it was drawn last
        self.drawn = {"what": None, "bottom": 0, "from": 0.0}  # what is on the screen, how far it was shown, when keys count

    @property
    def tab(self) -> dict | None:
        return self.tabs[self.at] if self.tabs else None

    # ---- readings

    def update(self, sessions: list[dict], now: float) -> None:
        """Takes a new reading. A tab keeps its place; a new session's comes last."""
        self.loaded, self.trouble = True, ""
        found = {s["id"]: s for s in sessions}
        known = {tab["id"] for tab in self.tabs}
        self.tabs += [{"id": sid, "ask": None, "waits": False, "note": None, "sent": None} for sid in found if sid not in known]
        for tab in self.tabs:
            session = found.get(tab["id"])
            before, asked = tab["ask"], tab["id"] in known and tab["waits"]
            tab["waits"] = session is not None
            tab["ask"] = _asked(session["ask"]) if session else None
            if session:
                folder = session.get("checkout") or session.get("cwd") or ""
                tab.update(name=clean(session.get("name") or session.get("agent_name") or tab["id"][:8]),
                           checkout=clean(Path(folder).name), tmux=clean(session.get("tmux")), pane=session.get("pane"),
                           since=session.get("since"), question=clean(session.get("question")),
                           waiting_for=clean(session.get("waiting_for")))
            same = bool(before and tab["ask"] and before["mark"] == tab["ask"]["mark"])
            if tab["sent"]:
                if not same:
                    tab["sent"], tab["note"] = None, ("The answer was taken." + (" This is what it asks next." if tab["ask"] else ""), "good")
                elif now - tab["sent"] > TAKEN_S:
                    tab["sent"], tab["note"] = None, ("Not taken, or asked again: the pane still shows the same question.", "bad")
            elif asked and tab["ask"] and not same and not (tab["note"] and "moved on" in tab["note"][0]):  # said already
                tab["note"] = ("The question changed.", "warn")

    def sent(self, sid: str, mark: str, stopped: str, now: float) -> None:
        """What came of an answer."""
        self.sending = False
        tab = next(t for t in self.tabs if t["id"] == sid)
        if stopped:
            tab["note"] = (stopped, "bad")
            return  # a line that was typed stays
        self.line = None
        tab["sent"], tab["note"] = now, ("Sent. Waiting for the pane to change.", "good")

    # ---- keys

    def feed(self, events: list[tuple[str, str]], now: float) -> tuple | None:
        """Takes the keys that came in one piece. Returns what is to be done, after which the rest of them is dropped.

        ("answer", session, mark, key, text), ("go", pane) or ("close",).
        """
        signs = [value for kind, value in events if kind == "char"]
        if self.line is None and len(signs) > 1 and signs[0] != "i":  # no hand is that fast: pasted, or typed ahead
            self.pressed = now
            self._say("Several keys came at once and none was taken. Press i first to type text.", "warn")
            return None
        for n, event in enumerate(events):
            if self.sending and event != ("key", "stop"):
                continue
            more = any(kind == "char" for kind, _ in events[n + 1:])
            action = self._typed(*event, more) if self.line is not None else self._pressed(*event, now)
            if action:
                self.sending = action[0] == "answer"
                return action
        return None

    def _say(self, text: str, style: str = "") -> None:
        if self.tab:
            self.tab["note"] = (text, style) if text else None

    def _typed(self, kind: str, value: str, more: bool) -> tuple | None:
        """A key while the line is open: every sign is text."""
        line, tab = self.line, self.tab
        if kind in ("char", "paste"):
            value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
            line["text"] += "".join(c for c in value if c == "\n" or unicodedata.category(c) != "Cc")
        elif value == "enter" and more:
            line["text"] += "\n"  # a new line inside pasted text
        elif value == "enter" and line["text"].strip():
            from .dashboard.answers import TEXT_LIMIT
            if not tab["ask"] or tab["ask"]["mark"] != line["mark"]:
                self._say("The question changed, and the text was not sent. Escape leaves the line; i opens a new one.", "bad")
            elif len(line["text"]) > TEXT_LIMIT:
                self._say(f"The text has {len(line['text'])} signs, and {TEXT_LIMIT} can be sent.", "bad")
            else:
                return "answer", tab["id"], line["mark"], None, line["text"]
        elif value == "back":
            line["text"] = line["text"][:-1]
        elif value == "clear":
            line["text"] = ""
        elif value == "esc":
            self.line = None
        elif value == "stop":
            return ("close",)
        return None

    def _pressed(self, kind: str, value: str, now: float) -> tuple | None:
        """A key while no line is open."""
        tab, armed = self.tab, self.armed
        if (kind, value) in (("char", "q"), ("key", "esc"), ("key", "stop")):
            return ("close",)
        if not tab or kind == "paste" or value == "":
            return None
        if kind == "char":
            quick, self.pressed = now - self.pressed < REPEAT_S, now
            if value == "i":
                self.armed = None
                return self._open(tab, quick)
            return self._answer(tab, value, quick, armed, now)
        self.armed = None
        if value != "enter" and not tab["sent"]:
            self._say("")  # it was read, and takes room
        if value in ("left", "right"):
            self.at = (self.at + (1 if value == "right" else -1)) % len(self.tabs)
            self.scroll = 0
        elif value in ("up", "down", "pgup", "pgdn"):
            self.scroll = max(0, self.scroll + {"up": -1, "down": 1, "pgup": 1 - self.page, "pgdn": self.page - 1}[value])
        elif value == "enter":
            if tab["waits"] and tab["pane"]:
                return "go", tab["pane"]
            self._say("There is no pane to go to: " + ("it runs outside tmux." if tab["waits"] else "it no longer waits."), "warn")
        return None

    def _open(self, tab: dict, quick: bool) -> None:
        ask = tab["ask"]
        if quick or not ask or not tab["pane"]:
            return
        if ask.get("flag") or ask["free"] is None:
            self._say("This prompt is answered in its pane. Enter goes there." if ask.get("flag") else "This question takes no text.", "warn")
        else:
            self.line = {"text": "", "mark": ask["mark"]}
            self._say("")

    def _answer(self, tab: dict, key: str, quick: bool, armed: tuple | None, now: float) -> tuple | None:
        ask = tab["ask"]
        if not ask or not tab["pane"]:
            return None  # the tab says why
        if ask.get("flag"):
            return self._say("This prompt is answered in its pane. Enter goes there.", "warn")
        answer = next((a for a in ask["answers"] if key in (a["key"], a["key"].lower())), None)
        if not answer:
            return self._say(f"No answer here has the key {clean(key, exact=True)}." + (" i opens a line for text." if ask["free"] is not None else ""), "warn")
        this = (tab["id"], ask["mark"], answer["key"])
        if tab["sent"]:
            return self._say("An answer is on its way. Waiting for the pane to change.", "warn")
        if self.drawn["what"] != self._what() or now < self.drawn["from"]:
            return self._say("This question just came up. Read it, then press the key again.", "warn")
        if quick:
            self.armed = armed if armed == this else None  # a held key: it neither confirms nor counts as a new press
            return self._say(f"Too quick after the last key. Press {answer['key']} again.", "warn")
        if answer["key"] != ask["free"] and self.drawn["bottom"] < len(self._body()):
            self.armed = None
            return self._say("Read all of it first: ↓ or PgDn shows the rest.", "warn")
        if lasting(ask, answer) and armed != this:
            self.armed = this
            return self._say(f"This allows something from now on. Press {answer['key']} again to send it.", "warn")
        self.armed = None
        self._say("")
        return "answer", tab["id"], ask["mark"], answer["key"], None

    # ---- rows

    def _what(self) -> tuple | None:
        """What the body on the screen is: another question, tab or width makes it another one."""
        tab = self.tab
        return tab and (tab["id"], tab["ask"] and tab["ask"]["mark"], self.width)

    def _body(self) -> list[list[tuple[str, str]]]:
        """All rows of the tab's body: what is asked, then the answers with their keys."""
        tab, width = self.tab, self.width - 2
        rows: list[list[tuple[str, str]]] = []

        def say(text: str, style: str = "", first: str = " ", sign: str = "") -> None:
            for n, row in enumerate(wrap(text, width - cell_len(first))):
                rows.append([(first if n == 0 else " " * cell_len(first), sign), (row, style)])
        if not self.loaded:
            say(self.trouble or "Reading the sessions …", "bad" if self.trouble else "dim")
        elif not tab:
            say(f"No session{' of ' + self.project if self.project else ''} waits for you.")
        elif not tab["waits"]:
            say("This session no longer waits. Its tab stays, so that no key lands on another one.", "dim")
        elif not tab["pane"] or not tab["ask"]:
            say(tab["question"] or (f"It waits for: {tab['waiting_for']}" if tab["waiting_for"] else "It waits for you."), "strong")
            rows.append([])
            say("What its pane shows cannot be read as a question. Enter goes to the pane." if tab["pane"]
                else "It does not run in tmux: it is answered in its own terminal.", "warn")
        else:
            self._asks(tab["ask"], say, rows, width)
        return rows

    def _asks(self, ask: dict, say, rows: list, width: int) -> None:
        say(ask["question"] or ("It shows a permission prompt." if ask.get("flag") else "It waits at its empty prompt."), "strong")
        if ask.get("flag"):
            rows.append([])
            say(f"This permission prompt is not answered from here: {ask['flag']}. Enter goes to its pane.", "bad")
            return
        if ask.get("command"):
            rows.append([])
            for line in ask["command"]:
                # The sign at the left tells a new line of the command from the rest of a long one.
                rows += [[(" ┃ " if n == 0 else " ┃↪", "head"), (row, "command")] for n, row in enumerate(wrap(line, width - 3, words=False))]
        rows.append([])
        for a in ask["answers"]:
            more = "  ★" if a["recommended"] and "ecommended" not in a["label"] else ""
            more += "  (press it twice)" if lasting(ask, a) else ""
            say(a["label"] + more, "", f" {clean(a['key'], exact=True)}  ", "key")
            if a["hint"]:
                say(a["hint"], "dim", "    ")
        if ask["free"] is not None:
            say("No, and say what to do instead" if ask["kind"] == "permission" else "Type text", "", " i  ", "key")

    def _header(self, now: float) -> list[list[tuple[str, str]]]:
        if not self.tabs:
            return [[(cut(" " + (self.project or "every project"), self.width), "head")], []]

        def waits(tab: dict) -> str:
            return ago(now - tab["since"]) if tab["since"] else "?"
        labels = [f" {cut(t['name'], 24 if self.width > 60 else 14)} {waits(t) if t['waits'] else '–'} " for t in self.tabs]
        row = [(f" {self.at + 1}/{len(self.tabs)} ", "head")]
        room = self.width - cell_len(row[0][0]) - 4
        first = self.at  # as many tabs before the one that is open as leave it on the screen
        while first and sum(cell_len(label) for label in labels[first - 1:self.at + 1]) <= room:
            first -= 1
        row.append(("‹ " if first else "", "dim"))
        for n in range(first, len(labels)):
            if cell_len(labels[n]) > room:
                row.append((" ›", "dim"))
                break
            room -= cell_len(labels[n])
            row.append((labels[n], "tab" if n == self.at else "dim"))
        tab = self.tab
        where = [f"waits {waits(tab)}" if tab["waits"] else "no longer waits", tab["checkout"], tab["tmux"] or "outside tmux", tab["name"]]
        return [row, [(cut(" " + " · ".join(w for w in where if w), self.width), "dim")]]

    def rows(self, now: float) -> list[list[tuple[str, str]]]:
        """The rows of the whole window, each a list of (text, style). What they show counts as seen from now on."""
        width, height = self.width, self.height
        what = self._what()
        if width < SMALL[0] or height < SMALL[1]:
            self.drawn = {"what": None, "bottom": 0, "from": now}
            return [[(cut("Too small a window.", width), "warn")]]
        if self.drawn["what"] != what:
            before = self.drawn["what"]
            changed = before and what and before[0] == what[0] and before[1] != what[1]
            self.drawn = {"what": what, "bottom": 0, "from": now + (NEW_S if changed else DRAWN_S)}
            self.scroll, self.armed = 0, None
        body, foot = self._body(), []
        if self.tab and self.tab["note"]:
            foot = [[(" " + row, self.tab["note"][1])] for row in wrap(self.tab["note"][0], width - 2)[:3]]
        if self.trouble and self.loaded:
            foot = [[(" " + row, "bad")] for row in wrap(self.trouble + " What is shown is old.", width - 2)[:2]] + foot[:1]
        if self.sending:
            foot = [[(" Sending …", "dim")]]
        elif self.line is not None:
            text = clean(self.line["text"].replace("\n", "⏎"), exact=True)
            while cell_len(text) > width - 5:
                text = "…" + text[2:]
            foot.append([(" › ", "key"), (text, ""), ("▏", "key")])
            foot = foot[-3:]
        self.page = page = height - 5 - len(foot)
        self.scroll = min(self.scroll, max(0, len(body) - page))
        if self.scroll <= self.drawn["bottom"]:  # else rows were jumped over, and not all was shown
            self.drawn["bottom"] = max(self.drawn["bottom"], self.scroll + page)
        below = len(body) - self.scroll - page
        shown = body[self.scroll:self.scroll + page]
        keys = "⏎ send · Esc leave the line" if self.line is not None else "←→ tab · ↑↓ read · i text · ⏎ pane · q"
        return [*self._header(now), self._rule(f"↑ {self.scroll} rows above" if self.scroll else ""),
                *shown, *[[] for _ in range(page - len(shown))],
                self._rule(f"↓ {below} more rows" if below > 0 else ""), *foot, [(cut(" " + keys, width), "dim")]]

    def _rule(self, text: str) -> list[tuple[str, str]]:
        text = f"── {text} " if text else ""
        return [(text, "warn"), ("─" * (self.width - cell_len(text)), "dim")]


# ---- the terminal -------------------------------------------------------------------------------------

# The owner's colors (Benjamin Blue).
STYLES = {"dim": "38;2;142;162;175", "head": "38;2;217;138;58", "key": "1;38;2;242;201;76", "tab": "1;38;2;16;45;70;48;2;242;201;76",
          "warn": "38;2;242;201;76", "bad": "1;38;2;185;85;71", "good": "38;2;95;141;78", "strong": "1", "command": "38;2;234;231;221"}
NAMES = {"\x1b[C": "right", "\x1bOC": "right", "\t": "right", "\x1b[D": "left", "\x1bOD": "left", "\x1b[Z": "left",
         "\x1b[A": "up", "\x1bOA": "up", "\x1b[B": "down", "\x1bOB": "down", "\x1b[5~": "pgup", "\x1b[6~": "pgdn",
         "\r": "enter", "\n": "enter", "\x7f": "back", "\x08": "back", "\x15": "clear", "\x1b": "esc", "\x03": "stop"}
KEY = re.compile(r"\x1b\[200~(.*?)\x1b\[201~|\x1b[\[O][0-9;?<]*[ -/]*[@-~]|\x1b[^\x1b]|.", re.S)
BEGUN = re.compile(r"\x1b\[200~(?!.*\x1b\[201~).*$|\x1b(?:[\[O][0-9;?<]*[ -/]*)?$", re.S)


def events(data: str) -> tuple[list[tuple[str, str]], str]:
    """The keys in what the terminal gave, as ("key", name), ("char", sign) or ("paste", text); and a key that is not whole yet."""
    begun = BEGUN.search(data)
    rest = begun.group() if begun else ""
    found = []
    for match in KEY.finditer(data.removesuffix(rest)):
        text = match.group()
        if match.group(1) is not None:
            found.append(("paste", match.group(1)))
        elif text in NAMES or len(text) > 1 or not text.isprintable():
            found.append(("key", NAMES.get(text, "")))
        else:
            found.append(("char", text))
    return found, rest


def _paint(rows: list[list[tuple[str, str]]]) -> str:
    """The rows as the terminal takes them: each is placed by its number, so that none can push another away."""
    out = []
    for n, row in enumerate(rows, 1):
        text = "".join(f"\x1b[{STYLES[style]}m{part}\x1b[0m" if style else part for part, style in row)
        out.append(f"\x1b[{n};1H{text}\x1b[K")
    return "".join(out) + "\x1b[J"


def _work(jobs: queue.Queue, results: queue.Queue, wake: int, project: str, catalog: list[dict]) -> None:
    """Reads and sends, one job after the other, away from the keys. A job is None, the end, or an answer, or ("read",)."""
    while (job := jobs.get()) is not None:
        try:
            result = reading(project, catalog) if job[0] == "read" else send(*job[1:])
        except Exception as why:  # noqa: BLE001 - said in the window; without this it would wait for ever
            result = why
        results.put((job, result))
        os.write(wake, b".")


def run(project: str, catalog: list[dict], client: str = "") -> None:
    """The window in this terminal, until the owner closes it."""
    import termios  # here, because the whole CLI loads this file, and Windows has neither
    import tty

    fd, out = sys.stdin.fileno(), sys.stdout
    window = Window(project, *os.get_terminal_size(out.fileno()))
    jobs, results, (woken, wake) = queue.Queue(), queue.Queue(), os.pipe()
    worker = threading.Thread(target=_work, args=(jobs, results, wake, project, catalog), daemon=True)
    worker.start()
    before = termios.tcgetattr(fd)
    decode = codecs.getincrementaldecoder("utf-8")("ignore").decode
    painted, rest, next_read, asked = "", "", 0.0, False

    def show() -> None:
        nonlocal painted
        frame = _paint(window.rows(time.time()))
        if frame != painted:
            out.write(frame)
            out.flush()
            painted = frame
    try:
        tty.setraw(fd)
        out.write("\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[?2004h\x1b[2J")  # its own screen; no cursor; no wrapping; pasted text is marked
        while True:
            if not asked and time.time() >= next_read:
                jobs.put(("read",))
                asked = True
            size = tuple(os.get_terminal_size(out.fileno()))
            if size != (window.width, window.height):
                window.width, window.height = size
                painted = ""
            show()
            # A key that has begun gets a moment to become whole: Escape alone is a key too.
            ready = select.select([fd, woken], [], [], (1 if rest.startswith("\x1b[200~") else 0.05) if rest else 0.5)[0]
            if woken in ready:
                os.read(woken, 1024)
                while not results.empty():
                    job, result = results.get()
                    failed = isinstance(result, Exception)
                    if job[0] == "read":
                        asked = False
                        if failed:
                            window.trouble = clean(f"The sessions could not be read ({type(result).__name__}: {result}).")
                        else:
                            window.update(result, time.time())
                    else:
                        window.sent(job[1], job[2], f"It failed ({type(result).__name__}). Look at the pane before you answer again." if failed else result,
                                    time.time())
                    next_read = time.time() + (0.5 if job[0] != "read" or any(t["sent"] for t in window.tabs) else READ_S)
                show()  # what changed is on the screen before a key is looked at
            if fd in ready:
                data = os.read(fd, 65536)
                if not data:
                    return  # the terminal is gone
                keys, rest = events(rest + decode(data))
            elif rest and not ready:
                keys, rest = [("key", "esc")] if rest == "\x1b" else [], ""
            else:
                continue
            action = window.feed(keys, time.time())
            if not action:
                continue
            if action[0] == "answer":
                jobs.put(action)
            elif action[0] == "close" or not (stopped := jump(action[1], client)):
                return
            else:
                window._say(stopped, "bad")
    finally:
        out.write("\x1b[?2004l\x1b[?7h\x1b[?25h\x1b[?1049l")
        out.flush()
        termios.tcsetattr(fd, termios.TCSAFLUSH, before)  # keys not read yet are dropped, not given to the shell
        jobs.put(None)
        if window.sending:
            worker.join(15)  # an answer on its way is finished, not left half typed


# ---- the command ----------------------------------------------------------------------------------------


def tmux_lines() -> list[str]:
    """The key that opens the window and the count in the status bar, for the owner's tmux configuration (PRD-X).

    tmux puts the pane's folder into a pop-up's start folder but not into its
    command; in the status bar q: guards the signs that a shell would act on.
    run-shell -C fills in the terminal in which the key was pressed; the doubled
    # leaves the folder for the pop-up to fill in.
    """
    program = shlex.quote(shutil.which("ww") or "ww") + " lead inbox"
    return [f'bind-key a run-shell -C "display-popup -E -w 80% -h 80% -d \\"##{{pane_current_path}}\\" \\"{program} --client #{{client_name}} --folder .\\""',
            f'set -ag status-right " #[fg=#F2C94C]❓#({program} --count --folder #{{q:pane_current_path}}) "']


@click.command("inbox")
@click.option("--folder", default=".", type=click.Path(), help="The folder whose project is shown (default: current)")
@click.option("--all", "everything", is_flag=True, help="The sessions of every project")
@click.option("--client", default="", help="The tmux terminal that Enter switches to a session's pane (default: the one used last)")
@click.option("--count", is_flag=True, help="Print the number of waiting sessions and end")
@click.option("--tmux", "lines", is_flag=True, help="Print the two lines for the tmux configuration; installs nothing")
def inbox_cmd(folder, everything, client, count, lines):
    """The sessions that wait for you, one tab each: read the question and answer it with a key."""
    from .cli_lead import _catalog

    if lines:
        click.echo("For ~/.tmux.conf, below the lines that set status-right; not installed. "
                   "The first opens the window with prefix a, the second shows how many sessions wait:", err=True)
        click.echo("\n".join(tmux_lines()))
        return
    catalog = _catalog()
    project = "" if everything else project_of(folder, catalog)
    if count:
        click.echo(len(reading(project, catalog)))
        return
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise click.ClickException("The window needs a terminal. --count prints the number of waiting sessions.")
    run(project, catalog, client)
