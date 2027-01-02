"""A waiting session of OpenCode on the board of the terminal dashboard (cicidi/walter-worker#273).

The board draws and sends what `ask` holds. The requests are those recorded from OpenCode 1.19.5; only the door of its
plugin is a stand-in (tests/python/test_live_opencode.py has what stands between the two).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from textual.widgets import Button, Input

from ww.dashboard import live, opencode_asks as asks

from test_tui import drive_live, press, seen, until

REQUESTS = Path(__file__).parents[1] / "python" / "fixtures" / "live_opencode"


@pytest.fixture
def opencode(board, monkeypatch):
    """One waiting session of OpenCode in pane %9. Each test names the requests that are open; what is sent is returned."""
    def of(*names: str, state: str = "waiting") -> list:
        sent, waiting = [], []
        for n, name in enumerate(names, 1):
            said = json.loads((REQUESTS / f"{name}.json").read_text(encoding="utf-8"))
            waiting.append({"request": {**said["request"], "id": f"per_{n}", "sessionID": "one"}, "tool": said["tool"], "args": said["args"]})

        def door(entry, line, wait=1):
            if "ask" in line:
                return {"open": waiting}
            sent.append((line["request"], line["reply"]))
            waiting[:] = [one for one in waiting if one["request"]["id"] != line["request"]]
            return {"done": True}
        monkeypatch.setattr(asks, "_door", door)
        monkeypatch.setattr(live, "_opencode_panes", lambda records: {sid: {"pid": 1, "tmux": "oc", "pane": "%9", "door": "x"} for sid in records})
        monkeypatch.setattr(live, "process_runs", lambda folder: True)
        board.live.put("one", state, agent="opencode", tool="bash", detail="look around")
        del board.live.alive["one"]  # Claude Code's list does not have it
        return sent
    return of


@pytest.mark.parametrize(("answer", "reply"), [("1. Allow once", "once"), ("2. Reject, with 1 more request of this session; its turn ends", "reject")])
def test_a_permission_is_shown_whole_and_answered(opencode, answer, reply):
    sent = opencode("bash_workdir", "edit")

    async def steps(app, pilot):
        # The answers are there before the board has given its parts a size; a line without one shows nothing.
        await until(pilot, lambda: all(t in seen(app) for t in ("folder: sub", "OpenCode asks to run a command", "1 more after it")))
        assert len(app.screen.query("Button.answer")) == 2
        assert not app.screen.query(".ask Input")
        press(app, answer)
        await until(pilot, lambda: sent == [("per_1", reply)])
    drive_live(steps)


def test_a_request_for_the_terminal_has_a_reason_and_no_buttons(opencode):
    sent = opencode("mcp")

    async def steps(app, pilot):
        await until(pilot, lambda: asks.UNKNOWN in " ".join(seen(app).split()))
        assert not app.screen.query("Button.answer") and not app.screen.query(".ask Input")
    drive_live(steps)
    assert sent == []


def test_a_command_that_a_terminal_can_turn_round_is_answered_on_the_page(opencode, monkeypatch):
    """Many terminals draw words written from right to left in the other order, and no program can tell which ones do."""
    sent = opencode("bash")
    shown = asks._shown
    monkeypatch.setattr(asks, "_shown", lambda waiting: {**shown(waiting), "command": 'cp "\u05d0\u05d0" "\u05d1\u05d1"'})

    async def steps(app, pilot):
        await until(pilot, lambda: "answer on the web page" in " ".join(seen(app).split()))
        assert not app.screen.query("Button.answer") and not app.screen.query(".ask Input")
    drive_live(steps)
    assert sent == []


def test_an_idle_session_has_no_line_to_type(opencode):
    opencode(state="idle")

    async def steps(app, pilot):
        await until(pilot, lambda: "OpenCode" in seen(app))
        assert not app.screen.query(Input).filter(".ask Input") and not app.screen.query(".ask").first().query(Button)
    drive_live(steps)
