"""TST-K and TST-M: a card says things in one order, and the arrow keys choose one (ui PRD-I, PRD-J)."""
import importlib.util
from pathlib import Path

import pytest
from rich.cells import cell_len
from rich.text import Text
from textual import events
from textual.widgets import Button, Static

from ww import look
from ww.dashboard import look_sample as sample
from ww.tui import blocks as b
from ww.tui import board as boards

_spec = importlib.util.spec_from_file_location("motion_tests", Path(__file__).with_name("test_motion.py"))
_motion = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_motion)
drive, made, until, screen = _motion.drive, _motion.made, _motion.until, _motion.screen


@pytest.mark.parametrize("state", ["working", "waiting", "ready", "idle", "ended"])
@pytest.mark.parametrize("open_", [False, True], ids=["folded", "open"])
def test_a_card_says_things_in_one_order(state, open_):
    s = {**sample.SESSIONS[0], "state": state, "place": "shop-pay"}
    text = "\n".join(line.plain for line in boards.Face(s, sample.SESSIONS, open_).lines(70))
    talk = ["claude: ", "you: "] if state == "working" else ["you: ", "claude: "]  # who spoke last stands last
    places = [text.index(words) for words in (" shop-pay ", "invoices lead", *talk, "model Opus 5")]
    assert places == sorted(places), text


def test_a_session_of_opencode_has_its_card():
    s = {**sample.SESSIONS[1], "agent": "opencode", "team": None, "lead": False, "state": "waiting", "prompt": "Build it.", "reply": "I look."}
    text = "\n".join(line.plain for line in boards.Face(s, [s], False).lines(70))
    assert " OpenCode " in text and "you: Build it." in text and "opencode: I look." in text and "claude" not in text


def test_the_window_and_screen_use_the_live_tmux_position():
    assert boards.place("cx:1.2", (1, 2, False)) == "cx · window 1 screen 2"
    assert boards.place("cx:1.2", (1, 2, True)) == "cx · screen 2"
    assert boards.place("cx:1.2") == "cx · window 2 screen 3"


# ── The two sides of the talk (ui TST-N) ─────────────────────────────────────

LONG = {"en": "Add an index to the table of the orders, and say how long the search takes before and after it. " * 9,
        "zh": "给订单表加一个索引，并且说明加之前和加之后搜索各要多长时间，不要改动别的表。" * 9,
        "mixed": "给 orders 表加一个 index，然后 run the tests；说明 before 和 after 各要多久（以 ms 计）。" * 9}
RULE = "─"


def talk(width, open_=False, **over) -> list[Text]:
    return boards.Face({**sample.SESSIONS[0], **over}, sample.SESSIONS, open_).lines(width)


def cells(line: Text) -> list[tuple[str, str | None, bool]]:
    """What each cell of a line shows: the sign, the color behind it, and whether it is slanted."""
    out = []
    for at, sign in enumerate(line.plain):
        style = line.get_style_at_offset(b.CONSOLE, at)
        out += [(sign, style.bgcolor and style.bgcolor.name, bool(style.italic))] * cell_len(sign)
    return out


def boxes(lines, side) -> list[tuple[int, int, str, bool, str]]:
    """The rows of one side's box: its first cell and the one after its last, the bar, whether the words are slanted, and the words."""
    ground = b.TONE[look.SIDE[side][1]]
    out = []
    for line in lines:
        row = cells(line)
        at = [n for n, (_, behind, _) in enumerate(row) if behind == ground]
        if at:
            assert at == list(range(at[0], at[-1] + 1))
            bar = row[at.pop(0 if side == "claude" else -1)]
            assert not bar[2]  # a slanted bar has steps from row to row
            slanted = {row[n][2] for n in at if row[n][0] != " "}
            assert len(slanted) == 1
            out.append((min(at) - (side == "claude"), max(at) + 1 + (side == "you"), bar[0], slanted.pop(), "".join(row[n][0] for n in at)))
    return out


@pytest.mark.parametrize("open_", [False, True], ids=["folded", "open"])
@pytest.mark.parametrize("state", ["working", "waiting", "ready", "idle", "ended"])
@pytest.mark.parametrize("agent", ["claude", "codex", "opencode", "Custom"])
def test_each_side_has_its_ground_its_bar_and_its_type(state, open_, agent):
    lines = talk(70, open_, state=state, agent=agent, prompt="Build it.", reply="It is built.")
    (you,), (claude,) = boxes(lines, "you"), boxes(lines, "claude")
    assert you[1:4] == (70, "▐", True) and "you: Build it." in you[4] and you[0] > 35
    assert claude[0] == 0 and claude[2:4] == ("▌", False) and f"{agent.lower()}: It is built." in claude[4] and claude[1] < 35
    first, second = ("claude", "you") if state == "working" else ("you", "claude")
    rows = {side: next(n for n, line in enumerate(lines) if boxes([line], side)) for side in ("you", "claude")}
    assert rows[second] == rows[first] + 2 and lines[rows[first] + 1].plain == RULE * 70


@pytest.mark.parametrize("silent, side", [("reply", "you"), ("prompt", "claude")])
def test_one_side_alone_has_no_line_and_no_empty_box(silent, side):
    lines = talk(70, **{silent: None})
    assert boxes(lines, side) and not boxes(lines, "you" if side == "claude" else "claude")
    assert not any(RULE * 3 in line.plain for line in lines)


@pytest.mark.parametrize("width", [60, 100, 160])
def test_a_folded_card_grows_by_the_line_only(width):
    """Each side was one row when its words fit; nothing but the line came to them."""
    few = {"prompt": "Build it.", "reply": "It is built."}
    none, both = talk(width, prompt=None, reply=None), talk(width, **few)
    assert len(talk(width, prompt="Build it.", reply=None)) == len(talk(width, prompt=None, reply="It is built.")) == len(none) + 1
    assert len(both) == len(none) + 2 + 1


@pytest.mark.parametrize("words", LONG)
@pytest.mark.parametrize("width", [60, 100, 160])
def test_the_edges_of_a_box_are_straight(width, words):
    for open_, most in ((False, {"you": 2, "claude": 3}), (True, {"you": 6, "claude": 30})):
        lines = talk(width, open_, prompt=LONG[words], reply=LONG[words])
        for side, rows in most.items():
            box = boxes(lines, side)
            assert 1 < len(box) <= rows and len({(left, right) for left, right, *_ in box}) == 1, (side, box)
            left, right = box[0][:2]
            assert (right == width and left >= width // 10) if side == "you" else (left == 0 and right <= width - width // 10)
        assert boxes(lines, "you")[-1][4].rstrip().endswith("…") or open_
        assert all(line.cell_len <= width for line in lines if boxes([line], "you") or boxes([line], "claude"))


@pytest.mark.parametrize("width", [10, 17, 24])
def test_a_narrow_card_still_holds_its_boxes(width):
    lines = talk(width, prompt=LONG["mixed"], reply=LONG["zh"])
    assert all(line.cell_len <= width for line in lines if boxes([line], "you") or boxes([line], "claude"))
    assert all(len({row[:2] for row in boxes(lines, side)}) == 1 for side in ("you", "claude"))


@pytest.mark.parametrize("size", [(60, 60), (100, 60), (160, 60)], ids=lambda s: str(s[0]))
def test_the_boxes_stand_straight_on_the_screen(board, monkeypatch, size):
    """As they are painted, on a chosen card and on another."""
    async def steps(app, pilot):
        app.screen.query(boards.Card).first().focus()
        await pilot.pause(0.1)
        strips = app.screen._compositor.render_strips()
        for n, card in enumerate(app.screen.query(boards.Card)):
            face, rows = card.query_one(".face").region, {"you": [], "claude": []}
            for y in range(face.y, face.bottom):
                line = Text.assemble(*((part.text, part.style) for part in strips[y].crop(face.x, face.right)))
                for side in rows:
                    rows[side] += boxes([line], side)
            assert len(rows["you"]) == 2 and len(rows["claude"]) == 3, n
            assert {row[1:4] for row in rows["you"]} == {(face.width, "▐", True)} and len({row[0] for row in rows["you"]}) == 1
            assert {(row[0], *row[2:4]) for row in rows["claude"]} == {(0, "▌", False)} and len({row[1] for row in rows["claude"]}) == 1
    drive(monkeypatch, [made(n, "idle", prompt=LONG["mixed"], reply=LONG["zh"]) for n in range(2)], steps, size=size)


@pytest.mark.parametrize("by_state", [False, True], ids=["by project", "by state"])
def test_the_tab_stands_first_and_never_cuts_the_state(board, monkeypatch, by_state):
    async def steps(app, pilot):
        cards = {c.s["id"]: c for c in app.screen.query(boards.Card)}
        rows = screen(app)

        def top(n):
            at = cards[f"made-{n}"].region
            return rows[at.y][0][at.x:at.right]
        assert top(0).index(" my tab ") < top(0).index("○ idle")
        assert "a very" in top(1) and "○ idle  2h " in top(1).partition("…")[2]
        assert top(2).strip("╭─┏━ ").startswith("○ idle")
    long = "a very long name " * 12 + "of a tab"
    drive(monkeypatch, [made(0, "idle", tab="my tab"), made(1, "idle", tab=long), made(2, "idle", tab=None)], steps, by_state=by_state)


def chosen(app):
    return getattr(app.focused, "s", {}).get("name") or app.focused.id or type(app.focused).__name__


async def walk(app, pilot, *way):
    for key, name in way:
        await pilot.press(key)
        await pilot.pause(0.05)
        assert chosen(app) == name, (key, name, chosen(app))


def project(name, *numbers, **over):
    return [made(n, "idle", project=name, place=name, checkout=f"/c/{name}", cwd=f"/c/{name}", **over) for n in numbers]


def test_the_arrows_lead_over_the_grid(board, monkeypatch):
    """By project, two beside each other: card 0 and 1, below them 2; in the next project 3 and 4."""
    async def steps(app, pilot):
        app.screen.query(boards.Card).first().focus()
        await walk(app, pilot, ("right", "card 1"), ("left", "card 0"), ("down", "card 2"), ("right", "card 2"), ("up", "card 0"), ("right", "card 1"),
                   ("down", "card 2"), ("down", "card 3"), ("right", "card 4"), ("down", "card 4"), ("up", "card 2"), ("down", "card 3"),
                   ("left", "nav"), ("right", "card 3"), ("up", "card 2"), ("k", "card 0"), ("j", "card 2"), ("k", "card 0"))
        await pilot.press("up")
        await pilot.pause(0.05)
        assert isinstance(app.focused, Button) and app.focused.name == "project"
        await pilot.press("right")
        assert app.focused.name == "state"
        await pilot.press("left")
        await walk(app, pilot, ("down", "card 0"))
    drive(monkeypatch, project("alpha", 0, 1, 2) + project("beta", 3, 4), steps)


def test_quick_presses_are_all_counted(board, monkeypatch):
    async def steps(app, pilot):
        app.screen.query(boards.Card).first().focus()
        await pilot.pause(0.1)
        for keys, name in ((("down", "down", "right"), "card 4"), (("up", "up"), "card 0"), (("right", "down", "down", "right"), "card 4")):
            for key in keys:
                app.post_message(events.Key(key, None))
            await pilot.pause(0.3)
            assert chosen(app) == name, keys
    drive(monkeypatch, project("alpha", 0, 1, 2) + project("beta", 3, 4), steps)


def test_the_arrows_lead_over_the_columns(board, monkeypatch):
    """By state: idle holds card 0 and 1, working none, waiting card 2 and 3 with a teammate a step in."""
    async def steps(app, pilot):
        app.screen.query(boards.Card).first().focus()
        assert chosen(app) == "card 0"
        await walk(app, pilot, ("down", "card 1"), ("down", "card 1"), ("right", "card 3"), ("up", "card 2"), ("left", "card 0"), ("left", "nav"))
    mate = {"team": "t", "lead_session": "made-2", "agent_name": "card 3"}
    drive(monkeypatch, [made(0, "idle"), made(1, "idle"), made(2, "waiting", team="t", lead=True), made(3, "waiting", **mate)], steps, by_state=True)


@pytest.mark.parametrize("size", [(160, 50), (80, 24)], ids=["wide", "80x24"])
def test_the_chosen_card_is_plain_to_see(board, monkeypatch, size):
    async def steps(app, pilot):
        cards = list(app.screen.query(boards.Card))
        for card in cards:
            card.focus()
            await pilot.pause(0.1)
            assert [c for c in cards if c.styles.border.top[0] == "heavy"] == [card]
            assert card.styles.border.top[1].hex.lower() == look.PALETTE["key-cursor"].lower()
            assert card.region.y < app.size.height and card.query_one(".face", Static).region.y < app.size.height  # it came into sight
    drive(monkeypatch, project("alpha", 0, 1) + project("beta", 2), steps, size=size)


def test_on_a_card_that_waits_the_arrows_stay_in_the_line(board, monkeypatch):
    async def steps(app, pilot):
        await until(lambda: app.screen.query(".ask Input"))
        line = app.screen.query_one(".ask Input")
        line.focus()
        await pilot.press("a", "b", "left", "c")
        assert app.focused is line and line.value == "acb"
        await pilot.press("right", "down")
        await pilot.pause(0.05)
        assert chosen(app) == "card 1" and line.value == "acb"
    drive(monkeypatch, [made(0, "waiting", ask=sample._ask("prompt")), made(1, "idle")], steps, size=(100, 50))


def test_a_click_beside_the_cards_does_not_take_the_arrows_away(board, monkeypatch):
    async def steps(app, pilot):
        app.screen.query_one("#main").focus()
        await pilot.press("down")
        await pilot.pause(0.05)
        assert chosen(app) == "card 0"
    drive(monkeypatch, project("alpha", 0, 1), steps)


@pytest.mark.parametrize("agent,label", [("claude-code", "Claude Code"), ("codex", "Codex"), ("opencode", "OpenCode"), ("other", "other")])
@pytest.mark.parametrize("role", ["lead", "teammate", "solo"])
def test_agent_beside_team(agent, label, role):
    s = {**sample.SESSIONS[0], "agent": agent, "lead": role == "lead", "team": None if role == "solo" else "test"}
    for expanded in (False, True):
        text = "\n".join(line.plain for line in boards.Face(s, [s], expanded).lines(70))
        assert f" {label} " in text
        if role != "solo":
            assert role in text
