"""What a page is made of, and the charts drawn with characters.

A page is a list of blocks. The pages (pages.py) only choose blocks and never
touch a widget; view.py turns blocks into widgets. The charts are Rich
renderables: each is told the width it has and draws itself to fit.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from rich.cells import cell_len, set_cell_size
from rich.console import Console, Group
from rich.text import Text

from .. import look
from . import fmt

# Every color, by its own name ("sky") and by the tone a page gives ("good"). They stand in look.py.
TONE = {**look.PALETTE, **{tone: look.PALETTE[color] for tone, color in look.TONE.items()}}
INK, INK2, INK3 = TONE["ink"], TONE["ink-2"], TONE["ink-3"]
LINE = TONE["line-strong"]


CONSOLE = Console(width=200, force_terminal=False)  # to wrap texts with


def tone(name: str | None) -> str:
    return TONE.get(name or "plain", INK3)


def rich(*parts) -> Text:
    """One text from plain strings, texts, and (string, style) pairs. Nothing in a string is read as markup."""
    out = Text(style=INK)
    for part in parts:
        if part is None:
            continue
        if isinstance(part, tuple):
            out.append(str(part[0]), style=part[1])
        else:
            out.append(part if isinstance(part, Text) else str(part))
    return safe(out)


def safe(text: Text) -> Text:
    """Every text on its way to the screen: none can steer the terminal. The length, and so the colors, stay."""
    plain = fmt.harmless(text.plain)
    if plain != text.plain:
        text.plain = plain
    return text


def strong(text) -> tuple[str, str]:
    return (str(text), "bold")


def dim(text) -> tuple[str, str]:
    return (str(text), INK3)


def pill(text, color: str | None = None) -> Text:
    return Text(str(text), style=f"bold {tone(color)}" if color else INK2)


def chip(text, color: str, share: float = 16) -> Text:
    """A word on a ground of its own color, as the web's labels are."""
    return Text(f" {text} ", style=f"bold {tone(color)} on {look.tint(look.TONE.get(color, color), share)}")


def project_name(name: str) -> Text:
    """A project's name. It stands on a ground of one color, so it is seen before the names of the sessions."""
    return Text(f" {name} ", style=f"bold {TONE['project-ink']} on {TONE['project']}")


def flowed(items: list[Text], width: int, gap: int = 2) -> list[Text]:
    """Items one after the other, in as many lines as they need. An item stays whole unless a line is too short for it."""
    lines: list[Text] = []
    for item in items:
        if lines and lines[-1].cell_len + gap + item.cell_len <= width:
            lines[-1].append(" " * gap).append_text(item)
        else:
            lines += [Text().append_text(line) for line in item.wrap(CONSOLE, width)]  # the color behind an item ends with it
    return lines


# ── Blocks ───────────────────────────────────────────────────────────────────

@dataclass
class Head:
    title: str
    lead: object = None


@dataclass
class Say:
    """A finding: one sentence with the number in it."""
    text: object
    tone: str = "plain"


@dataclass
class Note:
    text: object


@dataclass
class Sub:
    """A small heading inside a section."""
    text: str


@dataclass
class Raw:
    """Text shown as it is: a prompt, what a tool answered."""
    text: str


@dataclass
class Markdown:
    text: str


@dataclass
class Chart:
    draw: object  # a Rich renderable


@dataclass
class Section:
    title: str
    lead: object = None
    blocks: list = field(default_factory=list)


@dataclass
class Fold:
    title: str
    load: Callable[[], list]
    open: bool = False


@dataclass
class Col:
    key: str
    label: str
    render: Callable | None = None
    num: bool = False
    sort: Callable | None = None
    grow: int = 0      # its share of the room that is left; 0 takes what its text needs
    most: int = 28     # cells a column that does not grow may take
    spare: int = 0     # on a narrow screen the column with the highest number is left out first; 0 always stands


@dataclass
class Table:
    cols: list[Col]
    rows: list[dict]
    expand: Callable[[dict], list] | None = None
    title: Callable[[dict], str] | None = None  # the name of an opened row
    empty: str = "Nothing recorded for this filter."
    fill: bool = False   # it takes the rest of the page
    lines: int = 1       # lines of a row
    id: str | None = None
    states: dict | None = None  # session → its state now; followed while the table is shown


@dataclass
class Act:
    """A button. `run` works in a thread and returns what to say; `then` runs in the app afterwards."""
    label: str
    run: Callable[[], str] | None = None
    then: Callable | None = None
    danger: bool = False
    hint: str = ""
    again: str = ""  # what is made anew afterwards: "here", the screen the button is on, or "below", after closing that screen
    slow: bool = False  # waits for a model; quitting does not wait for it


@dataclass
class SwitchedOn:
    on: int
    of: int


@dataclass
class Live:
    """The board of the running sessions. `ask` gives them; the sample page has its own."""
    ask: Callable[[], dict] | None = None


@dataclass
class Own:
    """A widget the page makes by itself."""
    make: Callable


@dataclass
class Acts:
    acts: list[Act]


@dataclass
class Switches:
    """Rows with a switch: `rows` of (on, text, notes, set) where set(bool) returns what to say."""
    rows: list[tuple]


@dataclass
class Drawing:
    """A diagram drawn with characters. It keeps its width, and is moved sideways when the screen is narrower."""
    text: str


@dataclass
class DocRoot:
    """A folder of documents in a checkout, as a tree to open."""
    name: str
    checkout: Path
    folder: Path
    about: object = None


@dataclass
class Docs:
    roots: list[DocRoot]  # one without a name has no line of its own


@dataclass
class Files:
    root: dict


@dataclass
class SearchBar:
    value: str = ""


@dataclass
class Lessons:
    store: dict | None
    own: dict


@dataclass
class Settings:
    """The settings, with a line for words and a choice above them. `data` is the answer of /api/v2/settings, `ask` the way to it."""
    data: dict
    ask: Callable


# ── Charts ───────────────────────────────────────────────────────────────────

BLOCKS = " ▁▂▃▄▅▆▇█"
PARTS = " ▏▎▍▌▋▊▉█"


def cut(text: str, width: int) -> str:
    """At most `width` cells of a text, with a mark when something is left out."""
    return text if cell_len(text) <= width else set_cell_size(text, max(0, width - 1)).rstrip() + "…"


def bar(value, top, width: int, color: str) -> Text:
    eighths = 0 if not value or top <= 0 else max(1, round(min(1, value / top) * width * 8))
    whole, part = divmod(eighths, 8)
    text = "█" * whole + (PARTS[part] if part else "")
    return Text(text.ljust(width), style=f"{color} on {look.tint('sky', 9, 'ocean-800')}" if width else "")


def spark(values, color: str = "accent") -> Text:
    top = max([*values, 1])
    return Text("".join(BLOCKS[1 + round(v / top * 7)] if v else "▁" for v in values), style=tone(color))


def meter(value, top, label: str, color: str = "accent", width: int = 8) -> Text:
    return Text.assemble((label + " ", INK), bar(value, top, width, tone(color)))


class Drawn:
    """A chart: subclasses give the lines for a width."""

    def lines(self, width: int) -> list[Text]:
        raise NotImplementedError

    def __rich_console__(self, console, options):
        yield Group(*self.lines(max(10, options.max_width)))


class Bars(Drawn):
    """Horizontal bars. items: (label, value, tone, sub)."""

    def __init__(self, items, format=fmt.n, wide: bool = False):
        self.items, self.format, self.wide = [(*i, None, None)[:4] for i in items], format, wide

    def lines(self, width):
        if not self.items:
            return [Text("Nothing recorded for this filter.", style=INK3)]
        values = [self.format(v) + (f" {sub}" if sub else "") for _, v, _, sub in self.items]
        right = min(max(cell_len(v) for v in values), width // 3)
        left = min(max(cell_len(str(i[0])) for i in self.items), width * (6 if self.wide else 4) // 10)
        room = max(4, width - left - right - 3)
        top = max([i[1] or 0 for i in self.items] + [1])
        return [Text.assemble((set_cell_size(cut(str(label), left), left), INK2), " ", bar(v, top, room, tone(color or "accent")),
                              " ", (cut(said, right), INK)) for (label, v, color, _), said in zip(self.items, values)]


class Columns(Drawn):
    """Columns over time. series: (x, [(value, tone, name)])."""

    def __init__(self, series, height: int = 6, format=fmt.n):
        self.series, self.height, self.format = series, height, format

    def lines(self, width):
        totals = [sum(p[0] or 0 for p in parts) for _, parts in self.series]
        top = max(totals, default=0)
        if not top:
            return [Text("Nothing recorded for this filter.", style=INK3)]
        series, totals = self.series[-width:], totals[-width:]
        wide = max(1, min(8, width // len(series)))
        gap = 1 if wide > 2 else 0
        out = [Text(f"Tallest bar: {self.format(top)}", style=INK3)]
        for row in range(self.height - 1, -1, -1):
            line = Text()
            for (_, parts), total in zip(series, totals):
                filled = total / top * self.height
                if total and filled < 0.125:
                    filled = 0.125
                here = min(1, filled - row)
                if here <= 0:
                    line.append(" " * wide)
                    continue
                # The part that covers the middle of what this cell shows gives its color; parts stand from the bottom.
                middle, below, color = (row + here / 2) / self.height * top, 0, "accent"
                for value, name, *_ in parts:
                    below += value or 0
                    if value:
                        color = name
                    if middle <= below:
                        break
                line.append(BLOCKS[max(1, round(here * 8))] * (wide - gap), style=tone(color))
                line.append(" " * gap)
            out.append(line)
        step = max(1, -(-7 // wide))
        axis = Text(style=INK3)
        for i in range(0, len(series), step):
            x = str(series[i][0])
            axis.append(set_cell_size(x[5:] if len(x) > 7 else x, wide * step)[:wide * step])
        axis.truncate(width)
        return [*out, axis]


class Heat(Drawn):
    """Weekday by hour, Monday first."""

    def __init__(self, cells):
        self.grid = [[0] * 24 for _ in range(7)]
        for c in cells:
            self.grid[c["dow"]][c["hour"]] = c["c"]

    def lines(self, width):
        top = max(max(r) for r in self.grid)
        wide = max(1, min(4, (width - 4) // 24))
        head = Text("    ", style=INK3)
        for hour in range(0, 24, 3):
            head.append(f"{hour:02}".ljust(wide * 3))
        out = [head]
        for d in (1, 2, 3, 4, 5, 6, 0):
            line = Text(["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][d] + " ", style=INK3)
            for v in self.grid[d]:
                level = 0 if not v else min(5, 1 + int(v / top * 4.999))
                line.append("■" + " " * (wide - 1) if wide < 3 else "■" * (wide - 1) + " ", style=TONE[look.HEAT[level]])
            out.append(line)
        return out


class Funnel(Drawn):
    def __init__(self, stages):
        self.stages = stages

    def lines(self, width):
        top = max([s["value"] or 0 for s in self.stages] + [1])
        room = max(4, width // 3)
        return [Text.assemble((fmt.n(s["value"]).rjust(9), f"bold {INK}"), "  ", bar(s["value"], top, room, tone("red" if s is self.stages[-1] else "accent")),
                              "  ", (cut(s["stage"], width - room - 13), INK2)) for s in self.stages]


class Ledger(Drawn):
    """Figures side by side. items: (label, value, sub, spark)."""

    def __init__(self, items):
        self.items = [(*i, None, None)[:4] for i in items]

    def lines(self, width):
        across = max(1, min(4, width // 26))
        wide = width // across - 2
        out = []
        for at in range(0, len(self.items), across):
            group = self.items[at:at + across]
            rows = [Text(), Text(), Text()]
            for label, value, sub, line in group:
                figure = rich((str(value), f"bold {INK}"), "  ", line)
                figure.truncate(wide, overflow="ellipsis")
                figure.pad_right(wide - figure.cell_len)
                for row, text in zip(rows, (Text(set_cell_size(cut(label, wide), wide), style=INK3), figure,
                                            Text(set_cell_size(cut(sub or "", wide), wide), style=INK3))):
                    row.append("▏", style=LINE).append(text).append(" ")
            out += rows if any(i[2] for i in group) else rows[:2]
            out.append(Text())
        return out[:-1]


class Stretch(Drawn):
    """How far a list of tasks or tests is, as one bar in several colors. parts: (count, how it stands, word); see look.PROGRESS."""

    def __init__(self, label, total, parts, unmarked: int = 0):
        self.label, self.total, self.unmarked = label, total, unmarked
        self.parts = [p for p in parts if p[0]]
        self.done = parts[0][0]

    def lines(self, width):
        if not self.total:
            return [rich(self.label, dim(" none"))]
        head = rich(strong(self.label), " ", "–" if self.unmarked == self.total else f"{self.done}/{self.total}")
        for count, stands, word in self.parts:
            head.append(f"  {count} {word}", style=TONE[look.PROGRESS.get(stands, look.PROGRESS[""])])
        line, used, room = Text(), 0, min(width, 60)
        seen = 0
        for count, stands, _ in self.parts:
            seen += count
            end = round(seen / self.total * room)
            line.append("━" * (end - used), style=TONE[look.PROGRESS_BAR.get(stands, look.PROGRESS_BAR[""])])
            used = end
        return [head, line]


def flow(edges, sub: dict[str, str] | None = None) -> Text | None:
    """What comes before what, one line for each name that others need."""
    if not edges:
        return None
    after: dict[str, list[str]] = {}
    for e in edges:
        after.setdefault(e["from"], []).append(e["to"])
    out = Text()
    for i, (name, needs) in enumerate(after.items()):
        out.append("\n" if i else "").append(name, style=f"bold {INK}")
        if sub and sub.get(name):
            out.append(f" ({sub[name]})", style=INK3)
        out.append("  ──▶  ", style=tone("accent")).append(", ".join(needs), style=INK2)
    return out


def circles(edges) -> str:
    """Names that need each other, from the arrows that close a circle (static/app/ui.js, `closing`)."""
    after: dict[str, list[str]] = {}
    for e in edges:
        after.setdefault(e["from"], []).append(e["to"])
    state: dict[str, str] = {}
    back = []
    for start in after:
        if start in state:
            continue
        state[start] = "open"
        path = [(start, iter(after[start]))]
        while path:
            name, rest = path[-1]
            to = next(rest, None)
            if to is None:
                state[name] = "done"
                path.pop()
            elif state.get(to) == "open":
                back.append(f"{name} and {to}")
            elif to not in state:
                state[to] = "open"
                path.append((to, iter(after.get(to, []))))
    return "; ".join(back)
