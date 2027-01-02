"""The models a session asked with `ww ask`, on its card of `ww dashboard` (walter-worker-swarm PRD-BG; TST-EN, TST-EO)."""
import importlib.util
import re
import time
from pathlib import Path

from rich.cells import cell_len
from textual.widgets import Button, Static

from ww import look
from ww.asks import card as card_of
from ww.dashboard import look_sample as sample
from ww.tui import app as shell
from ww.tui import blocks as b
from ww.tui import board as boards

_spec = importlib.util.spec_from_file_location("motion_tests", Path(__file__).with_name("test_motion.py"))
_motion = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_motion)
until, made = _motion.until, _motion.made

ASTRA, OPUS, GLM = "codex gpt-6.3-astra", "claude claude-opus-5-6", "opencode glm-5.4"
TIME = r"(?:\d+h \d\dm|\d+m \d\ds|\d+s)"


def drive(steps, size=(160, 200)):
    """The Live page with the sessions of the `board`, through the real reading of the files."""
    import asyncio

    async def run():
        app = shell.Dashboard(start="live")
        async with app.run_test(size=size) as pilot:
            await until(lambda: len(app.screen.query(boards.Card)) and not app.screen.query_one(boards.Board).drawing.locked())
            await pilot.pause(0.2)
            await steps(app, pilot)
    asyncio.run(run())


def card(app, sid) -> boards.Card:
    return next(c for c in app.screen.query(boards.Card) if c.s["id"] == sid)


def lines(app, sid) -> list[str]:
    part = card(app, sid).query_one(".asked", Static)
    return ["".join(s.text for s in part.render_line(y)).rstrip() for y in range(part.size.height)] if part.display else []


def test_the_terminal_has_the_lines_of_the_page(board):
    board.asks.six(board.live)

    async def steps(app, pilot):
        *own, last = lines(app, "card-A")
        assert len(own) == 3 and all(re.fullmatch(rf"{re.escape(ASTRA)} · critic · {TIME}", line) for line in own) and last == "asked models: 1 more running, 10 done"
        times = [line.split(" · ")[-1] for line in own]
        assert [t.split("m")[0] for t in times] == ["1", "3", "5"]  # the newest call first
        running, failed = lines(app, "card-B")
        assert running.startswith(f"{ASTRA} · critic · 50m") and failed == f"{GLM} · critic · failed: not logged in"
        assert lines(app, "card-C") == ["asked models: 1 done"] and lines(app, "card-E") == [f"{ASTRA} · critic · failed: broken off"] and lines(app, "card-F") == []
        for sid in ("card-B", "card-D"):
            card(app, sid).action_fold()
        await pilot.pause(0.2)
        assert [line.split(" · ")[-1] for line in lines(app, "card-B")[1:]] == ["failed: not logged in", "failed: not ready", "done in 1s"]
        found = lines(app, "card-D")
        assert len(found) == 13 and found[-1] == "asked models: 3 more done" and found[3] == f"{OPUS} · critic · done in 1m 00s"
        assert [line.split(" · ")[-1].split()[0].rstrip(":") for line in found[1:12]] == ["failed"] * 2 + ["done"] * 9
        for sid in "ABCDEF":
            board.live.put(f"card-{sid}", "waiting")
        await until(lambda: lines(app, "card-A") == ["asked models: 4 running, 10 done"])
        assert len(lines(app, "card-D")) == 13  # it is open
        assert lines(app, "card-F") == []
    drive(steps)


def test_the_colors_of_the_states():
    for state, color in {"running": look.STATE["working"], "done": look.STATE["ready"], "failed": look.CHIP["failed"]}.items():
        text = boards.asked_line("codex", "m", "critic", state, "says", 40)
        assert text.get_style_at_offset(b.CONSOLE, text.plain.index("says")).color.name == look.PALETTE[color]


def test_a_running_line_counts(board, monkeypatch):
    board.live.put("one")
    board.asks.put("one", 130, ("codex", "running"))
    drawn = []
    real = boards.Face.upper
    monkeypatch.setattr(boards.Face, "upper", lambda self, width: drawn.append(1) or real(self, width))

    async def steps(app, pilot):
        def passed():
            minutes, seconds = re.fullmatch(rf"{re.escape(ASTRA)} · critic · (\d+)m (\d\d)s", lines(app, "one")[0]).groups()
            return int(minutes) * 60 + int(seconds)
        before, often = passed(), len(drawn)
        await pilot.pause(2)
        assert 1 <= passed() - before <= 3
        assert len(drawn) == often  # the rest of the card is not drawn again for it
    drive(steps)


NAMES = ("opencode", "m" * 60, "r" * 40)
SAYS = "failed: another model answered"


def test_the_state_is_never_cut():
    for width in range(10, 160):
        line = boards.asked_line(*NAMES, "failed", SAYS, width).plain
        assert cell_len(line) <= width
        assert line.endswith(SAYS) if width >= len(SAYS) else line.startswith("failed") and line.endswith("…"), (width, line)
    asks = [{**sample._asked("codex", "gpt-6.3-astra", "a\x1b[31mb", "failed", 5, 1, "stopped")}]
    face = boards.Face(made(0, "idle", asks=card_of(asks, "idle", time.time())), [], False)
    (line,) = [row for row in face.lines(60) if row.plain.startswith(f"{ASTRA} · ")]
    assert line.plain == "codex gpt-6.3-astra · a [31mb · failed: stopped"


def test_what_is_cut_first():
    seen = []
    for width in range(160, len(SAYS) - 1, -1):
        line = boards.asked_line(*NAMES, "failed", SAYS, width).plain
        whole = (line.startswith("opencode"), "r" * 40 in line, "m" * 60 in line)
        if not seen or seen[-1] != whole:
            seen.append(whole)
        if not whole[1]:
            assert "m" not in line.removesuffix(SAYS)
        if not whole[0]:
            assert "r" not in line.removesuffix(SAYS)
    assert seen == [(True, True, True), (True, True, False), (True, False, False), (False, False, False)]


def test_a_waiting_card_keeps_its_answers_in_sight(monkeypatch):
    asks = [sample._asked("codex", "gpt-6.3-astra", "critic", "running", 100 + n) for n in range(4)]
    waits = made(0, "waiting", since=time.time() - 9, prompt="Which one?", reply="Which color?", question="Which color?", asks=card_of(asks, "waiting", time.time()),
                 ask=sample._ask("choice", "Which color?", ("Green", "Blue", "Red")))

    async def steps(app, pilot):
        shown = "\n".join(text for text, _ in _motion.screen(app))
        assert "Which color?" in shown and "asked models: 4 running" in shown
        buttons = list(app.screen.query(".ask Button").results(Button))
        assert len(buttons) == 3 and all(app.screen.region.contains_region(button.region) and str(button.label) in shown for button in buttons)
    _motion.drive(monkeypatch, [waits], steps, size=(80, 24))
