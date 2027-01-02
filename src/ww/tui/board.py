"""The Live page: a card for each running session, by project or by state (the web's `watchLive`)."""
from __future__ import annotations

import asyncio
import re
import time
from datetime import datetime
from pathlib import Path

from rich.cells import cell_len
from rich.text import Text
from textual import events, on, work
from textual.actions import SkipAction
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid as CardGrid
from textual.containers import Horizontal, Vertical
from textual.content import Content
from textual.geometry import Offset
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static

from .. import look, project_files
from ..dashboard import answers, live
from . import blocks as b
from . import fmt, motion, pages
from .fmt import harmless
from .gone import gone, while_shown
from .hints import PromptHints
from .source import clean
from .view import Line

POLL_S = 3
NEW_PROMPT_S = 1.5  # how long a permission prompt that follows another question takes no answer
LINGER_S = 600  # a closed session stays in its group this long
LABEL = {"working": "● working", "waiting": "▲ waiting for you", "idle": "○ idle", "ready": "✔ ready", "unknown": "? unknown", "ended": "closed"}
READY_FOR = {"merge": " to merge", "pr": " for a PR", "commit": " to commit", "review": " for review"}
AGENTS = {"codex": "Codex", "opencode": "OpenCode"}  # the mark on a card; Claude Code has none
COLUMNS = ["idle", "working", "waiting", "ready"]
EFFORT = {"low": "low", "medium": "mid", "high": "full", "max": "max"}  # the level of an effort; another is high
SPEC_KINDS = ["prd", "design", "impl-plan", "test-plan", "decision-history"]


def plain(text: str) -> str:
    """Claude writes Markdown; the card shows its words without the marks."""
    text = re.sub(r"(^|\s)#{1,6}\s+", r"\1", text)
    return re.sub(r"\*\*|`", "", re.sub(r"\[([^\]]+)\]\([^)\s]+\)", r"\1", text))


def called(s: dict) -> str:
    return s["name"] or "session " + s["id"][:8]


def _az(text: str) -> list:
    """A to Z without regard to capitals, and 2 before 10."""
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p) for p in re.split(r"(\d+)", text.casefold()) if p]


def place(at: str, position: tuple[int, int, bool] | None = None) -> str:
    """Show the same window and screen as the web page."""
    hit = re.match(r"(.*):(\d+)\.(\d+)$", at)
    if not hit:
        return at
    window, screen, first = position or (int(hit[2]) + 1, int(hit[3]) + 1, hit[2] == "0")
    where = "" if first else f"window {window} "
    return f"{hit[1]} · {where}screen {screen}"


def in_order(sessions: list[dict]) -> list[dict]:
    """By name, with a team standing together, its lead first."""
    teams: dict[str, list] = {}
    for s in sorted(sessions, key=lambda s: (_az(called(s)), s["id"])):
        teams.setdefault(s["id"] if s["lead"] else s["lead_session"] or s["team"] or s["id"], []).append(s)
    return [s for lead, cards in teams.items() for s in sorted(cards, key=lambda c: c["id"] != lead)]


def groups(sessions: list[dict], now: float, by_state: bool, scripts: bool) -> tuple[list[tuple[str, str, list[dict]]], int]:
    """What the board shows: (project, its checkout or "", sessions), or (state, "", sessions). And how many a script runs."""
    held: dict[tuple[str, str], list] = {(c, ""): [] for c in COLUMNS} if by_state else {}
    ran = 0
    for s in sessions:
        if s["state"] == "ended" and (by_state or not now - (s["since"] or 0) < LINGER_S):
            continue
        if s["by_script"]:
            ran += 1
            if not scripts:
                continue
        key = (s["state"] if s["state"] in COLUMNS else "idle", "") if by_state else (s["project"] or "no project", s["checkout"] or "")
        held.setdefault(key, []).append(s)
    keys = list(held) if by_state else sorted(held, key=lambda k: (k[0].casefold(), not any(s["above_checkouts"] for s in held[k]), _az(Path(k[1]).name), k[1]))
    return [(*key, in_order(held[key])) for key in keys], ran


def tally(sessions: list[dict]) -> str:
    counts = {state: sum(1 for s in sessions if s["state"] == state) for state in LABEL}
    return " · ".join(f"{n} {'closed' if state == 'ended' else state}" for state, n in counts.items() if n)


def _level(value: float, *steps: float) -> str:
    """The status line's levels: low, mid, full."""
    return ["low", "mid", "full"][sum(value > step for step in steps)]


def _at(level: str) -> str:
    return f"bold {b.TONE[look.LEVEL[level]]}"


def status_items(s: dict) -> list[list[Text]]:
    """What the session's own status line shows, item by item, in its three lines."""
    st, c = s["status"] or {}, s["context"]
    lines = [[], [], []]

    def item(line, label, *value):
        """`value`: words, each with its style. A word alone has the color of its item (look.STATUS)."""
        if len(value) == 1 and not isinstance(value[0], tuple):
            strong = "bold " if label in ("model", "project") else ""
            value = ((str(value[0]), strong + b.TONE[look.STATUS.get(label, "ink-2")]),) if value[0] not in (None, "") else ()
        if value:
            lines[line].append(Text.assemble((label + " ", b.INK3), *value))

    item(0, "model", st.get("model"))
    if effort := st.get("effort"):
        item(0, "effort", (effort, _at(EFFORT.get(effort, "high"))))
    if c and c.get("tokens") is None:
        item(0, "ctx", "just compacted")
    elif c and c.get("percent") is None:
        item(0, "ctx", f"{fmt.n(c['tokens'] / 1000)}k tokens")
    elif c:
        p = max(0, min(100, c["percent"]))
        level = "low" if p < 50 else "mid" if p < 70 else "high" if p < 85 else "full"
        item(0, "ctx", b.bar(p, 100, 8, b.TONE[look.LEVEL[level]]), (f" {p}%", _at(level)))
    if st.get("cost") is not None:
        item(0, "cost", (fmt.money(st["cost"]), _at(_level(st["cost"], 1, 3))))
    if s["prompts"] is not None:
        item(0, "turns", (fmt.n(s["prompts"]), _at("mid" if s["prompts"] > 100 else "low")))
    item(0, "tool calls", None if s["tool_count"] is None else fmt.n(s["tool_count"]))
    item(1, "project", s["project"] or "no project")
    item(1, "feature", s["spec"]["feature"] if s["spec"] else ("none", _at("full")))
    if st.get("elapsed") is not None:
        item(1, "start", datetime.fromtimestamp(st["at"] - st["elapsed"] / 1000).strftime("%H:%M"))
        item(1, "elapsed", (fmt.span(st["elapsed"] / 1000), _at(_level(st["elapsed"], 1_800_000, 3_600_000))))
        if st.get("api") is not None and s["prompts"]:
            item(1, "avg_api", (fmt.ms(st["api"] / s["prompts"]), _at(_level(st["api"] / s["prompts"], 3000, 8000))))
    active = s["active_min"]
    item(1, "active", None if active is None else fmt.mins(active))
    item(2, "branch", s["branch"])
    if st.get("added") or st.get("removed"):
        item(2, "claude_change", (f"+{fmt.n(st.get('added') or 0)}", _at("low")), "/", (f"−{fmt.n(st.get('removed') or 0)}", _at("full")))
    elif st:
        item(2, "claude_change", "clean")
    item(2, "folder", (s["cwd"] or "").replace(str(Path.home()), "~", 1))
    item(2, "session", f"{s['name'] or '?'}#{s['id'][:8]}")
    return lines


def _document(name: str, kind: str, lines: int | None, state: str | None = None, stale: bool = False) -> Text:
    """A document as the web's tile: its kind in the kind's color, how long it is, and how it stands."""
    if lines is None:
        return Text.assemble((f" {name} ", b.INK2), ("none ", b.INK3))
    hue = look.KIND.get(kind, "ink-2")
    return Text.assemble((f" {name} ", b.TONE[hue]), (f"{fmt.n(lines)} ", f"bold {b.INK}"), (f"{state} ", b.TONE["forest" if state == "final" else "ink-2"]) if state else "",
                         ("newer than its page ", b.TONE["crayon"]) if stale else "", style=f"on {look.tint(hue, 10)}")


def spec_lines(s: dict, width: int) -> list[Text]:
    """How far the feature's documents, tasks and tests are."""
    p = s["spec"]
    states = s.get("documents") or {}
    local = b.flowed([_document((s["rules"] or {}).get("name") or project_files.FOR_NEW, "local", (s["rules"] or {}).get("local"))], width)
    if not p:
        return [Text("no feature", style=b.INK2), *local]
    if not p.get("documents"):
        return [b.rich(b.strong(p["feature"]), ("  no spec", b.INK2)), *local]
    q, t, c, research = p["questions"], p["tasks"], p["tests"], p["stage"] == "research"
    kinds = {d["type"]: d for d in p["documents"]}
    order = [k for k in SPEC_KINDS if k in kinds or not research] + [k for k in kinds if k not in SPEC_KINDS]
    counts = [(p["decisions"], "judgments" if research else "decisions", "decisions"), (q["answered"], "questions confirmed", "done"),
              (q["total"] - q["answered"], "not confirmed", "open"), (q["blocking"], "blocking", "failed")]
    return [*b.flowed([b.rich(b.strong(p["feature"])), b.chip(p["stage"], look.STAGE.get(p["stage"], "apricot")),
                       *([Text("pages out of date", style=b.TONE["crayon"])] if p.get("stale") else [])], width), *local,
            *b.flowed([_document(k, k, kinds[k]["lines"] if k in kinds else None, states.get(k), kinds.get(k, {}).get("stale")) for k in order], width),
            *b.flowed([b.chip(f"{fmt.n(count)} {word}", look.CHIP[stands], 14) for count, word, stands in counts if count or (count == 0 and stands == "decisions")], width),
            *b.Stretch("tasks", t["total"], [(t["done"], "done", "done"), (t["doing"], "doing", "in progress"),
                       (t["total"] - t["done"] - t["doing"] - t["unmarked"], "", "to do"), (t["unmarked"], "", "without a mark")], t["unmarked"]).lines(width),
            *b.Stretch("tests", c["total"], [(c["passed"], "done", "passed"), (c["failed"], "failed", "failed"),
                       (c["total"] - c["passed"] - c["failed"] - c["unmarked"], "", "not run"), (c["unmarked"], "", "without a result")], c["unmarked"]).lines(width)]


ASKED = {"running": look.STATE["working"], "failed": look.PROGRESS["failed"], "done": look.STATE["ready"]}


def asked(s: dict, open_: bool, now: float) -> tuple:
    """The models the session asked with `ww ask`: a line for each that has one, and the last line, which counts the others
    (walter-worker-swarm PRD-BG). `card` in asks.py says which they are."""
    def state(a):
        if a["state"] == "running":
            return fmt.age(now - a["started"])
        return "failed" + (f": {a['reason']}" if a["reason"] else "") if a["state"] == "failed" else "done" + ("" if a["seconds"] is None else f" in {fmt.age(a['seconds'])}")

    lines = s["asks"]["open" if open_ else "folded"]
    return tuple((a["tool"], a["model"], a["role"], a["state"], state(a)) for a in lines["own"]), lines["last"]


def asked_line(tool: str, model: str, role: str, state: str, says: str, width: int) -> Text:
    """The state is never cut: first the model gives way, then the role, then the tool."""
    says, names = b.cut(says, width), [tool, model, role]

    def before() -> str:
        return "".join(part + " · " for part in (" ".join(filter(None, names[:2])), names[2]) if part)
    for n in (1, 2, 0):
        if (over := cell_len(before() + says) - width) > 0:
            room = cell_len(names[n]) - over
            names[n] = b.cut(names[n], room) if room > 0 else ""
    return Text.assemble((before(), b.INK2), (says, b.TONE[ASKED[state]]))


class Asked(b.Drawn):
    """The lines of the asked models. They stand in a part of their own, because the time of a running one changes each second."""

    def __init__(self, own: tuple, last: str):
        self.own, self.last = own, last

    def lines(self, width):
        out = [asked_line(*one, width) for one in self.own]
        if self.last:
            out.append(Text(b.cut(self.last, width), style=b.INK3))
        return [b.safe(line) for line in out]


class Part(b.Drawn):
    """One part of a face."""

    def __init__(self, lines):
        self.lines = lines


class Face(b.Drawn):
    """The text of a card, drawn to the width it has."""

    def __init__(self, s: dict, sessions: list[dict], open_: bool, now: float | None = None):
        self.s, self.sessions, self.open, self.now = s, sessions, open_, time.time() if now is None else now

    def lines(self, width):
        return [*self.upper(width), *Asked(*asked(self.s, self.open, self.now)).lines(width), *self.lower(width)]

    def upper(self, width):
        s = self.s
        # The same order on every card (ui PRD-I): the tab, which stands in the border, the project, the
        # session, what was said last, and then what its status line shows. The first line begins after the figure.
        out = b.flowed([Text.assemble(" " * (motion.WIDE + 1) if s["state"] in motion.FIGURES else "", b.project_name(s["place"] or "no project"))], width)

        def said(who, text, color, most, room=width):
            text = Text.assemble((who + ": ", f"bold {color}"), (" ".join(text.split()), color))
            rows = text.wrap(b.CONSOLE, room)
            if len(rows) > most:
                rows = rows[:most]
                rows[-1].truncate(room - 1)
                rows[-1].append("…", color)
            return rows

        def box(side, who, text, most):
            """One side of the talk on its own ground: Claude's at the left, the user's at the right, each with its bar at that edge (DSGN-EC)."""
            words, ground, bar = (b.TONE[color] for color in look.SIDE[side])
            rows = said(who, text, words, most, width - max(2, width // 10) - 3)  # a tenth stays free; the bar and a space on both sides take 3
            wide = max(row.cell_len for row in rows)
            for row in rows:
                row = Text.assemble(" ", row, " " * (wide - row.cell_len + 1), style="italic" if side == "you" else "")
                if side == "you":
                    row = Text.assemble(row, ("▐", bar), style=f"on {ground}")
                    out.append(Text(" " * (width - row.cell_len)).append_text(row))
                else:
                    out.append(Text.assemble(("▌", bar), row, style=f"on {ground}"))

        marks = [Text(called(s), style=f"bold {b.INK}")]
        if s["lead"]:
            mates = sum(1 for m in self.sessions if m["lead_session"] == s["id"] and m["state"] != "ended")
            marks.append(b.chip(f"lead · {fmt.many(mates, 'teammate')}", "lilac"))
        elif s["team"]:
            lead = next((m for m in self.sessions if m["id"] == s["lead_session"]), None)
            marks.append(b.chip(f"teammate {s['agent_name'] or '?'} of {called(lead) if lead else s['team']}", "lilac"))
        elif s.get("agent") in AGENTS:
            marks.append(b.chip(AGENTS[s["agent"]], pages.AGENT[s["agent"]]))
        out += b.flowed(marks, width)
        you = (("you", "you", s["prompt"], 6 if self.open else 2),) if s["prompt"] else ()
        claude = (("claude", AGENTS.get(s.get("agent"), "Claude").lower(), plain(s["reply"]), 30 if self.open or s["question"] else 3),) if s["reply"] else ()
        for n, side in enumerate((*claude, *you) if s["state"] == "working" else (*you, *claude)):  # who spoke last stands last
            if n:
                out.append(Text("─" * width, style=b.LINE))
            box(*side)
        if s["task"]:
            out += said("task", s["task"], b.INK2, 1)
        if s["background"]:
            out.append(Text("a program still runs in the background", style=b.INK3))
        elif s["state"] in ("working", "waiting") and not s["question"]:
            doing = (Text.assemble((s["tool"], "bold"), " ", s["detail"] or "", style=b.INK2) if s["tool"]
                     else Text(s["waiting_for"] or "your answer" if s["state"] == "waiting" else "thinking" if s["last"] else "", style=b.INK3))
            doing.truncate(width, overflow="ellipsis")
            out.append(doing)
        return [b.safe(line) for line in out]

    def lower(self, width):
        s = self.s
        out = [Text(), *spec_lines(s, width), Text()] if self.open else []
        lines = status_items(s)
        for line in lines if self.open else lines[:1]:
            out += b.flowed(line, width)
        return [b.safe(line) for line in out]


class Moved(ModalScreen):
    """The line someone types in is gone, because the session moved on. What is typed next must not run as keys."""
    BINDINGS = [Binding("enter,escape", "leave", "Go on")]

    def __init__(self, name: str, text: str):
        super().__init__()
        self.about, self.text = name, text

    def compose(self) -> ComposeResult:
        kept = b.rich("\n\nNot sent, and kept: ", b.strong(self.text), "\nIn the next line of this session, ↑ takes it back.") if self.text else None
        with Vertical():
            yield Static(b.rich(b.strong(self.about), " has moved on from the question you were answering.", kept, b.dim("\n\nEnter goes on.")))

    def action_leave(self) -> None:
        self.dismiss()


async def deliver(app, sid: str, project: str, kept: dict, mark: str, key: str | None, text: str | None) -> None:
    """One answer, to the question it was given for: `mark` names it, and any other is refused (DSGN-DH).

    It belongs to the app and not to the card, so that its outcome is told even
    when the board is made anew or left meanwhile.
    """
    try:
        status, stopped = await asyncio.to_thread(live.answer, sid, mark, key, text)
    except Exception as e:
        status, stopped = 500, f"It is not known whether the answer arrived: {e}"
    kept["sending"] = False
    if status == 200 and text and "\n" not in text:
        app.known.prompts.insert(0, (text, project))
    draft = kept.get("draft")
    if status == 200 and text is not None and draft and draft == {"mark": mark, "text": text}:
        kept["draft"] = None
    for card in app.screen_stack[0].query(Card):
        if card.s["id"] == sid:
            card.sent(status, stopped, text)
    app.say("Sent." if status == 200 else stopped, bad=status != 200)


class Card(Vertical, can_focus=True):
    BINDINGS = [Binding("down,j", "beside(0, 1)", show=False), Binding("up,k", "beside(0, -1)", show=False),
                Binding("right", "beside(1, 0)", show=False), Binding("left", "beside(-1, 0)", show=False), Binding("enter,space", "fold", "Open or fold"), Binding("d", "documents", "Documents"), Binding("o", "timeline", "Prompts and timeline")]

    def __init__(self, s: dict, sessions: list[dict], now: float, kept: dict):
        super().__init__(classes="card")
        self.s, self.sessions, self.now, self.kept = s, sessions, now, kept
        self.drawn = self.asked = self.above = self.below = self.models = None
        self.beat = 0

    def compose(self) -> ComposeResult:
        yield Static(classes="face")
        yield Static(classes="face asked")
        yield Static(classes="face lower")
        yield motion.Figure()
        yield Vertical(classes="ask")

    def on_mount(self) -> None:
        self.show(self.s, self.sessions, self.now)

    def show(self, s: dict, sessions: list[dict], now: float) -> None:
        self.s, self.sessions, self.now = s, sessions, now
        if gone(self):
            return
        self.step(self.beat)
        position = s.get("tmux_position")
        if (below := (s["state"], s["tmux"], position)) != self.below:
            self.below = below
            name, _, where = place(s["tmux"] or "", position).partition(" · ")
            self.border_subtitle = Content.assemble((f" {name} ", f"bold {b.TONE['tag-ink']} on {look.tag(name)}"), (f" · {where} " if where else "", b.TONE["bark"])) if name else ""
            self.edge()
        self.set_class(s["state"] == "ended", "closed")
        self.set_class(bool(s["team"]) and not s["lead"], "teammate")
        sign = (repr({k: v for k, v in s.items() if k not in ("since", "ask", "active_min", "asks")}), self.kept.get("open"), sum(m["state"] != "ended" for m in sessions if m["lead_session"] == s["id"]))
        if sign != self.drawn:
            self.drawn = sign
            face = Face(s, sessions, bool(self.kept.get("open")))
            self.query_one(".face", Static).update(Part(face.upper))
            self.query_one(".lower", Static).update(Part(face.lower))
        models = asked(s, bool(self.kept.get("open")), now)
        if models != self.models:
            part = self.query_one(".asked", Static)
            part.display = any(models)
            part.update(Asked(*models), layout=not self.models or [len(self.models[0]), bool(self.models[1])] != [len(models[0]), bool(models[1])])
            self.models = models
        ask = s["ask"]
        mark = ask["mark"] if ask else ""
        if mark != self.asked:
            self.asked = mark
            self.ask()
        elif ask:
            self.hint()  # a suggestion can come later than its question, under the hands of someone typing

    def edge(self) -> None:
        """The border has the color of the state. The chosen card has a thick one, in the color of the key under the cursor."""
        hue, chosen = look.STATE.get(self.s["state"], "ink-3"), self.has_focus_within
        if chosen:
            self.kept["chosen"] = time.monotonic()
        self.styles.border = ("heavy", look.PALETTE["key-cursor"]) if chosen else ("round", b.LINE if hue == "ink-3" else b.TONE[hue])

    @on(events.DescendantFocus)
    @on(events.DescendantBlur)
    def _chosen(self) -> None:
        self.edge()

    def on_focus(self) -> None:
        self.edge()

    def on_blur(self) -> None:
        self.edge()

    def on_resize(self) -> None:
        self.step(self.beat)  # how much of the tab's name fits

    def step(self, beat: int) -> None:
        """The line above the card, with the clock and the sign, and the figure, as they are at this beat."""
        self.beat, s = beat, self.s
        hue, dark = look.STATE.get(s["state"], "ink-3"), motion.dark(s["state"], beat)
        age = f" {fmt.age(self.now - s['since'])} " if s["since"] else ""
        above = (s["tab"], s["state"], s["ready_for"], age, dark, self.size.width)
        if above != self.above:
            self.above = above
            state = f" {LABEL.get(s['state'], s['state'])}{READY_FOR.get(s['ready_for'], '')} "
            tab = Text(fmt.harmless(f" {s['tab']} ") if s["tab"] else "")
            # The state is never cut: first the seconds give way, and then a tab's name that is still too long.
            if self.size:  # not laid out yet: it has no width
                room = self.size.width - 2 - len(state)
                if tab.cell_len + len(age) > room:
                    age = f" {age.split()[0]} " if age else ""
                tab.truncate(max(5, room - len(age)), overflow="ellipsis")
            title = Content.assemble((tab.plain, f"bold {b.INK}"), (state, f"bold {b.TONE[hue]} on {look.tint(hue, 16)}"), (age, b.TONE[hue]))
            motion.write_title(self, title.stylize(dark, len(tab) + 1, len(tab) + 2) if dark else title)
        self.query_one(motion.Figure).show(s["state"], beat)

    def picture(self) -> list:
        """What a flight shows of the card."""
        figure = motion.Figure()
        figure.show(self.s["state"], self.beat)
        return [Static(Face(self.s, self.sessions, False, self.now), classes="face"), figure]

    def new(self) -> bool:
        return time.monotonic() < self.kept.get("until", 0)

    def settled(self) -> None:
        if not self.new() and not self.kept.get("sending"):
            for control in (*self.query(Button), *self.query(Input)):
                control.disabled = False
            self.tell(self.closed())

    def closed(self) -> str:
        """Why this question takes no answer here."""
        flag = (self.s["ask"] or {}).get("flag")
        return f"answer in the terminal: {flag}" if flag else ""

    def hint(self) -> None:
        ask, draft = self.s["ask"], self.kept.get("draft")
        for line in self.query(Line):
            if ask and line.mark == ask["mark"]:
                if ask["kind"] == "prompt" and ask.get("suggestion"):
                    hint, how = f"{ask['suggestion']}  (→ or Tab takes it)", ""
                else:
                    who = "Codex" if self.s.get("agent") == "codex" else "Claude"
                    hint = {"permission": f"No, and tell {who} what to do instead", "prompt": "Send a prompt"}.get(ask["kind"], "Type an answer")
                    how = "  (→ or Tab takes the dim rest)"
                line.placeholder = hint + (f"; ↑ takes: {draft['text']}" if draft and draft["mark"] != line.mark else how)

    def interrupted(self) -> None:
        """Someone was typing in this card, and the line goes away."""
        self.focus(scroll_visible=False)
        self.app.push_screen(Moved(called(self.s), (self.kept.get("draft") or {}).get("text", "")))

    @work(exclusive=True, group="ask")
    @while_shown
    async def ask(self) -> None:
        """What the session waits on, with the answers to send. Each control holds the mark of its question."""
        box, ask = self.query_one(".ask"), self.s["ask"]
        lines, mark, draft = self.query(Input), ask["mark"] if ask else None, self.kept.get("draft") or {}
        typing = any(i.has_focus for i in lines) or self.kept.pop("typing", False)
        if typing and lines and lines.first().mark != mark:
            self.interrupted()
            typing = False
        if ask:
            if ask["kind"] == "permission" and self.kept.get("asked", mark) != mark:
                self.kept["until"] = time.monotonic() + NEW_PROMPT_S  # an answer meant for the question before it must not land here
            self.kept["asked"] = mark
        await box.remove_children()
        if not ask:
            return
        made = []
        # A terminal may draw words written from right to left in the other order; no program can tell which ones do.
        # Such a command is answered on the web page, where the order is kept.
        page = bool(ask.get("command") and answers.turned_round(ask["command"]))
        if ask["kind"] not in ("text", "prompt"):
            made.append(Static(b.rich(b.chip(ask["kind"], "crayon", 18), " ", (plain(ask["question"]), b.INK2))))
        if ask.get("command") and not page:  # whole: what is allowed here has been shown (walter-worker-swarm DSGN-N)
            made.append(Static(Text(ask["command"], style=b.INK), classes="raw command"))
        for a in ask["answers"] if not page else []:
            button = Button(Content(harmless(f"{'★ ' if a['recommended'] else ''}{a['key']}. {plain(a['label'])}")), name=a["key"], compact=True,
                            classes="answer" + (" recommended" if a["recommended"] else ""))
            button.tooltip = Content(a["hint"]) if a.get("hint") else None
            button.mark = mark
            made.append(button)
        if ask["free"] is not None and not page:
            line = Line(draft["text"] if draft.get("mark") == mark else "", max_length=live.answers.TEXT_LIMIT,
                        suggester=PromptHints(self.app.known, self.s["project"] or "", lambda: (self.s["ask"] or {}).get("suggestion"),
                                              self.s.get("agent")))
            line.mark = mark
            made.append(line)
        for control in made:
            control.disabled = bool(self.kept.get("sending")) or self.new()
        said = "answer on the web page" if page else "This is a new prompt." if self.new() else self.closed()
        mounted = box.mount_all([*made, Static(words_dim(said), classes="said")])
        if self.new():
            self.set_timer(self.kept["until"] - time.monotonic() + 0.05, self.settled)
        self.hint()
        await mounted
        if typing and (line := box.query(Input)):
            self.screen.set_focus(line.first())

    @on(Input.Changed)
    def _typed(self, event: Input.Changed) -> None:
        event.stop()
        mark, draft = event.input.mark, self.kept.get("draft") or {}
        if event.value:
            self.kept["draft"] = {"mark": mark, "text": event.value}
        elif draft.get("mark") == mark:
            self.kept["draft"] = None

    def on_key(self, event: events.Key) -> None:
        line = self.app.focused
        if event.key == "right" and isinstance(line, Input) and not line.value and (self.s["ask"] or {}).get("suggestion"):
            event.stop()
            event.prevent_default()
            line.value = self.s["ask"]["suggestion"]
            line.cursor_position = len(line.value)
        elif event.key == "up" and isinstance(line, Input) and not line.value and self.kept.get("draft"):
            event.stop()
            event.prevent_default()
            line.value = self.kept["draft"]["text"]
            line.cursor_position = len(line.value)
        elif event.key == "escape" and line is not self:
            event.stop()
            self.focus()

    @on(Input.Submitted)
    def _sent(self, event: Input.Submitted) -> None:
        event.stop()
        if event.value.strip():
            self.send(event.input.mark, None, event.value)

    @on(Button.Pressed)
    def _pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.send(event.button.mark, event.button.name, None)

    def send(self, mark: str, key: str | None, text: str | None) -> None:
        if self.kept.get("sending") or self.new():
            return
        self.kept["sending"] = True
        self.focus(scroll_visible=False)
        for control in (*self.query(Button), *self.query(Input)):
            control.disabled = True
        self.tell("sending…")
        self.app.run_worker(deliver(self.app, self.s["id"], self.s["project"] or "", self.kept, mark, key, text))

    def tell(self, text: str) -> None:
        for said in self.query(".ask .said").results(Static):
            said.update(words_dim(text))

    def sent(self, status: int, stopped: str, text: str | None) -> None:
        for control in (*self.query(Button), *self.query(Input)):
            control.disabled = self.new()
            if status == 200 and isinstance(control, Input) and control.value == text:
                control.value = ""
        self.tell("sent" if status == 200 else stopped)
        draft = self.kept.get("draft") or {}
        for line in self.query(Line):
            if status != 200 and text is not None and self.has_focus and line.mark == draft.get("mark") and not line.disabled:
                self.screen.set_focus(line, scroll_visible=False)  # send() took the keys to the card, where a letter is a command

    def action_fold(self) -> None:
        self.kept["open"] = not self.kept.get("open")
        self.show(self.s, self.sessions, self.now)

    def on_click(self, event: events.Click) -> None:
        if event.widget is self or (event.widget and event.widget.has_class("face")):
            self.action_fold()

    def action_beside(self, x: int, y: int) -> None:
        """An arrow key leads to the nearest card on that side. Left of the first card stand the pages, above it the views."""
        if x and self.screen.focused is not self:  # has_focus is late when the keys come fast
            raise SkipAction  # in a line or on an answer, left and right have a meaning of their own
        me, by_state = self.region, self.app.live_by_state
        there = {}
        for card in self.screen.query(Card):
            at = card.region
            row, column = at.y < me.bottom and me.y < at.bottom, at.x < me.right and me.x < at.right
            # By project a row is not left sideways, and by state a column not up or down.
            if (not column and (row or by_state)) if x else (not row and (column or not by_state)):
                along, across = (at.x - me.x) * x + (at.y - me.y) * y, abs((at.x - me.x) * y) + abs((at.y - me.y) * x)
                if along > 0:
                    there[card] = along, across
        if there:
            least = min(along for along, _ in there.values()) + 2 * abs(x)  # a teammate stands a step in, in the same column
            # At once: focus() waits in a queue, and the next press may come before its turn.
            self.screen.set_focus(min((card for card, (along, _) in there.items() if along <= least), key=lambda card: there[card][1]))
        elif y < 0:
            self.screen.set_focus(self.screen.query("#views Button").first())
        elif x:
            raise SkipAction

    def action_timeline(self) -> None:
        self.app.open(called(self.s), lambda: pages.session(self.app.source, self.s))

    def action_documents(self) -> None:
        # The checkout of the feature, which is not always the one the session was started in.
        checkout = Path(at) if (at := (self.s["rules"] or {}).get("folder") or self.s["checkout"]) else None
        folder = (self.s["spec"] or {}).get("path")
        if not checkout:
            return self.app.say("The session runs in no checkout.", bad=True)

        def made() -> list:
            rules = [{"name": name, "path": checkout / name} for name in
                     (project_files.SHARED, project_files.OLD_SHARED, *project_files.PRIVATE_NAMES) if (checkout / name).is_file()]
            return [b.Head(self.s["project"] or checkout.name, str(checkout)),
                    *([b.Table([b.Col("name", "Rules", grow=1)], rules, expand=lambda r: pages.document(r["path"]), title=lambda r: r["name"])] if rules else []),
                    b.Docs([b.DocRoot("", checkout, Path(folder))]) if folder and Path(folder).is_dir() else b.Note("The session works on no feature with documents.")]
        self.app.open("Documents of " + called(self.s), made)


def words_dim(text: str) -> Text:
    return Text(text, style=b.INK3)


class Board(Vertical):
    """Asks for the states every three seconds and moves the clocks every second."""

    DEFAULT_CSS = "Board { layers: default flight; } Card { layers: default figure; }"
    BINDINGS = [Binding("down", "cards", show=False), Binding("right", "view(1)", show=False), Binding("left", "view(-1)", show=False)]

    def __init__(self, ask=None):
        super().__init__(id="board")
        self.ask = ask  # gives the sessions; None: those that run now
        self.data: dict = {"now": 0, "sessions": []}
        self.ahead, self.ticks, self.scripts, self.by_state = 0.0, 0, False, False
        self.laid = None
        self.asking, self.drawing = False, asyncio.Lock()

    def compose(self) -> ComposeResult:
        with Horizontal(classes="act-row", id="views"):
            yield Button("● By project", name="project", compact=True)
            yield Button("By state", name="state", compact=True)
            yield Button("", name="scripts", compact=True, id="scripts")
        yield Static("Loading…", id="none", classes="note")
        yield Vertical(id="cards")

    def choice(self) -> Card | None:
        """The card that was chosen last, else the first."""
        return max(self.query(Card), key=lambda card: card.kept.get("chosen", 0), default=None)

    def action_cards(self) -> None:
        """From the views above into the cards."""
        if not self.query("#views Button:focus") or not self.query(Card):
            raise SkipAction
        self.screen.set_focus(self.query(Card).first())

    def action_view(self, by: int) -> None:
        """Along the views. Left of the first stand the pages."""
        views = [button for button in self.query("#views Button") if button.display]
        at = next((n for n, button in enumerate(views) if button.has_focus), None)
        if at is None or not 0 <= at + by < len(views):
            raise SkipAction
        self.screen.set_focus(views[at + by])

    def on_mount(self) -> None:
        self.by_state, self.kept = self.app.live_by_state, self.app.live_kept
        self.set_interval(1, self.tick)
        self.beat, self.pulse = 0, self.set_interval(motion.BEAT_S, self.step, pause=True)
        self.load()

    def tick(self) -> None:
        if gone(self):
            return
        self.ticks += 1
        if motion.moves(self.app) and any(motion.in_sight(card) for card in self.query(Card)):
            self.pulse.resume()
        if self.ticks % POLL_S == 0:
            self.load()
        elif self.data["now"] and not self.drawing.locked():  # a card that is being made has nothing to show it in yet
            for card in self.query(Card):
                card.show(card.s, card.sessions, time.time() - self.ahead)

    def step(self) -> None:
        """One beat of the signs and the figures. It stops when no card is in sight; `tick` starts it again."""
        if gone(self) or self.drawing.locked():
            return
        cards = [card for card in self.query(Card) if motion.in_sight(card)]
        if not cards:
            return self.pulse.pause()
        self.beat += 1
        for card in cards:
            card.step(self.beat)

    @work(group="live")
    @while_shown
    async def load(self) -> None:
        if self.asking:
            return  # a slow machine: the answer that is on its way is awaited, not asked for again
        self.asking = True
        try:
            data = clean(await asyncio.to_thread(self.ask or live.live_sessions))
        except Exception:
            return  # keep the last states; the next try may get through
        finally:
            self.asking = False
        for s in data["sessions"]:
            if s["name"]:
                self.app.live_names[s["id"]] = s["name"]
            else:
                s["name"] = self.app.live_names.get(s["id"])
        self.data, self.ahead = data, time.time() - data["now"]
        await self.draw()

    @on(Button.Pressed, "#views Button")
    def _view(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.name == "scripts":
            self.scripts = not self.scripts
        else:
            self.by_state = self.app.live_by_state = event.button.name == "state"
        self.run_worker(self.draw())

    @while_shown
    async def draw(self) -> None:
        async with self.drawing:  # one at a time: a view chosen while the board is laid waits for it
            await self._draw(self.by_state)

    async def _draw(self, by_state: bool) -> None:
        now, sessions = time.time() - self.ahead, self.data["sessions"]
        shown, ran = groups(sessions, now, by_state, self.scripts)
        flat = [s for *_, cards in shown for s in cards]
        for button in self.query("#views Button").results(Button):
            if button.name == "scripts":
                button.display = bool(ran)
                button.label = Content(f"{'Hide' if self.scripts else 'Show'} {fmt.many(ran, 'session')} a script runs")
            else:
                chosen = (button.name == "state") == by_state
                label = ("● " if chosen else "") + ("By state" if button.name == "state" else "By project")
                if str(button.label) != label:
                    button.label = label
                    button.refresh(layout=True)  # else the longer label is cut
        none = self.query_one("#none", Static)
        none.display = not flat
        none.update("No session is running.")
        self.app.waiting(sum(1 for s in flat if s["state"] == "waiting"))
        plan = (by_state, [(top, sub, [s["id"] for s in cards]) for top, sub, cards in shown])
        cards = {card.s["id"]: card for card in self.query(Card)}
        # A card in use holds the board as it is: neither an open card nor a line being typed moves away under the hand.
        inside = next((c for c in cards.values() if c.has_focus_within and (self.kept.get(c.s["id"], {}).get("open") or c.query("Input:focus"))), None)
        same_view = self.laid and self.laid[0] == by_state
        ids = {s["id"] for s in flat}
        sending = any(card.kept.get("sending") for card in cards.values())  # what becomes of an answer is shown where it was given
        if plan == self.laid or (same_view and (sending or (inside and inside.s["id"] in ids))):
            for s in flat:
                if s["id"] in cards:
                    cards[s["id"]].show(s, sessions, now)
            self.titles(shown)
            return
        focus = next((sid for sid, c in cards.items() if c.has_focus_within), None)
        if focus and cards[focus].query("Input:focus"):
            if focus in ids:
                self.kept[focus]["typing"] = True
            else:
                cards[focus].interrupted()
        first, self.laid = self.laid is None, plan
        await self.lay(shown, sessions, now, by_state)
        if first and self.query(Card) and not self.has_focus_within and not self.app.screen.query("#nav:focus"):
            self.screen.set_focus(self.query(Card).first(), scroll_visible=False)  # at once, as Page.first does
        for card in self.query(Card):
            if card.s["id"] == focus and not card.has_focus_within:
                self.screen.set_focus(card, scroll_visible=False)

    def _group_title(self, top: str, sub: str, cards: list[dict], by_state: bool) -> Content:
        count = (f"  {len(cards)}", b.INK3)
        if by_state:
            return Content.assemble((top, f"bold {b.INK}"), count)
        branch = next((s["branch"] for s in cards if s["branch"]), "")
        return Content.assemble((harmless(Path(sub).name or "no folder"), b.TONE["clay"]), "  ", (harmless(branch), b.TONE["forest"]), count)

    def titles(self, shown) -> None:
        for box, (top, sub, cards) in zip(self.query(".checkout"), shown):
            box.border_title = self._group_title(top, sub, cards, self.laid[0])
        for line in self.query(".project-name").results(Static):
            line.update(self._project(line.name, shown))

    @staticmethod
    def _project(name: str, shown) -> Text:
        return b.rich(b.project_name(name), b.dim("  " + tally([s for top, _, cards in shown if top == name for s in cards])))

    async def lay(self, shown, sessions: list[dict], now: float, by_state: bool) -> None:
        def card(s: dict) -> Card:
            return Card(s, sessions, now, self.kept.setdefault(s["id"], {}))

        made, last = [], None
        for top, sub, cards in shown:
            if not by_state and top != last:
                made.append(Static(self._project(top, shown), classes="project-name", name=top))
                last = top
            holder = Vertical if by_state else CardGrid
            box = Vertical(holder(*[card(s) for s in cards], classes="cards"), classes="checkout")
            box.border_title = self._group_title(top, sub, cards, by_state)
            if by_state:
                box.styles.border_top = ("heavy", b.LINE if look.STATE[top] == "ink-3" else b.TONE[look.STATE[top]])
            made.append(box)
        area = self.query_one("#cards")
        stood = {flight.card.s["id"]: motion.place(flight, self) for flight in self.query(motion.Flight)}
        stood = {card.s["id"]: motion.place(card, self) for card in self.query(Card) if card.region} | stood
        with self.app.batch_update():
            await self.query(motion.Flight).remove()
            await area.remove_children()
            await area.mount_all([Horizontal(*made, id="columns")] if by_state else made)
            if stood and motion.moves(self.app) and motion.shown(self.screen):
                await self.fly(stood)

    async def fly(self, stood: dict[str, Offset]) -> None:
        """The cards that stand somewhere else than before glide there. One that is open or typed in does not."""
        cards = [card for card in self.query(Card) if card.s["id"] in stood]
        # What a card asks is a part of its height, and is put in by a worker of its own.
        await asyncio.gather(*(w.wait() for w in self.app.workers if w.group == "ask" and w.node in cards), return_exceptions=True)
        self.screen._refresh_layout()  # now, to know where the cards stand before they are seen there
        was = {card: stood[card.s["id"]] for card in cards if not card.kept.get("open") and not card.query("Input:focus")}
        await self.mount_all(motion.fly(self, was, Card.picture))
