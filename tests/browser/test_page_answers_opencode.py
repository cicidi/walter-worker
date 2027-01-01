"""A waiting session of OpenCode on the Live page (cicidi/walter-worker#273).

The page draws and sends what `ask` holds. The requests are those recorded from OpenCode 1.19.5; only the door of its
plugin is a stand-in (tests/python/test_live_opencode.py has what stands between the two).
"""
from __future__ import annotations

import json

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from test_pages import ANSWER_SCREENS, go  # noqa: E402
from ww.dashboard import live, opencode_asks as asks  # noqa: E402

REQUESTS = ANSWER_SCREENS.parent / "live_opencode"


def recorded(name: str, request: str = "per_1", session: str = "oc-1") -> dict:
    said = json.loads((REQUESTS / f"{name}.json").read_text(encoding="utf-8"))
    return {"request": {**said["request"], "id": request, "sessionID": session}, "tool": said["tool"], "args": said["args"]}


@pytest.fixture
def door(board, monkeypatch):
    """One waiting session of OpenCode in pane %9, and what its door has open."""
    class Door:
        open, sent, says = [], [], None

    def says(entry, line, wait=1):
        if "ask" in line:
            return {"open": Door.open}
        if Door.says:
            raise asks.InTerminal(Door.says)
        Door.sent.append((line["request"], line["reply"]))
        Door.open = [one for one in Door.open if one["request"]["id"] != line["request"]]
        return {"done": True}
    Door.open, Door.sent = [recorded("bash")], []
    monkeypatch.setattr(asks, "_door", says)
    monkeypatch.setattr(live, "_opencode_panes", lambda records: {sid: {"pid": 1, "tmux": "oc", "pane": "%9", "door": "x"} for sid in records})
    monkeypatch.setattr(live, "process_runs", lambda folder: True)
    board.live.put("oc-1", "waiting", agent="opencode", tool="bash", detail="look around")
    del board.live.alive["oc-1"]  # Claude Code's list does not have it
    return Door


def ask_box(page, board):
    go(page, board, "live")
    return page.locator('.live-item[data-sid="oc-1"] .live-ask')


@pytest.mark.parametrize(("name", "reply"), [("Allow once", "once"), ("Reject", "reject")])
def test_a_permission_of_opencode_is_allowed_and_refused_from_its_card(page, board, door, name, reply):
    door.open = [recorded("bash_workdir"), recorded("write", "per_2")]
    box = ask_box(page, board)
    expect(box.locator("pre")).to_have_text("folder: sub\n\nls")
    expect(box).to_contain_text("1 more after it")
    expect(box.locator("button")).to_have_text(["1. Allow once", "2. Reject, with 1 more request of this session; its turn ends"])
    expect(box.locator("input")).to_have_count(0)
    box.get_by_role("button", name=name).click()
    expect(box.locator(".live-ask-note")).to_have_text("sent")
    assert door.sent == [("per_1", reply)]


@pytest.mark.parametrize("agent", ["opencode", "codex", "claude-code"])
def test_words_written_from_right_to_left_keep_their_place(page, board, door, monkeypatch, agent):
    """A browser puts two such words beside each other in the other order: `cp a b` would be read as `cp b a`."""
    text = 'cp "\u05d0\u05d0" "\u05d1\u05d1" "\u0627\u0628" 12'
    ask = {"kind": "permission", "question": text, "answers": [{"key": "1", "label": text, "hint": "", "recommended": False}],
           "free": None, "command": text, "flag": None, "mark": "m"}
    monkeypatch.setattr(live, "_ask", lambda *of: ask)
    board.live.put("oc-1", "waiting", agent=agent, tool="bash")
    box = ask_box(page, board)
    for part in (box.locator("pre"), box.locator(".live-answer"), box.locator(".live-ask-q")):
        places = part.evaluate("""el => {
          const all = [], walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
          for (let n; (n = walk.nextNode()); ) for (let i = 0; i < n.length; i++) {
            const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 1); all.push(r.getBoundingClientRect().left) }
          return all }""")
        assert len(places) > 15 and places == sorted(places), part


def test_a_request_that_is_no_longer_open_is_said(page, board, door):
    door.says = "the request is no longer open"
    box = ask_box(page, board)
    box.get_by_role("button", name="Allow once").click()
    expect(box.locator(".live-ask-note")).to_have_text("Nothing was sent: the request is no longer open.")
    page.errors.clear()  # the refusal is a 409


def test_a_long_change_is_shown_whole_with_its_rows(page, board, door):
    one = recorded("edit")
    one["request"]["metadata"]["diff"] = "\n".join([f"+{n} " + "word " * 100 for n in range(200)])
    door.open = [one]
    box = ask_box(page, board)
    expect(box).to_contain_text("OpenCode asks to change a file · 202 rows")
    size = box.locator("pre").evaluate("el => [el.scrollHeight - el.clientHeight, el.scrollWidth - el.clientWidth]")
    assert size == [0, 0] and "+199 word" in box.locator("pre").inner_text()


def test_a_request_for_the_terminal_has_a_reason_and_no_buttons(page, board, door):
    door.open = [recorded("write_outside")]
    box = ask_box(page, board)
    expect(box).to_contain_text(f"answer in the terminal: {asks.UNKNOWN}")
    expect(box.locator("button, input, pre, .live-answer")).to_have_count(0)


def test_an_idle_session_has_no_line_to_type(page, board, door):
    board.live.put("oc-1", "idle", agent="opencode", reply="Done.")
    del board.live.alive["oc-1"]
    box = ask_box(page, board)
    expect(page.locator('.live-item[data-sid="oc-1"]')).to_contain_text("Done.")
    expect(box.locator("input, button")).to_have_count(0)
