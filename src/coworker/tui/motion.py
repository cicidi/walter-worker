"""What moves in the terminal dashboard: the signs that blink, the figures, and the cards that glide (ui DSGN-F).

The web's are the live-* movements of static/app.css and `glide` in static/app/pages-core.js.
With TEXTUAL_ANIMATIONS=none, Textual's own setting, nothing here moves.
"""
from __future__ import annotations

import gc

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.content import Content
from textual.coordinate import Coordinate
from textual.errors import NoWidget
from textual.geometry import Offset, Region
from textual.reactive import reactive
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import DataTable

from .. import look
from . import blocks as b
from .gone import gone

BEAT_S = 0.5
GLIDE_S = 0.8
BLINK = {"working": 1, "waiting": 2}  # beats a sign is lit, and then dark: once a second, and once in two seconds
DARK = 30  # percent of its color that is left of a dark sign
# state → its pictures, and the beats each stays (web-dashboard PRD-DL). Of characters one cell wide, because
# emoji joined of several are drawn with another width in some terminals.
FIGURES = {
    "working": (("o-_/", "o=_/"), 1),          # someone types; at the right the computer, seen from the side
    "idle": (("o/¬ ", "o─┐ ", "o\\▖ "), 2),    # a farmer lifts the hoe and brings it down
    "waiting": ((" o/ ", " o| "), 1),          # a raised hand that waves
    "ready": (("\\o/ ", "(o) "), 2),           # someone makes OK, the arms round above the head
}
WIDE = 4  # cells of a figure


def moves(app) -> bool:
    return app.animation_level != "none"


def dark(state: str, beat: int) -> str | None:
    """The color of a state's sign while it is dark; None while it is lit."""
    return look.tint(look.STATE[state], DARK) if state in BLINK and beat // BLINK[state] % 2 else None


def shown(screen: Screen) -> bool:
    """Whether the screen can be seen: only translucent ones are above it. Textual's `is_current` holds for any that is one below."""
    stack = screen.app.screen_stack
    return screen in stack and all(above.styles.background.a < 1 for above in stack[stack.index(screen) + 1:])


def in_sight(widget: Widget) -> bool:
    try:
        return shown(widget.screen) and bool(widget.screen.find_widget(widget).visible_region)
    except NoWidget:
        return False


def write_title(widget: Widget, title: Content) -> None:
    """Writes the title of a border and paints that line only; `border_title` paints the whole widget."""
    widget._border_title = title.expand_tabs(4).split()[0]
    widget.refresh(Region(0, 0, widget.outer_size.width, 1).translate(-widget.content_offset))


class Figure(Widget):
    """The figure of a state. It lies over the blank cells with which the text of the card begins."""

    DEFAULT_CSS = f"Figure {{ layer: figure; width: {WIDE}; height: 1; }}"

    def __init__(self):
        super().__init__()
        self.now = Text()

    def show(self, state: str, beat: int) -> None:
        pictures, stays = FIGURES.get(state, (("",), 1))
        now = Text(pictures[beat // stays % len(pictures)], style=f"bold {b.TONE[look.STATE.get(state, 'ink-3')]}")
        self.display = state in FIGURES
        if now != self.now or now.style != self.now.style:
            self.now = now
            self.refresh()

    def render(self) -> Text:
        return self.now


class Flight(Vertical):
    """The picture of a card on its way. It goes to where the card stands now; the card is unseen until it is there."""

    DEFAULT_CSS = "Flight { layer: flight; position: absolute; padding: 0 1; }"
    way = reactive(0.0, repaint=False)  # from 0, where the card stood, to 1, where it stands
    aloft: set[Flight] = set()
    held = False  # whether the garbage collection was switched off here, and not by somebody else

    def __init__(self, card: Widget, start: Offset, inside: list[Widget]):
        super().__init__()
        self.card, self.start, self.inside = card, start, inside
        self._border_title, self._border_subtitle = card._border_title, card._border_subtitle
        self.styles.border, (self.styles.width, self.styles.height) = card.styles.border, card.region.size
        self.offset_to(start)
        card.styles.opacity = 0

    def compose(self) -> ComposeResult:
        yield from self.inside

    def on_mount(self) -> None:
        self.aloft.add(self)
        if gc.isenabled():  # a collection stops everything for 0.1 to 0.4 seconds, half of the way
            gc.disable()
            Flight.held = True
        self.set_timer(GLIDE_S + 1, self.land)  # whatever becomes of the animation
        self.call_after_refresh(self.set_off)  # painting a new board takes a while, and its time is not that of the flight

    def set_off(self) -> None:
        self.animate("way", 1.0, duration=GLIDE_S, easing="in_out_cubic", on_complete=self.land, level="basic")

    def on_unmount(self) -> None:
        self.card.styles.opacity = None  # however the flight ends, the card is seen again
        self.aloft.discard(self)
        if self.held and not self.aloft:
            gc.enable()
            Flight.held = False

    def offset_to(self, at: Offset) -> None:
        self.styles.offset = (at.x, at.y)

    def watch_way(self, way: float) -> None:
        if not gone(self) and not gone(self.card):
            if self.styles.background != self.card.styles.background:  # another one when the card has the keyboard
                self.styles.background = self.card.styles.background
                self.query("*").refresh()
            self.offset_to(self.start.blend(place(self.card, self.parent), way))

    def land(self) -> None:
        self.card.styles.opacity = None  # at once: the flight itself goes a moment later
        self.remove()


def place(card: Widget, board: Widget) -> Offset:
    """Where a card stands on its board, however far the page is scrolled."""
    return card.region.offset - board.region.offset


def fly(board: Widget, was: dict[Widget, Offset], inside) -> list[Flight]:
    """A flight for each card that stands somewhere else than it `was`, when its way is in sight. The longest way is on top."""
    view = board.screen.find_widget(board).visible_region.translate(-board.region.offset)
    ways = [(start.get_distance_to(to), card, start) for card, start in was.items()
            if (to := place(card, board)) != start and any(view.overlaps(Region(*at, *card.region.size)) for at in (start, to))]
    return [Flight(card, start, inside(card)) for _, card, start in sorted(ways, key=lambda way: way[0])]


class Signs(Widget):
    """Lets the signs blink in the table that follows `states`; it has no place of its own on the page."""

    DEFAULT_CSS = "Signs { display: none; }"

    def __init__(self, states: dict, label):
        super().__init__()
        self.states, self.label, self.beat = states, label, 0

    def on_mount(self) -> None:
        self.pulse = self.set_interval(BEAT_S, self.step, pause=not moves(self.app))

    def step(self) -> None:
        self.beat += 1
        if gone(self) or not shown(self.screen) or not any(state in BLINK for state in self.states.values()):
            return
        for table in self.screen.query(DataTable):
            if getattr(table, "spec", None) and table.spec.states is self.states:
                self.write(table)

    def write(self, table: DataTable) -> None:
        column = next((at for at, i in enumerate(table.widths) if table.spec.cols[i].key == "state"), None)
        if column is None:
            return
        top = int(table.scroll_y) // table.spec.lines
        for at, row in enumerate(table.order[top:top + table.size.height // table.spec.lines + 1], top):
            state = self.states.get(row.get("id"))
            if state in BLINK and self.beat % BLINK[state] == 0:
                table.update_cell_at(Coordinate(at, column), self.label(state, dark(state, self.beat)))
