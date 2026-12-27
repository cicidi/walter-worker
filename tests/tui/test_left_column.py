"""The left column of `ww dashboard` is a row of keys, and the key of the open page is pressed in (ui TST-H)."""
from __future__ import annotations

import pytest
from textual import events

from coworker import look
from coworker.tui.app import PAGES

from test_tui import drive, settle, until

LABELS = [label for _, label, *_ in PAGES]
GROUPS = ["Session", "Analysis", "Insight", "Documents"]


def lines(column) -> list[tuple[str, dict[str, set[str]]]]:
    """What is in sight of the column, line by line: the text, and for each color of the ground the characters on it."""
    out = []
    for y in range(column.scrollable_content_region.height):
        text, grounds = "", {}
        for part in column.render_line(y):
            text += part.text
            if part.style and part.style.bgcolor:
                grounds.setdefault(part.style.bgcolor.get_truecolor().hex, set()).update(part.text)
        out.append((text, grounds))
    return out


def name(text: str) -> str:
    return text.strip(" ▌▐▛▀▄▟│▕")


def on(column, color: str) -> list[str]:
    """The names that stand on a ground of this color."""
    return [name(text) for text, grounds in lines(column) if look.PALETTE[color] in grounds and name(text)]


def tall(column) -> list[str]:
    """The names with an edge above and below them: the keys that are pressed in."""
    said = [text for text, _ in lines(column)]
    return [name(said[y]) for y in range(1, len(said) - 1) if "▀▀" in said[y - 1] and "▄▄" in said[y + 1]]


@pytest.mark.parametrize("size", [(160, 50), (80, 24)], ids=["wide", "80x24"])
def test_the_key_of_the_open_page_alone_is_pressed_in(board, size):
    async def steps(app, pilot):
        nav = app.query_one("#nav")
        for path, label, *_ in PAGES:
            app.go(path)
            await settle(app, pilot)
            app.screen.add_class("nav-open")  # on a small screen the column is hidden; here it is only looked at
            await pilot.pause(0.05)
            assert tall(nav) == [label] == on(nav, "key-down")
            assert on(nav, "key") == [other for other in LABELS if other != label] and on(nav, "key-cursor") == []
            names = [name(text) for text, _ in lines(nav)]
            assert set(names) - {""} == {*LABELS, *GROUPS}  # nothing is lost, also at 80 by 24
            starts = {text.index(name(text)) for text, _ in lines(nav) if name(text) in LABELS}
            assert len(starts) == 1, "the keys do not stand in one line"
    drive(steps, size=size)


@pytest.mark.parametrize("size", [(160, 50), (80, 24)], ids=["wide", "80x24"])
def test_the_cursor_is_seen_from_the_first_left(board, size):
    async def steps(app, pilot):
        nav = app.query_one("#nav")
        assert on(nav, "key-cursor") == []
        await pilot.press("left")
        await pilot.pause(0.05)
        assert app.focused is nav and on(nav, "key-cursor") == ["Session history"] == tall(nav)
        await pilot.press("down", "down")
        await pilot.pause(0.05)
        assert on(nav, "key-cursor") == ["Tools and skills"] and tall(nav) == ["Session history"] == on(nav, "key-down")
        app.action_filters()  # the keyboard goes elsewhere, and the cursor with it
        await until(pilot, lambda: app.focused is not nav)
        await pilot.pause(0.05)
        assert on(nav, "key-cursor") == [] and tall(nav) == ["Session history"]
        app.action_pages()
        await until(pilot, lambda: app.focused is nav)
        await pilot.pause(0.05)
        assert on(nav, "key-cursor") == ["Session history"]
        await pilot.press("down", "enter")
        await settle(app, pilot)
        app.screen.add_class("nav-open")
        await pilot.pause(0.05)
        assert app.path == "memory" and tall(nav) == ["Memory"] and on(nav, "key-cursor") == []
    drive(steps, size=size, start="sessions")


def test_the_cursor_waits_while_another_window_is_in_front(board):
    async def steps(app, pilot):
        nav = app.query_one("#nav")
        await pilot.press("left", "down")
        await pilot.pause(0.05)
        app.post_message(events.AppBlur())
        await until(pilot, lambda: not nav.has_focus)
        await pilot.pause(0.05)
        assert on(nav, "key-cursor") == []
        app.post_message(events.AppFocus())
        await until(pilot, lambda: nav.has_focus)
        await pilot.pause(0.05)
        assert on(nav, "key-cursor") == ["Memory"]
    drive(steps, start="sessions")


def test_a_low_window_scrolls_and_loses_no_page(board):
    async def steps(app, pilot):
        nav = app.query_one("#nav")
        for path, label, *_ in PAGES:
            app.go(path)
            await settle(app, pilot)
            assert tall(nav) == [label], "the key of the open page is out of sight"
        await pilot.press("left", "home")
        found = set()
        for label in LABELS:
            await pilot.pause(0.05)
            assert on(nav, "key-cursor") == [label]
            found |= {name(text) for text, _ in lines(nav)}
            await pilot.press("down")
        assert found - {""} == {*LABELS, *GROUPS}
        await pilot.press("home")
        app.action_filters()
        app.query_one("#main").focus()
        await until(pilot, lambda: app.focused is not nav)
        await pilot.pause(0.05)
        assert tall(nav) == ["Spec"]
        await pilot.resize_terminal(160, 50)
        await pilot.pause(0.1)
        await pilot.resize_terminal(160, 12)
        await pilot.pause(0.1)
        assert tall(nav) == ["Spec"]
    drive(steps, size=(160, 12))


def test_the_mouse_opens_the_page_of_each_key(board):
    async def steps(app, pilot):
        nav = app.query_one("#nav")

        async def click(words: str):
            y = next(y for y, (text, _) in enumerate(lines(nav)) if name(text) == words)
            await pilot.click("#nav", offset=(6, y + nav.scrollable_content_region.y - nav.region.y))
            await settle(app, pilot)
        for path, label, *_ in (*PAGES[::-1], PAGES[3]):
            await click(label)
            assert app.path == path and tall(nav) == [label]
        app.go("sessions")
        await settle(app, pilot)
        await click("Analysis")  # a group is no key
        assert app.path == "sessions"
    drive(steps)


@pytest.mark.parametrize("size", [(160, 50), (80, 24)], ids=["wide", "80x24"])
def test_the_sample_page_shows_the_column_at_rest_and_with_the_keyboard(board, size):
    async def steps(app, pilot):
        rest, held = app.screen.query(".sample-keys .keys")
        assert tall(rest) == tall(held) == ["Live"]
        assert on(rest, "key-cursor") == [] and on(held, "key-cursor") == ["Memory"]
        assert {name(text) for text, _ in lines(rest)} - {""} == {*LABELS, *GROUPS}  # whole: nobody can scroll in it by key
        assert tall(app.query_one("#nav")) == []  # the sample page has no key of its own
    drive(steps, size=size, start="look")


def test_the_ground_of_the_cursor_has_a_name_of_its_own():
    assert look.PALETTE["key-cursor"] not in {look.PALETTE[c] for c in ("key", "key-down", "key-light", "key-dark", "ocean-900")}
