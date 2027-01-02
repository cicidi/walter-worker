"""A waiting session of Codex on the Live page (cicidi/walter-worker#275).

The page draws and sends what `ask` holds, so only the name in the empty line is its own for Codex. These tests run it on the
screens captured from Codex, through the real reading and the real sending; only tmux is a stand-in.
"""
from __future__ import annotations

import re
import subprocess
import time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import expect  # noqa: E402

from test_pages import ANSWER_SCREENS, go  # noqa: E402
from ww import codex_title  # noqa: E402
from ww.dashboard import answers, live  # noqa: E402


class Tmux:
    def __init__(self):
        self.name, self.sent, self.after = "cmd", [], {}

    def __call__(self, *args, data=None):
        if args[0] == "capture-pane":
            return subprocess.CompletedProcess(args, 0, (ANSWER_SCREENS / "codex" / f"{self.name}.txt").read_bytes().rstrip() + b" cx-1\n", b"")
        self.sent.append(data.decode() if data else args[-1])
        self.name = self.after.get(args[-1], self.name)
        return subprocess.CompletedProcess(args, 0, b"", b"")


@pytest.fixture
def tmux(board, monkeypatch):
    """One waiting session of Codex, in pane %9 while `panes` has it."""
    tmux = Tmux()
    tmux.panes, tmux.titled = {"cx-1": {"tmux": "cx", "pane": "%9"}}, True
    tmux.discover = live._codex_panes
    monkeypatch.setattr(answers, "_tmux", tmux)
    monkeypatch.setattr(live, "_codex_panes", lambda sids: tmux.panes)
    monkeypatch.setattr(live, "process_runs", lambda folder: True)
    monkeypatch.setattr(codex_title, "is_set", lambda: tmux.titled)
    board.live.put("cx-1", "waiting", agent="codex")
    del board.live.alive["cx-1"]  # Claude Code's list does not have it
    return tmux


def ask_box(page, board):
    go(page, board, "live")
    card = page.locator('.live-item[data-sid="cx-1"]')
    expect(card.get_by_role("img", name="Codex", exact=True)).to_be_visible()
    return card.locator(".live-ask")


def test_an_approval_is_shown_with_its_command_and_allowed(page, board, tmux):
    box = ask_box(page, board)
    expect(box.locator("pre")).to_have_text("touch probe.txt && echo SECRET_TOKEN=abc123")
    expect(box.locator("button.live-answer")).to_have_count(3)
    box.get_by_role("button", name="1. Yes, proceed").click()
    expect(box.locator(".live-ask-note")).to_have_text("sent")
    assert tmux.sent == ["1"]


def test_the_line_names_codex(page, board, tmux):
    box = ask_box(page, board)
    expect(box.locator(".live-free")).to_have_attribute("placeholder", "No, and tell Codex what to do instead")


def test_codex_card_labels_each_location_and_hides_missing_rows(page, board, tmux):
    (board.repo / ".git/HEAD").write_text("ref: refs/heads/main\n")
    tmux.panes["cx-1"].update(tmux="cx:1.2", tmux_position=(1, 2, False), tab="my tab", name="check search")
    ask_box(page, board)
    card = page.locator('.live-item[data-sid="cx-1"]')
    for label, value in (("tab", "my tab"), ("project", "shop"), ("tmux", "cx"),
                         ("tmux position", "window 1 screen 2"), ("session", "check search")):
        row = card.locator(".live-head").filter(has=page.get_by_text(label, exact=True))
        expect(row).to_be_visible()
        expect(row).to_contain_text(value)
    expect(page.locator(".live-project > h3")).to_contain_text("project shop")
    expect(page.locator(".live-checkout > h4")).to_contain_text("folder shop")
    expect(page.locator(".live-checkout > h4")).to_contain_text("branch main")
    expect(card.get_by_role("button", name="check search", exact=True)).to_be_visible()

    tmux.panes["cx-1"].update(tmux="cx", tmux_position=None, tab=None)
    position = card.locator(".live-head").filter(has=page.get_by_text("tmux position", exact=True))
    expect(position).to_be_hidden(timeout=10_000)
    expect(card.get_by_text("tab", exact=True)).to_be_hidden()
    expect(card.get_by_text("tmux", exact=True)).to_be_visible()
    expect(card.locator("[data-live=state]")).to_be_visible()


def test_codex_card_without_a_folder_or_tmux_hides_location_labels(page, board, tmux):
    tmux.panes = {}
    board.live.put("cx-1", "working", agent="codex", cwd="")
    del board.live.alive["cx-1"]
    go(page, board, "live")

    card = page.locator('.live-item[data-sid="cx-1"]')
    expect(card.get_by_role("img", name="Codex", exact=True)).to_be_visible()
    for label in ("tab", "project", "tmux", "tmux position"):
        expect(card.get_by_text(label, exact=True)).to_be_hidden()
    project = page.locator(".live-project > h3")
    folder = page.locator(".live-checkout > h4")
    expect(project).to_contain_text("no project")
    expect(folder).to_contain_text("no folder")
    expect(project.get_by_text("project", exact=True)).to_be_hidden()
    expect(folder.get_by_text("folder", exact=True)).to_be_hidden()


@pytest.mark.parametrize(("pane_base", "first", "position"), [
    (1, 0, "window 1 screen 2"),
    (0, 0, "window 1 screen 3"),
    (1, 1, "screen 2"),
])
def test_codex_tmux_position_uses_the_servers_indices(page, board, tmux, monkeypatch, pane_base, first, position):
    def run(*command):
        if command[0] == "ps":
            return "pts/9 Sl+ codex\n"
        if "pane_title" in command[-1]:
            return "%9\tcx-1\n"
        panes = (f"16\tcx\t{first}.1\t%1\t/dev/pts/1", "19\tcx\t1.2\t%9\t/dev/pts/9")
        if "base-index" in command[-1]:
            return f"{panes[0]}\t1\t{pane_base}\t1\n{panes[1]}\t1\t{pane_base}\t{first}\n"
        return "\n".join(panes)

    monkeypatch.setattr(live, "_codex_panes", tmux.discover)
    monkeypatch.setattr(live, "_run", run)
    go(page, board, "live")
    expect(page.locator(".live-item [data-live=tmux-name]")).to_have_text("cx")
    place = page.locator(".live-item [data-live=tmux-position]")
    expect(place).to_have_text(position)
    expect(place).to_have_attribute("title", re.compile(r"tmux writes cx:1\.2\."))


def test_an_approval_is_refused_with_what_to_do_instead(page, board, tmux):
    tmux.after = {"3": "interrupted"}
    box = ask_box(page, board)
    box.locator(".live-free").fill("Use a temp folder instead")
    box.get_by_role("button", name="Send").click()
    expect(box.locator(".live-ask-note")).to_have_text("sent")
    assert tmux.sent[:2] == ["3", "Use a temp folder instead"] and tmux.sent[-1] == "Enter"


@pytest.mark.parametrize(("name", "why"), [("title", answers.FORGED), ("long", answers.CUT), (None, answers.NO_PANE)])
def test_what_takes_no_answer_says_why(page, board, tmux, name, why):
    if name:
        tmux.name = name
    else:
        tmux.panes = {}
    box = ask_box(page, board)
    expect(box).to_contain_text(f"answer in the terminal: {why}")
    expect(box.locator("button, input, pre, .live-answer")).to_have_count(0)


@pytest.mark.parametrize("state", ["waiting", "idle"])
def test_without_the_title_the_card_says_what_to_add(page, board, tmux, state):
    tmux.panes, tmux.titled = {}, False
    board.live.put("cx-1", state, agent="codex")
    del board.live.alive["cx-1"]
    box = ask_box(page, board)
    expect(box).to_contain_text('add terminal_title = ["thread-id"] under [tui] in ~/.codex/config.toml')
    expect(box.locator("button, input, pre")).to_have_count(0)


def test_the_line_takes_the_next_prompt_after_a_quick_reply(page, board, tmux):
    """The session worked and was done between two looks of the page, and its line reads as before."""
    def idle(ago):
        board.live.put("cx-1", "idle", agent="codex", since=int(time.time()) - ago)
        del board.live.alive["cx-1"]
    tmux.name = "line_180"
    idle(60)
    line = ask_box(page, board).locator(".live-free")
    line.fill("one")
    line.press("Enter")
    expect(line).to_be_disabled()
    idle(2)
    expect(line).to_be_enabled()
    expect(line).to_have_value("")


def test_another_machine_sees_no_command_of_codex(page, board, tmux):
    page.route("**/api/v2/sessions/live", lambda route: route.continue_(
        headers={**route.request.headers, "x-forwarded-for": "10.0.0.5"}))
    box = ask_box(page, board)
    expect(box).to_contain_text("answer on this machine")
    expect(box.locator("button, input, pre")).to_have_count(0)
    assert not re.search("SECRET_TOKEN|touch probe", page.content())
