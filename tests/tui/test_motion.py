"""TST-I: what moves in the terminal dashboard. The signs blink, each state has its figure, and a card glides (ui DSGN-F)."""
import asyncio
import gc
import time
import weakref

import pytest
from rich.cells import cell_len
from textual import constants
from textual.widgets import Footer, Input, Static
from textual.widgets._footer import FooterKey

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


async def beats(at, pilot, look_at, count) -> dict:
    """What `look_at` gives at each of the next beats. They are made by hand: a busy machine makes them late, not wrong."""
    await until(lambda: at.beat > 1)  # the timer itself works
    assert at.pulse._interval == motion.BEAT_S == 0.5
    at.pulse.stop()
    seen = {}
    for beat in range(at.beat + 1, at.beat + 1 + count):
        while at.beat < beat:  # none is made while the board is laid
            at.step()
            await pilot.pause()
        seen[beat] = look_at()
    return seen


# ── The signs ────────────────────────────────────────────────────────────────

def test_working_blinks_once_a_second_and_waiting_once_in_two(board, monkeypatch):
    """A beat is half a second: working changes at each, waiting at every second one, the others never."""
    async def steps(app, pilot):
        seen = await beats(app.screen.query_one(boards.Board), pilot, lambda: [sign(app, n) for n in range(4)], 8)
        for n, (state, half) in enumerate({"working": 1, "waiting": 2, "ready": None, "idle": None}.items()):
            hue = look.STATE[state]
            for beat, signs in seen.items():
                lit = half is None or beat // half % 2 == 0
                assert signs[n] == (boards.LABEL[state][0], b.TONE[hue] if lit else look.tint(hue, motion.DARK)), (state, beat)  # it is always there
    drive(monkeypatch, [made(n, state) for n, state in enumerate(STATES)], steps)


def test_the_signs_blink_in_the_session_history(board, monkeypatch):
    """Only the sign: the word beside it stays as it is."""
    async def steps(app, pilot):
        grid = next(iter(app.screen.query(Grid)))
        at = next(i for i, row in enumerate(grid.order) if row["id"] == "alpha-1")

        def cell():
            text = grid.get_cell_at((at, 0))
            return text.plain.strip(), *(text.get_style_at_offset(app.console, x).color.triplet.hex for x in (1, 3))
        for beat, seen in (await beats(app.screen.query_one(motion.Signs), pilot, cell, 4)).items():
            assert seen == (pages.STATE["working"], look.tint("sky", motion.DARK) if beat % 2 else b.TONE["sky"], b.TONE["sky"]), beat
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
        at = app.screen.query_one(boards.Board)
        for n, state in enumerate(STATES):
            card(app, n).scroll_visible(animate=False)
            await pilot.pause(0.1)
            region = card(app, n).content_region

            def painted():
                rows = [text[region.x:region.right] for text, _ in screen(app)[region.y:region.bottom]]
                return rows[0][:motion.WIDE], (rows[0][motion.WIDE:], *rows[1:])
            seen = (await beats(at, pilot, painted, 6)).values()
            assert {picture for picture, _ in seen} == set(motion.FIGURES[state][0]), state
            texts = {text for _, text in seen}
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
    monkeypatch.setattr(motion, "GLIDE_S", 3)  # long enough to do something meanwhile, on a busy machine too
    return taken


def test_a_card_passes_the_places_between(board, monkeypatch):
    """It changes its column: from where it stood, over the rows and columns between, to where it stands, in less than a second."""
    assert 0.5 < motion.GLIDE_S < 1  # shorter is a jump
    taken = places_of(monkeypatch)
    set_off = motion.Flight.set_off
    monkeypatch.setattr(motion.Flight, "set_off", lambda self: None)
    sessions = [made(0, "idle"), *(made(n, "working") for n in range(1, 4))]

    async def steps(app, pilot):
        at = app.screen.query_one(boards.Board)
        start = motion.place(card(app, 0), at)
        sessions[0].update(state="working", name="card 9")
        await until(lambda: app.screen.query(motion.Flight) and app.screen.query(motion.Flight).last().is_mounted)
        flight, there = next(f for f in app.screen.query(motion.Flight) if f.card.s["id"] == "made-0"), card(app, 0)
        await pilot.pause(0.1)
        end = motion.place(there, at)
        assert there.opacity == 0 and end.x > start.x + 10 and end.y > start.y + 10  # one card is seen, not two
        way = []
        for step in range(11):
            flight.way = step / 10
            await pilot.pause()
            way.append(motion.place(flight, at))  # where it is on the screen
        assert way == [start.blend(end, step / 10) for step in range(11)]
        rows = {place.y for place in way}
        assert way[0] == start and way[-1] == end and len(rows) == 11
        flight.way = 0.0
        taken.clear()
        set_off(flight)  # and by itself
        await until(lambda: there.opacity == 1)
        own = [place for sid, _, place in taken if sid == "made-0"]
        assert own[-1] == end and any(start.y < place.y < end.y for place in own)
        assert [place.y for place in own] == sorted(place.y for place in own)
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


def test_a_flight_that_is_ended_early_gives_its_card_back(board, monkeypatch):
    """The card is unseen while its picture flies. It is seen again when the picture goes before it has landed."""
    taken, sessions = places_of(monkeypatch), [made(0, "working"), made(1, "working")]

    async def steps(app, pilot):
        monkeypatch.setattr(motion.Flight, "land", lambda self: None)
        sessions[0]["name"] = "card 9"
        await until(lambda: taken)
        assert card(app, 0).opacity == 0
        await app.screen.query(motion.Flight).remove()
        assert card(app, 0).opacity == card(app, 1).opacity == 1
    drive(monkeypatch, sessions, steps)


@pytest.mark.parametrize("ends", ["lands", "is taken away", "the program ends", "the animation never ends"])
def test_the_garbage_collection_rests_only_during_a_flight(board, monkeypatch, ends):
    taken, sessions = places_of(monkeypatch), [made(0, "working"), made(1, "working")]
    if ends == "the animation never ends":
        monkeypatch.setattr(motion.Flight, "set_off", lambda self: None)
        monkeypatch.setattr(motion, "GLIDE_S", 0.5)

    async def steps(app, pilot):
        assert gc.isenabled()
        sessions[0]["name"] = "card 9"
        await until(lambda: motion.Flight.aloft)
        assert taken and not gc.isenabled()
        if ends == "the program ends":
            return app.exit()
        if ends == "is taken away":
            await app.screen.query(motion.Flight).remove()
        await until(lambda: not app.screen.query(motion.Flight))
        assert gc.isenabled() and card(app, 0).opacity == 1
    drive(monkeypatch, sessions, steps)
    assert gc.isenabled() and not motion.Flight.aloft


def test_a_collection_somebody_else_switched_off_stays_off(board, monkeypatch):
    taken, sessions = places_of(monkeypatch), [made(0, "working"), made(1, "working")]

    async def steps(app, pilot):
        sessions[0]["name"] = "card 9"
        await until(lambda: motion.Flight.aloft)
        await until(lambda: not app.screen.query(motion.Flight))
        assert taken and not gc.isenabled()
    gc.disable()
    try:
        drive(monkeypatch, sessions, steps)
        assert not gc.isenabled()
    finally:
        gc.enable()


def test_a_page_left_during_a_flight_ends_nothing(board, monkeypatch):
    taken, sessions = places_of(monkeypatch), [made(0, "working"), made(1, "working")]

    async def steps(app, pilot):
        sessions[0]["name"] = "card 9"
        await until(lambda: taken)
        app.go("rules")
        await until(lambda: not app.screen.query(boards.Board))
        await pilot.pause(1)
        assert app.is_running
    drive(monkeypatch, sessions, steps)


def test_the_footer_lets_its_old_keys_go(board, monkeypatch):
    """Each time the keys change they are made anew. The old ones, kept, would make every collection longer."""
    async def steps(app, pilot):
        footer, seen, count = app.screen.query_one(Footer), weakref.WeakSet(), 0
        for _ in range(5):
            old = weakref.WeakSet(footer.query(FooterKey))
            count += len(old)
            seen |= old
            footer.refresh(recompose=True)
            await until(lambda: footer.query(FooterKey) and not any(key in old for key in footer.query(FooterKey)))
        assert count > 25
        await until(lambda: gc.collect() is not None and all(key.is_attached for key in seen))
        assert footer.query(FooterKey)
    drive(monkeypatch, [made(0, "working")], steps)


# ── The switch ───────────────────────────────────────────────────────────────

def test_without_animations_nothing_moves(board, monkeypatch):
    """TEXTUAL_ANIMATIONS=none: every state has its sign, its color and its figure, and a card is at once where it belongs."""
    taken = places_of(monkeypatch)
    sessions = [made(n, state) for n, state in enumerate(STATES)]

    async def steps(app, pilot):
        def shown():
            return [(sign(app, n), figure(app, n)) for n in range(4)]
        first = shown()
        await pilot.pause(2.5)
        assert shown() == first and app.screen.query_one(boards.Board).beat == 0
        for ((mark, color), picture), state in zip(first, STATES):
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
