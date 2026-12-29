"""A waiting session of Codex on the board of the terminal dashboard (cicidi/walter-worker#275).

The board draws and sends what `ask` holds, so only the name in the empty line is its own for Codex. These tests run it on the
screens captured from Codex, through the real reading and the real sending; only tmux is a stand-in.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from textual.widgets import Button, Input

from ww import codex_title
from ww.dashboard import answers, live

from test_tui import drive_live, press, seen, type_in, until

SCREENS = Path(__file__).parents[1] / "python" / "fixtures" / "live_answers" / "codex"


class Tmux:
    """Shows a captured screen, and after "No" the next one; keeps what is sent."""

    def __init__(self, name: str):
        self.name, self.sent = name, []

    def __call__(self, *args, data=None):
        if args[0] == "capture-pane":
            return subprocess.CompletedProcess(args, 0, (SCREENS / f"{self.name}.txt").read_bytes().rstrip() + b" one\n", b"")
        self.sent.append(data.decode() if data else args[-1] if args[0] == "send-keys" else "")
        if self.sent == ["3"]:
            self.name = "interrupted"
        return subprocess.CompletedProcess(args, 0, b"", b"")

    def keys(self) -> list[str]:
        return [key for key in self.sent if key]


@pytest.fixture
def codex(board, monkeypatch):
    """One waiting session of Codex in pane %9. Each test names its screen."""
    def of(name: str | None, titled: bool = True, state: str = "waiting") -> Tmux:
        tmux = Tmux(name)
        monkeypatch.setattr(answers, "_tmux", tmux)
        monkeypatch.setattr(live, "_codex_panes", lambda sids: {"one": {"tmux": "cx", "pane": "%9"}} if name else {})
        monkeypatch.setattr(live, "process_runs", lambda folder: True)
        monkeypatch.setattr(codex_title, "is_set", lambda: titled)
        board.live.put("one", state, agent="codex")
        del board.live.alive["one"]  # Claude Code's list does not have it
        return tmux
    return of


def test_an_approval_is_shown_and_allowed(codex):
    tmux = codex("cmd")

    async def steps(app, pilot):
        # The answers are there before the board has given its parts a size; a line without one shows nothing.
        await until(pilot, lambda: "touch probe.txt && echo SECRET_TOKEN=abc123" in seen(app))
        assert "1. Yes, proceed" in seen(app) and len(app.screen.query("Button.answer")) == 3
        press(app, "1. Yes, proceed")
        await until(pilot, lambda: tmux.keys() == ["1"])
    drive_live(steps)


def test_a_tab_in_a_command_is_seen(codex, monkeypatch):
    codex("tab_180")
    call = {"text": "touch\ta.txt \U0001f468\u200d\U0001f469.txt"}
    monkeypatch.setattr(answers.codex_files, "open_calls", lambda sid: [call])

    async def steps(app, pilot):
        await until(pilot, lambda: re.search(r"touch\s+a\.txt", seen(app)))
        assert "toucha" not in seen(app)
    drive_live(steps)


def test_the_line_names_codex_and_offers_no_command_of_claude_code(codex):
    codex("cmd")

    async def steps(app, pilot):
        await until(pilot, lambda: app.screen.query(".ask Input"))
        line = app.screen.query(".ask Input").first()
        assert line.placeholder.startswith("No, and tell Codex what to do instead")
        app.known.commands, app.known.prompts = ["/research"], [("rerun the tests", "")]
        assert await line.suggester.get_suggestion("/re") is None
        assert await line.suggester.get_suggestion("re") == "rerun the tests"
    drive_live(steps)


def test_an_approval_is_refused_with_what_to_do_instead(codex):
    tmux = codex("cmd")

    async def steps(app, pilot):
        await type_in(app, pilot, ["o", "k", "enter"])
        await until(pilot, lambda: tmux.keys() == ["3", "ok", "Enter"])
    drive_live(steps)


@pytest.mark.parametrize(("name", "why"), [("title", answers.FORGED), ("long", answers.CUT), (None, answers.NO_PANE)])
def test_what_takes_no_answer_says_why(codex, name, why):
    tmux = codex(name)

    async def steps(app, pilot):
        await until(pilot, lambda: f"answer in the terminal: {why}" in " ".join(seen(app).split()))
        assert not app.screen.query(".ask").first().query(Button) and not app.screen.query(".ask").first().query(Input)
    drive_live(steps)
    assert not tmux.sent


@pytest.mark.parametrize("state", ["waiting", "idle"])
def test_without_the_title_the_card_says_what_to_add(codex, state):
    codex(None, titled=False, state=state)

    async def steps(app, pilot):
        await until(pilot, lambda: 'add terminal_title = ["thread-id"] under [tui]' in " ".join(seen(app).split()))
        assert not app.screen.query(".ask").first().query(Button) and not app.screen.query(".ask").first().query(Input)
    drive_live(steps)
