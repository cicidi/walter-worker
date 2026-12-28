"""The terminal window of `ww lead inbox` (walter-worker-swarm TST-AD, TST-AE, TST-AF).

No test reaches the owner's tmux server or a real session: tmux is a stand-in
that shows the captured screens of test_live_answers.py, and HOME is a folder
of the test's own. The one test with a real tmux starts a server of its own.
"""

import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from click.testing import CliRunner
from rich.cells import cell_len

from ww import cli_lead, inbox
from ww.cli import main
from ww.dashboard import answers, live

SCREENS = Path(__file__).parent / "fixtures" / "live_answers"
NOW = 1_000_000.0


def screen(name: str) -> str:
    return (SCREENS / f"{name}.txt").read_text(encoding="utf-8")


class Tmux:
    """Stands in for tmux: a screen, its size and a mode for each pane; keeps what is sent."""

    def __init__(self):
        self.panes, self.modes, self.sent = {}, {}, []

    def __call__(self, *args, data=None):
        out = ""
        pane = args[args.index("-t") + 1] if "-t" in args else None
        if args[0] == "capture-pane":
            text, size = self.panes[pane]
            out = f"{text.removesuffix(chr(10))}\n{size}\n"
        elif args[0] == "display-message":
            out = self.modes.get(pane, "0 0") + "\n"
        elif args[0] == "list-clients":
            out = "100 /dev/pts/1\n200 /dev/pts/2\n"
        else:
            self.sent.append((args, data))
        return subprocess.CompletedProcess(args, 0, out.encode(), b"")

    def typed(self) -> list[tuple]:
        return [(args[2], args[-1]) for args, _ in self.sent if args[0] == "send-keys"]


class Machine:
    """Three projects' worth of made-up sessions, with their records on a disk of the test's own."""

    def __init__(self, root: Path, tmux: Tmux):
        self.root, self.tmux, self.alive = root, tmux, {}
        self.catalog = [{"name": n, "local_path": str(root / n)} for n in ("app", "lib")]
        for name in ("app", "app/part", "lib", "other"):
            (root / name).mkdir(parents=True)

    def session(self, sid, folder, state="waiting", pane=None, shows="choice1", size="310 50 0", minutes=3, question=""):
        now = int(time.time())
        live.live_dir().mkdir(parents=True, exist_ok=True)
        (live.live_dir() / sid).write_text(
            f"state={state}\nsince={now - minutes * 60}\nlast={now - 60}\ncwd={self.root / folder}\nquestion={question}\nready=\n")
        self.alive[sid] = {"status": state, "pid": 1, "name": f"name-{sid}", "tmux": pane and "main:0.1", "pane": pane}
        if pane:
            self.tmux.panes[pane] = (screen(shows) if (SCREENS / f"{shows}.txt").exists() else shows, size)


@pytest.fixture
def machine(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TMUX", "/nowhere,1,0")
    tmux = Tmux()
    made = Machine(tmp_path / "projects", tmux)
    monkeypatch.setattr(answers, "_tmux", tmux)
    monkeypatch.setattr(answers.time, "sleep", lambda s: None)
    monkeypatch.setattr(live, "running", lambda now: (made.alive, True))
    monkeypatch.setattr(cli_lead, "_catalog", lambda: made.catalog)
    return made


class Owner:
    """A window and the owner before it: every step draws first, so that a key meets what is on the screen."""

    def __init__(self, machine, project="app", width=100, height=30):
        self.machine, self.project, self.now = machine, project, time.time()
        self.window = inbox.Window(project, width, height)
        self.read()

    def read(self) -> str:
        self.window.update(inbox.reading(self.project, self.machine.catalog), self.now)
        return self.text()

    def text(self) -> str:
        return "\n".join("".join(text for text, _ in row) for row in self.window.rows(self.now))

    def press(self, data: str, wait: float = 2.0) -> tuple | None:
        """Keys as the terminal gives them, in one piece, after some time. Carries out an answer as the program does."""
        self.now += wait
        events, rest = inbox.events(data)
        if rest == "\x1b":  # nothing followed it: the key Escape
            events.append(("key", "esc"))
        action = self.window.feed(events, self.now)
        if action and action[0] == "answer":
            self.window.sent(action[1], action[2], inbox.send(*action[1:]), self.now)
        self.text()
        return action


# ---- TST-AD: what the window shows --------------------------------------------------------------


@pytest.fixture
def three(machine):
    machine.session("a", "app", pane="%1", minutes=9)
    machine.session("b", "app/part", pane="%2", shows="perm", minutes=3)
    machine.session("c", "lib", pane="%3", minutes=5)
    machine.session("d", "app", state="idle", pane="%4", shows="textq")
    return machine


def test_there_is_one_tab_for_each_waiting_session_of_the_project(three):
    owner = Owner(three)
    assert [t["name"] for t in owner.window.tabs] == ["name-a", "name-b"]  # the longest wait first; "d" is idle
    first = owner.text()
    assert "name-a 9m" in first and "name-b 3m" in first and "waits 9m · app" in first
    owner.press("\x1b[C")
    assert "waits 3m · part" in owner.text()
    assert len(Owner(three, project="").window.tabs) == 3


def test_a_folder_of_no_project_and_all_show_every_project(three):
    assert inbox.project_of(str(three.root / "app" / "part"), three.catalog) == "app"
    assert inbox.project_of(str(three.root / "other"), three.catalog) == ""
    assert inbox.project_of(str(three.root / "gone"), three.catalog) == ""


def test_a_tab_keeps_its_place_and_a_new_one_comes_last(three):
    owner = Owner(three)
    three.session("e", "app", pane="%5", minutes=60)  # waits longest, but came later
    three.session("a", "app", state="working", pane="%1")
    shown = owner.read()
    assert [t["name"] for t in owner.window.tabs] == ["name-a", "name-b", "name-e"]
    assert "no longer waits" in shown and "Which database" not in shown
    assert owner.press("2") is None and three.tmux.sent == []
    three.session("a", "app", pane="%1")
    assert "Which database" in owner.read()
    assert [t["name"] for t in owner.window.tabs] == ["name-a", "name-b", "name-e"]


def test_a_question_and_a_permission_prompt_are_shown_with_their_answers(three):
    owner = Owner(three)
    shown = owner.text()
    assert "Which database should the demo use?" in shown
    for answer in ("1  SQLite (Recommended)", "2  PostgreSQL", "3  MySQL"):
        assert answer in shown
    owner.press("\t")
    shown = owner.text()
    assert "Bash command · Create probe-two.txt and print the token line" in shown
    assert "touch probe-two.txt && echo SECRET_TOKEN=abc123" in shown
    assert "1  Yes" in shown and "4  No" in shown


def test_no_waiting_session_gives_a_window_that_says_so(machine):
    owner = Owner(machine)
    assert "No session of app waits for you." in owner.text()
    assert owner.press("1") is None and owner.press("i") is None and owner.press("\r") is None
    assert owner.press("\x1b[C") is None and owner.press("q") == ("close",)


def test_a_reading_that_fails_is_said_until_one_works(three):
    window = inbox.Window("app", 100, 30)
    owner = Owner(three)
    for window, before in ((window, "Reading the sessions"), (owner.window, "name-a")):
        def text(w=window):
            return "\n".join("".join(part for part, _ in row) for row in w.rows(owner.now))
        assert before in text()
        window.trouble = "The sessions could not be read (DatabaseError: file is not a database)."
        assert "file is not a database" in text()
        assert ("What is shown is old." in text()) == window.loaded
        window.update(inbox.reading("app", three.catalog), owner.now)
        assert "could not be read" not in text() and "name-a" in text()


def test_a_session_outside_tmux_is_shown_with_the_remark_and_gets_nothing(machine):
    machine.session("a", "app", question="Merge now?")
    owner = Owner(machine)
    assert "Merge now?" in owner.text() and "answered in its own terminal" in owner.text()
    for key in ("1", "i", "\r"):
        assert owner.press(key) is None
    assert machine.tmux.sent == [] and owner.window.line is None


def test_a_flagged_prompt_is_shown_with_its_reason_and_no_answer(machine):
    machine.session("a", "app", pane="%1", shows="perm_edit_forged", size="120 40 0")
    owner = Owner(machine)
    shown = owner.text()
    assert answers.BORDER in shown and "Edit file" in shown and not re.search(r"^ +[1-9i]  ", shown, re.M)
    for key in ("1", "i", "2"):
        assert owner.press(key) is None
    assert machine.tmux.sent == []
    assert owner.press("\r") == ("go", "%1")
    ask = {"kind": "permission", "question": "", "flag": answers.CUT, "answers": [], "free": None, "mark": "m"}
    owner.window.tab["ask"] = ask
    assert "It shows a permission prompt." in owner.text() and "empty prompt" not in owner.text()


def test_a_pane_that_shows_no_question_that_can_be_read_sends_to_the_pane(machine):
    machine.session("a", "app", pane="%1", shows="typing")
    owner = Owner(machine)
    assert "cannot be read" in owner.text() and owner.press("1") is None and machine.tmux.sent == []


# ---- TST-AD: text that a session wrote -----------------------------------------------------------

EVIL = "\x1b]0;x\x07\x1b[31mred\x1b[2J \u202egnp.exe \u200b\x9b1m\r\n\ttab 中文\ufe0f ❓"


def test_nothing_a_session_wrote_reaches_the_terminal_as_a_control_sign(machine):
    machine.session("a", "app", pane="%1")
    ask = {"kind": "permission", "question": EVIL, "command": f"{EVIL}\n{EVIL}", "flag": None, "free": "2", "mark": "m",
           "answers": [{"key": "1", "label": EVIL, "hint": EVIL, "recommended": True}]}
    one = {"id": "a", "name": EVIL, "checkout": f"/x/{EVIL}", "cwd": None, "tmux": EVIL, "pane": "%1", "since": NOW,
           "question": EVIL, "waiting_for": EVIL, "ask": ask}
    for reading in ([one], [{**one, "pane": None}], [{**one, "ask": None}], [{**one, "ask": {**ask, "flag": EVIL, "answers": []}}]):
        for width, height in ((100, 40), (40, 12), (33, 9)):
            window = inbox.Window(EVIL, width, height)
            window.update(reading, NOW)
            for _ in range(60):
                for row in window.rows(NOW):
                    text = "".join(part for part, _ in row)
                    assert text.isprintable(), repr(text)
                    assert cell_len(text) <= width
                window.feed([("key", "down")], NOW)
    assert "<U+001B>" in inbox.clean("\x1b", True) and "<U+FE0F>" in inbox.clean("⚠\ufe0f", True)
    assert inbox.clean("⚠\ufe0f a\u3000b") == "⚠ a b"  # in a sentence such signs are only noise


def test_a_wrapped_row_loses_nothing_and_fits():
    command = "echo '中文字符 很长' && " + "x" * 50 + "  two  spaces " + "e\u0301" * 20
    for width in range(4, 40):
        rows = inbox.wrap(command, width, words=False)
        assert "".join(rows) == command and all(cell_len(r) <= width for r in rows)
    rows = inbox.wrap("one two three 中文 four", 9)
    assert all(cell_len(r) <= 9 for r in rows) and "".join(rows).replace(" ", "") == "onetwothree中文four"


def test_a_wrapped_row_of_a_command_cannot_be_taken_for_a_new_line(machine):
    machine.session("a", "app", pane="%1", shows="perm")
    shown = Owner(machine, width=40, height=30).text()
    assert re.search(r"┃ touch probe-two.txt.*\n.*┃↪", shown)


# ---- TST-AD, PRD-AD: a command longer than the window ---------------------------------------------


@pytest.fixture
def tall(machine):
    machine.session("a", "app", pane="%1", shows="perm_tall_history", size="120 40 0")
    return machine


def test_a_long_command_says_that_it_goes_on_and_takes_no_yes_before_all_of_it_was_shown(tall):
    owner = Owner(tall, width=80, height=20)
    assert re.search(r"↓ \d+ more rows", owner.text()) and "line-60" not in owner.text()
    assert owner.press("1") is None and tall.tmux.sent == []
    assert "Read all of it first" in owner.text()
    seen = owner.text()
    for _ in range(20):
        owner.press("\x1b[6~")
        seen += owner.text()
        assert "Read all of it first" not in owner.text()  # what was said gives its room back
    assert all(f"echo line-{n:02} >>" in seen for n in range(1, 61))
    assert re.search(r"↑ \d+ rows above", owner.text()) and "more rows" not in owner.text()
    owner.press("1")
    assert tall.tmux.typed() == [("%1", "1")]


def test_no_can_be_said_before_all_of_a_command_was_shown(tall):
    owner = Owner(tall, width=80, height=20)
    owner.press("4")
    assert tall.tmux.typed() == [("%1", "4")]


def test_rows_that_were_jumped_over_do_not_count_as_shown(tall):
    owner = Owner(tall, width=80, height=20)
    owner.press("\x1b[6~" * 30)  # all in one piece: only the last place is drawn
    assert owner.press("1") is None and "Read all of it first" in owner.text() and tall.tmux.sent == []


def test_a_window_too_small_to_show_anything_answers_nothing(machine):
    machine.session("a", "app", pane="%1")
    owner = Owner(machine, width=20, height=5)
    assert "Too small" in owner.text() and owner.press("1") is None and machine.tmux.sent == []


# ---- TST-AE: keys and text -----------------------------------------------------------------------


@pytest.fixture
def entry(machine, monkeypatch):
    """The page's answer entry, only recorded."""
    calls = []
    monkeypatch.setattr(live, "answer", lambda *args: calls.append(args) or (200, ""))
    return calls


def test_the_key_of_an_answer_reaches_the_entry_with_the_session_and_the_mark(machine, entry):
    machine.session("a", "app", pane="%1")
    owner = Owner(machine)
    owner.press("2")
    assert entry == [("a", answers.read_dialog(screen("choice1"))["mark"], "2", None)]


def test_a_letter_answers_too_and_a_small_one_counts(machine, entry):
    machine.session("a", "app", pane="%1", shows="textq", question="Which way? A. Keep it B. Drop it. Reply with A or B.")
    owner = Owner(machine)
    owner.press("b")
    assert [call[2] for call in entry] == ["B"]


def test_a_key_that_is_no_answer_sends_nothing(machine, entry):
    machine.session("a", "app", pane="%1")
    owner = Owner(machine)
    for key in ("9", "x", " ", "\x1bx", "\x1b[15~", "4"):  # 4 is "Type something else", which i opens
        assert owner.press(key) is None
    assert entry == []


@pytest.mark.parametrize("text", ["2 first, then 3", "quit it", "中文 ok"])
def test_text_after_i_reaches_the_entry_as_text(machine, entry, text):
    machine.session("a", "app", pane="%1")
    owner = Owner(machine)
    owner.press("i")
    for sign in text:
        assert owner.press(sign, wait=0.01) is None
    assert text in owner.text()
    owner.press("\r")
    assert [call[2:] for call in entry] == [(None, text)]
    assert owner.window.line is None


def test_escape_leaves_the_line_and_then_the_window(machine, entry):
    machine.session("a", "app", pane="%1")
    owner = Owner(machine)
    owner.press("i")
    owner.press("no")
    owner.press("\x7f")
    assert owner.window.line["text"] == "n"
    owner.press("\x7f")
    assert owner.press("\r") is None and owner.window.line is not None  # an empty line sends nothing
    assert owner.press("\x1b") is None and owner.window.line is None
    assert owner.press("\x1b") == ("close",) and entry == []


def test_a_question_that_takes_no_text_opens_no_line(machine, entry):
    machine.session("a", "app", pane="%1", shows="choice2")
    owner = Owner(machine)
    owner.press("i")
    assert owner.window.line is None and "takes no text" in owner.text()


def test_text_over_the_limit_is_not_sent(machine, entry):
    machine.session("a", "app", pane="%1")
    owner = Owner(machine)
    owner.press("i")
    owner.press("\x1b[200~" + "x" * (answers.TEXT_LIMIT + 1) + "\x1b[201~")
    assert owner.press("\r") is None and entry == [] and "2000" in owner.text()


def test_pasted_text_is_never_read_as_keys(machine, entry):
    machine.session("a", "app", pane="%1")
    owner = Owner(machine)
    assert owner.press("\x1b[200~1\r2\x1b[201~") is None  # marked as pasted by the terminal
    assert owner.press("yes 1") is None  # not marked, but in one piece
    assert owner.press("2", wait=0.1) is None  # the rest of such a piece, a moment later
    assert entry == [] and owner.window.line is None
    owner.press("i")
    owner.press("\x1b[200~one\r\ntwo\x1b]0;x\x07\x1b[201~")
    owner.press("\r")
    assert entry[0][3] == "one\ntwo]0;x"  # new lines stay part of the text; other control signs do not get in
    owner = Owner(machine)
    owner.press("i")
    assert owner.press("a\r1") is None and owner.window.line["text"] == "a\n1"


def test_keys_come_whole_from_the_terminals_bytes():
    assert inbox.events("\x1b\x1b[C")[0] == [("key", "esc"), ("key", "right")]
    assert inbox.events("a\x1b") == ([("char", "a")], "\x1b")  # it may go on
    assert inbox.events("\x1b[") == ([], "\x1b[") and inbox.events("\x1b[200~ab") == ([], "\x1b[200~ab")
    assert inbox.events("\x1b[1;5C\x1b[M\x1b[Z")[0] == [("key", ""), ("key", ""), ("key", "left")]


# ---- TST-AE: when nothing may be sent ------------------------------------------------------------


def changed(text: str) -> str:
    assert "echo two > b.txt" in text
    return text.replace("echo two > b.txt", "rm -rf b.txt")


@pytest.fixture
def permission(machine):
    machine.session("a", "app", pane="%1", shows="perm_lines", size="120 40 0")
    return machine


def test_a_key_is_refused_when_the_pane_shows_another_question_by_then(permission):
    owner = Owner(permission)
    permission.tmux.panes["%1"] = (changed(screen("perm_lines")), "120 40 0")
    owner.press("1")
    assert permission.tmux.sent == [] and "moved on to another question" in owner.text() and "Nothing was sent" in owner.text()
    shown = owner.read()
    assert "Nothing was sent" in shown and "rm -rf b.txt" in shown


def test_a_question_that_changed_on_the_screen_takes_no_key_for_a_moment(permission):
    owner = Owner(permission)
    permission.tmux.panes["%1"] = (changed(screen("perm_lines")), "120 40 0")
    owner.now += 5
    shown = owner.read()
    assert "The question changed" in shown and "rm -rf b.txt" in shown
    assert owner.press("1", wait=0.8) is None and permission.tmux.sent == []
    assert "just came up" in owner.text()
    owner.press("1")
    assert permission.tmux.typed() == [("%1", "1")]


def test_a_key_that_follows_a_change_of_tab_at_once_is_refused(three):
    owner = Owner(three)
    assert owner.press("\x1b[C1") is None  # the other tab was not even drawn
    assert owner.press("1", wait=0.2) is None and three.tmux.sent == []


def test_text_begun_for_one_question_is_not_sent_to_the_next(permission):
    owner = Owner(permission)
    owner.press("i")
    owner.press("use a temp folder")
    permission.tmux.panes["%1"] = (changed(screen("perm_lines")), "120 40 0")
    owner.read()
    assert owner.press("\r") is None and permission.tmux.sent == []
    assert "The question changed" in owner.text() and owner.window.line["text"] == "use a temp folder"


@pytest.mark.parametrize(("mode", "said"), [("1 0", "copy mode"), ("0 1", "synchronize-panes"), ("", "could not reach")])
def test_nothing_is_sent_to_a_pane_where_the_key_would_go_elsewhere(permission, mode, said):
    permission.tmux.modes["%1"] = mode
    owner = Owner(permission)
    owner.press("1")
    assert said in owner.text()
    owner.press("i")
    owner.press("no")
    owner.press("\r")
    assert permission.tmux.sent == [] and said in owner.text()
    assert owner.window.line["text"] == "no"  # what was typed is not lost


def test_an_answer_that_allows_something_from_now_on_needs_its_key_twice(permission):
    owner = Owner(permission)
    assert "press it twice" in owner.text()
    assert owner.press("2") is None and permission.tmux.sent == [] and "Press 2 again" in owner.text()
    owner.press("2")
    assert permission.tmux.typed() == [("%1", "2")]


def test_the_second_press_does_not_count_after_another_key_or_another_prompt(permission):
    owner = Owner(permission)
    owner.press("2")
    owner.press("\x1b[B")
    assert owner.press("2") is None
    permission.tmux.panes["%1"] = (changed(screen("perm_lines")), "120 40 0")
    owner.read()
    assert owner.press("2") is None and permission.tmux.sent == []


def test_a_key_held_down_does_not_confirm(permission):
    owner = Owner(permission)
    owner.press("2")
    for wait in (0.5, *[0.03] * 100):  # as a keyboard repeats it
        assert owner.press("2", wait=wait) is None
    assert permission.tmux.sent == []


@pytest.mark.parametrize(("name", "size", "once"), [
    ("perm", "310 50 0", {"1", "4"}), ("perm_edit", "120 40 0", {"1", "3"}), ("perm_fetch", "120 40 0", {"1", "3"})])
def test_only_yes_and_no_are_sent_at_the_first_press(machine, name, size, once):
    machine.session("a", "app", pane="%1", shows=name, size=size)
    ask = Owner(machine).window.tabs[0]["ask"]
    assert {a["key"] for a in ask["answers"] if not inbox.lasting(ask, a)} == once


def test_after_sending_the_tab_shows_what_comes_next(permission):
    owner = Owner(permission)
    owner.press("1")
    assert "Sent" in owner.text()
    assert owner.press("1") is None and len(permission.tmux.sent) == 1  # the pane has not changed yet
    permission.tmux.panes["%1"] = (screen("choice1"), "310 50 0")
    shown = owner.read()
    assert "was taken" in shown and "Which database" in shown


def test_an_answer_that_changes_nothing_is_said_to_be_not_taken(permission):
    owner = Owner(permission)
    owner.press("1")
    owner.now += 1
    assert "Not taken" not in owner.read()
    owner.now += 10
    assert "Not taken" in owner.read()
    owner.press("1")
    assert len(permission.tmux.sent) == 2


def test_a_session_that_ended_meanwhile_gets_nothing(permission):
    owner = Owner(permission)
    permission.alive.clear()
    owner.press("1")
    assert permission.tmux.sent == [] and "no longer in its tmux pane" in owner.text()
    assert "no longer waits" in owner.read()


def test_no_key_counts_while_an_answer_is_on_its_way(three):
    owner = Owner(three)
    owner.now += 2
    assert owner.window.feed([("char", "1")], owner.now)[0] == "answer"
    for event in (("char", "2"), ("key", "right"), ("key", "enter"), ("char", "q")):
        assert owner.window.feed([event], owner.now + 5) is None
    assert owner.window.at == 0


# ---- the way to the pane -------------------------------------------------------------------------


def test_enter_goes_to_the_sessions_pane(machine, monkeypatch):
    machine.session("a", "app", pane="%1")
    assert Owner(machine).press("\r") == ("go", "%1")
    assert inbox.jump("%1") == ""
    assert machine.tmux.sent == [(("switch-client", "-c", "/dev/pts/2", "-t", "%1"), None)]  # the client used last
    assert inbox.jump("%1", "/dev/pts/1") == ""
    assert machine.tmux.sent[1][0][2] == "/dev/pts/1"  # the client the key was pressed in, though another was used later
    monkeypatch.delenv("TMUX")
    assert "outside tmux" in inbox.jump("%1") and len(machine.tmux.sent) == 2


# ---- TST-AF: the count and the lines for tmux -----------------------------------------------------


def run(*args) -> tuple[str, str]:
    done = CliRunner().invoke(main, ["lead", "inbox", *args], catch_exceptions=False)
    assert done.exit_code == 0, done.output
    return done.stdout, done.stderr


def test_count_prints_the_waiting_sessions_of_the_folders_project(three):
    assert run("--count", "--folder", str(three.root / "app"))[0] == "2\n"
    assert run("--count", "--folder", str(three.root / "lib"))[0] == "1\n"
    assert run("--count", "--folder", str(three.root / "app"), "--all")[0] == "3\n"
    assert run("--count", "--folder", str(three.root / "other"))[0] == "3\n"
    for sid, folder in (("a", "app"), ("b", "app/part")):
        three.session(sid, folder, state="working", pane="%1")
    assert run("--count", "--folder", str(three.root / "app"))[0] == "0\n"
    assert three.tmux.sent == []


def test_tmux_prints_two_lines_that_pass_the_panes_folder_and_changes_no_file(machine, tmp_path):
    before = sorted(tmp_path.rglob("*"))
    lines, told = run("--tmux")
    key, count = lines.splitlines()
    assert key.startswith("bind-key ") and "display-popup -E" in key and "lead inbox" in key and "--folder" in key
    assert count.startswith("set -ag status-right ") and "--count" in count and "--folder" in count
    assert all("pane_current_path" in line for line in (key, count))
    assert "~/.tmux.conf" in told and sorted(tmp_path.rglob("*")) == before


def test_the_window_needs_a_terminal(machine):
    done = CliRunner().invoke(main, ["lead", "inbox", "--folder", str(machine.root)])
    assert done.exit_code == 1 and "terminal" in done.output


@pytest.mark.skipif(not shutil.which("tmux"), reason="tmux is not installed")
def test_the_printed_lines_work_in_a_tmux_of_its_own(tmp_path, tmux_folder, monkeypatch):
    """The folder's name holds what a shell would act on. The program is a stand-in that writes down its folder,
    and for the key also the terminal it was pressed in, one of two."""
    folder, got, program = tmp_path / "odd (a) $b's; x", tmp_path / "got", tmp_path / "coworker"
    folder.mkdir()
    program.write_text(f'#!/bin/sh\nfor last; do :; done\necho "$4" > {got}-terminal"$3"\ncd "$last" && pwd > {got}-"$3"\n')
    program.chmod(0o755)
    monkeypatch.setattr(inbox.shutil, "which", lambda name: str(program))
    conf = tmp_path / "conf"
    conf.write_text("\n".join(inbox.tmux_lines()) + "\n")
    env = {**os.environ, "TMUX_TMPDIR": str(tmux_folder)}
    env.pop("TMUX", None)

    def tmux(server, *args):
        return subprocess.run(["tmux", "-L", server, *args], env=env, check=True, capture_output=True, text=True).stdout.strip()
    try:
        tmux("in", "-f", str(conf), "new-session", "-d", "-s", "t", "-c", str(folder), "sleep 60")
        tmux("out", "-f", "/dev/null", "new-session", "-d", "-s", "o", "-x", "100", "-y", "30", "env -u TMUX tmux -L in attach -t t")
        tmux("out", "new-session", "-d", "-s", "other", "-x", "100", "-y", "30", "env -u TMUX tmux -L in attach -t t")
        for name in ("--count", "--client"):
            deadline = time.time() + 10
            while not (at := Path(f"{got}-{name}")).exists() and time.time() < deadline:
                if name == "--client":
                    tmux("out", "send-keys", "-t", "o", "C-b", "a")
                time.sleep(0.3)
            assert at.read_text().strip() == str(folder)
        assert Path(f"{got}-terminal--client").read_text().strip() == tmux("out", "display-message", "-p", "-t", "o", "#{pane_tty}")
    finally:
        for server in ("in", "out"):
            subprocess.run(["tmux", "-L", server, "kill-server"], env=env, capture_output=True)


@pytest.mark.skipif(not shutil.which("tmux"), reason="tmux is not installed")
def test_the_program_draws_takes_a_key_and_gives_the_terminal_back(tmp_path, tmux_folder):
    """The real loop in a pane of a tmux server of its own, on a machine where no session waits."""
    (tmp_path / "home/.ww/analytics/live").mkdir(parents=True)
    (tmp_path / "home/.ww/.walter-worker").touch()
    # A session that runs and does not wait; the page's code reads its totals from the database.
    (tmp_path / "home/.ww/analytics/live/a").write_text(f"state=idle\nsince={int(time.time())}\nlast={int(time.time())}\ncwd=/\n")
    (tmp_path / "claude").write_text(f"""#!/bin/sh\necho '[{{"sessionId": "a", "pid": {os.getpid()}, "status": "idle", "cwd": "/"}}]'\n""")
    (tmp_path / "claude").chmod(0o755)
    database = tmp_path / "analytics.db"
    database.write_text("no database " * 100)
    env = {**os.environ, "TMUX_TMPDIR": str(tmux_folder), "HOME": str(tmp_path / "home"), "PATH": f"{tmp_path}:{Path(shutil.which('tmux')).parent}:/usr/bin:/bin",
           "WW_ANALYTICS_DB": str(database),
           "PYTHONPATH": str(Path(inbox.__file__).parents[1])}
    env.pop("TMUX", None)

    def tmux(*args) -> str:
        return subprocess.run(["tmux", *args], env=env, capture_output=True, text=True).stdout

    def until(word: str) -> str:
        deadline = time.time() + 15
        while word not in (shown := tmux("capture-pane", "-p", "-t", "t")) and time.time() < deadline:
            time.sleep(0.1)
        return shown
    try:
        tmux("-f", "/dev/null", "new-session", "-d", "-s", "t", "-x", "40", "-y", "12",
             f"sh -c '{sys.executable} -c \"from ww.cli import main; main()\" lead inbox --all; stty -a | grep -o \" echo \"; echo left; sleep 60'")
        assert "could not be read (DatabaseError" in " ".join(until("could not be read").split())
        database.unlink()  # it can be read again
        assert "No session waits for you." in (shown := until("No session")) and "could not" not in shown
        tmux("send-keys", "-t", "t", "q")
        assert "echo" in (shown := until("left")) and "left" in shown and "No session" not in shown
    finally:
        tmux("kill-server")
