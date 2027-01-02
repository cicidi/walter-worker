"""`ww dashboard`: every page and every action, driven by keys over known data (analytics-dashboard TST-GB to TST-GM)."""
from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import threading
import time
from pathlib import Path

import pytest
from click.testing import CliRunner
from textual import events
from textual.content import Content
from textual.widgets import Button, Checkbox, Input, Select, Static, Switch, Tree

from ww.dashboard import app as web
from ww.dashboard import live
from ww.tui import app as shell
from ww.tui import board as boards
from ww.tui import fmt, pages, source
from ww.tui.app import PAGES, Dashboard, Detail
from ww.tui.view import Fold, Grid


@pytest.fixture(autouse=True)
def own_clipboard(monkeypatch):
    """The clipboard and the tmux buffer of whoever runs the tests stay as they are."""
    monkeypatch.setattr(shell, "to_clipboard", lambda text: True)


def drive(steps, *, size=(160, 50), **start):
    """Runs the app without a terminal and hands it to `steps`."""
    async def run():
        app = Dashboard(**start)
        async with app.run_test(size=size) as pilot:
            await settle(app, pilot)
            await steps(app, pilot)
    asyncio.run(run())


async def until(pilot, true, seconds=8):
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end, "it did not happen in time"
        await pilot.pause(0.05)


async def settle(app, pilot):
    """Until nothing loads any more."""
    await pilot.pause(0.05)
    await until(pilot, lambda: not any(w.is_running for w in app.workers) and "Loading…" not in seen(app))
    await pilot.pause(0.05)


def seen(app) -> str:
    """Every word the screen holds, scrolled into view or not."""
    out = []
    for w in app.screen.query("*"):
        if isinstance(w, Grid):
            out += [cell.plain for row in w.order for cell in w._cells(row)] + [c.label for c in w.spec.cols]
        elif isinstance(w, Button):
            out.append(str(w.label))
        elif isinstance(w, Static) and w.is_attached and w.size.width:
            out += ["".join(s.text for s in w.render_line(y)) for y in range(w.size.height)]
        elif isinstance(w, Tree):
            out += [node.label.plain for node in w.root.children]
        if w.border_title:
            out.append(str(w.border_title))
    return "\n".join(out)


def flat(app) -> str:
    return " ".join(seen(app).split())


def told(app) -> str:
    return " ".join(n.message for n in app._notifications)


def grid(app, *labels) -> Grid:
    return next(g for g in app.screen.query(Grid) if set(labels) <= {c.label for c in g.spec.cols})


def press(app, label):
    next(b for b in app.screen.query(Button) if label in str(b.label)).press()


SAYS = {  # page → words that only its own data can give
    "": ["19 sessions", "When you work", "Use by period", "Latest sessions"], "live": ["No session is running."],
    "sessions": ["19 sessions match.", "Login <b>repair</b>"], "memory": ["Is the memory work paying off?", "3 lessons match", "store is locked"],
    "tools": ["brainstorming", "MCP", "built-in tools"], "files": ["3 files touched", "alpha/"],
    "projects": ["3 projects have recorded sessions.", "oldies"], "rules": ["Never force push", "Keep names short", "Switched on 1 of 2"], "flags": ["Flags file", "hooks.auto_handoff", "Cloud model", "PR mode"],
    "health": ["Data health", "Last 30 days"], "insights": ["Where tools fail", "How you prompt", "Tokens, cache and cost"],
    "evolution": ["tidy-imports", "draft-keep"], "spec": ["Spec"],
}


@pytest.mark.parametrize("size", [(160, 50), (80, 24)], ids=["wide", "80x24"])
def test_every_page_shows_its_data(board, size):
    """TST-GB: each page opens at both sizes, and says what the web page says."""
    async def steps(app, pilot):
        for path, label, *_ in PAGES:
            app.go(path)
            await settle(app, pilot)
            words = flat(app)
            assert "could not load" not in words, (label, words[:400])
            for expected in SAYS[path]:
                assert expected in words, (label, expected)
            for g in app.screen.query(Grid):  # a table of sessions fits; any other may scroll sideways on a small screen
                assert g.virtual_size.width <= g.size.width or (size[0] == 80 and not any(c.spare for c in g.spec.cols)), (label, [c.label for c in g.spec.cols])
    drive(steps, size=size)


def test_the_pages_are_those_of_the_web():
    """TST-GC: the same pages in the same order, under the same names and groups, with the filters on the same ones."""
    script = (Path(web.__file__).parent / "static" / "app" / "main.js").read_text()
    theirs = re.findall(r'{ path: "(.*?)", label: "(.*?)", render: \w+, filtered: (true|false|"mine")(?:, group: "(.*?)")? }', script)
    assert len(theirs) == 12
    assert [(p, label, json.dumps(filtered), group or "") for p, label, _, filtered, group in PAGES if p != "spec"] == theirs


def can_be_resumed(board, sid="alpha-1"):
    """A session has a command when its folder and its transcript are still there."""
    with sqlite3.connect(board.database) as conn:
        conn.execute("UPDATE sessions SET cwd = ? WHERE id = ?", (str(board.repo), sid))
    conn.close()
    place = board.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(board.repo))
    place.mkdir(parents=True)
    (place / f"{sid}.jsonl").write_text("{}\n")
    return f"cd {board.repo} && claude --resume {sid}"


def test_search_finds_copies_and_opens(board):
    """TST-GD: / goes to the search, Enter searches, y copies the command, Enter opens the session, Escape goes back."""
    command = can_be_resumed(board)
    copied = []

    async def steps(app, pilot):
        app.copy_to_clipboard = copied.append
        await pilot.press("slash")
        await until(pilot, lambda: isinstance(app.focused, Input))
        await pilot.press(*"login auth", "enter")
        await settle(app, pilot)
        assert "1 session holds “login” and “auth” in one message" in flat(app)
        g = grid(app, "Time", "Name", "Description", "First prompt")
        assert [r["id"] for r in g.order] == ["alpha-1"] and app.focused is g
        await pilot.press("y")
        await until(pilot, lambda: copied == [command])
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, Detail))
        await settle(app, pilot)
        assert "Fix the login bug in the auth module please" in flat(app) and "Full timeline" in seen(app)
        await pilot.press("escape")
        await pilot.pause()
        assert not isinstance(app.screen, Detail) and app.screen.query_one("#search", Input).value == "login auth"
        press(app, "Clear search")
        await settle(app, pilot)
        assert "19 sessions match." in seen(app)
    drive(steps)


def test_a_search_that_finds_nothing_says_so(board):
    async def steps(app, pilot):
        assert "No recorded message holds “zebra”." in flat(app)
    drive(steps, start="sessions", q="zebra")


@pytest.mark.parametrize("width", [80, 100, 120, 150, 200])
def test_the_found_sessions_fit_the_screen(board, width):
    """TST-GD: on a small screen a column is left out, never cut off."""
    async def steps(app, pilot):
        g = grid(app, "Time", "Name")
        assert g.virtual_size.width <= g.size.width
        assert ("Directory" in [str(c.label) for c in g.columns.values()]) == (width >= 150)
    drive(steps, size=(width, 40), start="sessions", q="login")


def test_a_running_session_is_not_offered_to_be_resumed(board):
    """TST-GE: it runs already, so y says why instead of copying."""
    can_be_resumed(board)
    board.live.put("alpha-1", "busy")
    copied = []

    async def steps(app, pilot):
        app.copy_to_clipboard = copied.append
        g = grid(app, "State", "Started")
        g.move_cursor(row=[r["id"] for r in g.order].index("alpha-1"))
        assert "working" in g._cells(g.row)[0].plain
        await pilot.press("y")
        await settle(app, pilot)
        assert copied == [] and "It runs now" in told(app)
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, Detail))
        await settle(app, pilot)
        press(app, "Copy")
        await settle(app, pilot)
        assert copied == []
        await pilot.press("escape")
        board.live.close("alpha-1")
        await until(pilot, lambda: "working" not in g._cells(g.row)[0].plain)  # the list follows
    drive(steps, start="sessions")


def test_rows_sort_and_unknown_values_stand_last(board):
    """TST-GF"""
    async def steps(app, pilot):
        g = grid(app, "State", "Cost")
        at = [c.key for c in g.spec.cols].index("cost")
        for down in (True, False):
            g.sort_by(at, down)
            costs = [r["cost"] for r in g.order]
            known = [c for c in costs if c is not None]
            assert known == sorted(known, reverse=down) and costs[len(known):] == [None] * (len(costs) - len(known))
        g.focus()
        await pilot.press("s")
        assert g.by == 0
    drive(steps, start="sessions")


def test_client_parity_in_terminal_history(client_parity):
    async def steps(app, pilot):
        for session in client_parity:
            app.filter_to(ide=session["ide"])
            app.go("sessions")
            await settle(app, pilot)
            history = grid(app, "Tool calls", "Cost")
            records = {item["id"]: item for item in history.order}
            shown = records[session["id"]]
            headers = [column.label for column in history.spec.cols]
            values = [cell.plain for cell in history._cells(shown)]
            assert values[headers.index("Tool calls")] == str(session["calls"])
            assert values[headers.index("Cost")] == session["display_cost"]
            assert all(other["id"] not in records for other in client_parity if other != session)
    drive(steps, start="sessions")


def test_the_filters_narrow_the_pages(board):
    """TST-GG: the project chosen above holds on the next page too, and Clear lifts it."""
    async def steps(app, pilot):
        app.screen.query_one("#filter-project", Select).value = "beta"
        await settle(app, pilot)
        assert "1 sessions match." in seen(app)
        app.go("projects")
        await settle(app, pilot)
        assert "1 projects have recorded sessions." in seen(app)
        await pilot.click("#clear")
        await settle(app, pilot)
        assert "3 projects have recorded sessions." in seen(app)
        app.go("rules")
        await settle(app, pilot)
        assert not app.screen.query_one("#filters").display and app.screen.query_one("#unfiltered").display
    drive(steps, start="sessions")


WITH_AND_WITHOUT = {  # page → what it says with the trial beta-1, and with "Only mine"
    "": ("19 sessions, 6 prompts, 55 tool calls", "18 sessions, 3 prompts, 53 tool calls"), "sessions": ("19 sessions match.", "18 sessions match."),
    "memory": ("1 lookups in 1 of 19 sessions.", "0 lookups in 0 of 18 sessions."), "tools": ("6 built-in tools, 49 calls", "4 built-in tools, 47 calls"),
    "files": ("3 files touched", "2 files touched"), "projects": ("3 projects have recorded sessions.", "2 projects have recorded sessions."),
    "health": ("52 of 55", "50 of 53"), "insights": ("6 prompts", "3 prompts"), "evolution": ("5.3%", "0%"),
}


@pytest.mark.parametrize("size", [(160, 50), (80, 24)], ids=["wide", "80x24"])
def test_every_page_counts_what_a_script_ran_and_only_mine_leaves_it_out(board, size):
    """TST-HH in the terminal: one switch for all pages with figures, off at first."""
    with sqlite3.connect(board.database) as conn:
        conn.execute("UPDATE sessions SET cwd = '/trials/x' WHERE id = 'beta-1'")
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('beta-1', 90, 'user', "
                     "'<command-message>tidy-imports</command-message>\n<command-name>/tidy-imports</command-name>', '2026-01-01T00:00:00.000Z')")

    async def steps(app, pilot):
        only = app.screen.query_one("#only-mine", Checkbox)
        for at in (0, 1):
            for path, says in WITH_AND_WITHOUT.items():
                app.go(path)
                await settle(app, pilot)
                assert only.display and only.region.right <= size[0] and says[at] in flat(app), (path, at)
                assert ("Leaves out 1 session run by a script or in a temporary folder." in flat(app)) == bool(at), path
            app.go("live")
            await settle(app, pilot)
            assert not app.screen.query_one("#filters").display and "Leaves out" not in flat(app)
            app.go("sessions", q="ok")
            await settle(app, pilot)
            assert len(grid(app, "First prompt").order) == 2 - at
            app.go("health")
            await settle(app, pilot)
            await pilot.press("f", "space")  # the one filter of this page
            await settle(app, pilot)
            app.go("sessions", q="ok")
            await settle(app, pilot)
        assert not only.value and len(grid(app, "First prompt").order) == 2
        app.screen.set_focus(only)
        await pilot.press("space")
        await settle(app, pilot)
        assert len(grid(app, "First prompt").order) == 1 and app.focused is only
        app.screen.query_one("#filter-project", Select).value = "alpha"
        await settle(app, pilot)
        assert "Leaves out 0 sessions" in flat(app)  # none of them is of this project
        await pilot.click("#clear")
        await settle(app, pilot)
        assert not only.value and "Leaves out" not in flat(app)
    drive(steps, size=size)


def test_a_total_that_only_some_sessions_have_says_so(board):
    """TST-HI in the terminal."""
    async def steps(app, pilot):
        assert "from 2 of 19 sessions" in flat(app) and "from 1 of 19 sessions" in flat(app)
        app.go("projects")
        await settle(app, pilot)
        assert "50k 1 of 2" in seen(app)
        app.go("insights")
        await settle(app, pilot)
        assert "Token counts are from 2 of 19 sessions." in flat(app) and "1 of 17" in seen(app)
        app.filter_to(project="beta")
        app.go("insights")
        await settle(app, pilot)
        assert "Token counts are" not in flat(app)
    drive(steps)


def test_a_project_row_filters_every_page(board):
    async def steps(app, pilot):
        g = grid(app, "Project", "Agents")
        g.move_cursor(row=[r["project"] for r in g.order].index("beta"))
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, Detail))
        await settle(app, pilot)
        press(app, "Filter every page to beta")
        await settle(app, pilot)
        assert app.path == "" and app.screen.query_one("#filter-project", Select).value == "beta" and "1 sessions" in seen(app)
    drive(steps, start="projects")


def test_a_switch_writes_the_rule(board):
    """TST-GH: the file holds the change; a change that cannot be saved puts the switch back."""
    async def steps(app, pilot):
        switch = app.screen.query(Switch)[1]
        switch.toggle()
        await settle(app, pilot)
        assert "short-names" in (text := (board.home / ".ww/rules.yaml").read_text()) and text.count("enabled: true") == 2
        assert "Switched on 2 of 2" in flat(app)
        app.source.ask = lambda *a, **kw: (_ for _ in ()).throw(source.Refused("the disk is full"))
        switch.toggle()
        await settle(app, pilot)
        assert switch.value is True and "Not saved: the disk is full" in flat(app)
    drive(steps, start="rules")


def test_the_flags_page_has_every_switch(board):
    """web-dashboard TST-HK, in the terminal: the settings, the cloud model, and no switch for the PR mode."""
    from ww import flags, settings, switches

    async def steps(app, pilot):
        every = [*flags.listing(), *switches.listing()["switches"]]
        on, total = sum(switch["on"] for switch in every), len(every)
        assert f"Switched on {on} of {total}" in flat(app) and all(switch["name"] in flat(app) for switch in every)
        next(s for s in app.screen.query(Switch) if s.value).toggle()  # the first of them, hooks.feature_gate
        await settle(app, pilot)
        assert settings.get("hooks.feature_gate") is False and f"Switched on {on - 1} of {total}" in flat(app)
        press(app, "Choose deepseek")
        await until(pilot, lambda: "Now: deepseek" in flat(app))
        assert settings.get("llm.fallback") == "deepseek"
        assert not [b for b in app.screen.query(Button) if "pr-mode" in str(b.label).lower()]
    drive(steps, start="flags")


def test_a_draft_is_approved_and_one_rejected(board):
    """TST-GI"""
    async def steps(app, pilot):
        for name, label in (("draft-keep", "Approve"), ("draft-drop", "Reject")):
            g = grid(app, "Draft")
            g.focus()
            g.move_cursor(row=[r["name"] for r in g.order].index(name))
            await pilot.press("enter")
            await until(pilot, lambda: isinstance(app.screen, Detail))
            await settle(app, pilot)
            press(app, label)
            await until(pilot, lambda: not isinstance(app.screen, Detail))
            await settle(app, pilot)
        status = {n: json.loads((board.home / f".ww/pending/skills/{n}.json").read_text())["status"] for n in ("draft-keep", "draft-drop")}
        assert status == {"draft-keep": "approved", "draft-drop": "rejected"} and "Nothing is waiting for review." in flat(app)
    drive(steps, start="evolution")


def test_the_lessons_narrow_while_typing(board):
    """TST-GJ"""
    async def steps(app, pilot):
        app.screen.query_one("#lesson-words", Input).value = "ticket"
        await pilot.pause(0.4)
        await settle(app, pilot)
        assert "1 lessons match" in seen(app) and [r["id"] for r in grid(app, "Lesson").order] == ["m2"]
    drive(steps, start="memory")


def test_claudes_own_notes_stand_under_the_lessons(board):
    folder = board.home / ".claude" / "projects" / "-home-u-project-ledger" / "memory"
    folder.mkdir(parents=True)
    (folder / "stop.md").write_text("---\nname: retries-stop\ndescription: Retries stop [after] three\nmetadata:\n  type: feedback\n---\nThe [whole] text\n")
    board.lessons.broken = True

    async def steps(app, pilot):
        assert "1 notes match" in seen(app) and "Claude Code's own memory" in flat(app)
        notes = grid(app, "Note")
        assert [(n["name"], n["project"]) for n in notes.order] == [("retries-stop", "ledger")]
        opened = " ".join(str(part) for part in pages.own_note(notes.order[0]))
        assert "The [whole] text" in opened and str(folder / "stop.md") in opened and "Only the first" not in opened
        assert "Only the first 50,000 characters" in " ".join(str(part) for part in pages.own_note({**notes.order[0], "cut": True}))
        app.screen.query_one("#lesson-words", Input).value = "banana"
        await pilot.pause(0.4)
        await settle(app, pilot)
        assert "0 notes match" in seen(app)
        missed = " ".join(str(part) for part in pages._missed(app.source, {"args": "retries", "session_id": "beta-1"}))
        assert "retries-stop" in missed and str(folder / "stop.md") in missed
    drive(steps, start="memory")


ASK = {"kind": "question", "question": "Which one?", "mark": "m-1", "free": "3", "suggestion": None,
       "answers": [{"key": "1", "label": "Red", "hint": "", "recommended": True}, {"key": "2", "label": "Blue", "hint": "", "recommended": False}]}


def _with_ask(monkeypatch, asks):
    """The states as the board gets them, with a question put on the sessions named."""
    real = live.live_sessions

    def states():
        d = real()
        for s in d["sessions"]:
            s["ask"] = asks.get(s["id"])
        return d
    monkeypatch.setattr(live, "live_sessions", states)


def test_the_live_board_groups_and_opens(board):
    """TST-GK: by project and by state, a card opens to its spec, and its documents can be read."""
    board.live.put("one", "busy", prompt="build it", reply="")
    board.live.put("two", "waiting", waiting="permission")

    async def steps(app, pilot):
        await until(pilot, lambda: len(app.screen.query(boards.Card)) == 2 and "build it" in flat(app))
        assert app.title.startswith("(1) Live")
        card = next(c for c in app.screen.query(boards.Card) if c.s["id"] == "one")
        card.focus()
        await pilot.press("enter")
        await pilot.pause(0.1)
        assert card.kept["open"] and "folder" in flat(app)
        press(app, "By state")
        await until(pilot, lambda: len(app.screen.query("#columns > .checkout")) == 4 and len(app.screen.query(boards.Card)) == 2)
        titles = [Content.from_markup(b.border_title).plain for b in app.screen.query(".checkout")]
        assert titles == ["idle  0", "working  1", "waiting  1", "ready  0"]
        card = next(c for c in app.screen.query(boards.Card) if c.s["id"] == "one")
        assert card.kept["open"]  # it stays open in the other view
        card.focus()
        await pilot.press("d")
        await until(pilot, lambda: isinstance(app.screen, Detail))
        await settle_detail(app, pilot)
        assert "CLAUDE.md" in seen(app)
    drive_live(steps)


async def settle_detail(app, pilot):
    await until(pilot, lambda: "Loading…" not in seen(app))
    await pilot.pause(0.1)


def drive_live(steps, **kw):
    async def run():
        app = Dashboard(start="live")
        async with app.run_test(size=(160, 50)) as pilot:
            await until(pilot, lambda: bool(app.screen.query(boards.Board)))
            await steps(app, pilot)
    asyncio.run(run())


def test_an_answer_goes_to_the_question_shown(board, monkeypatch):
    """TST-GL: a button sends its key, the line sends its text, both with the mark of the question on the card."""
    board.live.put("one", "waiting")
    asks, sent = {"one": dict(ASK)}, []
    _with_ask(monkeypatch, asks)

    def answer(sid, mark, key, text):
        sent.append((sid, mark, key, text))
        return (200, "") if len(sent) < 3 else (409, "the question changed")
    monkeypatch.setattr(live, "answer", answer)

    async def steps(app, pilot):
        await until(pilot, lambda: len(app.screen.query(".ask Button")) == 2)
        press(app, "2. Blue")
        await until(pilot, lambda: len(sent) == 1)
        await until(pilot, lambda: not app.screen.query_one(".ask Input").disabled)
        app.screen.query_one(".ask Input", Input).focus()
        await pilot.press(*"green")
        await pilot.pause(3.5)  # the board asks again meanwhile
        line = app.screen.query_one(".ask Input", Input)
        assert line.value == "green" and line.has_focus
        await pilot.press("enter")
        await until(pilot, lambda: len(sent) == 2)
        await until(pilot, lambda: not app.screen.query_one(".ask Input").disabled)
        assert line.value == ""
        press(app, "1. Red")
        await until(pilot, lambda: "the question changed" in flat(app))
        assert sent == [("one", "m-1", "2", None), ("one", "m-1", None, "green"), ("one", "m-1", "1", None)]
    drive_live(steps)


def test_what_is_typed_stays_when_another_session_starts(board, monkeypatch):
    """TST-GL: a board that is laid anew must not take the line away from the hand."""
    board.live.put("one", "waiting")
    _with_ask(monkeypatch, {"one": dict(ASK)})

    async def steps(app, pilot):
        await until(pilot, lambda: bool(app.screen.query(".ask Input")))
        app.screen.query_one(".ask Input", Input).focus()
        await pilot.press(*"gre")
        board.live.put("two", "busy", cwd="/elsewhere")
        await pilot.pause(3.6)
        await pilot.press(*"en")
        assert app.focused.value == "green"
        await pilot.press("escape")
        app.screen.query_one("#views Button").focus()
        await until(pilot, lambda: len(app.screen.query(boards.Card)) == 2 and bool(app.screen.query(".ask Input")))
        assert app.screen.query_one(".ask Input", Input).value == "green"
    drive_live(steps)


def _asking(board, monkeypatch, answer=lambda *a: (200, "")):
    """A session that waits with a question a test can change, and what was sent to it."""
    board.live.put("one", "waiting")
    asks, sent = {"one": dict(ASK)}, []
    _with_ask(monkeypatch, asks)
    monkeypatch.setattr(live, "answer", lambda *a: (sent.append(a), answer(*a))[1])
    return asks, sent


async def type_in(app, pilot, text):
    await until(pilot, lambda: bool(app.screen.query(".ask Input")) and not app.screen.query_one(".ask Input").disabled)
    app.screen.query_one(".ask Input", Input).focus()
    await pilot.press(*text)


@pytest.mark.parametrize("then", ["another question", "none"])
def test_text_typed_for_one_question_never_goes_to_another(board, monkeypatch, then):
    """TST-GL: the question changes under the hand. What is typed on runs as no key, and the text is kept to be taken back."""
    asks, sent = _asking(board, monkeypatch)

    async def steps(app, pilot):
        await type_in(app, pilot, "yes")
        asks["one"] = {**ASK, "mark": "m-2", "question": "Delete everything?"} if then != "none" else None
        await until(pilot, lambda: isinstance(app.screen, boards.Moved))
        await pilot.press("d", "r", "q")
        assert isinstance(app.screen, boards.Moved) and "yes" in flat(app) and app.is_running
        await pilot.press("enter")
        await until(pilot, lambda: not isinstance(app.screen, boards.Moved))
        asks["one"] = {**ASK, "mark": "m-2"}
        await until(pilot, lambda: bool(app.screen.query(".ask Input")))
        await type_in(app, pilot, ["enter"])
        assert sent == [] and app.focused.value == ""
        await pilot.press("up", "enter")
        await until(pilot, lambda: sent == [("one", "m-2", None, "yes")])
    drive_live(steps)


def test_a_line_outlives_a_reload_and_another_page(board, monkeypatch):
    """TST-GL"""
    _asking(board, monkeypatch)

    async def steps(app, pilot):
        await type_in(app, pilot, "green")
        for leave in (app.reload, lambda: app.go("rules")):
            old = app.screen.query_one(boards.Board)
            leave()
            await until(pilot, lambda: not old.is_attached)
            app.go("live")
            await until(pilot, lambda: bool(app.screen.query(".ask Input")))
            assert app.screen.query_one(".ask Input", Input).value == "green"
    drive_live(steps)


@pytest.mark.parametrize("meanwhile", ["another session starts", "the board is made anew"])
def test_the_outcome_of_an_answer_is_told_whatever_the_board_does(board, monkeypatch, meanwhile):
    """TST-GL: an answer that arrived is not offered to be sent again."""
    _, sent = _asking(board, monkeypatch, lambda *a: (time.sleep(4), (200, ""))[1])

    async def steps(app, pilot):
        await type_in(app, pilot, [*"green", "enter"])
        if meanwhile == "another session starts":
            board.live.put("two", "busy", cwd="/elsewhere")
        else:
            app.reload()
        await until(pilot, lambda: "Sent." in told(app))
        await until(pilot, lambda: bool(app.screen.query(".ask Input")) and not app.screen.query_one(".ask Input").disabled)
        assert app.screen.query_one(".ask Input", Input).value == "" and len(sent) == 1
    drive_live(steps)


def test_a_button_pressed_as_its_question_goes_sends_the_old_mark(board, monkeypatch):
    """TST-GL"""
    _, sent = _asking(board, monkeypatch)

    async def steps(app, pilot):
        await until(pilot, lambda: bool(app.screen.query(".ask Button")))
        card = app.screen.query_one(boards.Card)
        pressed = []
        for ask in ({**ASK, "mark": "m-9"}, None):
            button = next((x for x in card.query(Button) if "Blue" in str(x.label)), None)
            card.show({**card.s, "ask": ask}, card.sessions, card.now)
            if button:
                pressed.append(button.mark)
                button.press()
            await pilot.pause(0.3)
        assert app.is_running and pressed == ["m-1", "m-9"] and {mark for _, mark, *_ in sent} <= set(pressed)
        assert [mark for _, mark, *_ in sent] == sorted({mark for _, mark, *_ in sent})  # each at most once
    drive_live(steps)


def test_views_changed_while_the_board_is_laid(board):
    """TST-GK"""
    for i in range(5):
        board.live.put(f"s{i}", "busy")

    async def steps(app, pilot):
        await until(pilot, lambda: len(app.screen.query(boards.Card)) == 5)
        at = app.screen.query_one(boards.Board)
        for i in range(6):
            app.screen.set_focus(None)
            board.live.put(f"new{i}", "busy", cwd=f"/x{i}")
            at.load()
            press(app, "By project" if at.by_state else "By state")
            press(app, "By state" if at.by_state else "By project")
        await until(pilot, lambda: len(at.query(boards.Card)) == 11)
        await settle(app, pilot)
        assert app.is_running and len(at.query("#columns")) == int(at.by_state)
    drive_live(steps)


def test_a_slow_machine_still_gets_its_board(board, monkeypatch):
    """TST-GK: a poll does not throw away the answer of the one before."""
    board.live.put("one", "busy")
    real = live.live_sessions
    monkeypatch.setattr(live, "live_sessions", lambda: (time.sleep(3.3), real())[1])

    async def steps(app, pilot):
        await until(pilot, lambda: bool(app.screen.query(boards.Card)), 9)
    drive_live(steps)


def test_a_closed_session_keeps_its_name(board):
    """TST-GK"""
    board.live.put("one", "busy", name="My name")

    async def steps(app, pilot):
        await until(pilot, lambda: "My name" in seen(app))
        board.live.close("one")
        await until(pilot, lambda: "closed" in seen(app))
        assert "My name" in seen(app)
    drive_live(steps)


def test_documents_come_from_the_checkout_of_the_feature(board, tmp_path):
    """TST-GK: a session started in one folder can work in another."""
    other = tmp_path / "elsewhere"
    (other / ".git").mkdir(parents=True)
    log = board.home / ".ww/analytics/sessions/one/edits.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"feature": "search", "checkout": str(board.repo)}) + "\n")
    board.live.put("one", "busy", cwd=str(other))

    async def steps(app, pilot):
        await until(pilot, lambda: bool(app.screen.query(boards.Card)))
        app.screen.query_one(boards.Card).focus()
        await pilot.press("d")
        await until(pilot, lambda: isinstance(app.screen, Detail))
        await settle_detail(app, pilot)
        assert "search-prd.md" in seen(app) and "CLAUDE.md" in seen(app)
    drive_live(steps)


def test_the_window_is_told_how_many_wait(board, monkeypatch):
    """TST-GK: Textual itself never writes a title."""
    board.live.put("one", "waiting", waiting="permission")
    written = []

    async def steps(app, pilot):
        monkeypatch.setattr(app._driver, "write", written.append)
        await until(pilot, lambda: any("\x1b]2;(1) Live" in w for w in written))
    drive(lambda app, pilot: _to_live(app, pilot, steps))


async def _to_live(app, pilot, steps):
    app.go("live")
    await steps(app, pilot)


def test_a_project_recorded_meanwhile_can_be_filtered_to(board):
    """TST-GG"""
    async def steps(app, pilot):
        app.filter_to(project="brand-new")
        await settle(app, pilot)
        assert app.screen.query_one("#filter-project", Select).value == "brand-new" and "Nothing matches these filters" in flat(app)
    drive(steps, start="projects")


def test_the_overview_follows_without_disturbing(board, monkeypatch):
    """TST-GB: nothing new, or a hand on the page: it stays as it is."""
    async def steps(app, pilot):
        def first():
            return app.screen.query_one("#main").children[0]
        before = first()
        app.follow()
        await settle(app, pilot)
        assert first() is before
        with sqlite3.connect(board.database) as conn:
            conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES ('n', 'claude-code', 'new', '/p/n', '2026-12-01T00:00:00Z')")
        conn.close()
        real = pages.overview
        monkeypatch.setattr(pages, "overview", lambda *a: (time.sleep(0.5), real(*a))[1])
        app.follow()
        await pilot.pause(0.1)
        table = grid(app, "Started")
        table.focus()  # while it loads
        await settle(app, pilot)
        assert first() is before and app.focused is table
        app.screen.query_one("#main").focus()
        await pilot.pause(0.1)
        app.follow()
        await settle(app, pilot)
        assert first() is not before and "20 sessions" in seen(app)
    drive(steps)


def test_a_page_that_comes_late_takes_no_key(board, monkeypatch):
    """TST-GB"""
    monkeypatch.setattr(shell, "PAGES", [(p, label, (lambda s, e: (time.sleep(0.6), pages.tools(s, e))[1]) if p == "tools" else make, f, g)
                                         for p, label, make, f, g in PAGES])

    async def steps(app, pilot):
        app.go("tools")
        await pilot.pause(0.1)
        await pilot.press("n")
        await settle(app, pilot)
        assert app.focused.id == "nav"
        app.go("live")
        app.go("sessions")
        await settle(app, pilot)
        assert not app.screen.query(boards.Board) and "19 sessions match." in seen(app)
    drive(steps)


def test_quitting_does_not_wait_for_a_model(board, monkeypatch):
    """TST-GB"""
    monkeypatch.setattr(web, "api_session_summary_write", lambda sid: time.sleep(20))
    at = []

    async def steps(app, pilot):
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, Detail))
        await settle(app, pilot)
        press(app, "Write a summary")
        await pilot.pause(0.3)
        at.append(time.monotonic())
        await pilot.press("q")
    drive(steps, start="sessions")
    assert time.monotonic() - at[0] < 5


def test_a_control_character_spelled_in_json_or_in_an_error_does_nothing(board, monkeypatch):
    """TST-GM: JSON can hold one as letters, and an error can quote one."""
    assert "\x9b" not in fmt.pretty(json.dumps({"command": "x\u009b2J\u009d52;c;ZXZpbA==\u009c"}))
    monkeypatch.setattr(shell, "PAGES", [(p, label, (lambda s, e: _raise("bad \x1b[2J \x9b2J")) if p == "health" else make, f, g)
                                         for p, label, make, f, g in PAGES])

    async def steps(app, pilot):
        drawn = app.screen._compositor.render_full_update().render_segments(app.console)
        assert "bad" in drawn and "\x1b[2J" not in drawn and "\x9b" not in drawn
    drive(steps, start="health")


def _raise(text):
    raise RuntimeError(text)


def test_text_cannot_steer_the_terminal(board):
    """TST-GM: a recorded escape sequence is shown as nothing, and markup as it was written."""
    conn = sqlite3.connect(board.database)
    conn.execute("UPDATE sessions SET name = ? WHERE id = 'alpha-1'", ("\x1b]52;c;ZXZpbA==\x07[red]x[/red]\x9b2J",))
    conn.commit()
    conn.close()

    async def steps(app, pilot):
        g = grid(app, "Started")
        name = next(r["name"] for r in g.order if r["id"] == "alpha-1")
        assert "[red]x[/red]" in name and not any(ord(c) < 32 or 127 <= ord(c) < 160 for c in name)
        g.move_cursor(row=[r["id"] for r in g.order].index("alpha-1"))
        await pilot.press("enter")
        await until(pilot, lambda: isinstance(app.screen, Detail))
        await settle(app, pilot)
        assert "[red]x[/red]" in seen(app)
    drive(steps, start="sessions")


def test_a_page_that_fails_says_why_and_is_tried_again(board, monkeypatch):
    """TST-GB"""
    real, broken = pages.health, [True]

    def health(src, extra):
        if broken[0]:
            raise RuntimeError("the database is locked")
        return real(src, extra)
    monkeypatch.setattr(shell, "PAGES", [(p, label, health if p == "health" else make, f, g) for p, label, make, f, g in PAGES])

    async def steps(app, pilot):
        assert "This page could not load. the database is locked" in flat(app)
        broken[0] = False
        press(app, "Try again")
        await settle(app, pilot)
        assert "How much of each field" in flat(app)
    drive(steps, start="health")


def test_the_memory_page_stands_when_the_store_is_broken(board):
    board.lessons.broken = True

    async def steps(app, pilot):
        assert "The lesson store could not be read" in flat(app) and "Capture" in seen(app)
    drive(steps, start="memory")


def test_every_fold_and_every_kind_of_row_opens(board):
    """TST-GB: what stands behind a page loads too."""
    async def steps(app, pilot):
        for path in ("tools", "insights", "memory", "projects", "evolution", "sessions"):
            app.go(path)
            await settle(app, pilot)
            for fold in app.screen.query(Fold):
                fold.collapsed = False
            await settle(app, pilot)
            assert "Could not load this" not in seen(app), path
            for i in range(len(app.screen.query(Grid))):
                g = app.screen.query(Grid)[i]
                if not g.spec.expand:
                    continue
                g.focus()
                await pilot.press("enter")
                await until(pilot, lambda: isinstance(app.screen, Detail))
                await settle(app, pilot)
                assert "could not load" not in seen(app), (path, [c.label for c in g.spec.cols], flat(app))
                await pilot.press("escape")
                await until(pilot, lambda: not isinstance(app.screen, Detail))
    drive(steps)


def test_the_command_refuses_what_it_cannot_do():
    """TST-GB"""
    from ww.cli import main

    piped = CliRunner().invoke(main, ["dashboard"])
    assert piped.exit_code == 1 and "needs a terminal" in piped.output
    unknown = CliRunner().invoke(main, ["dashboard", "nope"])
    assert unknown.exit_code == 2 and "is not a page" in unknown.output


def test_figures_are_written_as_on_the_web():
    assert [fmt.n(1234567), fmt.compact(1_500_000), fmt.pct(0.0312), fmt.mins(125)] == ["1,234,567", "1.5M", "3.1%", "2 h 5 m"]
    assert fmt.n(None) == fmt.DASH == fmt.money(None)


# ── From the second review of the code (TST-GO to TST-GU) ────────────────────

def _slow(monkeypatch, name, seconds):
    """The page of this name takes its time."""
    monkeypatch.setattr(shell, "PAGES", [
        (path, label, (lambda *a, make=make: (time.sleep(seconds), make(*a))[1]) if path == name else make, *rest) for path, label, make, *rest in shell.PAGES])


def _locked(*_):
    raise sqlite3.OperationalError("database is locked")


def test_a_failed_look_at_the_running_sessions_ends_nothing(board, monkeypatch):
    board.live.put("alpha-1", "busy")

    async def steps(app, pilot):
        table = app.screen.query_one("#sessions", Grid)
        monkeypatch.setattr(live, "live_sessions", _locked)
        table.follow()
        await settle(app, pilot)
        assert app.is_running and "● working" in seen(app)
        app.copy_resume("alpha-1", {"command": "claude --resume alpha-1", "reason": ""})
        await settle(app, pilot)
        assert app.is_running and "Not copied" in told(app) and "claude --resume" not in told(app)
    drive(steps, start="sessions")


def test_a_slow_machine_still_gets_the_states(board, monkeypatch):
    board.live.put("alpha-1", "busy")

    async def steps(app, pilot):
        real, table = live.live_sessions, app.screen.query_one("#sessions", Grid)
        board.live.put("alpha-1", "idle")
        monkeypatch.setattr(live, "live_sessions", lambda: (time.sleep(1), real())[1])
        for _ in range(5):  # each comes before the one before it has answered
            table.follow()
            await pilot.pause(0.4)
        assert "● working" not in seen(app) and "○ idle" in seen(app)
    drive(steps, start="sessions")


def test_a_change_of_state_leaves_the_table_where_it_is(board, monkeypatch):
    with sqlite3.connect(board.database) as db:
        db.executemany("INSERT INTO sessions (id, ide, project, cwd, name, created_at) VALUES (?, 'claude-code', 'big', '/p/n', 'a name', '2026-12-01T00:00:00Z')",
                       [(f"n{i:03}",) for i in range(200)])

    async def steps(app, pilot):
        table = app.screen.query_one("#sessions", Grid)
        table.scroll_to(y=60, animate=False)
        await pilot.pause(0.2)
        there = table.scroll_offset.y
        assert there and table.cursor_row == 0
        for state in ("working", "waiting"):  # the second needs a wider column
            monkeypatch.setattr(pages, "live_states", lambda state=state: {"n000": state, "elsewhere": "idle"})
            table.follow()
            await settle(app, pilot)
            at = next(i for i, r in enumerate(table.order) if r["id"] == "n000")
            assert state in str(table.get_cell_at((at, 0))) and table.scroll_offset.y == there
        monkeypatch.setattr(table, "clear", lambda *a, **kw: pytest.fail("the table was laid for a session it does not hold"))
        monkeypatch.setattr(pages, "live_states", lambda: {"n000": "waiting", "elsewhere": "working"})
        table.follow()
        await settle(app, pilot)
    drive(steps, start="sessions", size=(160, 30))


def test_a_suggestion_that_comes_late_keeps_what_is_typed(board, monkeypatch):
    asks, _ = _asking(board, monkeypatch)
    asks["one"] = {"kind": "prompt", "question": "", "answers": [], "free": "", "mark": "p", "suggestion": None}

    async def steps(app, pilot):
        await until(pilot, lambda: any("Send a prompt" in i.placeholder for i in app.screen.query(Input)))
        await type_in(app, pilot, "deploy")
        await pilot.press("left")
        asks["one"] = {**asks["one"], "suggestion": "run the tests"}
        await until(pilot, lambda: any("run the tests" in i.placeholder for i in app.screen.query(Input)))
        await pilot.press("X")
        assert app.focused.value == "deploXy"
    drive_live(steps)


def test_a_paste_of_several_lines_stays_whole(board, monkeypatch):
    _asking(board, monkeypatch)

    async def steps(app, pilot):
        await type_in(app, pilot, "do ")
        app.focused.post_message(events.Paste("line one\nline two"))
        await pilot.pause(0.2)
        assert app.focused.value == "do line one line two"
    drive_live(steps)


def test_the_overview_never_stays_loading(board, monkeypatch):
    real = pages.overview

    async def steps(app, pilot):
        monkeypatch.setattr(pages, "overview", lambda *a: (time.sleep(0.6), real(*a))[1])
        await pilot.press("r")
        await pilot.pause(0.2)
        app.follow()
        await settle(app, pilot)  # fails when "Loading…" stands for good
        assert "19 sessions" in seen(app)
    drive(steps)


def test_words_typed_before_the_search_bar_is_there_are_words(board, monkeypatch):
    _slow(monkeypatch, "sessions", 0.6)

    async def steps(app, pilot):
        await pilot.press("slash", *"quern")
        await settle(app, pilot)
        await until(pilot, lambda: app.focused is not None and app.focused.id == "search")
        assert app.focused.value == "quern" and not app.searching
        await pilot.press("escape", "[")
        app.go("")
        await settle(app, pilot)
        await pilot.press("slash", *"login", "enter")  # sent before the page is there
        await settle(app, pilot)
        assert app.extra == {"q": "login"} and app.screen.query_one("#search", Input).value == "login" and not app.searching
    drive(steps)


@pytest.mark.parametrize("apart", [0, 0.01, 0.07])
def test_no_letter_of_a_search_is_lost(board, monkeypatch, apart):
    """In one burst, as tmux sends them, and while the words go from the early line to the search bar."""
    _slow(monkeypatch, "sessions", 0.3)
    text = "abcdefghijklmnopqrstuvwxyz"

    async def steps(app, pilot):
        for _ in range(2):  # the second time the page is there already
            for key in ("slash", *text):
                app.post_message(events.Key(key, "/" if key == "slash" else key))
                if apart:
                    await asyncio.sleep(apart)
            await until(pilot, lambda: app.focused is not None and app.focused.id == "search" and not app.searching)
            await pilot.pause(0.3)
            assert app.focused.value == text
            app.focused.value = ""
            await pilot.press("tab")
    drive(steps)


def test_a_saved_switch_does_not_call_the_keys_back(board, monkeypatch):
    monkeypatch.setattr(web, "api_v2_rule_set", lambda *a: (time.sleep(0.6), {"synced": []})[1])

    async def steps(app, pilot):
        one, two, *_ = app.screen.query(Switch)
        one.focus()
        await pilot.press("enter")
        await pilot.pause(0.2)
        two.focus()
        await settle(app, pilot)
        assert app.focused is two
        await pilot.press("enter")
        await settle(app, pilot)
        assert app.focused is two  # nobody took them meanwhile
    drive(steps, start="rules")


def test_an_action_renews_its_own_screen(board):
    from ww.tui import blocks as b
    made = []

    async def steps(app, pilot):
        def first():
            made.append("first")
            return [b.Acts([b.Act("Write", lambda: time.sleep(0.6) or "Written.", again="here"), b.Act("Decide", lambda: time.sleep(0.6) or "Decided.", again="below")])]

        app.open("below", lambda: made.append("below") or [b.Note("the list")])
        await settle(app, pilot)
        app.open("first", first)
        await settle(app, pilot)
        for label in ("Write", "Decide"):
            made.clear()
            press(app, label)
            await pilot.pause(0.1)
            app.open("second", lambda: made.append("second") or [b.Note("a row")])
            await settle(app, pilot)
            if label == "Write":
                assert made == ["second", "first"] and app.screen.name_ == "second"
                await pilot.press("escape")
        assert made == ["second", "below"] and app.screen.name_ == "below"
    drive(steps)


def test_a_clock_that_ticks_while_cards_are_made_ends_nothing(board, monkeypatch):
    board.live.put("one", "busy")

    async def steps(app, pilot):
        at = app.screen.query_one(boards.Board)
        await until(pilot, lambda: len(app.screen.query(boards.Card)) == 1)
        shown = []
        async with at.drawing:  # free only when the cards are made, and each has shown itself once
            monkeypatch.setattr(boards.Card, "show", lambda *a: shown.append(a))
            at.ticks = 0
            at.tick()
        assert not shown
        at.ticks = 0
        at.tick()
        assert shown
    drive_live(steps)


def test_a_page_that_ends_loading_leaves_the_keys_in_its_line(board, monkeypatch):
    """On a busy machine the cards stand before the page is done. A letter typed then must not run as a key: r loads again."""
    _asking(board, monkeypatch)
    real = boards.Board.lay

    async def lay(self, *a):
        await real(self, *a)
        await until_there(self)
        self.app.screen.set_focus(self.query(".ask Input").first())

    async def until_there(at):
        while not at.query(".ask Input"):
            await asyncio.sleep(0.01)
    monkeypatch.setattr(boards.Board, "lay", lay)

    async def steps(app, pilot):
        await until(pilot, lambda: isinstance(app.focused, Input))
        await pilot.pause(0.3)
        assert isinstance(app.focused, Input)
        page = app.screen.query_one("#main", shell.Page)
        page.fill(lambda: [])  # and the page itself, when it ends
        await until(pilot, lambda: not page.query(boards.Board))
        page.fill(lambda: [shell.b.SearchBar("")])
        while not page.query("#search"):
            await asyncio.sleep(0)
        app.screen.set_focus(page.query_one("#search"))
        await pilot.pause(0.3)
        assert app.focused.id == "search"
    drive_live(steps)


def test_a_name_with_a_raised_digit_has_its_place():
    assert boards._az("v2²") == [(1, 0, "v"), (0, 2, ""), (1, 0, "²")]
    assert sorted(["b10", "①", "b2"], key=boards._az)[:2] == ["b2", "b10"]


def test_a_folder_nobody_may_read_does_not_hide_the_specs(board):
    root = pages.settings.path("dashboard.projects_root")
    (root / "readable" / "docs" / "features" / "one").mkdir(parents=True)
    data = root / "service" / "data"
    data.mkdir(parents=True)
    data.chmod(0)

    async def steps(app, pilot):
        assert "could not load" not in seen(app) and "readable" in seen(app)
    try:
        drive(steps, start="spec")
    finally:
        data.chmod(0o700)


def test_figures_round_as_the_web_rounds():
    """The left side is what node gives for the web's own `fmt`."""
    assert ["13%", "63%", "1.3 s", "$0.13", "11k", "1.3M", "1.0%"] == [
        fmt.pct(1 / 8), fmt.pct(5 / 8), fmt.ms(1250), fmt.money(0.125), fmt.compact(10500), fmt.compact(1250000), fmt.pct(0.01)]
    assert [fmt.fixed(1.005, 2), fmt.fixed(-2.5, 0), fmt.raw(4.0), fmt.raw(4.5), fmt.raw(4)] == ["1.00", "-3", "4", "4.5", "4"]


def test_only_the_overview_keeps_its_answers(board):
    src = source.Source()
    src.ask("v2_filters", src.scope())
    assert src.answers is None


# ── The rest of a typed text, dim behind the cursor (TST-GV) ─────────────────

def test_right_takes_the_rest_of_a_prompt(board, monkeypatch):
    asks, sent = _asking(board, monkeypatch)
    asks["one"] = {"kind": "prompt", "question": "", "answers": [], "free": "", "mark": "p", "suggestion": "Run the tests again"}

    async def steps(app, pilot):
        await settle(app, pilot)
        app.known.prompts = [("run away", "elsewhere"), ("Commit the work", "elsewhere"), ("commit and push", app.screen.query_one(boards.Card).s["project"])]
        await type_in(app, pilot, "ru")
        await until(pilot, lambda: app.focused._suggestion == "Run the tests again")  # Claude Code's own comes first
        await pilot.press("right")
        assert app.focused.value == "Run the tests again" and not sent
        app.focused.value = ""
        await pilot.press(*"com")
        await until(pilot, lambda: app.focused._suggestion == "commit and push")  # then the same project
        await pilot.press("enter")
        await until(pilot, lambda: bool(sent))
        assert sent[0][3] == "com"  # what is only shown is not sent
        await until(pilot, lambda: ("com", app.screen.query_one(boards.Card).s["project"]) in app.known.prompts)
    drive_live(steps)


def test_right_takes_the_rest_of_a_search(board):
    async def steps(app, pilot):
        await settle(app, pilot)
        assert app.known.prompts and app.known.words  # read from the database
        app.known.words, app.known.prompts = ["dashboard", "terminal"], [("继续做完", "")]
        await pilot.press("slash", *'Fix "Term')
        await until(pilot, lambda: app.focused._suggestion == 'Fix "Terminal')
        await pilot.press("right", "enter")
        await settle(app, pilot)
        assert app.extra == {"q": 'Fix "Terminal'}
        for typed, whole in (("fix", 'Fix "Terminal'), ("继续", "继续做完"), ("dash", "dashboard")):
            line = app.screen.query_one("#search", Input)
            app.screen.set_focus(line)
            line.value = typed
            line.cursor_position = len(typed)
            await until(pilot, lambda: line._suggestion == whole)
        line.value = "zzz"
        await pilot.pause(0.2)
        assert not line._suggestion
    drive(steps)


# ── The specs as a tree, their diagrams, and the arrow keys (TST-GW, TST-GX) ─

SEQUENCE = "```mermaid\nsequenceDiagram\n    participant A as 用户\n    A->>B: ask\n    B-->>A: answer\n```"


def _specs(files: dict[str, str], project="readable"):
    top = pages.settings.path("dashboard.projects_root") / project
    for name, text in files.items():
        path = top / "docs" / "features" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return top


def _labels(tree) -> list[str]:
    return [tree.get_node_at_line(i).label.plain.split("   ")[0] for i in range(tree.last_line + 1)]


def test_the_specs_are_a_tree(board):
    _specs({"shop/design/shop-design.md": "# The design", "shop/design/shop-design-cart.md": "# The cart", "shop/prd/shop-prd.md": f"# What\n\n{SEQUENCE}\n\nThe end.",
            "shop/features/pay/prd/pay-prd.md": "# Pay", "shop/raw/scratch.md": "# no", "shop/research/a.md": "# A"})
    _specs({"stripes/prd/stripes-prd.md": "# Zebra"}, "zebra")

    async def steps(app, pilot):
        tree = app.screen.query_one("Branches")
        assert app.focused is tree and _labels(tree) == ["readable", "zebra"]
        await pilot.press("right")
        await until(pilot, lambda: _labels(tree) == ["readable", "shop", "zebra"])
        await pilot.press("right", "right", "right")
        await pilot.pause(0.1)
        assert _labels(tree) == ["readable", "shop", "prd", "design", "pay", "research", "zebra"]  # the order of writing; a sub-feature beside its feature's documents
        await pilot.press("down", "right")
        await pilot.pause(0.1)
        assert _labels(tree)[3:6] == ["design", "shop-design.md", "shop-design-cart.md"]
        await pilot.press("up", "enter")
        await until(pilot, lambda: isinstance(app.screen, Detail))
        await settle(app, pilot)
        drawn = seen(app)
        assert "用户" in drawn and "┌" in drawn and "sequenceDiagram" not in drawn
        await pilot.press("left")  # back, to where it was
        await pilot.pause(0.2)
        assert app.focused is tree and tree.cursor_node.label.plain.startswith("prd")
        await pilot.press("left")
        assert tree.cursor_node.label.plain == "shop"
        await pilot.press("left", "left", "left", "left")  # closes shop, goes up, closes the project, leaves the tree
        await pilot.pause(0.1)
        assert _labels(tree) == ["readable", "zebra"]
        assert app.focused.id == "nav"
    drive(steps, start="spec")


def test_a_diagram_that_cannot_be_drawn_shows_its_source(monkeypatch):
    from ww.tui import blocks as b
    assert [type(x) for x in pages.drawn("sankey-beta\n a,b,1")] == [b.Note, b.Raw]
    assert isinstance(pages.drawn("sequenceDiagram\n A->>B: x")[0], b.Drawing)
    monkeypatch.setattr(pages.termaid, "render", lambda *a, **kw: _raise("broken"))
    assert "A->>B" in pages.drawn("sequenceDiagram\n A->>B: x")[1].text


@pytest.mark.parametrize("size", [(160, 50), (80, 24)])
def test_left_leads_to_the_pages_and_right_into_one(board, size):
    async def steps(app, pilot):
        for name in ("", "sessions", "rules", "tools"):
            app.go(name)
            await settle(app, pilot)
            await pilot.press("left")
            assert app.focused.id == "nav", name
            await pilot.press("right")
            await pilot.pause(0.1)
            assert app.path == name and app.focused.id != "nav" and app.screen.query_one("#main") in app.focused.ancestors_with_self
        app.go("sessions")
        await settle(app, pilot)
        await pilot.press("left", "down", "right")  # the page below in the list
        await settle(app, pilot)
        assert app.path == "memory" and app.focused.id != "nav"
        await pilot.press("slash", "a", "b", "left", "X")  # in a text the arrow moves in the text
        await until(pilot, lambda: app.focused.id == "search" and app.focused.value == "aXb")
    drive(steps, size=size)


# ── A page that is left while it works (TST-GY) ─────────────────────────────


@pytest.mark.parametrize("work", ["the states arrive", "a view is chosen"])
def test_a_board_that_is_left_while_it_draws_does_not_end_the_program(board, monkeypatch, work):
    """Textual takes the cards away first and the board last. What the board does in between finds nothing to draw on."""
    held, let_go, drew = threading.Event(), threading.Event(), []
    real, draw = boards.live.live_sessions, boards.Board._draw

    def slow():
        if held.is_set():
            let_go.wait(5)
        return real()

    async def between(self):
        assert not self.query("#none")
        if work == "a view is chosen":
            self.run_worker(self.draw())
        let_go.set()
        await until_true(lambda: drew)
        await asyncio.sleep(0.1)

    async def seen_draw(self, by_state):
        if let_go.is_set() and not self.query("#none"):
            drew.append(True)
        await draw(self, by_state)
    monkeypatch.setattr(boards.live, "live_sessions", slow)
    monkeypatch.setattr(boards.Board, "_draw", seen_draw)

    async def steps(app, pilot):
        old = app.screen.query_one(boards.Board)
        await until(pilot, lambda: not old.asking)
        monkeypatch.setattr(boards.Board, "on_unmount", between, raising=False)
        held.set()
        old.load()
        await until(pilot, lambda: old.asking)
        app.go("rules")
        await until(pilot, lambda: bool(drew) and not old.is_attached)
        await settle(app, pilot)
        assert "could not load" not in flat(app)
    drive_live(steps)


async def until_true(ready):
    for _ in range(200):
        if ready():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("it did not happen in time")


@pytest.mark.parametrize("closed", ["the widgets", "the screens too"])
def test_a_program_that_is_left_while_it_asks_for_the_choices_ends_quietly(board, monkeypatch, closed):
    """The answer comes when the filters are taken away already."""
    held, let_go, ask, close = threading.Event(), threading.Event(), source.Source.ask, Dashboard._close_all

    def slow(self, name, *args, **kw):
        if held.is_set() and name == "v2_filters":
            let_go.wait(5)
        return ask(self, name, *args, **kw)

    async def closing(self):
        if closed == "the widgets":
            await self.screen_stack[0].query_one("#shell").remove()
        else:
            await close(self)
        let_go.set()
        await until_true(lambda: not any(w.is_running for w in self.workers))
        await close(self)
    monkeypatch.setattr(source.Source, "ask", slow)
    monkeypatch.setattr(Dashboard, "_close_all", closing)

    async def steps(app, pilot):
        held.set()
        app.options()
        await pilot.pause()
    drive(steps)


def test_only_what_fails_on_a_widget_that_is_gone_is_let_pass():
    from types import SimpleNamespace

    from ww.tui.gone import while_shown

    @while_shown
    async def job(self):
        raise ValueError("broken")

    def widget(there=True, taken=False, page_taken=False):
        page, made = SimpleNamespace(_pruning=page_taken), SimpleNamespace(is_attached=there, _pruning=taken)
        made.ancestors_with_self = [made, page]
        return made
    for left in (widget(taken=True), widget(there=False), widget(page_taken=True)):
        asyncio.run(job(left))
    with pytest.raises(ValueError):
        asyncio.run(job(widget()))


def test_a_card_that_comes_when_its_board_is_left_does_not_end_the_program(board):
    """Textual makes nothing inside a widget that is mounted on one being taken away, but tells it that it is mounted."""
    board.live.put("one", "busy")

    async def steps(app, pilot):
        await until(pilot, lambda: bool(app.screen.query("Card .face")))  # a card comes before what is in it
        app.screen.query_one(boards.Board)._pruning = True  # and it stays so: what is left runs on until the program ends
        old = app.screen.query_one(boards.Card)
        await old.query_one(".face").remove()
        old.drawn = None
        old.on_mount()
        app.screen.query_one(boards.Board).tick()
    drive_live(steps)


# ── A permission prompt (TST-GZ) ────────────────────────────────────────────

PERMISSION = {**ASK, "kind": "permission", "question": "Bash command · Do you want to proceed?", "command": "rm -rf [build]/\\\n  && make", "flag": None, "mark": "p-1", "free": None}


def test_a_permission_prompt_shows_its_whole_command_or_takes_no_answer(board, monkeypatch):
    asks, sent = _asking(board, monkeypatch)
    asks["one"] = PERMISSION

    async def steps(app, pilot):
        await until(pilot, lambda: "make" in seen(app))
        assert "rm -rf [build]/" in seen(app) and len(app.screen.query("Button.answer")) == 2
        asks["one"] = {**PERMISSION, "command": None, "answers": [], "flag": "not all of it is on the screen", "mark": "p-2"}
        app.screen.query_one(boards.Board).load()
        await until(pilot, lambda: "answer in the terminal: not all of it is on the screen" in seen(app) or "This is a new prompt." in seen(app))
        assert not app.screen.query("Button.answer") and "make" not in seen(app)
        await until(pilot, lambda: "answer in the terminal: not all of it is on the screen" in seen(app))
    drive_live(steps)
    assert not sent


def test_a_permission_prompt_that_follows_a_question_takes_no_answer_at_once(board, monkeypatch):
    asks, sent = _asking(board, monkeypatch)
    monkeypatch.setattr(boards, "NEW_PROMPT_S", 4)

    async def steps(app, pilot):
        await until(pilot, lambda: bool(app.screen.query("Button.answer")))
        asks["one"] = PERMISSION
        app.screen.query_one(boards.Board).load()
        await until(pilot, lambda: "This is a new prompt." in seen(app))
        card = app.screen.query_one(boards.Card)
        assert all(button.disabled for button in card.query("Button.answer"))
        card.send("p-1", "1", None)  # also not by a key that was on its way
        assert not sent and not card.kept.get("sending")
        await until(pilot, lambda: bool(card.query("Button.answer")) and not any(button.disabled for button in card.query("Button.answer")))
        assert "This is a new prompt." not in seen(app)
        card.query("Button.answer").first(Button).press()
        await until(pilot, lambda: bool(sent))
        assert sent[0][1:3] == ("p-1", "1")
    drive_live(steps)


def test_a_session_above_the_checkouts_stands_first_in_its_project():
    def one(sid, checkout, led=False):
        return {"id": sid, "state": "idle", "since": 0, "by_script": False, "project": "shop", "checkout": checkout, "above_checkouts": led, "lead": False, "lead_session": None, "team": None, "name": sid}
    shown, _ = boards.groups([one("a", "/x/alpha"), one("b", "/x", True)], 0, False, False)
    assert [cards[0]["id"] for *_, cards in shown] == ["b", "a"]
