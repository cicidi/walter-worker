"""Typing one line into an old teammate's pane (walter-worker-swarm TST-AO).

No test reaches the developer's tmux server or sessions: tmux is a stand-in or
a server in the test's own folder, and Claude Code's list is made up here.
"""
from __future__ import annotations

import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from ww import lead
from ww.dashboard import answers, live

SCREENS = Path(__file__).parent / "fixtures" / "live_answers"
SID = "30ac9916-feb1-43aa-b1b4-c0f6edd5b32a"
TEXT = "Write your handoff, then stop."


def screen(name: str) -> str:
    return (SCREENS / f"{name}.txt").read_text(encoding="utf-8")


def at_prompt(line: str = "❯ ") -> str:
    """The captured prompt screen, with another prompt line."""
    lines = screen("textq").splitlines()
    at = max(i for i, one in enumerate(lines) if one.strip() == "❯")
    return "\n".join(lines[:at] + [line] + lines[at + 1:])


@pytest.fixture(autouse=True)
def own_machine(tmux_folder, monkeypatch):
    monkeypatch.delenv("TMUX", raising=False)
    monkeypatch.delenv("TMUX_PANE", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.setenv("TMUX_TMPDIR", str(tmux_folder))
    monkeypatch.setattr(live, "_ask_claude", lambda: {SID: {"pid": 77, "pane": "%9", "name": "impl-k"}})


# ---- what is sent, with a stand-in for tmux ------------------------------------------------------


class Tmux:
    """One pane: what tmux says of it, its screens one after the other (the last one stays), and what was sent."""

    def __init__(self, *screens: str):
        self.screens, self.size = list(screens), "310 50 0"
        self.is_, self.sent, self.changed = "0 0 0 70 /dev/pts/5", [], ()

    def __call__(self, *args, data=None):
        out = ""
        if args[0] == "capture-pane":
            shown = self.screens.pop(0) if len(self.screens) > 1 else self.screens[0]
            out = f"{shown.rstrip(chr(10))}\n{self.size}\n"
        elif args[0] == "display-message":
            out = self.is_ + "\n"
        else:
            guard = args.index("if-shell")
            then = args[guard + 5]
            assert args[guard:guard + 4] == ("if-shell", "-F", "-t", "%9")
            assert then.endswith(" -t %9") or then == "send-keys -t %9 Enter"
            if then.split("-")[0] in self.changed:
                out = "changed\n"
            else:
                self.sent.append((then.split(" ")[0], data and data.decode()))
        return subprocess.CompletedProcess(args, 0, out.encode(), b"")


@pytest.fixture
def pane(monkeypatch):
    tmux = Tmux(at_prompt(), at_prompt(f"❯\xa0{TEXT}"), at_prompt())
    monkeypatch.setattr(answers, "_tmux", tmux)
    monkeypatch.setattr(live, "_run", lambda *command: "77 77 pts/5\n")
    return tmux


def test_the_line_and_enter_go_to_the_pane_of_the_session(pane):
    assert lead.tell(SID, TEXT) == ""
    assert pane.sent == [("paste-buffer", TEXT), ("send-keys", None)]


def test_a_suggested_prompt_is_not_typed_text(pane):
    pane.screens[0] = at_prompt("\x1b[39m❯\xa0\x1b[2mrun the tests\x1b[0m")
    assert lead.tell(SID, TEXT) == "" and len(pane.sent) == 2


def test_a_teammates_prompt_has_its_name_in_the_line_above(pane):
    pane.screens = [one.replace("─" * 310, "─" * 300 + " @impl-k ─", 1) for one in pane.screens]
    assert "@impl-k" in pane.screens[0] and lead.tell(SID, TEXT) == "" and len(pane.sent) == 2


@pytest.mark.parametrize(("shown", "size", "why"), [
    (screen("choice1"), "310 50 0", "shows a question"),
    (screen("choice2c"), "310 50 0", "shows a question"),
    (screen("perm_lines"), "120 40 0", "shows a permission prompt"),
    (screen("perm_nobox"), "120 40 0", "shows a permission prompt"),
    (screen("perm_tall_fullscreen"), "120 40 1", "shows a permission prompt"),
    (screen("typing"), "310 50 0", "no empty prompt line"),
    (at_prompt("❯ half typed"), "310 50 0", "no empty prompt line"),
    (at_prompt("! ls"), "310 50 0", "no empty prompt line"),
    ("$ ls\nREADME.md\n$ ", "310 50 0", "no empty prompt line"),
])
def test_nothing_is_sent_when_the_pane_shows_anything_but_an_empty_prompt(pane, shown, size, why):
    pane.screens, pane.size = [shown], size
    said = lead.tell(SID, TEXT)
    assert said.startswith("Nothing was sent") and why in said and pane.sent == []


@pytest.mark.parametrize(("is_", "why"), [
    ("1 0 0 70 /dev/pts/5", "copy mode"),
    ("0 1 0 70 /dev/pts/5", "synchronize-panes"),
    ("0 0 0 70 /dev/pts/6", "another program has the keys"),  # the session runs in a terminal inside the pane
    ("", "could not reach"),
])
def test_nothing_is_sent_to_a_pane_where_the_keys_would_go_elsewhere(pane, is_, why):
    pane.is_ = is_
    assert why in lead.tell(SID, TEXT) and pane.sent == []


@pytest.mark.parametrize("group", ["77 80 pts/5\n", "70 -1 ?\n", ""], ids=["put aside", "started by another session", "gone"])
def test_nothing_is_sent_when_the_session_does_not_have_the_keys_of_its_pane(pane, monkeypatch, group):
    monkeypatch.setattr(live, "_run", lambda *command: group)
    assert "another program has the keys" in lead.tell(SID, TEXT) and pane.sent == []


@pytest.mark.parametrize(("alive", "why"), [
    (None, "did not say"),
    ({}, "does not run any more"),
    ({SID: {"pid": 77}}, "no pane in this tmux server"),
    ({SID: {"pid": 77, "pane": None}}, "no pane in this tmux server"),
])
def test_nothing_is_sent_to_a_session_without_a_pane(pane, monkeypatch, alive, why):
    monkeypatch.setattr(live, "_ask_claude", lambda: alive)
    assert why in lead.tell(SID, TEXT) and pane.sent == []


def test_the_list_is_asked_again_so_an_old_pane_is_not_used(pane, monkeypatch):
    monkeypatch.setattr(live, "_list", {"at": time.time(), "before": 0.0, "sessions": {SID: {"pid": 5, "pane": "%1"}}})
    assert lead.tell(SID, TEXT) == ""  # the stand-in takes only %9


def test_a_session_does_not_type_into_itself(pane, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    assert "this command runs in" in lead.tell(SID, TEXT) and pane.sent == []


@pytest.mark.parametrize("text", ["", "  ", "one\ntwo", "one\rtwo", "a\tb", "a\x1b[201~b", "a\x7f", "a\u202eb", "a\u2028b", "a\udc80",
                                  "/clear", " /exit", "／clear", "!rm -rf x", "！ls", "# note", "&go", "@impl-k hello",
                                  "exit", " Quit ", ":q", "x" * 2001, "a new line \\", "a new line \\ "])
def test_a_text_that_is_not_one_plain_message_is_not_sent(pane, text):
    assert lead.tell(SID, text).startswith("Nothing was sent") and pane.sent == []


@pytest.mark.parametrize("text", ["寫交接，然後停下。", "1", "- look at src/a.py & tell me, ok?", 'say "$(rm -rf x)" #{pane_id}; `ls`'])
def test_other_texts_go_whole(pane, text):
    pane.screens[1] = at_prompt(f"❯ {text}")
    assert lead.tell(SID, text) == "" and pane.sent[0] == ("paste-buffer", text)


def test_a_long_text_that_takes_several_rows_is_known_again(pane):
    text = "word " * 100
    pane.screens[1] = at_prompt("❯ " + "word " * 60 + "\n  " + "word " * 40)
    assert lead.tell(SID, text) == ""
    pane.screens, pane.sent = [at_prompt(), at_prompt("❯ [Pasted text #2]"), at_prompt()], []
    assert lead.tell(SID, text) == "" and len(pane.sent) == 2


def test_a_pane_that_changes_before_the_text_gets_nothing(pane):
    pane.changed = ("paste",)
    said = lead.tell(SID, TEXT)
    assert said.startswith("Nothing was sent") and "changed at the last moment" in said and pane.sent == []


@pytest.mark.parametrize("then", [screen("choice1"), at_prompt(f"❯ {TEXT}x"), at_prompt()], ids=["question", "owner types too", "not shown"])
def test_enter_is_not_pressed_when_the_text_does_not_stand_in_the_prompt_line(pane, monkeypatch, then):
    pane.screens = [at_prompt(), then]
    clock = iter(range(100))
    monkeypatch.setattr(lead.time, "monotonic", lambda: next(clock))
    assert "Enter was not pressed" in lead.tell(SID, TEXT)
    assert [what for what, _ in pane.sent] == ["paste-buffer"]


def test_enter_is_not_pressed_when_the_pane_changes_after_the_text(pane):
    pane.changed = ("send",)
    assert "Enter was not pressed" in lead.tell(SID, TEXT) and len(pane.sent) == 1


def test_a_line_that_was_not_taken_is_said(pane, monkeypatch):
    pane.screens = [at_prompt(), at_prompt(f"❯ {TEXT}")]
    clock = iter(range(100))
    monkeypatch.setattr(lead.time, "monotonic", lambda: next(clock))
    assert "still stands in the prompt line" in lead.tell(SID, TEXT)


def test_a_question_in_plain_words_is_named_as_the_owners():
    session = {"id": SID, "name": "impl-k", "pane": "%9", "state": "idle", "question": None, "reply": "Is it? Yes."}
    assert lead.told(session) == f"Sent to impl-k (id {SID}, pane %9)."
    said = lead.told({**session, "state": "waiting", "question": "Merge it\nnow?\x1b[2J"})
    assert "stays the owner's to answer: Merge it now?" in said and "\x1b" not in said
    assert "owner's to answer: Is it?" in lead.told({**session, "state": "unknown"})


# ---- which session is meant ----------------------------------------------------------------------


@pytest.fixture
def who(tmp_path):
    """`find(wanted)` in the checkout `here`, with one more checkout `there` and a roster."""
    from ww.analytics.db import SCHEMA

    here, there = tmp_path / "here", tmp_path / "there"
    for folder in (here, there):
        (folder / ".git").mkdir(parents=True)
        (folder / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (here / "docs").mkdir()
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    sessions: list[dict] = []

    def add(sid, folder, agent, state="idle", title="", stored=True):
        if stored:
            conn.execute("INSERT INTO sessions (id, ide, cwd, created_at, name, agent_name) VALUES (?, 'claude-code', ?, ?, ?, ?)",
                         (sid, str(folder), f"2026-12-25T10:00:{len(sessions):02}Z", title, agent))
        sessions.append({"id": sid, "state": state, "cwd": str(folder), "checkout": str(folder), "agent_name": agent, "name": None})
    yield add, lambda wanted: lead.addressee(conn, sessions, wanted, here / "docs"), here, there
    conn.close()


def test_a_session_is_found_by_its_id_or_by_its_name_in_this_checkout(who):
    add, find, here, there = who
    add("aaaaaaaa-1", here, "impl-k", title="Ranking")
    add("bbbbbbbb-1", there, "impl-m")
    add("cccccccc-1", here, "impl-n", stored=False)  # not imported yet
    for wanted, sid in (("aaaaaaaa", "aaaaaaaa-1"), ("impl-k", "aaaaaaaa-1"), ("Ranking", "aaaaaaaa-1"),
                        ("bbbbbbbb-1", "bbbbbbbb-1"), ("impl-n", "cccccccc-1")):
        assert find(wanted)[0]["id"] == sid, wanted


def test_a_name_that_only_runs_elsewhere_needs_the_id(who):
    add, find, here, there = who
    add("aaaaaaaa-1", here, "impl-k", state="ended")
    add("bbbbbbbb-1", there, "impl-k")
    found, why = find("impl-k")
    assert found is None and "bbbbbbbb-1" in why and "give the id" in why


def test_the_one_of_this_checkout_is_meant_and_two_of_them_are_not_guessed(who):
    add, find, here, there = who
    add("aaaaaaaa-1", here, "impl-k")
    add("bbbbbbbb-1", there, "impl-k")
    assert find("impl-k")[0]["id"] == "aaaaaaaa-1"
    add("cccccccc-1", here, "impl-k")
    found, why = find("impl-k")
    assert found is None and "aaaaaaaa-1" in why and "cccccccc-1" in why and "bbbbbbbb-1" not in why


def test_a_session_that_ended_is_not_known_or_named_by_too_little_is_not_taken(who):
    add, find, here, _ = who
    add("aaaaaaaa-1", here, "impl-k", state="ended")
    add("dddddddd-1", here, "impl-m\x1b[2J")
    assert "lead reopen aaaaaaaa-1" in find("impl-k")[1]
    assert "No session has" in find("impl-z")[1] and find("")[0] is None
    assert find("dddd")[0] is None and "\x1b" not in find("dddd")[1]


def test_the_command_sends_or_says_why_and_fails(who, pane, tmp_path, monkeypatch):
    from click.testing import CliRunner

    from ww import cli_lead
    from ww.cli import main

    here = tmp_path / "here"
    asked = {"id": SID, "state": "waiting", "cwd": str(here), "checkout": str(here), "name": "impl-k", "pane": "%9", "question": "A or B?"}
    monkeypatch.setattr(cli_lead, "_live", lambda: [asked])
    monkeypatch.chdir(here / "docs")

    def run(*args):
        return CliRunner().invoke(main, ["lead", "tell", *args])
    done = run("impl-k", TEXT)
    assert done.exit_code == 0 and done.output.startswith("Sent to impl-k") and "owner's to answer: A or B?" in done.output
    assert pane.sent == [("paste-buffer", TEXT), ("send-keys", None)]
    pane.sent, pane.screens = [], [screen("choice1")]
    for args, why in ((("impl-k", TEXT), "shows a question"), (("impl-z", TEXT), "No session has"), (("impl-k", "/clear"), "as a command"),
                      (("impl-k",), "Missing argument")):
        done = run(*args)
        assert done.exit_code != 0 and why in done.output, args
    assert pane.sent == []


# ---- a real pane, on a tmux server of the test's own ----------------------------------------------

STAND_IN = r"""
import os, sys, tty
kind, log = sys.argv[1], open(sys.argv[2], "ab")
wide = "\u2500" * 78
typed, dialog = "half" if kind == "typed" else "", False
def draw():
    if dialog:
        text = f"{wide}\r\n Ask \u00b7 Database\r\n\r\n Which one?\r\n\r\n \u276f 1. Red\r\n   2. Blue\r\n\r\n enter to select \u00b7 esc to cancel\r\n"
    else:
        text = f"Hello\r\n{wide}\r\n\u276f\u00a0{typed}\r\n{wide}\r\n  manual mode on\r\n"
    os.write(1, ("\x1b[2J\x1b[H" + text).encode())
tty.setraw(0)
os.write(1, b"\x1b[?2004h")
draw()
while True:
    got = os.read(0, 4096)
    log.write(got); log.flush()
    if got.startswith(b"\x1b[200~"):
        typed += got[6:].split(b"\x1b[201~")[0].decode()
        dialog = kind == "asks"
    if got.endswith(b"\r"):
        typed = ""
    draw()
"""


@pytest.fixture
def real(tmp_path, monkeypatch):
    """`start(kind)` runs the stand-in for Claude Code in a pane; gives the pane, and what the program got."""
    if not shutil.which("tmux"):
        pytest.skip("tmux is not installed")
    script, log = tmp_path / "stand_in.py", tmp_path / "log"
    script.write_text(STAND_IN, encoding="utf-8")

    def tmux(*args) -> str:
        return subprocess.run(["tmux", "-f", "/dev/null", *args], capture_output=True, text=True, check=True).stdout.strip()

    def start(kind: str):
        pane = tmux("new-session", "-d", "-P", "-F", "#{pane_id}", "-x", "80", "-y", "24",
                    f"PYTHONUTF8=1 exec {sys.executable} {script} {kind} {log}")
        entry = {"pid": int(tmux("display-message", "-p", "-t", pane, "#{pane_pid}")), "pane": pane}
        monkeypatch.setattr(live, "_ask_claude", lambda: {SID: entry})
        until = time.time() + 5
        while "manual mode" not in answers.screen(pane)[0] and time.time() < until:
            time.sleep(0.05)
        return pane, lambda: log.read_bytes() if log.exists() else b""
    yield start, tmux
    subprocess.run(["tmux", "kill-server"], capture_output=True)


def test_a_line_reaches_a_real_pane_whole_and_enter_follows(real):
    start, tmux = real
    _, got = start("prompt")
    text = 'Say "$(echo hi)" #{pane_id}; 寫交接'
    assert lead.tell(SID, text) == ""
    assert got() == b"\x1b[200~" + text.encode() + b"\x1b[201~\r"
    assert tmux("list-buffers") == ""


def test_a_question_that_opens_as_the_text_arrives_gets_no_enter(real):
    _, got = real[0]("asks")
    assert "Enter was not pressed" in lead.tell(SID, TEXT) and b"\r" not in got()


def test_a_real_pane_in_another_state_gets_no_key(real):
    start, tmux = real
    pane, got = start("prompt")
    tmux("copy-mode", "-t", pane)
    assert "copy mode" in lead.tell(SID, TEXT)
    tmux("send-keys", "-t", pane, "-X", "cancel")
    tmux("set-option", "-w", "-t", pane, "synchronize-panes", "on")
    assert "synchronize-panes" in lead.tell(SID, TEXT)
    tmux("set-option", "-w", "-t", pane, "synchronize-panes", "off")
    assert got() == b""
    pane, got = start("typed")
    assert "no empty prompt line" in lead.tell(SID, TEXT) and got() == b""


def test_tmux_itself_stops_a_key_when_the_pane_is_not_as_checked(real):
    start, tmux = real
    pane, got = start("prompt")
    process = tmux("display-message", "-p", "-t", pane, "#{pane_pid}")
    enter = f"send-keys -t {pane} Enter"
    assert "changed" in lead._guarded(pane, "1", enter)  # another process than the one that was checked
    tmux("copy-mode", "-t", pane)
    assert "changed" in lead._guarded(pane, process, enter)
    tmux("send-keys", "-t", pane, "-X", "cancel")
    tmux("send-keys", "-t", pane, "-l", "\x1b[200~x esc to cancel\x1b[201~")
    until = time.time() + 5
    while "esc to cancel" not in answers.screen(pane)[0] and time.time() < until:
        time.sleep(0.05)
    before = got()
    assert "changed" in lead._guarded(pane, process, enter, "delete-buffer -b b ; ", ("load-buffer", "-b", "b", "-", ";"), b"x")
    assert got() == before and tmux("list-buffers") == ""


def test_a_session_put_aside_in_its_pane_gets_no_key(real, monkeypatch):
    """The pane is the one the session was started in, and another program has its terminal now."""
    start, _ = real
    pane, got = start("prompt")
    monkeypatch.setattr(live, "_ask_claude", lambda: {SID: {"pid": 1, "pane": pane}})
    assert "another program has the keys" in lead.tell(SID, TEXT) and got() == b""
