"""TST-K and TST-M: a card says things in one order, and the arrow keys choose one (ui PRD-I, PRD-J)."""
import importlib.util
from pathlib import Path

import pytest
from textual import events
from textual.widgets import Button, Static

from coworker import look
from coworker.dashboard import look_sample as sample
from coworker.tui import board as boards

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
