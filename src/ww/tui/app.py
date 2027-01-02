"""`ww dashboard`: the shell of the terminal dashboard. The pages on the left, the filters above, the page itself."""
from __future__ import annotations

import asyncio
import os
import shutil
import subprocess

from rich.segment import Segment
from textual import events, on, work
from textual.actions import SkipAction
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.color import Color
from textual.containers import Horizontal, VerticalScroll
from textual.content import Content
from textual.screen import Screen
from textual.strip import Strip
from textual.style import Style
from textual.visual import Visual
from textual.widgets import Button, Checkbox, Footer, HelpPanel, Input, OptionList, Select, Static
from textual.widgets.option_list import Option

from .. import look
from . import blocks as b
from . import fmt, look_page, pages
from .fmt import harmless
from .gone import while_shown
from .hints import Known, SearchHints
from .source import Source
from .view import SEARCH_HINT, Line, widgets, words

# In the order of the web's left column: path, label, what makes it, whether the filters apply ("mine": only "Only mine"), its group.
PAGES = [("", "Overview", pages.overview, True, None), ("live", "Live", pages.running, False, "Session"), ("sessions", "Session history", pages.sessions, True, "Session"),
         ("memory", "Memory", pages.memory, "mine", "Analysis"), ("tools", "Tools and skills", pages.tools, True, "Analysis"),
         ("files", "Files", pages.files, True, "Analysis"), ("projects", "Projects", pages.projects, True, "Analysis"), ("rules", "Rules", pages.rules, False, "Analysis"),
         ("settings", "Settings", pages.settings_page, False, "Analysis"),
         ("health", "Data health", pages.health, "mine", "Analysis"),
         ("insights", "Insights", pages.insights, True, "Insight"), ("evolution", "Evolution", pages.evolution, "mine", "Insight"), ("spec", "Spec", pages.specs, False, "Documents")]
SAMPLE = ("look", "Look", look_page.look, False, None)  # every part in every state; it is not in the left column
NAMES = [p[0] or "overview" for p in (*PAGES, SAMPLE)]
MOVED = {"flags": "settings"}  # a page that another took in; its old name opens that one
RANGES = [("All time", 0), ("7 days", 7), ("30 days", 30), ("90 days", 90)]
REFRESH_S = 60
ALWAYS = {False: "This page always shows everything; the filters apply to the other pages.",
          "mine": "Every agent, model and project over all time: no other filter applies here."}


class Key(Visual):
    """A page in the left column. It stands out by a lit edge at the left and a dark one at the right; pressed in,
    it is three rows high and the light falls the other way (ui DSGN-E)."""

    GROUND, LIGHT, DARK, DOWN, NAME = (Color.parse(look.PALETTE[c]) for c in ("key", "key-light", "key-dark", "key-down", "crayon"))
    COLUMN, CURSOR = (Color.parse(look.PALETTE[c]) for c in ("ocean-900", "key-cursor"))  # the grounds app.tcss gives a line

    def __init__(self, label: str, pressed: bool = False):
        self.label, self.pressed = label, pressed

    def render_strips(self, width, height, style, options) -> list[Strip]:
        if self.pressed and style.background != self.CURSOR:
            style += Style(background=self.DOWN, foreground=self.NAME, bold=True)
        elif style.background == self.COLUMN:
            style += Style(background=self.GROUND)

        def row(*parts) -> Strip:
            return Strip([Segment(text, (style + Style(foreground=color) if color else style).rich_style) for text, color in parts], width)
        inner = width - 2
        name = f" {self.label}"[:inner].ljust(inner)
        if not self.pressed:
            return [row(("▌", self.LIGHT), (name, None), ("▐", self.DARK))]
        return [row(("▛" + "▀" * inner, self.DARK), ("▐", self.LIGHT)), row(("▌", self.DARK), (name, None), ("▐", self.LIGHT)), row(("▌", self.DARK), ("▄" * inner + "▟", self.LIGHT))]

    def get_optimal_width(self, rules, container_width) -> int:
        return len(self.label) + 3

    def get_height(self, rules, width) -> int:
        return 3 if self.pressed else 1


class Keys(OptionList):
    """The pages by group, a key for each: the left column, and its like on the sample page.
    The key of the open page is pressed in. The cursor is seen only while the column has the keyboard."""

    pressed: int | None = None

    def __init__(self, **how):
        options, group = [], None
        for path, label, *_, of in PAGES:
            if of != group:
                options.append(Option(Content.styled(of or "", f"bold {b.INK}"), disabled=True))
                group = of
            options.append(Option(Key(label), id="page-" + path))
        super().__init__(*options, **how)

    def press(self, path: str | None) -> None:
        """Presses the key of this page in, lets the one before come up, and puts the cursor there. None: the page has no key."""
        at = None if path is None else self.get_option_index("page-" + path)
        if at != self.pressed:
            for index, down in ((self.pressed, False), (at, True)):
                if index is not None:
                    self.replace_option_prompt_at_index(index, Key(self.get_option_at_index(index).prompt.label, down))
            self.pressed = at
        self.highlighted = at
        self.scroll_to_highlight()  # also when the cursor stood there already: the key has grown

    def on_resize(self) -> None:
        self.scroll_to_highlight()

    def on_blur(self) -> None:
        """The cursor goes back to the open page, so its key is in sight; not when only another window came to the front."""
        if self.app.app_focus:
            self.highlighted = self.pressed


def to_clipboard(text: str) -> bool:
    """Hands the text to the clipboard program of this machine and to tmux. Whether one of them took it."""
    tools = [["pbcopy"]] if shutil.which("pbcopy") else []
    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
        tools.append(["wl-copy"])
    elif os.environ.get("DISPLAY") and shutil.which("xclip"):
        tools.append(["xclip", "-selection", "clipboard"])
    if os.environ.get("TMUX") and shutil.which("tmux"):
        tools.append(["tmux", "load-buffer", "-w", "-"])  # -w hands it on to the terminal's clipboard too
    done = False
    for tool in tools:
        try:
            done |= subprocess.run(tool, input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            continue
    return done


class Page(VerticalScroll, can_focus=True):
    """Shows what a function returns, made in a thread while the page says that it loads. The arrows scroll it."""

    busy = False
    take = False  # whether the page takes the keys when it is made: not when they went elsewhere, or to a part of it, meanwhile

    @work(exclusive=True)
    @while_shown
    async def fill(self, make, quiet: bool = False, focus: bool = True, still=lambda: True, shown=lambda: None) -> None:
        """`quiet`: what is shown stays until the new is made, and stays for good when `make` gives None or `still` says no."""
        self.take = focus
        if not quiet:
            await self.remove_children()
            await self.mount(Static(words("Loading…", b.INK3), classes="note"))
        try:
            made = await asyncio.to_thread(make)
        except Exception as e:
            if quiet:
                return  # keep what is shown; the next try may get through
            made = [b.Head("This page could not load.", str(e)), b.Acts([b.Act("Try again", then=lambda app: app.action_reload())])]
        if quiet and (made is None or not still()):
            return
        at = self.scroll_offset
        with self.app.batch_update():
            await self.remove_children()
            await self.mount_all(widgets(made))
        self.busy = False
        shown()
        if quiet:
            self.scroll_to(*at, animate=False)
        elif self.take and not self.app.searching and not (self.screen.focused and self in self.screen.focused.ancestors):
            self.first()

    def first(self) -> None:
        self.scroll_home(animate=False)
        self.enter()

    def enter(self) -> None:
        """The table or the tree that fills the page takes the keys, or a card; on a page to read, the page itself does."""
        if not self.choose():
            # At once: focus() waits in a queue, and the keys may have gone elsewhere when its turn comes.
            self.screen.set_focus(self.query(".fill").first() if self.query(".fill") else self, scroll_visible=False)

    def choose(self) -> bool:
        """The card that was chosen last takes the keys, else the first one. False on a page without cards."""
        card = next((board.choice() for board in self.query("Board")), None)
        if card:
            self.screen.set_focus(card)
        return bool(card)

    def action_scroll_down(self) -> None:
        if not (self.has_focus and self.choose()):  # a click beside the cards gives the keys to the page
            super().action_scroll_down()

    def action_scroll_up(self) -> None:
        if not (self.has_focus and self.choose()):
            super().action_scroll_up()


class Foot(Footer):
    """Textual's own keeps every key it ever showed, until its `compact` is set."""

    def compose(self) -> ComposeResult:
        self.mutate_reactive(Footer.compact)
        yield from super().compose()


class Detail(Screen):
    """An opened row. What opens from it stands on top, and Escape goes back one step."""

    BINDINGS = [Binding("escape,backspace,left", "leave", "Back"), Binding("r", "app.reload", "Reload")]

    def __init__(self, title: str, make):
        super().__init__(classes="detail")
        self.name_, self.make = title, make

    def compose(self) -> ComposeResult:
        above = " › ".join(s.name_ for s in self.app.screen_stack if isinstance(s, Detail) and s is not self)
        yield Static(b.rich(b.dim(self.app.label + " › " + (above + " › " if above else "")), b.strong(self.name_)), id="crumbs")
        yield Page(id="detail")
        yield Foot(show_command_palette=False)

    def on_mount(self) -> None:
        self.query_one(Page).fill(self.make)

    def action_leave(self) -> None:
        self.dismiss()


class Dashboard(App):
    TITLE = "walter-worker"
    CSS_PATH = "app.tcss"
    ENABLE_COMMAND_PALETTE = False
    HORIZONTAL_BREAKPOINTS = [(0, "-narrow"), (110, "-wide")]
    BINDINGS = [Binding("slash", "search", "Search", key_display="/"), Binding("f", "filters", "Filters"), Binding("n", "pages", "Pages", key_display="← n"), Binding("left", "pages", show=False), Binding("right", "into_page", show=False),
                Binding("left_square_bracket", "step(-1)", "Previous page", key_display="[", show=False),
                Binding("right_square_bracket", "step(1)", "Next page", key_display="]", show=False), Binding("r", "reload", "Reload"),
                Binding("question_mark", "keys", "Keys", key_display="?"), Binding("q", "quit", "Quit")]

    def __init__(self, start: str = "", q: str = "", project: str = ""):
        super().__init__()
        self.source = Source()
        self.source.filters["project"] = project
        self.choices: dict[str, list[str]] = {"ide": [], "model": [], "project": []}
        self.overview_sign = ""  # of the Overview that is shown
        self.path, self.extra = start, ({"q": q} if q else {})
        self.known = Known()  # what a typed text is completed with
        self.live_by_state = False
        self.live_kept: dict[str, dict] = {}  # session → what its card keeps while the board is made anew or left
        self.live_names: dict[str, str] = {}  # a closed session keeps the name it had

    def get_css_variables(self) -> dict[str, str]:
        return {**super().get_css_variables(), **look.PALETTE}

    @property
    def page(self) -> tuple:
        return next(p for p in (*PAGES, SAMPLE) if p[0] == self.path)

    @property
    def label(self) -> str:
        return self.page[1]

    def compose(self) -> ComposeResult:
        with Horizontal(id="shell"):
            yield Keys(id="nav", classes="keys")
            with Horizontal(id="right"):
                with VerticalScroll(id="column", can_focus=False):
                    with Horizontal(id="filters"):
                        for key, label in (("ide", "Agent"), ("model", "Model"), ("project", "Project")):
                            yield Select([], prompt=f"{label}: all", name=key, id="filter-" + key, compact=True)
                        yield Select(RANGES, value=0, allow_blank=False, name="days", id="filter-days", compact=True)
                        yield Checkbox("Only mine", id="only-mine", compact=True)
                        yield Button("Clear", id="clear", compact=True)
                    yield Static(id="left-out", classes="aside")
                    yield Static(id="unfiltered", classes="aside")
                    yield Line(placeholder=SEARCH_HINT, id="early", suggester=SearchHints(self.known))
                    yield Page(id="main")
        yield Foot(show_command_palette=False)

    def on_mount(self) -> None:
        self._terminal("\x1b[22;2t")  # the window's own title comes back at the end
        self.set_interval(REFRESH_S, self.follow)
        self.options()
        self.learn()
        self.show()

    def on_unmount(self) -> None:
        self._terminal("\x1b[23;2t")

    def _terminal(self, sequence: str) -> None:
        if self._driver:
            self._driver.write(sequence)

    def watch_title(self, title: str) -> None:
        """Textual keeps the title to itself; the window, or the tmux pane, is told here."""
        self._terminal(f"\x1b]2;{title}\x07")

    # ── The pages ────────────────────────────────────────────────────────────

    def go(self, path: str, **extra) -> None:
        """Opens a page. What was opened on top of the one before is closed."""
        while len(self.screen_stack) > 1:
            self.pop_screen()
        self.path, self.extra = path, {k: v for k, v in extra.items() if v}
        self.show()

    def show(self, focus: bool = True) -> None:
        path, label, make, filtered, _ = self.page
        self.waiting(0)
        self.screen_stack[0].query_one("#main", Page).busy = True
        base = self.screen_stack[0]
        nav = base.query_one("#nav", Keys)
        with nav.prevent(OptionList.OptionSelected):
            nav.press(None if self.page is SAMPLE else path)
        base.query_one("#filters").display = bool(filtered)
        for pick in base.query("#filters Select"):
            pick.display = filtered is True
        base.query_one("#clear").display = filtered is True and any(self.source.filters.values())
        base.query_one("#unfiltered").display = filtered is not True
        base.query_one("#unfiltered", Static).update(words(ALWAYS.get(filtered, ""), b.INK3))
        self.leave_out(filtered)
        main = base.query_one("#main", Page)
        extra, self.overview_sign = dict(self.extra), ""
        if path == "":
            self._overview(main, focus=focus)
        else:
            main.fill(lambda: make(self.source, extra), focus=focus)

    @work(exclusive=True, group="left-out")
    @while_shown
    async def leave_out(self, filtered: bool | str) -> None:
        """How many sessions "Only mine" leaves out of the page."""
        line = self.screen_stack[0].query_one("#left-out", Static)
        line.update("")
        line.display = bool(filtered) and self.source.filters["mine"]
        if not line.display:
            return
        over = {} if filtered is True else {"ide": "", "model": "", "project": "", "days": 0}
        try:
            count = (await asyncio.to_thread(lambda: self.source.ask("v2_filters", self.source.scope(**over))))["left_out"]
        except Exception:
            return
        line.update(words(f"Leaves out {fmt.many(count, 'session')} run by a script or in a temporary folder.", b.INK3))

    def _overview(self, page: Page, only_new: bool = False, **how) -> None:
        """Fills the page with the Overview; `only_new`: not when it is the one shown already."""
        src = Source(dict(self.source.filters), answers=[])

        def make() -> list | None:
            made = pages.overview(src, {})
            return None if only_new and repr(src.answers) == self.overview_sign else made

        def shown() -> None:
            self.overview_sign = repr(src.answers)
        page.fill(make, shown=shown, **how)

    def follow(self) -> None:
        """The Overview follows the work while it is open, but not under the hands of someone reading a row."""
        def unused() -> bool:
            page = self.screen_stack[0].query_one("#main", Page)
            return self.path == "" and not page.busy and len(self.screen_stack) == 1 and not isinstance(self.focused, Select) and (
                self.focused is None or self.focused is page or page not in self.focused.ancestors)

        if unused():
            self._overview(self.screen.query_one("#main", Page), only_new=True, quiet=True, still=unused)

    def waiting(self, count: int) -> None:
        """The terminal's title says how many sessions wait, so it is seen from another window."""
        self.title = (f"({count}) " if count else "") + self.label + " · walter-worker"

    def open(self, title: str, make) -> None:
        self.push_screen(Detail(title, make))

    def again(self, screen: Screen, close: bool = False) -> None:
        """Makes a screen anew, also when another was opened on top of it meanwhile. `close`: closes it, and makes the one below anew."""
        while close and screen in self.screen_stack[1:]:
            self.pop_screen()
        self.reload(self.screen if close else screen)

    def reload(self, screen: Screen | None = None) -> None:
        screen = screen or self.screen
        if isinstance(screen, Detail):
            screen.query_one(Page).fill(screen.make)
        else:
            self.show()

    def copy(self, text: str) -> None:
        self.copy_to_clipboard(text)  # the terminal's own way, which also works over ssh; it gives no answer

        async def others() -> None:
            sure = await asyncio.to_thread(to_clipboard, text)
            self.say(("Copied: " if sure else "Given to the terminal to copy. If pasting gives nothing, mark it by hand: ") + text)
        self.run_worker(others())

    @work(exclusive=True, group="copy")
    async def copy_resume(self, sid: str, resume: dict) -> None:
        """The command that resumes a session, unless it runs at this moment: two of one session overwrite each other."""
        if not resume["command"]:
            return self.say(resume["reason"], bad=True)
        try:
            runs = await asyncio.to_thread(pages.runs_now, sid)
        except Exception as e:
            return self.say(f"Not copied: it could not be checked whether the session runs now. {e}", bad=True)
        if runs:
            self.say("It runs now, so it is not to be resumed a second time.", bad=True)
        else:
            self.copy(resume["command"])

    def say(self, text: str, bad: bool = False) -> None:
        self.notify(harmless(text), severity="error" if bad else "information", markup=False)

    # ── The filters ──────────────────────────────────────────────────────────

    @work(group="hints")
    async def learn(self) -> None:
        try:
            await asyncio.to_thread(self.known.load)
        except Exception:
            return  # the lines work without hints

    def search_for(self, words: str) -> None:
        if words and words not in self.known.searches:
            self.known.searches.insert(0, words)
        self.go("sessions", q=words)

    @work(exclusive=True, group="options")
    @while_shown
    async def options(self) -> None:
        try:
            found = await asyncio.to_thread(self.source.ask, "v2_filters", self.source.scope())
        except Exception:
            return
        for key, items in (("ide", "ides"), ("model", "models"), ("project", "projects")):
            pick = self.screen_stack[0].query_one("#filter-" + key, Select)
            with self.prevent(Select.Changed):
                pick.set_options([(Content(f"{i['value']} ({i['count']})"), i["value"]) for i in found[items]])
                self.choices[key] = [i["value"] for i in found[items]]
                self._pick(key)

    def _pick(self, key: str) -> None:
        """Puts the filter in force into its control. A project recorded since the controls were filled is added to it."""
        pick, value = self.screen_stack[0].query_one("#filter-" + key, Select), self.source.filters[key]
        if value and value not in self.choices[key]:
            self.choices[key] = [value, *self.choices[key]]
            pick.set_options([(Content(harmless(v)), v) for v in self.choices[key]])
        if value:
            pick.value = value
        else:
            pick.clear()

    @on(Select.Changed, "#filters Select")
    def _filtered(self, event: Select.Changed) -> None:
        value = ("" if event.select.is_blank() else event.value)
        if self.source.filters[event.select.name] != value:
            self.source.filters[event.select.name] = value
            self.show(focus=False)

    @on(Checkbox.Changed, "#only-mine")
    def _only_mine(self, event: Checkbox.Changed) -> None:
        self.source.filters["mine"] = event.value
        self.options()
        self.show(focus=False)

    def filter_to(self, **filters) -> None:
        narrowed = self.source.filters["mine"]
        self.source.filters.update({"ide": "", "model": "", "project": "", "days": 0, "mine": False, **filters})
        base = self.screen_stack[0]
        with self.prevent(Select.Changed, Checkbox.Changed):
            base.query_one("#only-mine", Checkbox).value = False
            for key in ("ide", "model", "project"):
                self._pick(key)
            base.query_one("#filter-days", Select).value = self.source.filters["days"]
        if narrowed:
            self.options()  # the choices count every session again
        self.go("" if filters else self.path, **({} if filters else self.extra))

    @on(Button.Pressed, "#clear")
    def _clear(self) -> None:
        self.filter_to()

    # ── Keys ─────────────────────────────────────────────────────────────────

    @on(OptionList.OptionSelected, "#nav")
    def _chosen(self, event: OptionList.OptionSelected) -> None:
        self.screen.remove_class("nav-open")
        self.go(event.option.id.removeprefix("page-"))

    @property
    def early(self) -> Input:
        """A line that takes the words while the page with the search bar is being made. Without it they would be read as keys: q quits."""
        return self.screen_stack[0].query_one("#early", Input)

    @property
    def searching(self) -> bool:
        return self.early.display

    def action_search(self) -> None:
        if self.path != "sessions" or len(self.screen_stack) > 1:
            self.go("sessions")
        main = self.screen.query_one("#main", Page)
        if not main.busy and main.query("#search"):
            self.screen.set_focus(main.query_one("#search"))
            return
        self.early.display, self.early.value = True, ""
        self.screen.set_focus(self.early)  # at once: focus() would let the keys that wait go first
        self._to_search()

    @work(exclusive=True, group="to-search")
    @while_shown
    async def _to_search(self) -> None:
        """Hands the words on when the page is there."""
        early, main = self.early, self.screen_stack[0].query_one("#main", Page)
        while early.display and self.path == "sessions" and main.busy:
            await asyncio.sleep(0.05)
        if early.display and self.path == "sessions" and (found := main.query("#search")):
            line, handed = found.first(Input), asyncio.Event()
            if early.has_focus:
                self.screen_stack[0].set_focus(line)

            def hand_on() -> None:
                at = len(early.value) + line.cursor_position
                line.value, line.cursor_position = early.value + line.value, at
                handed.set()
            early.call_later(hand_on)  # after the keys that are still on their way to the early line
            await handed.wait()
        early.display = False
        if self.path == "sessions" and self.screen_stack[0].focused is None:
            main.first()  # the page could not load

    async def _on_key(self, event: events.Key) -> None:
        """Keys that came in one burst with `/` were sent to what had the keys before it. They belong to the search too."""
        line = self.focused
        if event.is_printable and isinstance(line, Input) and line.id in ("early", "search"):
            line.insert_text_at_cursor(event.character)
            event.prevent_default()  # else it runs as a key of the program

    @on(Input.Submitted, "#early")
    def _searched(self, event: Input.Submitted) -> None:
        self.early.display = False
        self.search_for(event.value.strip())

    def action_filters(self) -> None:
        if len(self.screen_stack) == 1 and self.screen.query_one("#filters").display:
            self.screen.query_one("#main", Page).take = False
            whole = self.page[3] is True
            self.screen.query_one("#filter-ide" if whole else "#only-mine").focus()

    def action_pages(self) -> None:
        if len(self.screen_stack) == 1:
            self.screen.add_class("nav-open")
            self.screen.query_one("#main", Page).take = False
            self.screen.query_one("#nav").focus()

    def action_into_page(self) -> None:
        """From the list of pages into the page it points at."""
        nav = self.screen_stack[0].query_one("#nav", OptionList)
        if self.focused is not nav or nav.highlighted is None:
            raise SkipAction
        path = nav.get_option_at_index(nav.highlighted).id.removeprefix("page-")
        self.screen.remove_class("nav-open")
        main = self.screen.query_one("#main", Page)
        if path != self.path:
            self.go(path)
        elif main.busy:
            main.take = True
        else:
            main.enter()

    def action_step(self, by: int) -> None:
        at = PAGES.index(self.page) if self.page in PAGES else 0
        self.go(PAGES[(at + by) % len(PAGES)][0])

    def action_reload(self) -> None:
        self.reload()

    def action_keys(self) -> None:
        if self.screen.query(HelpPanel):
            self.action_hide_help_panel()
        else:
            self.action_show_help_panel()
