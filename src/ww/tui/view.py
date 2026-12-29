"""Turns the blocks of a page into Textual widgets."""
from __future__ import annotations

import asyncio
import threading
from pathlib import Path

from rich.cells import cell_len
from rich.text import Text
from textual import events, on, work
from textual.actions import SkipAction
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, HorizontalScroll, Vertical
from textual.content import Content
from textual.coordinate import Coordinate
from textual.suggester import SuggestFromList
from textual.timer import Timer
from textual.widget import Widget
from textual.widgets import Button, Collapsible, DataTable, Input, Select, Static, Switch, Tree
from textual.widgets import Markdown as MarkdownView

from . import blocks as b
from . import fmt, pages
from .gone import while_shown
from .hints import PromptHints, SearchHints


def words(text, style: str = b.INK) -> Text:
    """A text for a Static: a plain string is never read as markup."""
    out = b.rich(text)
    out.style = style
    return out


class Line(Input):
    """An input line. It keeps every line of a pasted text, joined by spaces as a browser does, and its text is not selected when it takes the keys.
    Tab takes the dim rest as → does. At the start of the text ← goes on to what is left of the line."""

    BINDINGS = [Binding("tab", "take", show=False)]

    def __init__(self, *args, **kw):
        super().__init__(*args, select_on_focus=False, compact=True, **kw)

    def on_unmount(self) -> None:
        self.screen.text_selection_started_signal.unsubscribe(self)  # Textual does not, and the line, with its card, would stay in memory

    def action_cursor_left(self, select: bool = False) -> None:
        if not select and self.selection.is_empty and self.cursor_position == 0:
            raise SkipAction
        super().action_cursor_left(select)

    def action_take(self) -> None:
        whole = self._suggestion if self.value else self.suggester.suggested() if isinstance(self.suggester, PromptHints) else None
        if not whole or not self.cursor_at_end:
            raise SkipAction  # there is nothing to take, so Tab goes to the next control
        self.value = whole
        self.cursor_position = len(whole)

    def _on_paste(self, event: events.Paste) -> None:
        event.text = " ".join(event.text.splitlines())  # Textual's own handler, which runs next, takes the first line only


class Grid(DataTable):
    """A table whose rows open, sorted by a column's head or by keys. Columns that grow share the room that is left."""

    BINDINGS = [Binding("enter", "select_cursor", "Open"), Binding("s", "sort(1)", "Sort"), Binding("S", "flip", "Reverse"),
                Binding("y", "copy_resume", "Copy resume")]
    GAP = 2  # cells between two columns

    def __init__(self, spec: b.Table):
        super().__init__(cursor_type="row", cell_padding=1, id=spec.id, classes="fill" if spec.fill else "")
        self.spec, self.order = spec, list(spec.rows)
        self.by, self.down = None, True
        self.cells: dict[int, list] = {}
        self.laid, self.widths = 0, {}
        self.asking = False

    def on_mount(self) -> None:
        self.lay()
        if self.spec.states is not None:
            self.set_interval(3, self.follow)

    @work(group="states")
    @while_shown
    async def follow(self) -> None:
        """A session that starts or ends while the table is shown changes its state there."""
        if self.asking:
            return  # a slow machine: the answer that is on its way is awaited, not asked for again
        self.asking = True
        try:
            now, held = await asyncio.to_thread(pages.live_states), self.spec.states
        except Exception:
            return  # keep the last states; the next try may get through
        finally:
            self.asking = False
        changed = {sid for sid in now.keys() | held.keys() if now.get(sid) != held.get(sid)}
        if changed:
            held.clear()
            held.update(now)
            self.renew([i for i, row in enumerate(self.order) if row.get("id") in changed])

    def renew(self, places: list[int]) -> None:
        """Writes some rows anew where they stand. The table is laid again only when a column needs another width."""
        for at in places:
            self.cells.pop(id(self.order[at]), None)
        if not places or not self.laid:
            return
        if self._widths(self._room()) != self.widths:
            return self.lay(stay=True)
        for at in places:
            for column, cell in enumerate(self._line(self.order[at])):
                self.update_cell_at(Coordinate(at, column), cell)

    def on_resize(self) -> None:
        if self.size.width != self.laid:
            self.lay()

    def _cells(self, row: dict) -> list:
        """The row's cells, made once: a chart in a cell costs time."""
        if id(row) not in self.cells:
            made = []
            for col in self.spec.cols:
                value = col.render(row) if col.render else row.get(col.key)
                made.append(b.safe(value) if isinstance(value, Text) else b.rich((fmt.DASH if value in (None, "") else fmt.raw(value), b.INK2)))
            self.cells[id(row)] = made
        return self.cells[id(row)]

    def _widths(self, room: int) -> dict[int, int]:
        """The columns that stand, by their place in the page's list, each with its width."""
        cols, sample = self.spec.cols, self.order[:200]
        need = {i: min(col.most, max([cell_len(col.label) + 2, *(max(cell_len(part) for part in self._cells(r)[i].plain.split("\n")) for r in sample)]))
                for i, col in enumerate(cols)}
        shares, growing = sum(col.grow for col in cols), sum(1 for col in cols if col.grow)
        wanted = max(40, 16 * growing)  # cells for the columns that grow, before a spare one stands beside them

        def left() -> int:
            return room - sum(w + self.GAP for i, w in need.items() if not cols[i].grow) - self.GAP * growing

        while left() < wanted and (spare := [i for i in need if cols[i].spare]):
            del need[max(spare, key=lambda i: cols[i].spare)]
        rest = max(0, left() - 12 * growing)  # 12 cells for each, and the rest by its share
        return {i: 12 + rest * cols[i].grow // shares if cols[i].grow else w for i, w in need.items()}

    def _room(self) -> int:
        return self.size.width - (1 if len(self.order) * self.spec.lines > self.size.height else 0)

    def _line(self, row: dict) -> list[Text]:
        """The row's cells, cut to the widths of the columns."""
        line = []
        for i, width in self.widths.items():
            cell = self._cells(row)[i]
            parts = [part.copy() for part in cell.split("\n")] or [Text()]
            for part in parts:
                part.truncate(width, overflow="ellipsis")
                if self.spec.cols[i].num:  # by hand: a text set to the right loses the blank end of a bar
                    part.pad_left(width - part.cell_len)
            shown = Text("\n").join(parts)
            shown.no_wrap = True
            line.append(shown)
        return line

    def lay(self, stay: bool = False) -> None:
        """Lays the table. `stay`: what is in view stays there, wherever the cursor is."""
        if not self.size.width:
            return
        self.laid, at, scrolled = self.size.width, self.cursor_row, self.scroll_offset
        self.clear(columns=True)
        self.widths = self._widths(self._room())
        for i, width in self.widths.items():
            col = self.spec.cols[i]
            mark = (" ▼" if self.down else " ▲") if i == self.by else ""
            self.add_column(Text(col.label + mark, style=b.TONE["clay"] if mark else b.INK3, justify="right" if col.num else "left"), width=width, key=str(i))
        for row in self.order:
            self.add_row(*self._line(row), height=self.spec.lines)
        if self.order:
            self.move_cursor(row=min(at, len(self.order) - 1), scroll=not stay)
        if stay:
            self.call_after_refresh(self.scroll_to, *scrolled, animate=False)

    @property
    def row(self) -> dict | None:
        return self.order[self.cursor_row] if 0 <= self.cursor_row < len(self.order) else None

    def sort_by(self, i: int, down: bool | None = None) -> None:
        col = self.spec.cols[i]
        self.down = down if down is not None else (not self.down if i == self.by else col.num)
        self.by = i

        def value(row):
            v = col.sort(row) if col.sort else row.get(col.key)
            return None if v == "" else v

        known, unknown = [r for r in self.spec.rows if value(r) is not None], [r for r in self.spec.rows if value(r) is None]
        try:
            known.sort(key=value, reverse=self.down)
        except TypeError:
            known.sort(key=lambda r: str(value(r)), reverse=self.down)
        self.order = known + unknown  # unknown values stand last in either direction
        self.lay()

    def action_sort(self, step: int) -> None:
        self.sort_by(0 if self.by is None else (self.by + step) % len(self.spec.cols), down=None)

    def action_flip(self) -> None:
        self.sort_by(self.by or 0, not self.down)

    def action_cursor_left(self) -> None:
        if not self.scroll_offset.x:
            raise SkipAction  # nothing of the table is further left, so the list of pages is
        super().action_cursor_left()

    def action_copy_resume(self) -> None:
        row = self.row or {}
        if resume := row.get("resume"):
            self.app.copy_resume(row["id"], resume)

    def check_action(self, action: str, parameters) -> bool | None:
        if action == "copy_resume":
            return any(r.get("resume") for r in self.spec.rows[:50])
        return True

    @on(DataTable.HeaderSelected)
    def _head(self, event: DataTable.HeaderSelected) -> None:
        event.stop()
        self.sort_by(int(event.column_key.value))

    @on(DataTable.RowSelected)
    def _open(self, event: DataTable.RowSelected) -> None:
        event.stop()
        row = self.row
        if self.spec.expand and row is not None:
            self.app.open(self.spec.title(row) if self.spec.title else "Detail", lambda: self.spec.expand(row))


class Fold(Collapsible):
    """A part that is loaded when it is first opened."""

    def __init__(self, spec: b.Fold):
        self.spec, self.asked = spec, False
        super().__init__(Vertical(classes="fold-body"), title=Content(spec.title), collapsed=not spec.open)

    def on_mount(self) -> None:
        if self.spec.open:
            self.load()

    @on(Collapsible.Expanded)
    def _opened(self, event) -> None:
        if event.collapsible is self:
            self.load()

    @work
    @while_shown
    async def load(self) -> None:
        if self.asked:
            return
        self.asked = True
        body = self.query_one(".fold-body")
        try:
            made = await asyncio.to_thread(self.spec.load)
        except Exception as e:
            self.asked = False
            await body.remove_children()
            await body.mount(Static(words(f"Could not load this. {e}", b.TONE["bad"])))
            return
        await body.remove_children()
        await body.mount_all(widgets(made))


async def aside(work):
    """Runs `work` in a thread that quitting does not wait for."""
    loop, done = asyncio.get_running_loop(), asyncio.Event()
    got: dict = {}

    def run() -> None:
        try:
            got["answer"] = work()
        except Exception as e:
            got["error"] = e
        try:
            loop.call_soon_threadsafe(done.set)
        except RuntimeError:
            pass  # the app has quit meanwhile
    threading.Thread(target=run, daemon=True).start()
    await done.wait()
    if "error" in got:
        raise got["error"]
    return got["answer"]


class Acts(Vertical):
    def __init__(self, spec: b.Acts):
        super().__init__(classes="acts")
        self.spec = spec

    def compose(self) -> ComposeResult:
        with Horizontal(classes="act-row"):
            for i, act in enumerate(self.spec.acts):
                button = Button(Content(fmt.harmless(act.label)), name=str(i), compact=True, classes="danger" if act.danger else "")
                button.tooltip = act.hint or None
                yield button
        yield Static("", classes="said")

    @on(Button.Pressed)
    def _pressed(self, event: Button.Pressed) -> None:
        event.stop()
        act = self.spec.acts[int(event.button.name)]
        if act.run is None:
            act.then(self.app)
        else:
            self.run_act(act, event.button)

    @work
    @while_shown
    async def run_act(self, act: b.Act, button: Button) -> None:
        said = self.query_one(".said", Static)
        button.disabled = True
        said.update(words("Working…", b.INK3))
        try:
            answer = await (aside(act.run) if act.slow else asyncio.to_thread(act.run))
        except Exception as e:
            said.update(words(f"Did not work: {e}", b.TONE["bad"]))
            button.disabled = False
            return
        button.disabled = False
        said.update(words(answer or "Done.", b.TONE["good"]))
        if act.again:
            self.app.say(answer or "Done.")
            self.app.again(self.screen, close=act.again == "below")


def on_of(on: int, of: int) -> Text:
    return b.rich(("Switched on  ", b.INK3), b.strong(f"{on} of {of}"))


class Switches(Vertical):
    def __init__(self, spec: b.Switches):
        super().__init__(classes="switches")
        self.spec = spec

    def compose(self) -> ComposeResult:
        for i, (state, text, notes, _) in enumerate(self.spec.rows):
            with Horizontal(classes="switch-row"):
                yield Switch(state, name=str(i), animate=False)
                with Vertical(classes="switch-text"):
                    yield Static(words(text))
                    for line in notes:
                        yield Static(words(line, b.INK3))
                    yield Static("", classes="said")

    @on(Switch.Changed)
    def _changed(self, event: Switch.Changed) -> None:
        event.stop()
        self.put(event.switch, event.value)

    @work
    @while_shown
    async def put(self, switch: Switch, value: bool) -> None:
        said = switch.parent.query_one(".said", Static)
        count = self.screen.query(".switched-on")
        switch.disabled = True
        try:
            answer = await asyncio.to_thread(self.spec.rows[int(switch.name)][3], value)
            said.update(words(answer, b.TONE["good"]))
            if count:
                switches = self.screen.query(Switch)
                count.first(Static).update(on_of(sum(s.value for s in switches), len(switches)))
        except Exception as e:
            said.update(words(f"Not saved: {e}", b.TONE["bad"]))
            with switch.prevent(Switch.Changed):
                switch.value = not value
        switch.disabled = False
        if self.screen.focused is None:  # it lost the keys while it was off; when they went elsewhere meanwhile, they stay there
            self.screen.set_focus(switch)


class Branches(Tree):
    """A tree that ← and → walk as in a file manager. ← on its first level goes on to what is left of it."""

    BINDINGS = [Binding("left", "close", "Close", show=False), Binding("right", "unfold", "Open", show=False)]

    def __init__(self):
        super().__init__("", classes="fill")
        self.show_root = False

    def on_focus(self) -> None:
        if self.cursor_line < 0:
            self.cursor_line = 0

    def action_close(self) -> None:
        node = self.cursor_node
        if node and node.is_expanded and node.allow_expand:
            node.collapse()
        elif node and node.parent and node.parent is not self.root:
            self.move_cursor(node.parent)
        else:
            raise SkipAction

    def action_unfold(self) -> None:
        node = self.cursor_node
        if node and node.allow_expand and not node.is_expanded:
            node.expand()
        elif node and node.children:
            self.move_cursor(node.children[0])


class DocTree(Branches):
    """Project → feature → kind → document. A document opens."""

    def __init__(self, roots: list[b.DocRoot]):
        super().__init__()
        self.roots = roots

    def on_mount(self) -> None:
        self.root.expand()
        if not self.roots[0].name:
            self.root.data = self.roots[0]
            self.read(self.root)
        else:
            for one in self.roots:
                self.root.add(b.rich((one.name, "bold"), "   ", one.about), data=one, expand=len(self.roots) == 1)
            if len(self.roots) == 1:
                self.read(self.root.children[0])

    @on(Tree.NodeExpanded)
    def _expanded(self, event: Tree.NodeExpanded) -> None:
        if isinstance(event.node.data, b.DocRoot) and event.node is not self.root and not event.node.children:
            self.read(event.node)

    @work(group="read")
    @while_shown
    async def read(self, node) -> None:
        try:
            found = await asyncio.to_thread(pages.doc_tree, node.data)
        except Exception as e:
            node.add_leaf(b.rich((f"This folder could not be read. {e}", b.TONE["bad"])))
            return
        if node.children:
            return
        self.fill(node, found)
        if not node.children:
            node.add_leaf(b.rich(b.dim("No document is here.")))
        if self.has_focus:
            self.on_focus()

    def fill(self, at, folder: dict) -> None:
        for path in sorted(folder["files"], key=lambda p: (len(p.name), p.name)):
            at.add_leaf(b.rich((path.name, b.INK2)), data=path)
        for name, inner in sorted(folder["folders"].items(), key=lambda i: pages.in_reading_order(i[0])):
            if len(inner["files"]) == 1 and not inner["folders"]:  # one document alone needs no folder to open first
                at.add_leaf(b.rich((name, "bold"), b.dim("   " + inner["files"][0].name)), data=inner["files"][0])
            else:
                self.fill(at.add(b.rich((name, "bold"))), inner)

    @on(Tree.NodeSelected)
    def _open(self, event: Tree.NodeSelected) -> None:
        event.stop()
        if isinstance(path := event.node.data, Path):
            self.app.open(path.name, lambda: pages.document(path))


class FileTree(Branches):
    """Project → folder → file, filled as it is opened."""

    def __init__(self, root: dict):
        super().__init__()
        self.data_root = root

    def on_mount(self) -> None:
        self.root.expand()
        self.fill(self.root, self.data_root)

    def fill(self, at, node: dict) -> None:
        kids = sorted(node["kids"].values(), key=lambda k: -(k["reads"] + k["writes"]))
        for kid in kids:
            name = kid["name"]
            while len(kid["kids"]) == 1 and at is not self.root:  # a chain of folders with one child each stands on one line
                only = next(iter(kid["kids"].values()))
                if not only["kids"]:
                    break
                kid, name = only, f"{name}/{only['name']}"
            folder = bool(kid["kids"])
            label = b.rich((name + ("/" if folder else ""), "bold" if folder else b.INK2), b.dim(f"   {fmt.n(kid['writes'])} edits  {fmt.n(kid['reads'])} reads  "
                           + (fmt.many(kid["files"], "file") if folder else fmt.ago(kid["leaf"]["last_touched"]))))
            at.add(label, data=kid) if folder else at.add_leaf(label)

    @on(Tree.NodeExpanded)
    def _expanded(self, event: Tree.NodeExpanded) -> None:
        if event.node is not self.root and event.node.data and not event.node.children:
            self.fill(event.node, event.node.data)


SEARCH_HINT = 'Words said in a session, then Enter; put a phrase in "quotes"'


class SearchBar(Horizontal):
    def __init__(self, value: str):
        super().__init__(classes="search-bar")
        self.value = value

    def compose(self) -> ComposeResult:
        yield Static("Search ", classes="search-label")
        yield Line(self.value, placeholder=SEARCH_HINT, id="search", suggester=SearchHints(self.app.known))

    @on(Input.Submitted)
    def _submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self.app.search_for(event.value.strip())


class Lessons(Vertical):
    """The lessons, narrowed by words and by kind, state and project."""

    def __init__(self, store: dict | None, own: dict):
        super().__init__(classes="lessons")
        self.store, self.own, self.asked = store or {}, own, {"q": "", "type": "", "state": "", "project": ""}
        self.timer: Timer | None = None

    def compose(self) -> ComposeResult:
        with Horizontal(classes="lesson-filters"):
            yield Line(placeholder="Words in the lesson, topic or problem", id="lesson-words")
            for key, label, items in (("type", "Kind", "by_type"), ("state", "State", "by_state"), ("project", "Project", "by_project")):
                options = [(Content(f"{value} ({n})"), value) for value, n in pages.both(self.store.get(items), self.own.get(items, []))]
                yield Select(options, prompt=f"{label}: all", name=key, compact=True)
        yield Vertical(classes="lesson-rows")

    def on_mount(self) -> None:
        self.load()

    @on(Input.Changed)
    def _typed(self, event: Input.Changed) -> None:
        event.stop()
        self.asked["q"] = event.value
        if self.timer:
            self.timer.stop()
        self.timer = self.set_timer(0.25, self.load)

    @on(Select.Changed)
    def _picked(self, event: Select.Changed) -> None:
        event.stop()
        self.asked[event.select.name] = "" if event.select.is_blank() else event.value
        self.load()

    @work(exclusive=True)
    @while_shown
    async def load(self) -> None:
        out = self.query_one(".lesson-rows")
        try:
            made = await asyncio.to_thread(pages.lessons, self.app.source, dict(self.asked))
        except Exception as e:
            made = [b.Say(f"Could not load lessons. {e}", "bad")]
        await out.remove_children()
        await out.mount_all(widgets(made))


class Setting(Vertical):
    """One setting with its control. What it is comes from the page around it, which asks and tells what came of a change."""

    def __init__(self, name: str, page: Settings):
        super().__init__(classes="setting")
        self.key, self.page = name, page

    @property
    def row(self) -> dict:
        return self.page.rows[self.key]

    def _line(self, name: str, value: str = "", **how) -> Line:
        return Line(self.page.typed.get((self.key, name), value), name=name, **how)

    def _button(self, label: str, name: str, **how) -> Button:
        return Button(Content(fmt.harmless(label)), name=name, compact=True, **how)

    def compose(self) -> ComposeResult:
        row = self.row
        fixed = bool(row["locked"]) or row["who"] == "shown" or row["kind"] == "secret"
        text = Static(pages.setting(row), classes="setting-text")
        if row["kind"] == "switch":
            with Horizontal(classes="switch-row"):
                yield Switch(row["value"], name="value", animate=False, disabled=fixed)
                yield text
        else:
            yield text
            if not fixed:
                yield from getattr(self, "_" + row["kind"])(row)
        if row["resets"] and not fixed:
            with Horizontal(classes="act-row"):
                yield self._button("Back to the default", "default")
        yield from self._came()

    def _choice(self, row: dict) -> ComposeResult:
        with Horizontal(classes="act-row"):
            yield Select([(c, c) for c in row["choices"]], value=row["value"], allow_blank=False, name="value", compact=True)

    def _text(self, row: dict) -> ComposeResult:
        with Horizontal(classes="act-row"):
            yield self._line("value", "" if row["hidden"] else str(row["value"]), placeholder=row["says"])
            yield self._button("Save", "save")

    _number = _text

    def _list(self, row: dict) -> ComposeResult:
        for i, item in enumerate(row["value"]):
            with Horizontal(classes="act-row"):
                yield self._button(f"Take out: {item}", f"out {i}")
        with Horizontal(classes="act-row"):
            yield self._line("new", placeholder=", ".join(row["offers"]) or "another one", suggester=SuggestFromList(row["offers"]) if row["offers"] else None)
            yield self._button("Add", "add")

    def _names(self, row: dict) -> ComposeResult:
        for i, one in enumerate(row["names"]):
            with Horizontal(classes="act-row"):
                yield self._button("Change", f"change {i}")
                if one["own"]:
                    yield self._button("Take out", f"out {i}")
                yield Static(b.rich(b.strong(one["name"]), (f"  {one['says']}{' (yours)' if one['own'] else ''}", b.INK2)))
        with Horizontal(classes="act-row"):
            yield self._line("name", placeholder="name", classes="short")
            yield self._line("says", placeholder="main opus, critic fable and astra" if self.key == "ask.teams" else "claude:claude-opus-5-6@high")
            yield self._button("Save", "save")

    def _came(self) -> ComposeResult:
        """What came of the last change: a sentence, a question, or the offer to try again."""
        came = self.page.came.get(self.key)
        if not came:
            return
        yield Static(words(came["text"] if came["good"] or came["confirm"] else f"Not saved: {came['text']}", b.TONE["good" if came["good"] else "warn" if came.get("asks") else "bad"]), classes="said")
        if came.get("asks"):
            with Horizontal(classes="act-row"):
                yield self._button(came["asks"], "yes")
                yield self._button("Leave it", "leave")

    # ── what the user does ───────────────────────────────────────────────────

    def _typed(self, name: str) -> str:
        return next(line for line in self.query(Line) if line.name == name).value

    @on(Switch.Changed)
    @on(Select.Changed)
    def _picked(self, event) -> None:
        event.stop()
        if event.value != self.row["value"]:  # a Select also tells the value that it begins with
            self.page.put(self, event.value)

    @on(Input.Changed)
    def _writes(self, event: Input.Changed) -> None:
        event.stop()
        self.page.seen.setdefault(self.key, self.row["value"])
        self.page.typed[self.key, event.input.name] = event.value

    @on(Input.Submitted)
    def _entered(self, event: Input.Submitted) -> None:
        event.stop()
        self._save()

    def _save(self) -> None:
        row, kind = self.row, self.row["kind"]
        if kind in ("text", "number"):
            self.page.put(self, self._typed("value"), was=self.page.seen.get(self.key, row["value"]))
        elif kind == "list" and (new := self._typed("new").strip()):
            self.page.put(self, [*(x for x in row["value"] if x != new), new])
        elif kind == "names" and (name := self._typed("name").strip()):
            self.page.put(self, {**row["own"], name: self._typed("says")})

    @on(Button.Pressed)
    def _pressed(self, event: Button.Pressed) -> None:
        event.stop()
        row, came = self.row, self.page.came.get(self.key, {})
        what, _, at = event.button.name.partition(" ")
        if what in ("save", "add"):
            self._save()
        elif what == "default":
            self.page.put(self)
        elif what == "yes":
            self.page.put(self, *came["value"], was=came["was"], confirmed=came["confirmed"])
        elif what == "leave":
            self.page.leave(self)
        elif what == "out" and row["kind"] == "list":
            self.page.put(self, [x for i, x in enumerate(row["value"]) if i != int(at)])
        elif what == "out":
            self.page.put(self, {name: held for name, held in row["own"].items() if name != row["names"][int(at)]["name"]})
        elif what == "change":
            for line in self.query(Line):
                line.value = row["names"][int(at)][line.name]
            self.screen.set_focus(self.query(Line).last())


class Settings(Vertical):
    """The settings, narrowed by words and by what is off or differs, and what was typed and said while the page is open."""

    def __init__(self, spec: b.Settings):
        super().__init__(classes="lessons")
        self.ask, self.words, self.show = spec.ask, "", ""
        self.timer: Timer | None = None
        self.typed: dict[tuple[str, str], str] = {}
        self.seen: dict[str, object] = {}  # what stood there when the typing began
        self.came: dict[str, dict] = {}
        self.touched: set[str] = set()  # stays in sight, also when the filter no longer fits it
        self.take(spec.data)

    def take(self, data: dict) -> None:
        self.data, self.rows = data, {row["name"]: row for row in data["settings"]}

    def _rows(self) -> list[Widget]:
        return widgets(pages.settings_rows(self.data, self.words, self.show, self.touched, lambda name: Setting(name, self)))

    def compose(self) -> ComposeResult:
        with Horizontal(classes="lesson-filters"):
            yield Line(placeholder="A word of a setting's title, its name or what it does", id="setting-words")
            yield Select(pages.SETTINGS_SHOWN, prompt="All settings", compact=True, id="setting-show")
        yield Vertical(*self._rows(), classes="lesson-rows")

    @on(Input.Changed, "#setting-words")
    def _typed_words(self, event: Input.Changed) -> None:
        event.stop()
        self.words = event.value
        if self.timer:
            self.timer.stop()
        self.timer = self.set_timer(0.25, self.draw)

    @on(Select.Changed, "#setting-show")
    def _picked(self, event: Select.Changed) -> None:
        event.stop()
        self.show = "" if event.select.is_blank() else event.value
        self.draw()

    @work(exclusive=True)
    @while_shown
    async def draw(self) -> None:
        self.touched.clear()
        out = self.query_one(".lesson-rows")
        await out.remove_children()
        await out.mount_all(self._rows())

    @work(group="put")
    @while_shown
    async def put(self, at: Setting, *value, was=None, confirmed: bool = False) -> None:
        """Change the setting to the value, or without one to its default. `was` is what the user saw, where that is not what is shown now."""
        row = at.row
        was = row.get("own", row["value"]) if was is None else was
        before, self.came[at.key] = self.data, {"text": "Saving…", "good": True}
        self.touched.add(at.key)
        try:
            answer = await asyncio.to_thread(self.ask, "v2_setting_set", at.key, {"was": was, "confirmed": confirmed, **({"value": value[0]} if value else {})})
            self.take(answer)
            self.came[at.key] = {"text": answer["said"], "good": True}
            self.forget(at.key)
        except Exception as e:  # noqa: BLE001 - whatever it was: nothing was saved, and the row says so
            more = getattr(e, "more", {})
            error = more.get("error")
            self.came[at.key] = {"text": str(e), "good": False, "value": value, "was": was, "confirmed": confirmed or error == "confirm",
                                 "confirm": error == "confirm", "asks": more.get("yes") if error == "confirm" else "Try again" if error == "busy" else None}
            if error == "changed":
                self.forget(at.key)
            if error in ("changed", "locked", "damaged"):
                self.take(await asyncio.to_thread(self.ask, "v2_settings"))
        await self.renew(at, before)

    def forget(self, name: str) -> None:
        self.seen.pop(name, None)
        for key in [key for key in self.typed if key[0] == name]:
            del self.typed[key]

    @work(group="put")
    @while_shown
    async def leave(self, at: Setting) -> None:
        self.came.pop(at.key, None)
        await self.renew(at, self.data)

    async def renew(self, changed: Setting, before: dict) -> None:
        """Make the changed row anew, and every other that is no longer as it was. The keys go back to where they were in it."""
        old = {row["name"]: row for row in before["settings"]}
        for row in list(self.query(Setting)):
            if row is not changed and row.row == old.get(row.key):
                continue
            focused = self.screen.focused
            held = focused.name if focused and row in focused.ancestors else None
            with self.app.batch_update():
                await row.recompose()
            if held is not None:
                controls = [w for w in row.query("Switch, Select, Input, Button") if not w.disabled]
                asked = row is changed and self.came.get(row.key, {}).get("asks")
                to = next((w for w in controls if w.name == ("leave" if asked else held)), controls[0] if controls else None)
                if to:
                    self.screen.set_focus(to)
        for fold in self.query(Fold):
            fold.title = Content(pages.skills_said(self.data))


def _section(spec: b.Section) -> Widget:
    box = Vertical(*([Static(words(spec.lead, b.INK2), classes="lead")] if spec.lead else []), *widgets(spec.blocks), classes="section")
    box.border_title = Content(spec.title)
    return box


def widget(block) -> Widget:
    match block:
        case b.Head():
            return Static(b.rich((block.title, f"bold {b.TONE['clay']}"), "\n" if block.lead else None, words(block.lead, b.INK2) if block.lead else None), classes="head")
        case b.SwitchedOn():
            return Static(on_of(block.on, block.of), classes="switched-on")
        case b.Say():
            return Static(b.rich(("● ", b.tone(block.tone)), block.text), classes="finding")
        case b.Note():
            return Static(words(block.text, b.INK3), classes="note")
        case b.Sub():
            return Static(words(block.text, f"bold {b.INK}"), classes="sub")
        case b.Raw():
            return Static(words(block.text), classes="raw")
        case b.Markdown():
            return MarkdownView(block.text, open_links=False)
        case b.Chart():
            return Static(block.draw, classes="chart")
        case b.Section():
            return _section(block)
        case b.Fold():
            return Fold(block)
        case b.Table():
            return Grid(block) if block.rows else Static(words(block.empty, b.INK3), classes="note")
        case b.Acts():
            return Acts(block)
        case b.Switches():
            return Switches(block)
        case b.Drawing():
            return HorizontalScroll(Static(Text(block.text, style=b.INK2, no_wrap=True)), classes="drawing")
        case b.Docs():
            return DocTree(block.roots)
        case b.Files():
            return FileTree(block.root)
        case b.SearchBar():
            return SearchBar(block.value)
        case b.Live():
            from .board import Board  # it is made of pages and blocks too
            return Board(block.ask)
        case b.Own():
            return block.make()
        case b.Lessons():
            return Lessons(block.store, block.own)
        case b.Settings():
            return Settings(block)
    raise TypeError(block)


def widgets(made: list) -> list[Widget]:
    return [widget(block) for block in made]
