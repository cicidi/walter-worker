"""Answering a waiting session of Codex from the Live page (cicidi/walter-worker#275).

The screens under fixtures/live_answers/codex were captured on 2026-12-28 from Codex 0.154.0 in panes of tmux 3.4,
with a stand-in for the model that asked for each command and edit. Each file is what `answers.screen` gets from tmux:
the pane's text with its colors, and its size in the last row. A screen a test changes or makes up is called made_up
there: no Codex drew it.
"""

import json
import os
import re
import subprocess
import time
from pathlib import Path

import pytest
from test_live_answers import HEADER, client

from ww.dashboard import answers, live

SCREENS = Path(__file__).parent / "fixtures" / "live_answers" / "codex"
RUN, EDIT = "Would you like to run the following command?", "Would you like to make the following edits?"
REASON = "Reason: Do you want to allow this test command?"
NO = "No, and tell Codex what to do differently"
FOLDER = "/var/tmp/ww-275/other"


def raw(name: str) -> str:
    return (SCREENS / f"{name}.txt").read_text(encoding="utf-8")


def screen(name: str) -> str:
    """A captured screen without the row that has its size."""
    return raw(name).removesuffix("\n").rpartition("\n")[0] + "\n"


def made_up(name: str, *changes: tuple[str, str]) -> str:
    text = screen(name)
    for old, new in changes:
        assert old in text, old
        text = text.replace(old, new)
    return text


def reading(text: str, question: str | None = None, waiting: bool = True) -> dict | None:
    return answers.read_codex_screen(text, question, waiting)


# ---- the approval prompt on the screen ----------------------------------------------------------

LONG_ANSWER = "Yes, and don't ask again for commands that start with `echo " + " ".join(f"word{n}" for n in range(80)) + " > wide.txt`"


@pytest.mark.parametrize(("name", "question", "command", "between"), [
    ("cmd", f"Environment: local · {REASON} · {RUN}", "touch probe.txt && echo SECRET_TOKEN=abc123",
     ["Yes, and don't ask again for commands that start with `touch probe.txt`"]),
    ("lines", f"Environment: local · {REASON} · {RUN}", "echo one > a.txt\necho two > b.txt\necho three > c.txt", []),
    ("noreason", f"Environment: local · {RUN}", "touch x.txt", ["Yes, and don't ask again for commands that start with `touch x.txt`"]),
    ("optrow", f"Environment: local · {REASON} · {RUN}", "echo start\n\n1. Yes, proceed (y)\n2. No", []),
    ("addperm", f"Environment: local · {REASON} · Permission rule: write `{FOLDER}` · {RUN}", "touch perm.txt", []),
    ("patchout", f"Description: Apply proposed file edits · Destination: /var/tmp/ww-275/outside.txt · {EDIT}",
     "Added /var/tmp/ww-275/outside.txt (+2 -0)\n  1 +hello\n  2 +there", ["Yes, and don't ask again for these files"]),
    ("addtwo", f"Description: Apply proposed file edits · Destination: {FOLDER}/new.txt · Destination: {FOLDER}/new2.txt · {EDIT}",
     f"Edited 2 files (+3 -0)\n└ {FOLDER}/new.txt (+2 -0)\n  1 +alpha\n  2 +beta\n\n└ {FOLDER}/new2.txt (+1 -0)\n  1 +gamma",
     ["Yes, and don't ask again for these files"]),
])
def test_an_approval_is_read_with_its_command_and_answers(name, question, command, between):
    ask = reading(screen(name))
    assert ask["kind"] == "permission" and ask["flag"] is None and ask["agent"] == "codex"
    assert ask["question"] == question and ask["command"] == command
    labels = ["Yes, proceed", *between, NO]
    assert [(a["key"], a["label"]) for a in ask["answers"]] == [(str(n + 1), label) for n, label in enumerate(labels)]
    assert ask["free"] == str(len(labels))  # "No", then what Codex should do instead


def test_the_approvals_of_codex_0_180_are_read_and_its_line_is_not():
    """The line stands between two rules there, and /new or its Command Center puts another session behind it without a word."""
    assert reading(screen("cmd_180"))["command"] == reading(screen("cmd"))["command"]
    edit = reading(screen("edit_180"))
    assert edit["flag"] is None and edit["command"].startswith("Added /var/tmp/ww-275/outside.txt (+2 -0)\n  1 +hello\n  2 +there")
    edit, removal = reading(screen("editold_180")), reading(screen("delete_180"))  # of files that were there
    assert edit["flag"] is removal["flag"] is None
    assert edit["command"].startswith("Edited /var/tmp/ww-275/other/notes180.txt (+1 -1)\n  2 -two\n  2 +2")
    assert removal["command"].startswith("Deleted /var/tmp/ww-275/other/gone180.txt (+0 -1)\n  1 -bye")
    assert reading(screen("line_180"), waiting=False) is None
    assert reading(screen("line_180"), "Go on?")["flag"] == answers.UNKNOWN


def test_a_long_command_and_a_long_answer_are_read_whole():
    ask = reading(screen("wide"))
    assert " ".join(ask["command"].split()) == "echo " + " ".join(f"word{n}" for n in range(80)) + " > wide.txt"
    assert ask["answers"][1]["label"] == LONG_ANSWER and len(ask["answers"]) == 3


def test_a_long_edit_is_read_from_the_earlier_lines():
    for name in ("patchlong", "smallpatch"):  # the second in a pane of 16 rows
        ask = reading(screen(name))
        assert ask["flag"] is None and ask["question"].startswith("Description: command failed; retry without sandbox?")
        rows = ask["command"].split("\n")
        assert rows[0] == "big.txt (+89 -0)".join(["Added ", ""]) and [r.split("+")[1] for r in rows[1:]] == [f"row {n}" for n in range(1, 90)]


def test_a_wide_row_of_an_edit_is_one_row_in_its_count():
    command = reading(screen("editwide"))["command"]
    assert command.startswith(f"Added {FOLDER}/wide.txt (+3 -0)") and "word59" in command and command.endswith("3 +last")


def test_nothing_between_the_title_and_the_answers_is_left_out():
    """A reason made to look like a command can move the border between question and command, and hide nothing."""
    ask = reading(screen("dollar"))
    assert ask["command"] == "true" and ask["question"].endswith(f"x $ ls and more words · {RUN}")
    ask = reading(screen("space"))  # 300 blanks before the second command
    assert " ".join(ask["command"].split()) == "echo a ; rm -f hidden.txt"
    ask = reading(screen("patchforged"))  # each row of a file has its number before it
    assert ask["flag"] is None and ask["command"].count("\n") == 11 and ask["question"].endswith(EDIT)


@pytest.mark.parametrize(("name", "flag"), [
    ("title", answers.FORGED),  # the command has a title of its own, drawn where the real one is
    ("long", answers.CUT), ("small", answers.CUT), ("cutoptions", answers.CUT), ("marker", answers.CUT),
    ("blankreason", answers.UNKNOWN), ("grant", answers.NO_BOX), ("ask", answers.UNKNOWN),
])
def test_an_approval_that_is_cut_forged_or_unknown_is_flagged(name, flag):
    ask = reading(screen(name))
    assert ask["flag"] == flag and ask["command"] is None and ask["answers"] == [] and ask["free"] is None
    assert "ls" not in ask["question"] and "echo" not in ask["question"]


def test_a_command_that_holds_a_whole_prompt_is_shown_whole():
    """Its rows stand two places further in than the real ones, so there is one title and one marked answer."""
    ask = reading(screen("forged"))
    assert ask["flag"] is None and ask["command"].startswith("echo start\n  Would you like to run")
    assert ask["command"].endswith("Press enter to confirm or esc to cancel") and [a["key"] for a in ask["answers"]] == ["1", "2"]


def test_a_narrow_pane_flags_what_it_wraps():
    assert reading(screen("narrow"))["command"] == "echo one > a.txt\necho two > b.txt\necho three > c.txt"  # 60 columns are enough
    rows = answers.plain(screen("cmd"))
    wrapped = "\n".join(part for row in rows.split("\n") for part in ([row[i:i + 40] for i in range(0, len(row), 40)] or [""]))
    assert reading(wrapped)["flag"]  # the pane was made narrower, and Codex has not drawn again


def test_signs_that_steer_a_terminal_are_gone_before_they_are_read():
    """Codex itself leaves out a tab, an escape, a carriage return and signs that are not seen; its own prompt does not show them either."""
    assert reading(screen("ctl"))["command"] == "echo  tab  bidi [1m esc  cr  zw"


B = "\x1b[1m"


@pytest.mark.parametrize("text", [
    made_up("cmd", ("Press enter to confirm or esc to cancel", "Press enter to confirm")),
    made_up("cmd", ("  3. ", "  4. ")),
    made_up("cmd", ("  2. ", "› 2. ")),
    made_up("cmd", (f"  3. {NO}", "  3. No")),
    made_up("cmd", (f"  3. {NO} (\x1b[2mesc\x1b[0m)\n", "")),
    made_up("cmd", (f"{B}{RUN}", RUN)),  # not bold: a row of the command
    made_up("cmd", (f"{B}{RUN}", f"{B}\x1b[38;5;2m{RUN}")),
    made_up("cmd", (RUN, "Would you like to launch the rocket?")),
    made_up("cmd", ("  Environment: ", "  Thread: ")),  # asked by a helper of this session
    made_up("cmd", ("  Environment: ", "Environment: ")),
    made_up("cmd", ("probe.txt \x1b", "probe.txt\u202e\x1b")),
    made_up("cmd", ("  $ ", "  \x1b[3m$\x1b[0m ")),
    made_up("lines", ("\n\n\x1b[1m\x1b[38;5;6m› 1.", "\n\x1b[1m\x1b[38;5;6m› 1.")),
    screen("cmd").rstrip("\n") + "\n$ \n",  # a shell came back below it
    # An edit whose text is not surely the one above it.
    made_up("patchout", ("+2\x1b", "+3\x1b")),
    made_up("patchout", ("Added\x1b[0m /var/tmp/ww-275/outside.txt", "Added\x1b[0m /var/tmp/ww-275/another.txt")),
    made_up("patchout", ("Added\x1b[0m", "Ran\x1b[0m")),
    made_up("patchout", (f"\n  {B}{EDIT}", f"\n• Something else\n\n  {B}{EDIT}")),
    made_up("addtwo", (f"Destination: {B}{FOLDER}/new2.txt", f"Destination: {B}{FOLDER}/new3.txt")),
    made_up("addtwo", (f"  Destination: {B}{FOLDER}/new2.txt\x1b[0m\n", "")),
], ids=["footer", "a gap", "two marked", "another last answer", "last answer cut", "title not bold", "title in color", "unknown title",
        "unknown row", "a row at the edge", "direction sign", "styled $", "answers right below", "a shell", "wrong count", "another file", "no edit",
        "something between", "another second file", "one file more"])
def test_a_made_up_prompt_the_reader_cannot_be_sure_of_takes_no_answer(text):
    ask = reading(text)
    assert ask["flag"] and ask["command"] is None and ask["answers"] == [] and ask["free"] is None


def test_an_edit_of_a_file_that_is_there_is_read_by_the_same_rules():
    """Made up from the drawing of a new file: here Codex could not read a file in its sandbox, so none was captured."""
    row = "    \x1b[2m{} \x1b[0m{}\n"
    edit = "".join(row.format(*r) for r in ((1, " one"), (2, "-two"), (2, "+2"), (3, " three")))
    old = screen("patchout")
    start, end = old.index("\x1b[2m• \x1b[0;1mAdded"), old.index(f"\n\n  {B}{EDIT}")
    head = "\x1b[2m• \x1b[0;1mEdited\x1b[0m /var/tmp/ww-275/outside.txt (\x1b[38;5;2m+1\x1b[39m \x1b[38;5;1m-1\x1b[39m)\n"
    ask = reading(old[:start] + head + edit + old[end:])
    assert ask["flag"] is None and ask["command"].split("\n")[1:] == ["  1  one", "  2 -two", "  2 +2", "  3  three"]
    assert reading(old[:start] + head + edit.replace("-two", " two") + old[end:])["flag"]


def test_a_prompt_whose_earlier_lines_are_gone_is_flagged():
    """The pane keeps a limited number of lines: what is left may begin in the middle of a command that holds a title."""
    text = screen("cmd")
    ask = reading(text[text.index(f"\n  {B}{RUN}"):])
    assert ask["flag"] == answers.CUT and ask["answers"] == []


def test_two_prompts_that_differ_only_in_the_command_have_different_marks():
    one, two = reading(screen("lines")), reading(made_up("lines", (" two ", " TWO ")))
    assert one["question"] == two["question"] and one["answers"] == two["answers"] and one["mark"] != two["mark"]
    moved = made_up("cmd", ("› 1. ", "  1. "), ("  2. ", "› 2. "))  # someone moved the choice with the arrow keys
    assert reading(moved)["mark"] == reading(screen("cmd"))["mark"]


def test_every_captured_screen_is_used():
    text = Path(__file__).read_text(encoding="utf-8")
    assert not [path.stem for path in SCREENS.glob("*.txt") if f'"{path.stem}"' not in text]


# ---- the line to type on ------------------------------------------------------------------------

QUESTION = "Reply with A or B. — A. Keep the cache (recommended) / B. Drop the cache"


def test_a_reply_that_asked_is_answered_at_the_empty_line():
    ask = reading(screen("text"), QUESTION)
    assert ask["kind"] == "text" and ask["question"] == QUESTION and ask["free"] == "" and ask["agent"] == "codex"
    assert [(a["key"], a["label"], a["recommended"]) for a in ask["answers"]] == [
        ("A", "Keep the cache (recommended)", True), ("B", "Drop the cache", False)]


@pytest.mark.parametrize("name", ["idle", "fine", "interrupted"])
def test_an_idle_session_takes_a_new_prompt(name):
    ask = reading(screen(name), waiting=False)
    assert ask["kind"] == "prompt" and ask["free"] == "" and ask["suggestion"] is None  # the dim text is no suggestion


def test_a_line_somebody_types_on_takes_nothing():
    assert reading(screen("typing"), waiting=False) is None
    assert reading(screen("typing"), QUESTION)["flag"] == answers.TYPED
    assert reading(made_up("idle", ("\x1b[2mAsk Codex to do anything", "Ask Codex to do anything")), waiting=False) is None


def test_a_turn_that_runs_takes_no_answer():
    """Codex tells nothing when an approval was given: while the command runs, the record still says waiting."""
    assert reading(screen("busy")) is None and reading(screen("busy"), waiting=False) is None


def test_the_line_is_seen_on_a_tinted_background():
    """A terminal that tells its colors gets a tinted line. Made up: tmux did not pass one on in the trials."""
    tinted = made_up("idle", ("\x1b[1m›\x1b[0m \x1b[2mAsk", "\x1b[1m\x1b[48;2;40;40;50m›\x1b[0m\x1b[48;2;40;40;50m \x1b[2mAsk"))
    assert reading(tinted, waiting=False)["kind"] == "prompt"


# ---- the pane of a session ----------------------------------------------------------------------


class Machine:
    """A home with records of Codex sessions, and what ps and tmux say. One pane, %9, on terminal pts/7."""

    def __init__(self, home: Path):
        self.home, self.sent, self.next = home, [], []
        self.shown, self.terminal, self.panes = raw("cmd"), "pts/7", "50\tcx\t0.0\t%9\t/dev/pts/7\n"
        self.command = "codex"
        self.started = subprocess.run(["ps", "-o", "lstart=", "-p", str(os.getpid())], capture_output=True, text=True,
                                      env={**os.environ, "LC_ALL": "C"}).stdout.strip()

    def session(self, sid: str, state: str = "waiting", at: float | None = None, **fields) -> None:
        now = int(time.time())
        record = {"state": state, "since": now, "last": now, "tmux": "cx", "cwd": "/w", "agent": "codex", **fields}
        path = self.home / ".ww" / "analytics" / "live" / sid
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"{k}={v}\n" for k, v in record.items()))
        process = self.home / ".ww" / "analytics" / "sessions" / sid / "process"
        process.parent.mkdir(parents=True, exist_ok=True)
        process.write_text(f"{os.getpid()} {self.started}\n")  # this test stands in for Codex: it runs
        if at:
            os.utime(process, (at, at))

    def run(self, *command: str) -> str:
        if command[0] == "ps":
            return f"   50     1 {self.terminal} 01:00 zsh\n{os.getpid()}    50 {self.terminal} 01:00 {self.command}\n"
        return self.panes if command[1] == "list-panes" else ""

    def tmux(self, *args, data=None):
        if args[0] == "capture-pane":
            return subprocess.CompletedProcess(args, 0, self.shown.encode(), b"")
        self.sent.append((args, data))
        if args[0] == "send-keys" and self.next:
            self.shown = self.next.pop(0)
        return subprocess.CompletedProcess(args, 0, b"", b"")

    def keys(self) -> list:
        return [data.decode() if data else args[-1] for args, data in self.sent if args[0] in ("send-keys", "load-buffer")]


@pytest.fixture
def machine(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    (tmp_path / ".ww").mkdir()
    (tmp_path / ".ww" / ".walter-worker").touch()
    found = Machine(tmp_path)
    monkeypatch.setattr(live, "_run", found.run)
    monkeypatch.setattr(live, "running", lambda now: ({}, True))  # Claude Code runs nothing
    monkeypatch.setattr(answers, "_tmux", found.tmux)
    monkeypatch.setattr(answers.time, "sleep", lambda s: None)
    return found


def shown(sid: str = "s1") -> dict:
    return next(s for s in client().get("/api/v2/sessions/live").json()["sessions"] if s["id"] == sid)


def post(body: dict, sid: str = "s1", **kwargs):
    return client(**kwargs).post(f"/api/v2/sessions/{sid}/answer", json=body, headers=HEADER)


def test_the_pane_of_a_session_is_found_from_the_process_its_start_wrote_down(machine):
    machine.session("s1")
    session = shown()
    assert (session["agent"], session["state"], session["tmux"]) == ("codex", "waiting", "cx")
    assert session["ask"]["command"] == "touch probe.txt && echo SECRET_TOKEN=abc123"


@pytest.mark.parametrize("why", ["no tmux", "another terminal"])
def test_a_session_outside_tmux_says_answer_in_the_terminal(machine, why):
    """R5. The second runs below a pane with a terminal of its own, as a `codex exec` that a session started."""
    machine.session("s1", tmux="")
    if why == "no tmux":
        machine.panes = ""
    else:
        machine.panes = machine.panes.replace("pts/7", "pts/8")
    ask = shown()["ask"]
    assert ask["flag"] == answers.NO_PANE and ask["answers"] == [] and ask["free"] is None
    assert post({"mark": ask["mark"], "key": "1"}).status_code == 409 and machine.sent == []


def test_a_session_in_the_background_server_of_codex_says_so(machine):
    """Codex 0.180.0 runs the hooks of all sessions in one server. It keeps the terminal and the tmux name of the window that started it."""
    machine.command = "/c/packages/app-server-daemon/releases/0.180.0/bin/codex app-server --listen unix:// --managed-daemon"
    for sid in ("s1", "s2"):
        machine.session(sid)
        session = shown(sid)
        assert session["ask"]["flag"] == answers.SERVER and session["ask"]["answers"] == [] and session["ask"]["free"] is None
        assert session["tmux"] is None  # the name written down is that of another window
        assert post({"mark": session["ask"]["mark"], "key": "1"}, sid).status_code == 409 and machine.sent == []
    machine.session("s1", state="idle")
    assert shown()["ask"] is None


def test_an_idle_session_outside_tmux_has_nothing_to_say(machine):
    machine.session("s1", state="idle")
    machine.panes = ""
    assert shown()["ask"] is None


def test_of_two_sessions_in_one_process_only_the_newest_has_the_pane(machine):
    """After /new the first session's record still names the process, but the screen is that of the second."""
    machine.session("s1", state="idle", at=time.time() - 60)
    machine.session("s2", state="idle", at=time.time())
    machine.shown = raw("idle")
    assert shown("s1")["ask"] is None and shown("s2")["ask"]["kind"] == "prompt"
    assert post({"mark": shown("s2")["ask"]["mark"], "text": "go on"}, "s1").status_code == 409 and machine.sent == []


def test_a_session_that_was_left_for_a_new_one_gets_nothing(machine):
    """Until its first prompt the new conversation has no record, and its empty line looks like that of the old one."""
    left = re.search(r"codex resume (\S{36})", raw("left")).group(1)
    machine.session(left, state="idle", question=QUESTION)
    machine.shown = raw("text")
    mark = shown(left)["ask"]["mark"]
    machine.shown = raw("left")
    ask = shown(left)["ask"]
    assert ask["flag"] == answers.LEFT and ask["answers"] == [] and ask["free"] is None
    assert post({"mark": mark, "key": "B"}, left).status_code == 409 and machine.sent == []
    machine.session(left, state="idle")
    assert shown(left)["ask"] is None  # nor does it take a new prompt
    assert reading(screen("left"), QUESTION)["kind"] == "text"  # for another session the row means nothing
    rows = screen("left").replace(f"resume {left}", f"resume, then select my name ({left[:20]}\n{left[20:]})")
    assert answers.read_codex_screen(rows, None, False, left) is None  # a session with a name, in a narrow pane
    back = rows[:rows.index("\x1b[1m›\x1b[0m \x1b[2mAsk")] + "\x1b[1;2m› \x1b[0mthe prompt of the session taken up again\n\n" + "\x1b[1m›\x1b[0m \x1b[2mAsk Codex to do anything\x1b[0m\n"
    assert answers.read_codex_screen(back, None, False, left)["kind"] == "prompt"


def test_a_command_that_was_allowed_shows_the_session_at_work(machine):
    machine.session("s1")
    machine.shown = raw("busy")
    assert (shown()["state"], shown()["ask"]) == ("working", None)


def test_a_question_of_codexs_own_tool_is_said_to_wait(machine):
    machine.session("s1", state="working", tool="request_user_input")
    machine.shown = raw("ask")
    session = shown()
    assert session["state"] == "waiting" and session["ask"]["flag"] == answers.UNKNOWN
    machine.shown = raw("busy")  # answered in the terminal: the turn goes on, and no event has come
    assert (shown()["state"], shown()["ask"]) == ("working", None)


# ---- who may send, and what is sent -------------------------------------------------------------


def test_an_approval_is_answered_only_while_its_command_is_the_one_seen(machine):
    machine.session("s1")
    mark = shown()["ask"]["mark"]
    machine.shown = raw("noreason")
    assert post({"mark": mark, "key": "1"}).status_code == 409 and machine.sent == []
    machine.shown = raw("cmd")
    assert post({"mark": mark, "key": "1"}).status_code == 200
    assert [args for args, _ in machine.sent] == [("send-keys", "-t", "%9", "-l", "1")]


@pytest.mark.parametrize("then", ["lines", "idle", "busy", "title", "typing", "ask"])
def test_the_pane_is_read_once_more_right_before_the_key(machine, monkeypatch, then):
    machine.session("s1")
    mark, whole = shown()["ask"]["mark"], live.live_sessions

    def and_then_it_changes(now=None):
        found = whole(now)
        machine.shown = raw(then)
        return found
    monkeypatch.setattr(live, "live_sessions", and_then_it_changes)
    late = post({"mark": mark, "key": "1"})
    assert late.status_code == 409 and "another question" in late.json()["detail"] and machine.sent == []


@pytest.mark.parametrize("name", ["title", "long", "small", "cutoptions", "grant", "ask", "blankreason"])
def test_no_answer_is_taken_for_a_flagged_prompt(machine, name):
    machine.session("s1")
    machine.shown = raw(name)
    ask = shown()["ask"]
    for body in ({"key": "1"}, {"text": "no"}):
        refused = post({"mark": ask["mark"], **body})
        assert refused.status_code == 409 and "terminal" in refused.json()["detail"]
    assert ask["flag"] and machine.sent == []


@pytest.mark.parametrize("name", ["cmd", "patchout"])
def test_another_machine_gets_neither_the_command_nor_a_mark_and_may_not_answer(machine, monkeypatch, name):
    machine.session("s1")
    machine.shown = raw(name)
    mark = shown()["ask"]["mark"]
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    far = client(host="192.168.1.20", peer="192.168.1.30")
    answer = far.get("/api/v2/sessions/live", auth=("coworker", "pw"))
    ask = answer.json()["sessions"][0]["ask"]
    assert ask["command"] is None and ask["mark"] is None and ask["question"]
    assert ask["answers"][1]["label"] == "Yes, and don't ask again …"  # the rest names the command
    assert not re.search("SECRET_TOKEN|touch probe|hello", answer.text)
    refused = far.post("/api/v2/sessions/s1/answer", json={"mark": mark, "key": "1"}, headers=HEADER, auth=("coworker", "pw"))
    assert refused.status_code == 403 and machine.sent == []


def test_the_command_is_kept_nowhere(machine, caplog):
    machine.session("s1")
    caplog.set_level("DEBUG")
    ask = shown()["ask"]
    assert "SECRET_TOKEN" in ask["command"]
    post({"mark": "old", "key": "1"})
    machine.next = [raw("interrupted")]
    assert post({"mark": ask["mark"], "text": "use a temp folder"}).status_code == 200
    assert "SECRET_TOKEN" not in caplog.text and "temp folder" not in caplog.text
    assert not [p for p in machine.home.rglob("*") if p.is_file() and re.search(b"SECRET_TOKEN|temp folder", p.read_bytes())]


def test_a_refusal_with_a_text_goes_to_the_line_it_leaves(machine):
    machine.session("s1")
    machine.next = [raw("interrupted")]
    assert post({"mark": shown()["ask"]["mark"], "text": "use a temp folder"}).status_code == 200
    assert machine.keys() == ["3", "use a temp folder", "Enter"]


@pytest.mark.parametrize("then", ["cmd", "noreason", "title", "ask", "typing", "long"])
def test_the_text_of_a_refusal_goes_to_no_other_screen(machine, then):
    """After the key of "No" the next approval may be up, where Enter would take its marked answer: Yes."""
    machine.next = [raw(then)]
    assert "not sent" in answers.send("%9", reading(screen("cmd")), None, "use a temp folder")
    assert machine.keys() == ["3"]


@pytest.mark.parametrize("then", ["cmd", "ask", "title"])
def test_enter_is_not_pressed_when_a_prompt_came_after_the_text(machine, monkeypatch, then):
    monkeypatch.setattr(answers, "_paste", lambda pane, text: setattr(machine, "shown", raw(then)) or True)
    assert "Enter was not pressed" in answers.send("%9", reading(screen("idle"), waiting=False), None, "go on")
    assert machine.keys() == []


def test_a_text_question_and_an_idle_session_get_their_text_as_one_paste(machine):
    """Codex takes an Enter right after typed letters for a new line, so the letter of an answer is pasted too."""
    machine.session("s1", state="idle", question=QUESTION)
    machine.shown = raw("text")
    ask = shown()["ask"]
    assert ask["kind"] == "text" and post({"mark": ask["mark"], "key": "B"}).status_code == 200
    assert machine.keys() == ["B", "Enter"] and [args[0] for args, _ in machine.sent] == ["load-buffer", "paste-buffer", "send-keys"]
    assert "-p" in machine.sent[1][0]
    assert post({"mark": ask["mark"], "key": "C"}).status_code == 409
    machine.sent.clear()
    machine.session("s1", state="idle")
    machine.shown = raw("idle")
    assert post({"mark": shown()["ask"]["mark"], "text": 'say "hi" $(id)\nand why'}).status_code == 200
    assert machine.keys() == ['say "hi" $(id)\nand why', "Enter"]


@pytest.mark.parametrize("text", ["!rm -rf x", "  !ls"])
@pytest.mark.parametrize("name", ["cmd", "idle"])
def test_a_text_that_codex_would_run_as_a_command_is_refused(machine, name, text):
    """A line that begins with ! is a shell command in Codex, run without a question, also when it was pasted."""
    machine.session("s1", state="waiting" if name == "cmd" else "idle")
    machine.shown = raw(name)
    refused = post({"mark": shown()["ask"]["mark"], "text": text})
    assert refused.status_code == 409 and "!" in refused.json()["detail"] and machine.sent == []


def test_a_text_that_stays_on_the_line_is_said_not_to_be_sent(machine):
    """Seen with a text that ends in a word with @: Enter took a file from the list that had opened."""
    machine.shown, machine.next = raw("idle"), [raw("typing")]
    assert "was not sent" in answers.send("%9", reading(screen("idle"), waiting=False), None, "look at @notes")


def test_the_result_has_the_parts_the_page_and_the_terminal_dashboard_draw(machine):
    """R4: both draw what `ask` holds, and nothing else of a Codex session's question."""
    claude = answers.read_dialog((SCREENS.parent / "perm_lines.txt").read_text(encoding="utf-8"), 120, 40)
    for name in ("cmd", "title"):
        ask = reading(screen(name))
        assert ask.keys() - {"agent"} == claude.keys() and json.dumps(ask)
