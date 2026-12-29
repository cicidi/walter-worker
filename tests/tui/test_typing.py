"""The lines to type in: what completes a text, how it is taken, and the way out with ← (ui TST-J)."""
from __future__ import annotations

import asyncio
import gc
import json
import threading

import pytest
from textual.widgets import Input

from ww.tui import board as boards
from ww.tui import hints
from ww.tui.app import Detail
from ww.tui.blocks import SearchBar
from ww.tui.view import Line

from test_tui import ASK, _asking, drive, drive_live, press, settle, type_in, until

PROMPT = {"kind": "prompt", "question": "", "answers": [], "free": "", "mark": "p", "suggestion": None}


def offered(typed: str, prompts=(), suggested=None, commands=()) -> str | None:
    """The whole text that is offered in a line of the project `here`."""
    known = hints.Known()
    known.prompts, known.commands = list(prompts), list(commands)
    return asyncio.run(hints.PromptHints(known, "here", lambda: suggested).get_suggestion(typed))


# ── The word being typed ─────────────────────────────────────────────────────

def test_a_word_in_the_middle_of_a_sentence_is_completed():
    prompts = [("open the dashboard", "here"), ("the dashboard and the dashes", "here"), ("JSON please", "here")]
    assert offered("Please look at the Dash", prompts) == "Please look at the Dashboard"  # used most, and what was typed stays as it was
    assert offered("it is JS", prompts) == "it is JSON"
    assert offered("see the dashboard", prompts) is None  # it is whole
    assert offered("see the zzz", prompts) is None and offered("see the dash ", prompts) is None


def test_whole_prompts_come_before_words_and_the_project_before_the_others():
    there = [("deployment", "there")] * 3
    assert offered("dep", [*there, ("deploy it now", "here")]) == "deploy it now"
    assert offered("please dep", [*there, ("deploy it now", "here")]) == "please deploy"
    assert offered("please dep", there) == "please deployment"
    assert offered("please dep", [("deploy it now", "here")], suggested="Run the dependency check") == "please dependency"
    assert offered("run", [("run away", "here")], suggested="Run the dependency check") == "Run the dependency check"


CHINESE = [("然后测试一下", "here"), ("先测试再提交", "here"), ("测试通过了吗", "there"), ("把文档写完", "there"), ("看看文档", "there"), ("用dashboard看", "here")]


@pytest.mark.parametrize("typed, whole", [
    ("帮我把测", "帮我把测试"),  # without spaces, and no further than what mostly follows
    ("帮我测试", None),
    ("改一下文", "改一下文档"),  # known in another project only
    ("请看 README 的文", "请看 README 的文档"),
    ("先用dash", "先用dashboard"),  # Latin letters right after Chinese ones, and the Chinese ones after them are no part of the word
    ("把文", "把文档写完"),  # a whole prompt still comes first
    ("我看龘", None),
])
def test_chinese(typed, whole):
    assert offered(typed, CHINESE) == whole


def test_chinese_from_the_suggestion():
    assert offered("现在提交", [], suggested="先提交代码") == "现在提交代码"
    assert offered("现在提", [], suggested="先提交代码") is None  # one character says too little


# ── Commands and skills ──────────────────────────────────────────────────────

def test_a_slash_offers_the_commands_and_skills_on_the_disk(tmp_path, monkeypatch):
    claude = tmp_path / "claude"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(claude))
    assert hints.commands() == []  # no Claude Code on this machine
    top, usual, off = (tmp_path / name for name in ("top", "usual", "off"))
    for path in (claude / "skills/graph/SKILL.md", claude / "commands/ship.md", claude / "skills/empty/notes.md",
                 top / "research/SKILL.md", usual / "skills/feature/SKILL.md", usual / "commands/plan.md", off / "skills/hidden/SKILL.md"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
    (claude / "plugins").mkdir()
    (claude / "plugins/installed_plugins.json").write_text(json.dumps({"plugins": {
        f"{p.name}@market": [{"scope": "user", "installPath": str(p)}] for p in (top, usual, off)}}))
    (claude / "settings.json").write_text(json.dumps({"enabledPlugins": {"top@market": True, "usual@market": True, "off@market": False}}))
    found = hints.commands()
    assert found == ["/feature", "/graph", "/plan", "/research", "/ship", "/top:research", "/usual:feature", "/usual:plan"]
    prompts = [("/results are in", "here"), ("research the reasons", "here")]
    assert offered("/re", prompts, commands=found) == "/research"
    assert offered("/top", prompts, commands=found) == "/top:research"
    assert offered("/rea", prompts, commands=found) is None  # no word makes a command that does not exist
    assert offered("/research the rea", prompts, commands=found) == "/research the reasons"
    assert offered("see /gra", prompts, commands=found) is None  # only at the start


def test_a_plugin_that_shares_its_folder_offers_only_the_skills_the_marketplace_lists(tmp_path, monkeypatch):
    """Three plugins are made from one folder of imported skills, so twelve commands were offered that do not exist."""
    claude, shared = tmp_path / "claude", tmp_path / "import-skills"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(claude))
    for name in ("humanizer", "wayfinder", "implement"):
        (shared / name).mkdir(parents=True)
        (shared / name / "SKILL.md").write_text("x")
    listed = {"one": ["./humanizer"], "two": ["./wayfinder", "./implement"], "all": ["./"]}
    market = claude / "plugins/marketplaces/market/.claude-plugin/marketplace.json"
    market.parent.mkdir(parents=True)
    market.write_text(json.dumps({"plugins": [{"name": name, "skills": skills} for name, skills in listed.items()]}))
    (claude / "plugins/installed_plugins.json").write_text(json.dumps({"plugins": {
        f"{name}@market": [{"installPath": str(shared)}] for name in listed}}))

    def offered_by(*names):
        (claude / "settings.json").write_text(json.dumps({"enabledPlugins": {f"{name}@market": True for name in names}}))
        return hints.commands()

    assert offered_by("one", "two") == ["/humanizer", "/implement", "/one:humanizer", "/two:implement", "/two:wayfinder", "/wayfinder"]
    assert offered_by("all") == ["/all:humanizer", "/all:implement", "/all:wayfinder", "/humanizer", "/implement", "/wayfinder"]
    market.write_text("{broken")
    assert "/one:wayfinder" in offered_by("one"), "without the list, every skill in the folder"


# ── The keys ─────────────────────────────────────────────────────────────────

def test_tab_takes_the_rest_and_else_goes_on(board, monkeypatch):
    asks, sent = _asking(board, monkeypatch)
    asks["one"] = dict(PROMPT)

    async def steps(app, pilot):
        await settle_known(app, pilot, [("open the dashboard", ""), ("测试一下", ""), ("再测试", "")])
        await type_in(app, pilot, "now the dash")
        line = app.focused
        await until(pilot, lambda: line._suggestion == "now the dashboard")
        await pilot.press("left", "tab")  # the cursor is not at the end: nothing is taken
        assert line.value == "now the dash" and app.focused is not line
        app.screen.set_focus(line)
        await pilot.press("end", "b")
        await until(pilot, lambda: line._suggestion == "now the dashboard")
        await pilot.press("tab")
        assert line.value == "now the dashboard" and line.cursor_at_end and app.focused is line
        await pilot.press(*" 再测")
        await until(pilot, lambda: line._suggestion.endswith("再测试"))
        await pilot.press("tab", "tab")  # the second finds nothing to take
        assert line.value == "now the dashboard 再测试" and app.focused is not line and not sent
    drive_live(steps)


def test_enter_sends_only_what_stands_in_the_line(board, monkeypatch):
    asks, sent = _asking(board, monkeypatch)
    asks["one"] = dict(PROMPT)

    async def steps(app, pilot):
        await settle_known(app, pilot, [("open the dashboard", "")])
        await type_in(app, pilot, "the dash")
        await until(pilot, lambda: app.focused._suggestion == "the dashboard")
        await pilot.press("enter")
        await until(pilot, lambda: len(sent) == 1)
        await type_in(app, pilot, "my dash")
        await until(pilot, lambda: app.focused._suggestion == "my dashboard")
        await pilot.press("tab")
        await pilot.pause(0.1)
        assert len(sent) == 1  # Tab alone sends nothing
        await pilot.press("enter")
        await until(pilot, lambda: len(sent) == 2)
        assert [s[3] for s in sent] == ["the dash", "my dashboard"]
    drive_live(steps)


def test_tab_takes_the_suggestion_of_an_empty_line(board, monkeypatch):
    asks, sent = _asking(board, monkeypatch)
    asks["one"] = {**PROMPT, "suggestion": "Run the tests"}

    async def steps(app, pilot):
        await type_in(app, pilot, "")
        await pilot.press("tab")
        assert app.focused.value == "Run the tests" and not sent
    drive_live(steps)


async def settle_known(app, pilot, prompts):
    await until(pilot, lambda: not any(w.group == "hints" and w.is_running for w in app.workers))  # else what it reads comes on top
    app.known.prompts, app.known.commands = prompts, []


# ── ← out of a text ──────────────────────────────────────────────────────────

def test_left_at_the_start_of_an_answer_leads_to_the_pages_and_keeps_it(board, monkeypatch):
    _, sent = _asking(board, monkeypatch)

    async def steps(app, pilot):
        await type_in(app, pilot, "好的 ok")
        line = app.focused
        await pilot.press(*["left"] * 5)
        assert app.focused is line and line.cursor_position == 0
        await pilot.press("shift+right", "left")  # with a part selected it goes to the start of that
        assert app.focused is line and line.selection.is_empty
        await pilot.press("left")
        assert app.focused.id == "nav"
        await pilot.press("right")
        await pilot.pause(0.2)
        assert app.screen.query_one(".ask Input", Input).value == "好的 ok"
        app.go("rules")
        await settle(app, pilot)
        app.go("live")
        await until(pilot, lambda: bool(app.screen.query(boards.Card)) and bool(app.screen.query(".ask Input")))
        assert app.screen.query_one(".ask Input", Input).value == "好的 ok" and not sent
    drive_live(steps)


def test_left_leaves_a_search_and_an_opened_row(board):
    async def steps(app, pilot):
        await pilot.press("slash", *"ab", "left", "left")
        assert app.focused.id == "search" and app.focused.value == "ab"
        await pilot.press("left")
        assert app.focused.id == "nav" and app.screen.query_one("#search", Input).value == "ab"
        app.open("A row", lambda: [SearchBar("cd")])
        await until(pilot, lambda: isinstance(app.screen, Detail) and bool(app.screen.query("#search")))
        app.screen.set_focus(app.screen.query_one("#search"))
        await pilot.press("home", "left")
        await until(pilot, lambda: not isinstance(app.screen, Detail))
    drive(steps, start="sessions")


# ── What an empty line says, and an answer that was refused (#178) ───────────

@pytest.mark.parametrize("ask, says", [
    ({}, "Type an answer  (→ or Tab takes the dim rest)"),
    ({"kind": "permission"}, "No, and tell Claude what to do instead  (→ or Tab takes the dim rest)"),
    ({**PROMPT, "suggestion": None}, "Send a prompt  (→ or Tab takes the dim rest)"),
    ({**PROMPT, "suggestion": "Run the tests"}, "Run the tests  (→ or Tab takes it)"),
])
def test_an_empty_line_says_how_a_hint_is_taken(board, monkeypatch, ask, says):
    asks, _ = _asking(board, monkeypatch)
    asks["one"] = {**ASK, **ask}

    async def steps(app, pilot):
        await until(pilot, lambda: bool(app.screen.query(".ask Input")))
        assert app.screen.query_one(".ask Input", Input).placeholder == says
    drive_live(steps)


def test_after_a_refused_answer_the_keys_go_on_into_the_line(board, monkeypatch):
    _, sent = _asking(board, monkeypatch, lambda *a: (409, "refused"))

    async def steps(app, pilot):
        await type_in(app, pilot, "yes")
        await pilot.press("enter")
        await until(pilot, lambda: len(sent) == 1 and not app.screen.query_one(".ask Input").disabled)
        await pilot.press("q", "d")  # on the card they quit the program and open the documents
        await pilot.pause(0.2)
        assert app.screen.query_one(".ask Input", Input).value == "yesqd" and app.is_running and app._exit is False
    drive_live(steps)


@pytest.mark.parametrize("then", ["the user is on another card", "another question came"])
def test_a_refused_answer_takes_the_keys_from_nobody(board, monkeypatch, then):
    let_go = threading.Event()
    asks, sent = _asking(board, monkeypatch, lambda *a: (let_go.wait(8), (409, "refused"))[1])
    board.live.put("two", "idle")

    async def steps(app, pilot):
        await until(pilot, lambda: len(app.screen.query(boards.Card)) == 2)
        await type_in(app, pilot, "yes")
        await pilot.press("enter")
        await until(pilot, lambda: len(sent) == 1)
        card, other = sorted(app.screen.query(boards.Card), key=lambda c: c.s["id"])
        if then == "another question came":
            asks["one"] = {**ASK, "mark": "m-2"}
            await until(pilot, lambda: [line.mark for line in card.query(Line)] == ["m-2"])
        else:
            other.focus()
        await pilot.pause(0.1)
        held = app.focused
        let_go.set()
        await until(pilot, lambda: not card.query_one(Line).disabled)
        await pilot.pause(0.2)
        assert app.focused is held and held is (card if then == "another question came" else other)
    try:
        drive_live(steps)
    finally:
        let_go.set()


# ── A line that is gone ──────────────────────────────────────────────────────

def test_a_line_that_is_gone_leaves_the_memory(board, monkeypatch):
    """With it goes its card, which its hints hold."""
    _asking(board, monkeypatch)

    async def steps(app, pilot):
        await until(pilot, lambda: bool(app.screen.query(".ask Input")))
        for view in ("By state", "By project") * 3:
            old = app.screen.query_one(".ask Input")
            press(app, view)
            await until(pilot, lambda: old not in app.screen.query(".ask Input") and bool(app.screen.query(".ask Input")))
        app.open("A row", lambda: [SearchBar("cd")])  # and one that goes with its whole screen
        await until(pilot, lambda: isinstance(app.screen, Detail) and bool(app.screen.query("#search")))
        app.pop_screen()
        old = None

        def alive() -> list[str]:
            gc.collect()
            return sorted(type(o).__name__ for o in gc.get_objects() if isinstance(o, (Line, boards.Card)) and o.app is app)
        await until(pilot, lambda: alive() == ["Card", "Line", "Line"])  # the card's, and the one for an early search
    drive_live(steps)
