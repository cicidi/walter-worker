"""TST-I: what moves in the terminal dashboard. The signs blink, each state has its figure, and a card glides (ui DSGN-F)."""
import asyncio
import gc
import time

import pytest
from rich.cells import cell_len
from textual import constants
from textual.widgets import Input, Static

from coworker import look
from coworker.dashboard import live
from coworker.dashboard import look_sample as sample
from coworker.tui import app as shell
from coworker.tui import blocks as b
from coworker.tui import board as boards
from coworker.tui import motion, pages
from coworker.tui.view import Grid

STATES = ["working", "waiting", "ready", "idle"]


def made(n, state, **over):
    """A made-up session that runs nowhere."""
    return {**sample.SESSIONS[5], "id": f"made-{n}", "name": f"card {n}", "state": state, "ask": None, "since": time.time() - 7200 - n, **over}


def drive(monkeypatch, sessions, steps, *, start="live", size=(160, 50), by_state=False, still=False):
    """The app with these sessions. `sessions` is asked for again every three seconds, so a test can change it."""
    monkeypatch.setattr(live, "live_sessions", lambda: {"now": time.time(), "sessions": [dict(s) for s in sessions]})
    monkeypatch.setattr(live, "answer", lambda *a: (409, "made up"))

    async def run():
        app = shell.Dashboard(start=start)
        app.live_by_state = by_state
        app.animation_level = "none" if still else "full"
        async with app.run_test(size=size) as pilot:
            await until(lambda: len(app.screen.query(boards.Card)) == len(sessions) if start == "live" else app.screen.query(Grid))
            await pilot.pause(0.2)
            await steps(app, pilot)
    asyncio.run(run())


async def until(true, seconds=8):
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "it did not happen in time"
        await asyncio.sleep(0.02)


def card(app, n) -> boards.Card | None:
    """None for the moment in which the board is made anew."""
    return next((c for c in app.screen.query(boards.Card) if c.s["id"] == f"made-{n}"), None)


def screen(app) -> list[tuple[str, list]]:
    """Each row of the terminal as it is painted: its text, and the color of each cell."""
    rows = []
    for strip in app.screen._compositor.render_strips():
        text, colors = "", []
        for part in strip:
            text += part.text
            color = part.style and part.style.color and part.style.color.triplet
            colors += [color.hex if color else None] * cell_len(part.text)
        rows.append((text, colors))
    return rows


def sign(app, n) -> tuple[str, str]:
    """The sign of a card as it is painted, and its color."""
    at = card(app, n).region
    text, colors = screen(app)[at.y]
    title = text[at.x:at.right]
    x = at.x + next(title.index(label[0]) for label in boards.LABEL.values() if label in title)
    return text[x], colors[x]


def figure(app, n) -> str:
    return card(app, n).query_one(motion.Figure).render().plain


async def watched(look_at, seconds) -> list:
    """What `look_at` gives, each time it is another, with the time since the one before."""
    seen, start = [], time.monotonic()
    while (now := time.monotonic()) < start + seconds:
        if not seen or seen[-1][0] != (value := look_at()):
            seen.append((look_at() if not seen else value, now))
        await asyncio.sleep(0.02)
    return seen


# ── The signs ────────────────────────────────────────────────────────────────

def test_working_blinks_once_a_second_and_waiting_once_in_two(board, monkeypatch):
    async def steps(app, pilot):
        seen = await watched(lambda: tuple(sign(app, n) for n in range(4)), 6)
        for n, (state, half) in enumerate({"working": 0.5, "waiting": 1.0, "ready": None, "idle": None}.items()):
            signs = [(signs[n], at) for signs, at in seen]
            changes = [at for (one, _), (other, at) in zip(signs, signs[1:]) if one != other]
            assert {mark for (mark, _), _ in signs} == {boards.LABEL[state][0]}  # it is always there, lit or dark
            colors = {color for (_, color), _ in signs}
            if half is None:
                assert colors == {b.TONE[look.STATE[state]]}, state
                continue
            assert colors == {b.TONE[look.STATE[state]], look.tint(look.STATE[state], motion.DARK)}, state
            apart = (changes[-1] - changes[0]) / (len(changes) - 1)
            assert half * 0.8 < apart < half * 1.25, (state, apart)
    drive(monkeypatch, [made(n, state) for n, state in enumerate(STATES)], steps)


def test_the_signs_blink_in_the_session_history(board, monkeypatch):
    """Only the sign: the word beside it, the row, and what was scrolled to stay."""
    async def steps(app, pilot):
        grid = next(iter(app.screen.query(Grid)))
        at = next(i for i, row in enumerate(grid.order) if row["id"] == "alpha-1")

        def cell():
            text = grid.get_cell_at((at, 0))
            return text.plain, text.get_style_at_offset(app.console, 1).color.triplet.hex, text.get_style_at_offset(app.console, 3).color.triplet.hex
        seen = await watched(cell, 3)
        sky = b.TONE["sky"]
        assert {text.strip() for (text, *_), _ in seen} == {pages.STATE["working"]}
        assert {color for (_, color, _), _ in seen} == {sky, look.tint("sky", motion.DARK)} and {word for (*_, word), _ in seen} == {sky}
        assert len(seen) >= 5
    drive(monkeypatch, [made(0, "working", id="alpha-1")], steps, start="sessions")


# ── The figures ──────────────────────────────────────────────────────────────

def test_each_state_has_its_figure_of_one_width():
    assert list(motion.FIGURES) == ["working", "idle", "waiting", "ready"]
    pictures = [set(frames) for frames, _ in motion.FIGURES.values()]
    assert all(len(frames) > 1 for frames in pictures) and len(set.union(*pictures)) == sum(map(len, pictures))
    for picture in set.union(*pictures):
        assert len(picture) == cell_len(picture) == motion.WIDE and all(cell_len(c) == 1 for c in picture)  # nothing joined, nothing two cells wide


@pytest.mark.parametrize("size,by_state", [((160, 50), True), ((80, 24), False)], ids=["wide, by state", "80x24, by project"])
def test_the_figures_move_and_no_text_does(board, monkeypatch, size, by_state):
    """The figure stands before the first words of the card, on every card, whatever its width. No word is under it."""
    async def steps(app, pilot):
        for n, state in enumerate(STATES):
            card(app, n).scroll_visible(animate=False)
            await pilot.pause(0.1)
            region = card(app, n).content_region

            def painted():
                rows = [text[region.x:region.right] for text, _ in screen(app)[region.y:region.bottom]]
                return rows[0][:motion.WIDE], (rows[0][motion.WIDE:], *rows[1:])
            seen = await watched(painted, 2.6)
            assert {picture for (picture, _), _ in seen} == set(motion.FIGURES[state][0]), state
            texts = {text for (_, text), _ in seen}
            assert len(texts) == 1, state
            first = next(iter(texts))[0]
            assert first.startswith(f" card {n}" if by_state else (" you: Read my notes", " claude: I have read")), first
    drive(monkeypatch, [made(n, state) for n, state in enumerate(STATES)], steps, size=size, by_state=by_state)


def test_a_closed_card_has_no_figure_and_no_gap(board, monkeypatch):
    async def steps(app, pilot):
        assert not card(app, 0).query_one(motion.Figure).display
        assert card(app, 0).query_one(".face", Static).render_line(0).text.startswith("you: ")
    drive(monkeypatch, [made(0, "ended", since=time.time() - 5)], steps)


def test_the_timer_stops_when_no_card_is_in_sight(board, monkeypatch):
    async def steps(app, pilot):
        at = app.screen.query_one(boards.Board)
        await until(lambda: at.beat > 1)
        app.open("Something else", lambda: [b.Note("above the board")])
        await until(lambda: not at.pulse._active.is_set())
        beat = at.beat
        await asyncio.sleep(1.3)
        assert at.beat == beat
        app.screen.dismiss()
        await until(lambda: at.beat > beat + 1)
    drive(monkeypatch, [made(0, "working")], steps)


# ── The glide ────────────────────────────────────────────────────────────────

def places_of(monkeypatch) -> list:
    """Every place a flight takes. Each is written down as it is taken: a look now and then sees a jump."""
    taken, real = [], motion.Flight.offset_to

    def offset_to(self, at):
        taken.append((self.card.s["id"], time.monotonic(), at))
        real(self, at)
    monkeypatch.setattr(motion.Flight, "offset_to", offset_to)
    return taken


def test_a_card_passes_the_places_between(board, monkeypatch):
    """It changes its column: from where it stood, over many rows and columns, to where it stands, in less than a second."""
    taken = places_of(monkeypatch)
    sessions = [made(0, "idle"), *(made(n, "working") for n in range(1, 4))]

    async def steps(app, pilot):
        at, start = app.screen.query_one(boards.Board), motion.place(card(app, 0), app.screen.query_one(boards.Board))
        sessions[0].update(state="working", name="card 9")
        await until(lambda: any(sid == "made-0" for sid, *_ in taken))
        there = card(app, 0)
        assert there.opacity == 0  # one card, not two
        await until(lambda: not app.screen.query(motion.Flight))
        way = [(when, place) for sid, when, place in taken if sid == "made-0"]
        end = motion.place(there, at)
        rows, columns = [place.y for _, place in way], [place.x for _, place in way]
        assert way[0][1] == start and way[-1][1] == end and end.x > start.x and end.y > start.y + 10
        assert rows == sorted(rows) and columns == sorted(columns)
        assert len(set(rows)) > 6 and len(set(columns)) > 6
        moved = [when for (_, before), (when, place) in zip(way, way[1:]) if before != place]
        assert moved[-1] - moved[0] < 1
        assert there.opacity == 1 and gc.isenabled()
    drive(monkeypatch, sessions, steps, by_state=True)


def test_a_card_that_stays_does_not_fly(board, monkeypatch):
    taken, sessions = places_of(monkeypatch), [made(0, "working"), made(1, "working")]

    async def steps(app, pilot):
        sessions.append(made(5, "working"))
        await until(lambda: len(app.screen.query(boards.Card)) == 3)
        await pilot.pause(0.3)
        assert taken == []  # the new one stands behind them, and comes from nowhere
    drive(monkeypatch, sessions, steps)


def test_the_focus_and_the_keys_go_with_a_card(board, monkeypatch):
    taken, sessions = places_of(monkeypatch), [made(0, "working"), made(1, "working"), made(2, "working")]

    async def steps(app, pilot):
        card(app, 0).focus()
        await pilot.pause(0.1)
        sessions[0]["name"] = "card 9"
        await until(lambda: taken)
        await until(lambda: card(app, 0).has_focus)
        assert app.screen.query(motion.Flight)
        await pilot.press("enter")  # while it flies
        assert card(app, 0).kept["open"]
        await until(lambda: not app.screen.query(motion.Flight))
        assert card(app, 0).has_focus and card(app, 0).opacity == 1
    drive(monkeypatch, sessions, steps)


@pytest.mark.parametrize("use", ["open", "typed in"])
def test_a_card_in_use_is_not_moved(board, monkeypatch, use):
    """Nor is any other while it is in use. A card left open stands at its new place without a flight."""
    taken = places_of(monkeypatch)
    sessions = [made(0, "waiting", ask=sample._ask("prompt")), made(1, "working"), made(2, "working")]

    async def steps(app, pilot):
        await until(lambda: app.screen.query(".ask Input"))
        mine = card(app, 0)
        if use == "open":
            mine.focus()
            await pilot.press("enter")
        else:
            app.screen.query_one(".ask Input", Input).focus()
            await pilot.press(*"yes")
        await pilot.pause(0.2)
        stood = mine.region
        sessions[0]["name"] = "card 9"
        await until(lambda: "card 9" in (mine.border_title or ""))
        await pilot.pause(0.3)
        assert card(app, 0) is mine and mine.region == stood and taken == []
        if use == "typed in":
            assert app.focused.value == "yes"
            return
        app.screen.query_one("#views Button").focus()
        await until(lambda: card(app, 0) not in (mine, None) and {sid for sid, *_ in taken})
        await until(lambda: not app.screen.query(motion.Flight))
        assert "made-0" not in {sid for sid, *_ in taken} and card(app, 0).kept["open"]
    drive(monkeypatch, sessions, steps)


def test_a_page_left_during_a_flight_ends_nothing(board, monkeypatch):
    taken, sessions = places_of(monkeypatch), [made(0, "working"), made(1, "working")]

    async def steps(app, pilot):
        sessions[0]["name"] = "card 9"
        await until(lambda: taken)
        app.go("rules")
        await until(lambda: not app.screen.query(boards.Board))
        await pilot.pause(1)
        assert app.is_running and gc.isenabled() and not motion.Flight.aloft
    drive(monkeypatch, sessions, steps)


# ── The switch ───────────────────────────────────────────────────────────────

def test_without_animations_nothing_moves(board, monkeypatch):
    """TEXTUAL_ANIMATIONS=none: every state has its sign, its color and its figure, and a card is at once where it belongs."""
    taken = places_of(monkeypatch)
    sessions = [made(n, state) for n, state in enumerate(STATES)]

    async def steps(app, pilot):
        seen = await watched(lambda: tuple((sign(app, n), figure(app, n)) for n in range(4)), 2.5)
        assert len(seen) == 1
        for (mark, color), picture, state in zip(*zip(*seen[0][0]), STATES):
            assert (mark, color, picture) == (boards.LABEL[state][0], b.TONE[look.STATE[state]], motion.FIGURES[state][0][0])
        before = card(app, 0)
        sessions[0]["name"] = "card 9"
        await until(lambda: card(app, 0) not in (before, None))
        await pilot.pause(0.1)
        assert taken == [] and card(app, 0).opacity == 1
    drive(monkeypatch, sessions, steps, still=True)


def test_the_switch_is_textuals_own(monkeypatch):
    monkeypatch.setenv("TEXTUAL_ANIMATIONS", "none")
    assert constants._get_textual_animations() == "none"
    monkeypatch.setattr(constants, "TEXTUAL_ANIMATIONS", "none")
    assert not motion.moves(shell.Dashboard())
