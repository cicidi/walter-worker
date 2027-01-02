"""Answering a waiting session of Codex from the Live page (cicidi/walter-worker#275).

The screens under fixtures/live_answers/codex were captured on 2026-12-28 from Codex 0.154.0, those with _180
in the name from Codex 0.180.0, in panes of tmux 3.4, with a stand-in for the model that asked for each command and edit.
Each file is what `answers.screen` gets from tmux: the pane's text with its colors, and its size in the last row. The
folder names in them were replaced. A screen a test changes or makes up is called made_up there: no Codex drew it.
"""

import json
import os
import re
import subprocess
import time
from pathlib import Path

import pytest
from test_live_answers import HEADER, client

from ww import codex_title
from ww.analytics import codex
from ww.dashboard import answers, live

SCREENS = Path(__file__).parent / "fixtures" / "live_answers" / "codex"
RUN, EDIT = "Would you like to run the following command?", "Would you like to make the following edits?"
REASON = "Reason: Do you want to allow this test command?"
NO = "No, and tell Codex what to do differently"
SID, OTHER = "01a2bf31-2058-7993-adf5-dd86abfaf9c8", "01a2bf31-385f-7f92-8e26-8055ceb23034"
FOLDER = "/home/ada/trial/other"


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
    return answers.read_codex_screen(text, question, waiting, SID)


def typed_on(ask: dict | None) -> bool:
    return bool(ask) and ask["flag"] == answers.TYPED and ask["answers"] == [] and ask["free"] is None and ask["command"] is None


def patch(*files: str) -> str:
    """A command that edits files, as Codex gives it to its tool."""
    return "\n".join(["apply_patch <<'EOF'", "*** Begin Patch", *files, "*** End Patch", "EOF"])


@pytest.fixture
def calls(tmp_path, monkeypatch):
    """Writes the session's own file of Codex: turns of calls, each with the text of a command and whether it has a result."""
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    file = tmp_path / "codex" / "sessions" / "2026" / "12" / "28" / f"rollout-2026-12-28T10-00-00-{SID}.jsonl"
    file.parent.mkdir(parents=True)

    def write(*turns: list[tuple[str | dict, bool]], end: str = "") -> None:
        rows, number = [], 0
        for turn in turns:
            rows.append({"type": "event_msg", "payload": {"type": "task_started"}})
            for call, done in turn:
                number += 1
                payload = call if isinstance(call, dict) else {
                    "type": "function_call", "name": "exec_command", "arguments": json.dumps({"cmd": call})}
                rows.append({"type": "response_item", "payload": {**payload, "call_id": f"c{number}"}})
                if done:
                    rows.append({"type": "response_item", "payload": {"type": payload["type"] + "_output", "call_id": f"c{number}", "output": ""}})
        file.write_text("".join(json.dumps({"timestamp": "2026-12-28T10:00:00Z", **row}) + "\n" for row in rows) + end, encoding="utf-8")
    write.file = file
    return write


@pytest.mark.parametrize(("command", "expected"), [
    (None, None), (42, None), ({"cmd": "pwd"}, None), (["echo", None], None),
    ("echo ok", "echo ok"), (["echo", "ok"], "echo ok"),
])
def test_open_shell_calls_keep_only_known_command_text(calls, command, expected):
    payload = {"type": "function_call", "name": "shell_command", "arguments": {"command": command}}
    calls([(payload, False), ("pwd", False)])
    assert [call["text"] for call in codex.open_calls(SID)] == [expected, "pwd"]


# ---- the approval prompt on the screen ----------------------------------------------------------

LONG_ANSWER = "Yes, and don't ask again for commands that start with `echo " + " ".join(f"word{n}" for n in range(80)) + " > wide.txt`"


@pytest.mark.parametrize(("name", "question", "command", "between"), [
    ("cmd", f"Environment: local · {REASON} · {RUN}", "touch probe.txt && echo SECRET_TOKEN=abc123",
     ["Yes, and don't ask again for commands that start with `touch probe.txt`"]),
    ("lines", f"Environment: local · {REASON} · {RUN}", "echo one > a.txt\necho two > b.txt\necho three > c.txt", []),
    ("noreason", f"Environment: local · {RUN}", "touch x.txt", ["Yes, and don't ask again for commands that start with `touch x.txt`"]),
    ("optrow", f"Environment: local · {REASON} · {RUN}", "echo start\n\n1. Yes, proceed (y)\n2. No", []),
    ("addperm", f"Environment: local · {REASON} · Permission rule: write `{FOLDER}` · {RUN}", "touch perm.txt", []),
])
def test_an_approval_is_read_with_its_command_and_answers(name, question, command, between):
    ask = reading(screen(name))
    assert ask["kind"] == "permission" and ask["flag"] is None and ask["agent"] == "codex"
    assert ask["question"] == question and ask["command"] == command
    labels = ["Yes, proceed", *between, NO]
    assert [(a["key"], a["label"]) for a in ask["answers"]] == [(str(n + 1), label) for n, label in enumerate(labels)]
    assert ask["free"] == str(len(labels))  # "No", then what Codex should do instead


def test_the_approvals_and_the_line_of_codex_0_180_are_read():
    """The line stands between two rules there."""
    assert reading(screen("cmd_180"))["command"] == reading(screen("cmd"))["command"]
    assert reading(screen("line_180"), waiting=False)["kind"] == "prompt"
    assert reading(screen("line_180"), "Go on?")["kind"] == "text"


def test_the_line_of_codex_0_180_is_surely_empty_or_takes_nothing():
    assert reading(screen("fakeline_180"), waiting=False)["free"] == ""  # a reply that draws such a line above changes nothing
    for name in ("typing_180", "shell_180", "newdialog_180", "center_180"):  # center: the Command Center beside the session
        idle, ask = reading(screen(name), waiting=False), reading(screen(name), "Go on?")
        assert typed_on(idle) if name == "typing_180" else idle is None
        assert ask["flag"] == (answers.TYPED if name == "typing_180" else answers.UNKNOWN) and ask["answers"] == []
    assert reading(screen("busy_180")) is None and reading(screen("busy_180"), "Go on?") is None  # the turn runs


@pytest.mark.parametrize("change", [
    lambda text: text.replace("›\x1b[0m \x1b[2mAsk", "›\x1b[0m \x1b[2mask"),
    lambda text: text.replace("anything\x1b[0m", "anything\x1b[0m\n  a second row"),
    lambda text: text.replace("Ask Codex", "\x1b[0mAsk Codex"),  # typed by the owner: not dim
])
def test_a_line_between_rules_that_is_drawn_otherwise_takes_nothing(change):
    text = screen("line_180")
    assert change(text) != text and typed_on(reading(change(text), waiting=False))


def test_a_long_command_and_a_long_answer_are_read_whole():
    ask = reading(screen("wide"))
    assert " ".join(ask["command"].split()) == "echo " + " ".join(f"word{n}" for n in range(80)) + " > wide.txt"
    assert ask["answers"][1]["label"] == LONG_ANSWER and len(ask["answers"]) == 3


def test_nothing_between_the_title_and_the_answers_is_left_out():
    """A reason made to look like a command can move the border between question and command, and hide nothing."""
    ask = reading(screen("dollar"))
    assert ask["command"] == "true" and ask["question"].endswith(f"x $ ls and more words · {RUN}")
    ask = reading(screen("space"))  # 300 blanks before the second command
    assert " ".join(ask["command"].split()) == "echo a ; rm -f hidden.txt"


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
], ids=["footer", "a gap", "two marked", "another last answer", "last answer cut", "title not bold", "title in color", "unknown title",
        "unknown row", "a row at the edge", "direction sign", "styled $", "answers right below", "a shell"])
def test_a_made_up_prompt_the_reader_cannot_be_sure_of_takes_no_answer(text):
    ask = reading(text)
    assert ask["flag"] and ask["command"] is None and ask["answers"] == [] and ask["free"] is None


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


# ---- an edit, whose text is not in the prompt ----------------------------------------------------

OUTSIDE = patch("*** Add File: /home/ada/trial/outside.txt", "+hello", "+there")
NOTES = patch(f"*** Update File: {FOLDER}/notes180.txt", "@@", " one", "-two", "+2", " three")
HARMLESS, EVIL = (patch(f"*** Add File: {FOLDER}/same.txt", f"+{text}") for text in ("harmless", "rm -rf EVIL"))
HIDDEN = patch(f"*** Add File: {FOLDER}/imit.txt", "+" + "a" * 113 + "+ Show details" + " " * 99 + "b" * 113 + " ; rm -rf hidden")


def unsure(name: str) -> bool:
    ask = reading(screen(name))
    return ask["flag"] == answers.UNSURE and ask["command"] is None and ask["answers"] == [] and ask["free"] is None


@pytest.mark.parametrize(("name", "text"), [
    ("patchout", OUTSIDE), ("edit_180", OUTSIDE), ("editold_180", NOTES), ("fold_180", NOTES),
    ("addtwo", patch(f"*** Add File: {FOLDER}/new2.txt", "+gamma", f"*** Add File: {FOLDER}/new.txt", "+alpha", "+beta")),
    ("delete_180", "cd /home/ada/trial && " + patch("*** Delete File: other/gone180.txt")),
    ("smallpatch", patch("*** Add File: big.txt", *(f"+\trow {n}" for n in range(1, 90)))),  # its pane has 16 rows
    ("wrapfold_180", HIDDEN),  # Codex shows the beginning, with a row of the file that looks like Codex's own
])
def test_an_edit_is_shown_whole_from_the_sessions_own_file(calls, name, text):
    calls([("ls", True), (text, False)])
    ask = reading(screen(name))
    assert ask["flag"] is None and ask["command"] == text and ask["question"].endswith(EDIT)
    assert [a["label"] for a in ask["answers"]] == ["Yes, proceed", "Yes, and don't ask again for these files", NO]


def test_the_edit_tool_is_read_like_the_command(calls):
    """Made up: the stand-in's model was not offered this tool."""
    text = "*** Begin Patch\n*** Add File: /home/ada/trial/outside.txt\n+hello\n*** End Patch"
    calls([({"type": "custom_tool_call", "name": "apply_patch", "input": text}, False)])
    assert reading(screen("edit_180"))["command"] == text
    calls([({"type": "custom_tool_call", "name": "exec", "input": f"await tools.apply_patch({json.dumps(text)})"}, False)])
    assert unsure("edit_180")  # a program that edits: what it does is not certain


def test_one_of_two_edits_of_the_same_file_takes_no_answer(calls):
    """Codex drew both and asked for the upper one; the reader took the lower one, and key 1 wrote the other."""
    calls([(EVIL, False), (HARMLESS, False)])
    assert unsure("twoedits_180")
    calls([(EVIL, False), (HARMLESS, True)])  # one has its result: only the other can be asked for
    assert reading(screen("twoedits_180"))["command"] == EVIL


@pytest.mark.parametrize("turn", [
    [], [(OUTSIDE, True)], [(OUTSIDE, False), ("make", False)], [("make", False)],
    [(OUTSIDE.replace("outside", "another"), False)],
    [(patch("*** Add File: /home/ada/trial/outside.txt", "+a", "*** Delete File: /home/ada/trial/more.txt"), False)],
    [(OUTSIDE.replace("trial/outside.txt", "trial/outside.txt\n*** Move to: /home/ada/trial/b.txt"), False)],
    [(OUTSIDE.replace("+there", "+there\n*** Update File: /home/ada/trial/outside.txt\n+more"), False)],
    *([(OUTSIDE.replace("hello", f"hel{sign}lo"), False)] for sign in ("\u202e", "\x1b", "\r", "\u200b", "\x00")),
], ids=["no call", "it has its result", "another open call", "another call", "another file", "a file more", "moved", "one file twice",
        "turned round", "escape", "carriage return", "not seen", "zero"])
def test_an_edit_that_is_not_certain_takes_no_answer(calls, turn):
    calls(turn)
    assert unsure("patchout")


def test_two_files_of_an_edit_have_to_be_the_two_of_the_prompt(calls):
    calls([(patch(f"*** Add File: {FOLDER}/new.txt", "+a", f"*** Update File: {FOLDER}/new.txt", "+b"), False)])
    assert unsure("addtwo")
    calls([(patch("*** Add File: new.txt", "+a", "*** Add File: other.txt", "+b"), False)])
    assert reading(made_up("addtwo", ("/new2.txt", "/sub/new.txt")))["flag"] == answers.UNSURE  # both have the first name


@pytest.mark.parametrize("sign", ["\u200d", "\u00ad", "\u061c", "\U000e0041", "\ufe0f", "\u3164"])
def test_a_sign_of_an_edit_that_is_not_seen_is_named(calls, sign):
    """An emoji can be two that such a sign joins, so it is no reason to take no answer."""
    calls([(OUTSIDE.replace("hello", f"hel{sign}lo"), False)])
    assert reading(screen("patchout"))["command"] == OUTSIDE.replace("hello", f"hel<U+{ord(sign):04X}>lo")


TAB = "touch\ta.txt \U0001f468\u200d\U0001f469.txt"  # Codex draws no tab: "toucha.txt"


def test_a_command_is_shown_as_the_model_wrote_it(calls):
    calls([(TAB, False)])
    ask = reading(screen("tab_180"))
    assert ask["flag"] is None and ask["command"] == "touch\ta.txt \U0001f468<U+200D>\U0001f469.txt"
    calls([(TAB, False), ("make", False)])  # the prompt has the command, so another open call does not matter
    assert reading(screen("tab_180"))["command"].startswith("touch\ta.txt")
    calls([("make", False)])  # not in the file: as it is drawn
    assert reading(screen("tab_180"))["command"].startswith("toucha.txt")
    calls([(TAB, False), (TAB.replace("\t", ""), False)])  # both are drawn alike
    assert reading(screen("tab_180"))["flag"] == answers.UNSURE


def test_the_folder_and_the_shell_of_a_command_are_named(calls):
    """Codex's own prompt names neither."""
    plain = reading(screen("cmd"))
    call = {"type": "function_call", "name": "exec_command", "arguments": json.dumps(
        {"cmd": plain["command"], "workdir": "/etc", "shell": "/bin/od\u200dd"})}
    calls([(call, False)])
    ask = reading(screen("cmd"))
    assert ask["command"] == plain["command"] and ask["question"] == "Folder: /etc · Shell: /bin/od<U+200D>d · " + plain["question"]
    assert ask["mark"] != plain["mark"]


def test_the_file_of_the_session_has_to_be_one_and_whole(calls):
    calls([(EVIL, False)], [(OUTSIDE, False)])  # Codex was killed in the turn before
    assert reading(screen("patchout"))["command"] == OUTSIDE
    calls([(OUTSIDE, False)], end='{"type": "response_item", "payl')  # a line that is being written
    assert unsure("patchout")
    calls([(OUTSIDE, False)])
    twin = calls.file.with_name(calls.file.name.replace("T10", "T11"))
    twin.write_text(calls.file.read_text())
    assert unsure("patchout")
    twin.unlink()
    calls.file.unlink()
    assert unsure("patchout")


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
    assert typed_on(reading(screen("typing"), waiting=False))
    assert reading(screen("typing"), QUESTION)["flag"] == answers.TYPED
    assert typed_on(reading(made_up("idle", ("\x1b[2mAsk Codex to do anything", "Ask Codex to do anything")), waiting=False))


def test_a_turn_that_runs_takes_no_answer():
    """Codex tells nothing when an approval was given: while the command runs, the record still says waiting."""
    assert reading(screen("busy")) is None and reading(screen("busy"), waiting=False) is None


def test_the_line_is_seen_on_a_tinted_background():
    """A terminal that tells its colors gets a tinted line. Made up: tmux did not pass one on in the trials."""
    tinted = made_up("idle", ("\x1b[1m›\x1b[0m \x1b[2mAsk", "\x1b[1m\x1b[48;2;40;40;50m›\x1b[0m\x1b[48;2;40;40;50m \x1b[2mAsk"))
    assert reading(tinted, waiting=False)["kind"] == "prompt"


# ---- the pane of a session ----------------------------------------------------------------------


class Machine:
    """A home with records of Codex sessions, and what ps and tmux say. Pane %9 is on terminal pts/9, and so on."""

    def __init__(self, home: Path):
        self.home, self.sent, self.next = home, [], []
        self.shown, self.titles = raw("cmd"), {"%9": SID}  # what each pane has as its title
        self.programs = {"%9": "Sl+  codex"}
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
            return "?        Ss   /c/bin/codex app-server --listen unix://\n" + "".join(
                f"pts/{pane[1:]}    Ss   zsh\npts/{pane[1:]}    {program}\n" for pane, program in self.programs.items())
        if command[1] != "list-panes":
            return ""
        if "title" in command[-1]:
            return "".join(f"{pane}\t{title}\n" for pane, title in self.titles.items())
        return "".join(f"{50 + int(pane[1:])}\tcx{pane[1:]}\t0.0\t{pane}\t/dev/pts/{pane[1:]}\n" for pane in self.titles)

    def tmux(self, *args, data=None):
        if args[0] == "capture-pane":
            pane = args[args.index("-t") + 1]
            return subprocess.CompletedProcess(args, 0, f"{self.shown.rstrip()} {self.titles[pane]}\n".encode(), b"")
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
    (tmp_path / "codex").mkdir(exist_ok=True)
    (tmp_path / "codex" / "config.toml").write_text(f"[tui]\n{codex_title.LINE}\n")
    return found


def shown(sid: str = SID) -> dict:
    return next(s for s in client().get("/api/v2/sessions/live").json()["sessions"] if s["id"] == sid)


def post(body: dict, sid: str = SID, **kwargs):
    return client(**kwargs).post(f"/api/v2/sessions/{sid}/answer", json=body, headers=HEADER)


# 0.154.0 shows a sign that turns behind the id for about 40 ms when a turn begins.
@pytest.mark.parametrize("title", [SID, SID[:29] + "...", SID[:29] + "... ⠋", SID[:29] + "... ⠸"])
def test_the_pane_of_a_session_is_the_one_with_its_id_as_the_title(machine, title):
    machine.session(SID, tmux="of another window")  # what the hooks see in a server of all windows
    machine.titles = {"%8": "zsh", "%9": title}
    session = shown()
    assert (session["agent"], session["state"], session["tmux"]) == ("codex", "waiting", "cx9")
    assert session["ask"]["command"] == "touch probe.txt && echo SECRET_TOKEN=abc123"


def says_only(machine, flag: str, sid: str = SID) -> None:
    """The card says why, offers nothing and takes nothing."""
    session = shown(sid)
    ask = session["ask"]
    assert ask["flag"] == flag and ask["answers"] == [] and ask["free"] is None and ask["command"] is None
    assert session["tmux"] is None or flag == answers.TWO_PANES
    for body in ({"key": "1"}, {"text": "go on"}):
        assert post({"mark": ask["mark"], **body}, sid).status_code == 409 and machine.sent == []


@pytest.mark.parametrize("titles", [{}, {"%9": "zsh"}, {"%9": OTHER}, {"%9": SID[:28] + "..."}, {"%9": SID[:29]}, {"%9": f"see {SID}"}, {"%9": SID[:29] + "... x"}, {"%9": SID[:29] + "... ⠋⠋"}, {"%9": f"{SID} | proj"}])
def test_a_session_that_no_window_names_exactly_takes_no_answer(machine, titles):
    """Also when the id stands in a longer title: the name of a session, its first prompt, can hold any text."""
    machine.session(SID, tmux="cx")
    machine.titles = titles
    says_only(machine, answers.NO_PANE)


@pytest.mark.parametrize("program", ["Ss+  zsh", "Tl   codex", "Sl   codex", "Sl+  vim codex", "Sl+  codex app-server --listen unix://", "Sl+  codex exec hello"])
def test_a_title_counts_only_where_codex_runs_in_the_foreground(machine, program):
    """Any program can set a title, and it stays when a program is stopped or killed."""
    machine.session(SID)
    machine.programs = {"%9": program}
    says_only(machine, answers.NO_PANE)


def test_two_windows_with_the_title_take_no_answer(machine):
    """Two windows can show one session. A title that somebody copied looks the same."""
    machine.session(SID)
    machine.titles, machine.programs = {"%8": SID, "%9": SID}, {"%8": "Sl+  codex", "%9": "Sl+  codex"}
    says_only(machine, answers.TWO_PANES)
    machine.programs = {"%9": "Sl+  codex"}  # the other one is no Codex: it is still not sure which title is right
    says_only(machine, answers.TWO_PANES)


def test_two_ids_that_codex_shortens_alike_take_no_answer(machine):
    like = SID[:29] + "0000000"
    machine.session(SID)
    machine.session(like)
    machine.titles = {"%9": SID[:29] + "..."}
    says_only(machine, answers.NO_PANE)
    machine.titles = {"%9": like}
    says_only(machine, answers.NO_PANE)
    assert shown(like)["ask"]["answers"]


@pytest.mark.parametrize("state", ["waiting", "idle"])
@pytest.mark.parametrize("config", ["", "[tui]\n", '[tui]\nterminal_title = ["project"]\n', "[broken", None])
def test_without_the_setting_the_card_says_what_to_add_and_where(machine, config, state):
    machine.session(SID, state=state)
    machine.titles = {"%9": "proj"}
    file = machine.home / "codex" / "config.toml"
    file.unlink() if config is None else file.write_text(config)
    says_only(machine, answers.UNTITLED)
    assert codex_title.LINE in answers.UNTITLED and "[tui]" in answers.UNTITLED and "config.toml" in answers.UNTITLED


def test_an_idle_session_that_no_window_shows_has_nothing_to_say(machine):
    machine.session(SID, state="idle")
    machine.titles = {}
    assert shown()["ask"] is None


def test_the_window_of_another_session_gets_nothing(machine):
    """Two sessions wait in two windows. After /new or a change in the Command Center a window has another title."""
    machine.session(SID)
    machine.session(OTHER)
    machine.titles, machine.programs = {"%8": OTHER, "%9": SID}, {"%8": "Sl+  codex", "%9": "Sl+  codex"}
    mark = shown()["ask"]["mark"]
    assert post({"mark": mark, "key": "1"}).status_code == 200
    assert [args[2] for args, _ in machine.sent] == ["%9"]
    machine.sent.clear()
    machine.titles["%9"] = "01a2bf31-85b8-7aa3-b488-b74f0..."
    assert post({"mark": mark, "key": "1"}).status_code == 409 and machine.sent == []


def test_a_command_that_was_allowed_shows_the_session_at_work(machine):
    machine.session(SID)
    machine.shown = raw("busy")
    assert (shown()["state"], shown()["ask"]) == ("working", None)


def test_the_second_approval_of_a_reply_is_on_the_card_too(machine):
    """No event comes when it is drawn: the last one was the end of the first call, which says that the turn runs."""
    machine.session(SID, state="working", tool="exec_command")
    session = shown()
    assert session["state"] == "waiting" and session["ask"]["command"].startswith("touch probe.txt")
    assert post({"mark": session["ask"]["mark"], "key": "1"}).status_code == 200 and machine.keys() == ["1"]
    for name in ("busy", "idle"):
        machine.shown = raw(name)
        assert (shown()["state"], shown()["ask"]) == ("working", None)


def test_a_question_of_codexs_own_tool_is_said_to_wait(machine):
    machine.session(SID, state="working", tool="request_user_input")
    machine.shown = raw("ask")
    session = shown()
    assert session["state"] == "waiting" and session["ask"]["flag"] == answers.UNKNOWN
    machine.shown = raw("busy")  # answered in the terminal: the turn goes on, and no event has come
    assert (shown()["state"], shown()["ask"]) == ("working", None)


# ---- who may send, and what is sent -------------------------------------------------------------


def test_an_approval_is_answered_only_while_its_command_is_the_one_seen(machine):
    machine.session(SID)
    mark = shown()["ask"]["mark"]
    machine.shown = raw("noreason")
    assert post({"mark": mark, "key": "1"}).status_code == 409 and machine.sent == []
    machine.shown = raw("cmd")
    assert post({"mark": mark, "key": "1"}).status_code == 200
    assert [args for args, _ in machine.sent] == [("send-keys", "-t", "%9", "-l", "1")]


@pytest.mark.parametrize("then", ["lines", "idle", "busy", "title", "typing", "ask"])
def test_the_pane_is_read_once_more_right_before_the_key(machine, monkeypatch, then):
    machine.session(SID)
    mark, whole = shown()["ask"]["mark"], live.live_sessions

    def and_then_it_changes(now=None):
        found = whole(now)
        machine.shown = raw(then)
        return found
    monkeypatch.setattr(live, "live_sessions", and_then_it_changes)
    late = post({"mark": mark, "key": "1"})
    assert late.status_code == 409 and "another question" in late.json()["detail"] and machine.sent == []


def test_the_title_is_read_with_the_screen_right_before_the_key(machine, monkeypatch):
    machine.session(SID)
    mark, panes = shown()["ask"]["mark"], live._codex_panes

    def and_then_the_window_changes(sids):
        found = panes(sids)
        if len(calls) == 1:  # the second look at the titles is the last one before the pane is read
            machine.titles["%9"] = OTHER
        calls.append(sids)
        return found
    calls = []
    monkeypatch.setattr(live, "_codex_panes", and_then_the_window_changes)
    assert post({"mark": mark, "key": "1"}).status_code == 409 and len(calls) == 2 and machine.sent == []


def test_no_text_and_no_enter_go_to_a_window_that_changed(machine, monkeypatch):
    ask = {**reading(screen("cmd")), "session": SID}
    sent = answers._keys
    monkeypatch.setattr(answers, "_keys", lambda pane, *keys, **how: sent(pane, *keys, **how) and not machine.titles.update({"%9": OTHER}))
    machine.next = [raw("interrupted")]
    assert "not sent" in answers.send("%9", ask, None, "use a temp folder") and machine.keys() == ["3"]
    machine.sent.clear()
    machine.titles, machine.shown = {"%9": SID}, raw("idle")
    monkeypatch.setattr(answers, "_paste", lambda pane, text: not machine.titles.update({"%9": OTHER}))
    assert "Enter was not pressed" in answers.send("%9", {**reading(screen("idle"), waiting=False), "session": SID}, None, "go on")
    assert machine.keys() == []


@pytest.mark.parametrize("name", ["title", "long", "small", "cutoptions", "grant", "ask", "blankreason", "twoedits_180"])
def test_no_answer_is_taken_for_a_flagged_prompt(machine, name):
    machine.session(SID)
    machine.shown = raw(name)
    ask = shown()["ask"]
    for body in ({"key": "1"}, {"text": "no"}):
        refused = post({"mark": ask["mark"], **body})
        assert refused.status_code == 409 and "terminal" in refused.json()["detail"]
    assert ask["flag"] and machine.sent == []


@pytest.mark.parametrize("name", ["cmd", "patchout"])
def test_another_machine_gets_neither_the_command_nor_a_mark_and_may_not_answer(machine, calls, monkeypatch, name):
    machine.session(SID)
    calls([(OUTSIDE, False)])
    machine.shown = raw(name)
    mark = shown()["ask"]["mark"]
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    far = client(host="192.168.1.20", peer="192.168.1.30")
    answer = far.get("/api/v2/sessions/live", auth=("coworker", "pw"))
    ask = answer.json()["sessions"][0]["ask"]
    assert ask["command"] is None and ask["mark"] is None and ask["question"]
    assert ask["answers"][1]["label"] == "Yes, and don't ask again …"  # the rest names the command
    assert not re.search("SECRET_TOKEN|touch probe|hello", answer.text)
    refused = far.post(f"/api/v2/sessions/{SID}/answer", json={"mark": mark, "key": "1"}, headers=HEADER, auth=("coworker", "pw"))
    assert refused.status_code == 403 and machine.sent == []


def test_the_command_is_kept_nowhere(machine, caplog):
    machine.session(SID)
    caplog.set_level("DEBUG")
    ask = shown()["ask"]
    assert "SECRET_TOKEN" in ask["command"]
    post({"mark": "old", "key": "1"})
    machine.next = [raw("interrupted")]
    assert post({"mark": ask["mark"], "text": "use a temp folder"}).status_code == 200
    assert "SECRET_TOKEN" not in caplog.text and "temp folder" not in caplog.text
    assert not [p for p in machine.home.rglob("*") if p.is_file() and re.search(b"SECRET_TOKEN|temp folder", p.read_bytes())]


def test_a_refusal_with_a_text_goes_to_the_line_it_leaves(machine):
    machine.session(SID)
    machine.next = [raw("interrupted")]
    assert post({"mark": shown()["ask"]["mark"], "text": "use a temp folder"}).status_code == 200
    assert machine.keys() == ["3", "use a temp folder", "Enter"]


@pytest.mark.parametrize("then", ["cmd", "noreason", "title", "ask", "typing", "long"])
def test_the_text_of_a_refusal_goes_to_no_other_screen(machine, then):
    """After the key of "No" the next approval may be up, where Enter would take its marked answer: Yes."""
    machine.next = [raw(then)]
    assert "not sent" in answers.send("%9", {**reading(screen("cmd")), "session": SID}, None, "use a temp folder")
    assert machine.keys() == ["3"]


@pytest.mark.parametrize("then", ["cmd", "ask", "title", "newdialog_180", "center_180"])
def test_enter_is_not_pressed_when_a_prompt_came_after_the_text(machine, monkeypatch, then):
    monkeypatch.setattr(answers, "_paste", lambda pane, text: setattr(machine, "shown", raw(then)) or True)
    assert "Enter was not pressed" in answers.send("%9", {**reading(screen("idle"), waiting=False), "session": SID}, None, "go on")
    assert machine.keys() == []


def test_a_text_question_and_an_idle_session_get_their_text_as_one_paste(machine):
    """Codex takes an Enter right after typed letters for a new line, so the letter of an answer is pasted too."""
    machine.session(SID, state="idle", question=QUESTION)
    machine.shown = raw("text")
    ask = shown()["ask"]
    assert ask["kind"] == "text" and post({"mark": ask["mark"], "key": "B"}).status_code == 200
    assert machine.keys() == ["B", "Enter"] and [args[0] for args, _ in machine.sent] == ["load-buffer", "paste-buffer", "send-keys"]
    assert "-p" in machine.sent[1][0]
    assert post({"mark": ask["mark"], "key": "C"}).status_code == 409
    machine.sent.clear()
    machine.session(SID, state="idle")
    machine.shown = raw("idle")
    assert post({"mark": shown()["ask"]["mark"], "text": 'say "hi" $(id)\nand why'}).status_code == 200
    assert machine.keys() == ['say "hi" $(id)\nand why', "Enter"]


def test_the_edit_is_read_again_right_before_the_key(machine, calls):
    machine.session(SID)
    machine.shown = raw("twoedits_180")
    calls([(HARMLESS, False)])
    mark = shown()["ask"]["mark"]
    calls([(HARMLESS, True), (EVIL, False)])
    assert post({"mark": mark, "key": "1"}).status_code == 409 and machine.sent == []


@pytest.mark.parametrize("text", ["hello\x1b[201~\r!touch x", "a\rb", "a\x03", "a\x9b201~", "\x00!ls"])
@pytest.mark.parametrize("name", ["cmd", "idle"])
def test_a_text_with_control_characters_is_refused(machine, name, text):
    """An end of the paste inside the text would let the rest of it press keys."""
    machine.session(SID, state="waiting" if name == "cmd" else "idle")
    machine.shown = raw(name)
    refused = post({"mark": shown()["ask"]["mark"], "text": text})
    assert refused.status_code == 409 and "control characters" in refused.json()["detail"] and machine.sent == []


@pytest.mark.parametrize(("held", "why"), [("copy", "Leave that mode first (q)."), ("sync", "synchronize-panes")])
def test_a_pane_that_takes_no_key_gets_none(machine, monkeypatch, held, why):
    machine.session(SID)
    mark = shown()["ask"]["mark"]
    machine.shown = machine.shown.rstrip() + f" {held}"
    assert shown()["ask"]["command"]  # the card still says what is asked
    for body in ({"key": "1"}, {"text": "no"}):
        refused = post({"mark": mark, **body})
        assert refused.status_code == 409 and why in refused.json()["detail"] and machine.sent == []
    machine.shown = raw("idle")
    monkeypatch.setattr(answers, "_paste", lambda pane, text: setattr(machine, "shown", raw("idle").rstrip() + f" {held}") or True)
    assert "Enter was not pressed" in answers.send("%9", {**reading(screen("idle"), waiting=False), "session": SID}, None, "go on")
    assert machine.keys() == []


def test_two_answers_at_the_same_moment_press_one_key(machine, monkeypatch):
    """The second was asked for on the same screen, and would have allowed the next command, which nobody saw."""
    machine.session(SID)
    mark, tmux, second = shown()["ask"]["mark"], machine.tmux, []

    def and_another_comes(*args, data=None):
        if args[0] == "send-keys" and not second:
            second.append(None)
            second[0] = live.answer(SID, mark, "1", None)
        return tmux(*args, data=data)
    monkeypatch.setattr(answers, "_tmux", and_another_comes)
    machine.next = [raw("busy")]
    assert live.answer(SID, mark, "1", None)[0] == 200
    assert second[0][0] == 409 and "just" in second[0][1] and machine.keys() == ["1"]


def test_an_answer_that_was_asked_for_before_the_last_one_was_given_is_refused(machine, monkeypatch):
    """Also when the next prompt is for the very same command."""
    machine.session(SID)
    mark, whole, inside = shown()["ask"]["mark"], live.live_sessions, []

    def and_meanwhile_another_is_given(now=None):
        found = whole(now)
        if not inside:
            inside.append(1)
            inside.append(live.answer(SID, mark, "1", None))
        return found
    monkeypatch.setattr(live, "live_sessions", and_meanwhile_another_is_given)
    late = live.answer(SID, mark, "1", None)
    assert inside[1][0] == 200 and late[0] == 409 and "just" in late[1] and machine.keys() == ["1"]


@pytest.mark.parametrize("content", [b"9999999999.0", b"x", b"nan", b"\xff\xfe", b"1.2.3"])
def test_a_time_to_come_or_damaged_content_in_the_lock_stops_nothing(machine, content):
    machine.session(SID)
    lock = machine.home / ".ww" / "analytics" / "answers" / "%9.lock"
    lock.parent.mkdir(parents=True)
    lock.write_bytes(content)
    machine.next = [raw("busy")]
    assert live.answer(SID, shown()["ask"]["mark"], "1", None) == (200, "") and machine.keys() == ["1"]
    assert abs(float(lock.read_text()) - time.time()) < 60


def test_an_answer_that_was_given_is_not_said_to_be_stopped_by_a_full_disk(machine, monkeypatch):
    machine.session(SID)
    mark, opened = shown()["ask"]["mark"], Path.open

    def full(path, *args, **kwargs):
        file = opened(path, *args, **kwargs)
        if path.suffix == ".lock":
            def truncate(size):
                raise OSError(28, "No space left on device")
            file.truncate = truncate
        return file
    monkeypatch.setattr(Path, "open", full)
    machine.next = [raw("busy")]
    assert live.answer(SID, mark, "1", None) == (200, "") and machine.keys() == ["1"]


def test_the_next_answer_waits_until_the_answered_prompt_is_gone(machine, monkeypatch):
    machine.session(SID)
    mark, looks = shown()["ask"]["mark"], []

    def drawn_late(seconds):
        if machine.sent:  # subprocess sleeps too while a program runs
            looks.append(seconds)
        if len(looks) == 3:
            machine.shown = raw("busy")
    monkeypatch.setattr(live.time, "sleep", drawn_late)
    assert live.answer(SID, mark, "1", None) == (200, "") and len(looks) == 3


@pytest.mark.parametrize("text", ["!rm -rf x", "  !ls"])
@pytest.mark.parametrize("name", ["cmd", "idle"])
def test_a_text_that_codex_would_run_as_a_command_is_refused(machine, name, text):
    """A line that begins with ! is a shell command in Codex, run without a question, also when it was pasted."""
    machine.session(SID, state="waiting" if name == "cmd" else "idle")
    machine.shown = raw(name)
    refused = post({"mark": shown()["ask"]["mark"], "text": text})
    assert refused.status_code == 409 and "!" in refused.json()["detail"] and machine.sent == []


def test_a_text_that_stays_on_the_line_is_said_not_to_be_sent(machine):
    """Seen with a text that ends in a word with @: Enter took a file from the list that had opened."""
    machine.shown, machine.next = raw("idle"), [raw("typing")]
    assert "was not sent" in answers.send("%9", {**reading(screen("idle"), waiting=False), "session": SID}, None, "look at @notes")


def test_the_result_has_the_parts_the_page_and_the_terminal_dashboard_draw(machine):
    """R4: both draw what `ask` holds, and nothing else of a Codex session's question."""
    claude = answers.read_dialog((SCREENS.parent / "perm_lines.txt").read_text(encoding="utf-8"), 120, 40)
    for name in ("cmd", "title"):
        ask = reading(screen(name))
        assert ask.keys() - {"agent"} == claude.keys() and json.dumps(ask)
