"""Answering a waiting session from the Live page (analytics-dashboard TST-EW to TST-FB, walter-worker-swarm TST-AP).

The screens under fixtures/live_answers were captured from Claude Code 2.1.348
in a tmux pane on 2026-12-16, with the folder in them renamed; those named
perm_* from Claude Code 2.1.349 on 2026-12-25, unchanged. The two named
teammate_* are the foot of two teammates' panes, 2.1.349 on 2026-12-26, with
their colors; the conversation and the owner's status line were taken out. The two named *_named are
dialogs of sessions with a name, from the field test of the same day. A screen a test
changes or makes up is called made_up there: no Claude Code drew it.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tmux_server import REQUIRED

from ww.dashboard import answers, live
from ww.dashboard import app as dashboard

SCREENS = Path(__file__).parent / "fixtures" / "live_answers"


def screen(name: str) -> str:
    return (SCREENS / f"{name}.txt").read_text(encoding="utf-8")


# ---- TST-EW: the dialog on the screen -----------------------------------------------------------


def test_a_choice_dialog_gives_its_question_answers_and_the_recommended_one():
    ask = answers.read_dialog(screen("choice1"))
    assert ask["kind"] == "choice" and ask["question"] == "Which database should the demo use?"
    assert [(a["key"], a["label"], a["recommended"]) for a in ask["answers"]] == [
        ("1", "SQLite (Recommended)", True), ("2", "PostgreSQL", False), ("3", "MySQL", False)]
    assert ask["answers"][0]["hint"].startswith("Embedded, zero-setup")
    assert ask["free"] == "4"  # "Type something else" opens the line to type on; it is no button


def test_a_dialog_of_two_questions_is_shown_one_step_at_a_time():
    first, second, submit = (answers.read_dialog(screen(n)) for n in ("choice2", "choice2b", "choice2c"))
    assert first["question"] == "Which language?" and second["question"] == "Which test tool?"
    assert submit["question"] == "Language: Python (Recommended) · Test tool: unittest"
    assert [a["label"] for a in submit["answers"]] == ["Submit answers", "Cancel"]
    assert {first["free"], second["free"], submit["free"]} == {None}  # clicks only (DSGN-DH)
    assert len({first["mark"], second["mark"], submit["mark"]}) == 3


# ---- TST-EW, TST-AP: a permission prompt, with its command ---------------------------------------

# The pane each screen was captured in: columns and rows. perm.txt was saved without its empty last rows.
SIZE = {"perm": (310, 50), "perm_lines_narrow": (60, 30), "perm_named": (60, 49)}


def prompt(name: str) -> dict:
    return answers.read_dialog(screen(name), *SIZE.get(name, (120, 40)))


@pytest.mark.parametrize(("name", "question", "command", "last", "free"), [
    ("perm", "Bash command · Create probe-two.txt and print the token line · Do you want to proceed?",
     "touch probe-two.txt && echo SECRET_TOKEN=abc123", "No", "4"),
    ("perm_lines", "Bash command · Create three text files · Do you want to proceed?",
     "│ echo one > a.txt\n│ echo two > b.txt\n│ echo three > c.txt", "No", "4"),
    ("perm_lines_narrow", "Bash command · Create three text files · Do you want to proceed?",
     "│ echo one > a.txt\n│ echo two > b.txt\n│ echo three > c.txt", "No", "4"),
    ("perm_tall_history", "Bash command · Append 60 lines to tall.txt · Do you want to proceed?",
     "\n".join(f"│ echo line-{n:02} >> tall.txt" for n in range(1, 61)), "No", "4"),
    ("perm_named", "Bash command · from the impl-b agent · impl-b: create ask-impl-b.txt before commit · Do you want to proceed?",
     "touch ask-impl-b.txt", "No", "2"),
    ("perm_edit", "Edit file · notes.txt · Do you want to make this edit to notes.txt?",
     "1  one\n2 -two\n2 +2\n3  three", "No", "3"),
    ("perm_write", "Create file · new.txt · Do you want to create new.txt?", " 1 alpha\n 2 beta", "No", "3"),
    ("perm_fetch", "Fetch · from the web-fetch agent · Claude wants to fetch content from example.com · "
     "Do you want to allow Claude to fetch this content?",
     "url: https://example.com/\nprompt: title", "No, and tell Claude what to do differently", "3"),
])
def test_a_permission_prompt_is_read_with_its_command(name, question, command, last, free):
    ask = prompt(name)
    assert ask["kind"] == "permission" and ask["flag"] is None
    assert ask["question"] == question and ask["command"] == command
    assert [a["key"] for a in ask["answers"]] == [str(n + 1) for n in range(len(ask["answers"]))]
    assert ask["answers"][-1]["label"] == last and ask["free"] == free  # "No", then what Claude should do instead


@pytest.mark.parametrize(("name", "question", "flag"), [
    ("perm_borders", "Bash command · Do you want to proceed?", answers.BORDER),
    ("perm_tool_borders", "Tool use · Do you want to proceed?", answers.BORDER),
    ("perm_edit_forged", "Edit file · Do you want to make this edit to forge.txt?", answers.BORDER),
    ("perm_plan", "Would you like to proceed?", answers.BORDER),  # its own rule stands below its box
    ("perm_nobox", "Run a dynamic workflow?", answers.NO_BOX),
    ("perm_tall", "Do you want to proceed?", answers.CUT),
    ("perm_tall_fullscreen", "Do you want to proceed?", answers.CUT),
])
def test_a_permission_prompt_that_cannot_be_shown_whole_is_flagged(name, question, flag):
    ask = prompt(name)
    assert ask["kind"] == "permission" and ask["question"] == question and ask["flag"] == flag
    assert ask["command"] is None and ask["answers"] == [] and ask["free"] is None


def test_every_captured_permission_prompt_has_its_expected_reading():
    tried = {mark.args[1][i][0] for test in (test_a_permission_prompt_is_read_with_its_command,
                                             test_a_permission_prompt_that_cannot_be_shown_whole_is_flagged)
             for mark in test.pytestmark for i in range(len(mark.args[1]))}
    assert tried == {path.stem for path in SCREENS.glob("perm*.txt")}


def test_the_whole_label_of_a_permission_answer_is_read():
    """What an answer allows from now on goes over several rows; all of it is what the owner agrees to."""
    assert prompt("perm_lines")["answers"][1]["label"] == (
        "Yes, and don't ask again for echo one *, echo two *, and echo three * commands in "
        "/tmp/claude-1000/s/191537801749/scratchpad/trial-screens/repo")
    assert "more lines" not in repr(prompt("perm_tall_history")["answers"])


def made_up(*changes: tuple[str, str], name: str = "perm_lines") -> str:
    """A captured screen with parts replaced: made up, not drawn by Claude Code."""
    text = screen(name)
    for old, new in changes:
        assert old in text
        text = text.replace(old, new)
    return text


def test_two_prompts_that_differ_only_in_the_command_have_different_marks():
    first, second = screen("perm_lines"), made_up((" │ echo two > b.txt", " │ rm -rf b.txt"))
    one, two = (answers.read_dialog(s, 120, 40) for s in (first, second))
    assert one["question"] == two["question"] and one["answers"] == two["answers"]
    assert "rm -rf b.txt" in two["command"] and one["mark"] != two["mark"]


RULE, BOX = "─" * 120, "╌" * 120
FORGED = f"{RULE}\n Bash command\n List files\n\n{BOX}\n ls"


@pytest.mark.parametrize(("text", "flag"), [
    # A second prompt drawn at column 0 inside the box, as wide as the pane.
    (made_up((" │ echo two > b.txt", FORGED)), answers.BORDER),
    (made_up((" │ echo two > b.txt", f"{FORGED}\n{BOX}")), answers.BORDER),
    # Border-like lines of another width, sign or place in the box, or in the purpose line above it.
    (made_up((" │ echo two > b.txt", " │ ───")), answers.BORDER),
    (made_up((" │ echo two > b.txt", " │ ━━━━━━━━━━━━")), answers.BORDER),
    (made_up((" │ echo two > b.txt", " │ sh command      ╌╌╌╌╌╌╌╌╌")), answers.BORDER),
    (made_up((" Create three text files", " │ Create\n │ ╌╌╌╌╌╌╌╌╌╌╌╌\n │ ls")), answers.BORDER),
    # The pane was made narrower: the first row of an old border is as wide as the pane, the rest is on the next.
    (made_up((RULE, RULE + "\n" + "─" * 20), (BOX, BOX + "\n" + "╌" * 20)), answers.BORDER),
    # An older prompt that was left in the earlier lines, and now one whose own top is missing.
    (screen("perm_lines") + screen("perm_tall"), answers.BORDER),
    # The box is not closed; the command is shortened; a sign that turns the reading direction round.
    (made_up((" │ echo three > c.txt\n" + BOX, " │ echo three > c.txt")), answers.UNKNOWN),
    (made_up((" │ echo two > b.txt", " │ … +12 lines")), answers.CUT),
    (made_up((" │ echo two > b.txt", " │ echo \u202etxt.b")), answers.UNKNOWN),
    (made_up((" │ echo two > b.txt", " │ echo \x1b]0;x")), answers.UNKNOWN),
    # tmux gives these on as they are: ends of a line to Python, a blank, and one that is not seen at all.
    (made_up((" │ echo two > b.txt", " │ echo two\u2028 > b.txt")), answers.UNKNOWN),
    (made_up((" │ echo two > b.txt", " │ echo two\x85 > b.txt")), answers.UNKNOWN),
    (made_up((" │ echo two > b.txt", " │ echo two\u3164 > b.txt")), answers.UNKNOWN),
    (made_up((" │ echo two > b.txt", " │ echo two\U000e0041 > b.txt")), answers.UNKNOWN),
    # The number of lines above the screen is not the number that was read.
    (made_up((" ↑ 36 more lines", " ↑ 90 more lines"), name="perm_tall_history"), answers.CUT),
    (made_up((" ↑ 36 more lines\n", ""), name="perm_tall_history"), answers.CUT),
    (made_up((" ↑ 36 more lines", " ↓ 3 more lines"), name="perm_tall_history"), answers.CUT),
    (made_up((" │ echo one > a.txt\n │ echo two > b.txt\n │ echo three > c.txt\n", "")), answers.NO_BOX),
], ids=["second prompt", "second prompt, closed", "short", "other sign", "end of a row", "purpose line", "narrower pane",
        "older prompt", "open box", "shortened", "direction sign", "control sign", "line sign", "next line", "blank letter", "tag", "wrong count", "no count", "scrolled", "empty box"])
def test_a_made_up_prompt_the_reader_cannot_be_sure_of_is_flagged(text, flag):
    ask = answers.read_dialog(text, 120, 40)
    assert ask["kind"] == "permission" and ask["flag"] == flag, ask
    assert ask["command"] is None and ask["answers"] == [] and ask["free"] is None
    assert "List files" not in ask["question"]


def test_a_permission_prompt_in_a_pane_of_unknown_or_other_width_is_flagged():
    assert answers.read_dialog(screen("perm_lines"))["flag"] == answers.CUT
    assert answers.read_dialog(screen("perm_lines"), 140, 40)["flag"] == answers.CUT  # the pane was made wider


def test_earlier_text_that_only_looks_like_a_prompt_does_not_flag_the_present_one():
    """In perm_borders the owner's own request, indented, holds a prompt; here it stands above a plain one."""
    earlier = "\n".join(screen("perm_borders").splitlines()[:14])
    ask = answers.read_dialog(f"{earlier}\n{screen('perm_lines')}", 120, 40)
    assert ask["flag"] is None and ask["command"] == prompt("perm_lines")["command"]


def test_a_dialog_nobody_knows_is_not_taken_for_a_choice():
    made = f"{RULE}\n Launch the rocket?\n\n ❯ 1. Yes\n   2. No\n\n enter to confirm · esc to cancel\n"
    ask = answers.read_dialog(made, 120, 40)
    assert ask["kind"] == "permission" and ask["flag"] == answers.NO_BOX and ask["answers"] == []


def test_a_question_in_plan_mode_is_a_choice():
    """There the plan's file stands above the question. Made up from choice1 after a capture that is no fixture."""
    planning = made_up(("  Ask · Database", "  Planning: /home/me/.claude/plans/a.md\n\n  Ask · Database"), name="choice1")
    ask = answers.read_dialog(planning, 310, 40)
    assert ask["kind"] == "choice" and len(ask["answers"]) == 3 and "Which database" in ask["question"]


def test_a_choice_that_is_partly_scrolled_away_takes_no_answer():
    rows = screen("choice1").split("\n")
    at = next(i for i, row in enumerate(rows) if "Which database" in row)
    assert answers.read_dialog("\n".join([*rows[:at], "  ↑ 14 more lines", *rows[at:]])) is None


def test_choices_are_read_the_same_with_the_size_of_the_pane():
    for name in ("choice1", "choice2", "choice2b", "choice2c"):
        ask = answers.read_dialog(screen(name), 310, 40)
        assert ask == answers.read_dialog(screen(name)) and ask["kind"] == "choice"


def test_a_screen_with_no_dialog_to_answer_gives_none():
    assert answers.read_dialog(screen("textq")) is None  # the prompt waits
    assert answers.read_dialog(screen("typing")) is None  # someone types in the terminal
    trust = "─" * 40 + "\n Is this a project you trust?\n ❯ No, exit\n   Yes, I trust this folder\n enter to confirm · esc to cancel\n"
    assert answers.read_dialog(trust) is None  # no numbers: answered in the terminal
    assert answers.prompt_is_empty(screen("textq")) and not answers.prompt_is_empty(screen("choice1"))
    lines = screen("textq").splitlines()
    at = max(i for i, line in enumerate(lines) if line.strip() == "❯")
    typed = "\n".join(lines[:at] + ["❯ half typed"] + lines[at + 1:])
    assert not answers.prompt_is_empty(typed)  # the owner has begun to type in the terminal
    # A suggested prompt, drawn dim, is not typed text (seen on Claude Code 2.1.348).
    suggested = "\n".join(lines[:at] + ["\x1b[39m❯\xa0\x1b[2mset up the SQLite database\x1b[0m"] + lines[at + 1:])
    assert answers.prompt_is_empty(suggested)
    assert not answers.prompt_is_empty("\n".join(lines[:at] + ["\x1b[39m❯\xa0abc"] + lines[at + 1:]))


@pytest.mark.parametrize("name", ["teammate_idle", "teammate_working"])
def test_the_empty_prompt_of_a_real_teammate_is_seen(name):
    assert " @impl-" in answers.plain(screen(name)).split("\n")[0]
    assert answers.prompt_is_empty(screen(name))
    assert not answers.prompt_is_empty(screen(name).replace("❯\xa0", "❯\xa0half typed"))


@pytest.mark.parametrize("name", sorted(path.stem for path in SCREENS.glob("perm*.txt")))
def test_a_name_in_a_border_makes_no_permission_prompt_safer(name):
    """Such a line above a prompt changes nothing of it; in the place of its border it leaves the prompt flagged."""
    width, height = SIZE.get(name, (120, 40))
    named = "─" * (width - 10) + " @impl-r ─"
    before, above = prompt(name), answers.read_dialog(f"{named}\n{screen(name)}", width, height)
    assert {k: above[k] for k in ("flag", "command", "answers")} == {k: before[k] for k in ("flag", "command", "answers")}
    assert not answers.prompt_is_empty(f"{named}\n{screen(name)}")
    instead = answers.read_dialog(screen(name).replace("─" * width, named), width, height)
    assert instead["flag"] and instead["answers"] == []


def test_a_named_session_draws_its_name_below_a_dialog_and_it_is_answered_all_the_same():
    """Every lead has a name; before this its question was not seen and its permission prompt was flagged."""
    choice = answers.read_dialog(screen("choice_named"), 200, 50)
    assert (choice["kind"], choice["question"]) == ("choice", "Which color should the test use?")
    assert [(a["key"], a["label"]) for a in choice["answers"]] == [("1", "Red"), ("2", "Blue"), ("3", "Green")]
    permission = prompt("perm_named")
    assert (permission["flag"], permission["command"]) == (None, "touch ask-impl-b.txt")
    assert [a["key"] for a in permission["answers"]] == ["1", "2"]
    for name in ("choice_named", "perm_named"):  # only as the last line of all, right below the footer
        width, height = {"choice_named": (200, 50)}.get(name) or SIZE[name]
        more = answers.read_dialog(screen(name) + "  one more line\n", width, height)
        assert more is None or more["flag"]


@pytest.mark.parametrize("name", sorted(path.stem for path in SCREENS.glob("perm*.txt") if path.stem != "perm_named"))
def test_a_name_below_a_permission_prompt_changes_nothing_of_it(name):
    width, height = SIZE.get(name, (120, 40))
    whole = screen(name).removesuffix("\n")
    text = whole.rstrip("\n")
    empty = len(whole) - len(text)  # rows the pane has free below the footer: the name takes the first
    text += "\n" + "─" * (width - 10) + " the-lead ─" + "\n" * max(1, empty)
    assert answers.read_dialog(text, width, height + (empty == 0)) == prompt(name)


@pytest.mark.parametrize("label", ["@impl-r", "walter-worker-swarm-lead", "Photo fix"])
def test_the_prompt_of_a_teammate_or_a_named_session_has_a_name_in_its_upper_line(label):
    """Seen on Claude Code 2.1.349 on 2026-12-26: `──── @impl-r ─`, as wide as the pane."""
    head, foot = "● Done.\n\n" + "─" * (117 - len(label)) + f" {label} ─", "─" * 120 + "\n  ⏵⏵ auto mode on\n"
    assert answers.prompt_is_empty(f"\x1b[38;5;5m{head}\x1b[39m\n❯\xa0\n{foot}")
    assert not answers.prompt_is_empty(f"{head}\n❯\xa0half typed\n{foot}")
    assert not answers.prompt_is_empty(f"{head}\n❯\xa0\n  second row\n{foot}")
    assert answers.suggestion(f"{head}\n❯\xa0\x1b[2mrun the tests\x1b[0m\n{foot}") == "run the tests"
    # As the border of a permission prompt such a line is not certain, and the prompt stays flagged.
    assert answers.read_dialog(screen("perm_lines").replace("─" * 120, head.split("\n")[-1]), 120, 40)["flag"]


# ---- TST-EZ: answers in the words of a reply ---------------------------------------------------


@pytest.mark.parametrize(("question", "expected"), [
    ("Which option do you want? A. Keep the cache (recommended) B. Drop the cache. Reply with A or B.",
     [("A", "Keep the cache (recommended)", True), ("B", "Drop the cache", False)]),
    ("要我怎么做？ — 1. 先合并 / 2. 先补测试（推荐） / 3. 都不做",
     [("1", "先合并", False), ("2", "先补测试（推荐）", True), ("3", "都不做", False)]),
    ("Which way? | A | fast path | | B | safe path | I recommend B.", [("A", "fast path", False), ("B", "safe path", True)]),
    ("**A.** red **B.** blue — 建议选 B", [("A", "red", False), ("B", "blue", True)]),
    ("I fixed 2 bugs in 3. files, ok?", []),
])
def test_the_answers_of_a_reply_are_read_from_its_words(question, expected):
    assert [(a["key"], a["label"], a["recommended"]) for a in answers.text_answers(question)] == expected


# ---- TST-EX, TST-FA: who may send, and what is sent ---------------------------------------------


class Tmux:
    """Stands in for tmux: shows one screen, then the size of its pane, and keeps what is sent."""

    def __init__(self, shown: str, size: str = "310 50 0"):
        self.shown, self.size, self.sent = shown, size, []
        self.next = []  # the screens that follow, one after each key

    def __call__(self, *args, data=None):
        if args[0] == "send-keys" and self.next:
            self.shown = self.next.pop(0)
        if args[0] == "capture-pane":
            return subprocess.CompletedProcess(args, 0, f"{self.shown.rstrip(chr(10))}\n{self.size}\n".encode(), b"")
        self.sent.append((args, data))
        return subprocess.CompletedProcess(args, 0, b"", b"")


@pytest.fixture
def waiting(monkeypatch):
    """One session that waits, in pane %9; the screen is the choice dialog."""
    tmux = Tmux(screen("choice1"))
    monkeypatch.setattr(answers, "_tmux", tmux)
    monkeypatch.setattr(answers.time, "sleep", lambda s: None)
    monkeypatch.setattr(live, "running", lambda now: ({"s1": {"status": "waiting", "pid": 1, "tmux": "main", "pane": "%9"}}, True))
    monkeypatch.setattr(live, "live_dir", lambda: Path("/nonexistent"))
    return tmux


def client(host="127.0.0.1", port=8099, peer="127.0.0.1") -> TestClient:
    return TestClient(dashboard.app, base_url=f"http://{host}:{port}", client=(peer, 50000))


HEADER = {"X-Coworker-Dashboard": "1"}
# The captured screen of "Type something else", whose number is 3 there and 4 in choice1.
OPEN = screen("typing").replace("❯ 3. Type", "❯ 4. Type")


def mark_now() -> str:
    return answers.read_dialog(screen("choice1"))["mark"]


def test_only_a_request_from_this_machine_may_send(waiting, monkeypatch):
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    body = client().get("/api/v2/sessions/live").json()
    assert body["can_send"] is True
    assert body["sessions"][0]["ask"]["question"] == "Which database should the demo use?"
    assert client(peer="::1").get("/api/v2/sessions/live", headers={"Host": "[::1]:8099"}).json()["can_send"] is True
    assert client().get("/api/v2/sessions/live", headers={"X-Forwarded-For": "10.0.0.5"}).json()["can_send"] is False
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")  # another machine comes in with the password
    auth = ("coworker", "pw")
    assert client(host="192.168.1.20", peer="192.168.1.30").get("/api/v2/sessions/live", auth=auth).json()["can_send"] is False
    assert client(host="evil.example", peer="127.0.0.1").get("/api/v2/sessions/live", auth=auth).json()["can_send"] is False


def test_the_answer_route_refuses_what_it_must(waiting, monkeypatch):
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    good = {"mark": mark_now(), "key": "2"}
    assert client().post("/api/v2/sessions/s1/answer", json=good).status_code == 403  # no header
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    far = client(host="192.168.1.20", peer="192.168.1.30").post("/api/v2/sessions/s1/answer", json=good, headers=HEADER, auth=("coworker", "pw"))
    assert far.status_code == 403
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD")
    here = client()
    assert here.post("/api/v2/sessions/s1/answer", json={**good, "mark": "old"}, headers=HEADER).status_code == 409
    assert here.post("/api/v2/sessions/s1/answer", json={"mark": good["mark"], "text": "x" * 2001}, headers=HEADER).status_code == 422
    assert here.post("/api/v2/sessions/s1/answer", json={"mark": good["mark"]}, headers=HEADER).status_code == 422
    assert here.post("/api/v2/sessions/s1/answer", json={**good, "key": "9"}, headers=HEADER).status_code == 409
    assert here.post("/api/v2/sessions/nope/answer", json=good, headers=HEADER).status_code == 409
    assert waiting.sent == []  # nothing reached a pane


def test_each_kind_of_answer_presses_its_keys(waiting, monkeypatch, caplog):
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    here = client()
    caplog.set_level("INFO")
    assert here.post("/api/v2/sessions/s1/answer", json={"mark": mark_now(), "key": "2"}, headers=HEADER).json() == {"sent": True}
    assert waiting.sent == [(("send-keys", "-t", "%9", "-l", "2"), None)]
    waiting.sent.clear()
    secret = 'Use "Redis" $(rm -rf x)\nand say why'
    waiting.next = [OPEN]
    assert here.post("/api/v2/sessions/s1/answer", json={"mark": mark_now(), "text": secret}, headers=HEADER).status_code == 200
    kinds = [args[0] for args, _ in waiting.sent]
    assert kinds == ["send-keys", "load-buffer", "paste-buffer", "send-keys"]
    assert waiting.sent[0][0][-1] == "4" and waiting.sent[1][1] == secret.encode()  # "Type something else", then the text
    assert "-p" in waiting.sent[2][0] and waiting.sent[3][0][-1] == "Enter"
    assert secret not in caplog.text and "rm -rf" not in caplog.text and "answer to session s1: text, sent" in caplog.text


def test_a_text_question_is_answered_at_the_prompt(waiting, monkeypatch):
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    waiting.shown = screen("textq")
    question = "Which option do you want? A. Keep the cache (recommended) B. Drop the cache. Reply with A or B."
    record = {"sessions": [{"id": "s1", "state": "waiting", "question": question}]}
    ask = answers.read("%9", question)
    record["sessions"][0]["ask"] = ask
    monkeypatch.setattr(live, "live_sessions", lambda now=None: record)
    assert ask["kind"] == "text" and [a["key"] for a in ask["answers"]] == ["A", "B"]
    assert client().post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], "key": "B"}, headers=HEADER).status_code == 200
    assert [args for args, _ in waiting.sent] == [("send-keys", "-t", "%9", "-l", "B"), ("send-keys", "-t", "%9", "Enter")]
    waiting.sent.clear()
    assert client().post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], "text": "neither"}, headers=HEADER).status_code == 200
    assert [args[0] for args, _ in waiting.sent] == ["load-buffer", "paste-buffer", "send-keys"]


# ---- TST-AP: what a permission prompt lets through ----------------------------------------------


@pytest.fixture
def permission(waiting, monkeypatch):
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    waiting.shown, waiting.size = screen("perm_lines"), "120 40 0"
    return waiting


def live_ask(browser: TestClient, **kwargs) -> dict:
    return browser.get("/api/v2/sessions/live", **kwargs).json()["sessions"][0]["ask"]


def test_a_permission_prompt_is_answered_only_while_its_command_is_the_one_seen(permission):
    ask = live_ask(client())
    assert "echo two > b.txt" in ask["command"] and ask["flag"] is None
    permission.shown = made_up((" │ echo two > b.txt", " │ rm -rf b.txt"))
    late = client().post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], "key": "1"}, headers=HEADER)
    assert late.status_code == 409 and permission.sent == []
    permission.shown = screen("perm_lines")
    assert client().post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], "key": "1"}, headers=HEADER).status_code == 200
    assert permission.sent == [(("send-keys", "-t", "%9", "-l", "1"), None)]


@pytest.mark.parametrize("name", ["perm_borders", "perm_tool_borders", "perm_edit_forged", "perm_plan", "perm_nobox",
                                  "perm_tall", "perm_tall_fullscreen"])
def test_no_answer_is_taken_for_a_flagged_prompt(permission, name):
    permission.shown = screen(name)
    ask = live_ask(client())
    assert ask["flag"] and ask["mark"]
    for body in ({"key": "1"}, {"text": "no"}):
        sent = client().post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], **body}, headers=HEADER)
        assert sent.status_code == 409 and "terminal" in sent.json()["detail"]
    assert permission.sent == []


def test_a_permission_prompt_that_came_without_its_command_is_never_answered(permission):
    ask = {**prompt("perm_lines"), "command": None}
    assert "terminal" in answers.send("%9", ask, "1", None) and permission.sent == []


@pytest.mark.parametrize("far", ["proxy", "machine"])
def test_another_machine_gets_neither_the_command_nor_a_mark(permission, monkeypatch, far):
    monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "pw")
    where = {"proxy": (client(), {"X-Forwarded-For": "10.0.0.5"}),
             "machine": (client(host="192.168.1.20", peer="192.168.1.30"), {})}[far]
    answer = where[0].get("/api/v2/sessions/live", headers=where[1], auth=("coworker", "pw"))
    ask = answer.json()["sessions"][0]["ask"]
    assert ask["question"] == "Bash command · Create three text files · Do you want to proceed?"
    assert ask["command"] is None and ask["mark"] is None
    assert [a["label"] for a in ask["answers"]][:2] == ["Yes", "Yes, and don't ask again …"]  # the rest names the commands
    assert "echo" not in answer.text
    permission.shown = screen("choice1")  # a choice keeps its mark: it holds no command
    assert live_ask(where[0], headers=where[1], auth=("coworker", "pw"))["mark"]


def test_the_command_is_kept_nowhere(permission, caplog, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    caplog.set_level("DEBUG")
    here = client()
    answer = here.get("/api/v2/sessions/live")
    assert answer.headers["cache-control"] == "no-store"  # nor does the browser keep it
    ask = answer.json()["sessions"][0]["ask"]
    assert "echo two" in ask["command"]
    here.post("/api/v2/sessions/s1/answer", json={"mark": "old", "key": "1"}, headers=HEADER)
    here.post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], "key": "1"}, headers=HEADER)
    assert "echo two" not in caplog.text
    kept = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert not [path for path in kept if b"echo two" in path.read_bytes()]


@pytest.mark.parametrize("then", [
    made_up((" │ echo two > b.txt", " │ rm -rf b.txt")), screen("perm_lines"), screen("choice1"), screen("choice_named"),
    screen("perm_borders"), "$ ", screen("typing")],
    ids=["next prompt", "the same command again", "a question", "a named session's question", "a flagged prompt", "a shell", "a line in a dialog"])
def test_text_goes_only_to_the_prompt_line_that_a_refusal_leaves(permission, then):
    """After the key of "No" a dialog may be up, where Enter would take its highlighted answer: Yes."""
    permission.next = [then]
    assert "not sent" in answers.send("%9", prompt("perm_lines"), None, "use a temp folder")
    assert [args[-1] for args, _ in permission.sent] == ["4"]


def test_text_after_a_refusal_is_sent_at_the_empty_prompt_line(permission):
    permission.next = [screen("textq")]
    assert answers.send("%9", prompt("perm_lines"), None, "use a temp folder") == ""
    assert [args[0] for args, _ in permission.sent] == ["send-keys", "load-buffer", "paste-buffer", "send-keys"]


def test_a_dialog_that_comes_a_moment_after_the_refusal_gets_no_text(permission, monkeypatch):
    permission.next, naps = [screen("textq")], []

    def later(seconds):
        naps.append(seconds)
        if len(naps) == 2:
            permission.shown = screen("perm_lines")
    monkeypatch.setattr(answers.time, "sleep", later)
    assert "not sent" in answers.send("%9", prompt("perm_lines"), None, "use a temp folder")
    assert [args[-1] for args, _ in permission.sent] == ["4"]


@pytest.mark.parametrize("then", [screen("perm_lines"), screen("choice1"), "$ "], ids=["a permission prompt", "a question", "a shell"])
def test_enter_is_not_pressed_when_a_dialog_came_after_the_text(permission, monkeypatch, then):
    permission.next = [screen("textq")]
    monkeypatch.setattr(answers, "_paste", lambda pane, text: setattr(permission, "shown", then) or True)
    assert "Enter was not pressed" in answers.send("%9", prompt("perm_lines"), None, "use a temp folder")
    assert [args[-1] for args, _ in permission.sent] == ["4"]


@pytest.mark.parametrize("then", [screen("choice1"), screen("typing"), screen("perm_lines"), screen("textq")],
                         ids=["not opened", "another line", "a permission prompt", "no dialog"])
def test_text_for_a_choice_goes_only_to_its_open_line(waiting, then):
    waiting.next = [then]
    assert "not sent" in answers.send("%9", answers.read_dialog(screen("choice1")), None, "Redis")
    assert [args[-1] for args, _ in waiting.sent] == ["4"]


@pytest.mark.parametrize("then", [made_up((" │ echo two > b.txt", " │ rm -rf b.txt")), screen("choice1"), screen("textq"), "$ ",
                                  screen("perm_borders"), screen("typing")],
                         ids=["next prompt", "a question", "no question", "a shell", "a flagged prompt", "a line being typed"])
def test_the_pane_is_read_once_more_right_before_the_key(permission, monkeypatch, then):
    """Between the reading of this session and the key the other sessions are read; the prompt can change meanwhile."""
    ask = live_ask(client())
    whole = live.live_sessions

    def and_then_it_changes(now=None):
        found = whole(now)
        permission.shown = then
        return found
    monkeypatch.setattr(live, "live_sessions", and_then_it_changes)
    late = client().post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], "key": "1"}, headers=HEADER)
    assert late.status_code == 409 and "another question" in late.json()["detail"] and permission.sent == []


@pytest.mark.parametrize(("held", "why"), [("copy", "copy mode"), ("sync", "synchronize-panes")])
def test_a_pane_that_takes_no_key_gets_none(waiting, held, why):
    waiting.size = f"310 50 0 {held}"
    assert client().get("/api/v2/sessions/live").json()["sessions"][0]["ask"]["mark"] == mark_now()  # the card stays as it is
    for body in ({"key": "1"}, {"text": "Redis"}):
        refused = client().post("/api/v2/sessions/s1/answer", json={"mark": mark_now(), **body}, headers=HEADER)
        assert refused.status_code == 409 and why in refused.json()["detail"] and waiting.sent == []


def test_a_text_with_control_characters_is_refused(waiting):
    refused = client().post("/api/v2/sessions/s1/answer", json={"mark": mark_now(), "text": "Redis\x1b[201~\r1"}, headers=HEADER)
    assert refused.status_code == 409 and "control characters" in refused.json()["detail"] and waiting.sent == []


def test_two_answers_at_the_same_moment_press_one_key(waiting, monkeypatch):
    second = []

    def and_another_comes(*args, data=None):
        if args[0] == "send-keys" and not second:
            second.append(None)
            second[0] = live.answer("s1", mark_now(), "2", None)
        return waiting(*args, data=data)
    monkeypatch.setattr(answers, "_tmux", and_another_comes)
    assert live.answer("s1", mark_now(), "1", None) == (200, "")
    assert second[0][0] == 409 and "just" in second[0][1] and [args[-1] for args, _ in waiting.sent] == ["1"]


# ---- TST-FB: keys reach a real pane ------------------------------------------------------------

STAND_IN = r"""
import os, sys, tty
out = open(sys.argv[1], "wb")
fd = sys.stdin.fileno()
tty.setraw(fd)
os.write(sys.stdout.fileno(), b"\x1b[?2004h")  # asks for bracketed paste, as Claude Code does
os.write(sys.stdout.fileno(), "  ❯ 3. Type something else\r\n\r\n  enter to submit · esc to cancel\r\n".encode())
while True:
    out.write(os.read(fd, 1024)); out.flush()
"""


@pytest.mark.skipif(not REQUIRED and not shutil.which("tmux"), reason="tmux is not installed")
def test_keys_and_pasted_text_reach_a_pane_whole(tmp_path, monkeypatch):
    monkeypatch.delenv("TMUX", raising=False)
    # A tmux server of its own, not the user's. In /tmp, because macOS allows about 104 characters for the path of a socket.
    folder = tempfile.mkdtemp(prefix="ww-tmux-", dir="/tmp")
    monkeypatch.setenv("TMUX_TMPDIR", folder)
    got, script = tmp_path / "got", tmp_path / "stand_in.py"
    script.write_text(STAND_IN)
    try:
        # -f: with the user's own ~/.tmux.conf, their sessions would be restored into this server.
        subprocess.run(["tmux", "-f", "/dev/null", "new-session", "-d", "-s", "t", f"{sys.executable} {script} {got}"], check=True)
        pane = subprocess.run(["tmux", "list-panes", "-t", "t", "-F", "#{pane_id}"], capture_output=True, text=True).stdout.strip()
        deadline = time.time() + 5
        while not got.exists() and time.time() < deadline:
            time.sleep(0.05)
        ask = {"kind": "choice", "answers": [{"key": "1", "label": "Red"}], "free": "3", "mark": "m"}
        assert answers.send(pane, ask, "1", None) == ""
        assert answers.send(pane, ask, None, 'Green, "light" $(echo hi)\nsecond line') == ""
        deadline = time.time() + 5
        while not got.read_bytes().endswith(b"\r") and time.time() < deadline:
            time.sleep(0.05)
        data = got.read_bytes()
        assert data.startswith(b"13\x1b[200~Green, \"light\" $(echo hi)") and b"second line\x1b[201~\r" in data
    finally:
        # By the path of its socket, and before the folder goes: without the folder tmux falls back to the user's server.
        subprocess.run(["tmux", "-S", f"{folder}/tmux-{os.getuid()}/default", "kill-server"], capture_output=True)
        shutil.rmtree(folder, ignore_errors=True)


@pytest.mark.skipif(not shutil.which("tmux"), reason="tmux is not installed")
def test_a_prompt_taller_than_a_real_pane_is_read_from_its_earlier_lines(tmp_path, tmux_folder, monkeypatch):
    """The captured text in a pane of a tmux server of its own; no Claude Code runs in it."""
    monkeypatch.delenv("TMUX", raising=False)
    monkeypatch.setenv("TMUX_TMPDIR", str(tmux_folder))
    text = tmp_path / "screen"
    text.write_text(screen("perm_tall_history").removesuffix("\n"), encoding="utf-8")

    def pane(before: str) -> str:
        return subprocess.run(["tmux", "-f", "/dev/null", "new-session", "-d", "-P", "-F", "#{pane_id}", "-x", "120", "-y", "40",
                               f"{before} cat {text}; sleep 60"], capture_output=True, text=True, check=True).stdout.strip()

    def reading(at: str, done) -> dict:
        deadline = time.time() + 5
        while not done(ask := answers.read(at, None)) and time.time() < deadline:
            time.sleep(0.05)
        return ask
    try:
        normal = pane("")
        ask = reading(normal, lambda a: a and not a["flag"])
        assert ask["flag"] is None and ask["command"] == prompt("perm_tall_history")["command"]
        subprocess.run(["tmux", "resize-window", "-t", normal, "-x", "100"], check=True)
        ask = reading(normal, lambda a: a and a["flag"])
        assert ask["flag"] and ask["answers"] == []
        # Fullscreen mode draws on the terminal's second screen: the lines above it belong to something else.
        full = pane(f"cat {text}; printf '\\033[?1049h\\033[H';")
        ask = reading(full, lambda a: a and a["flag"])
        assert ask["flag"] == answers.CUT and ask["question"] == "Do you want to proceed?"
    finally:
        subprocess.run(["tmux", "kill-server"], capture_output=True)


# ---- TST-FF: the prompt Claude Code suggests ---------------------------------------------------


def at_prompt(prompt_line: str) -> str:
    """The captured prompt screen, with another prompt line."""
    lines = screen("textq").splitlines()
    at = max(i for i, line in enumerate(lines) if line.strip() == "❯")
    return "\n".join(lines[:at] + [prompt_line] + lines[at + 1:])


def test_the_suggested_prompt_is_read_from_its_dim_text():
    # As Claude Code 2.1.348 draws it: the sign, a no-break space, then the suggestion dim.
    assert answers.suggestion(at_prompt("\x1b[39m❯\xa0\x1b[2mset up the SQLite database\x1b[0m")) == "set up the SQLite database"
    assert answers.suggestion(at_prompt("\x1b[39m❯\xa0abc")) is None  # typed, not suggested
    assert answers.suggestion(at_prompt("❯")) is None
    assert answers.suggestion(screen("choice1")) is None


def test_a_session_at_its_empty_prompt_takes_a_prompt_and_offers_the_suggestion(waiting, monkeypatch):
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    waiting.shown = at_prompt("\x1b[39m❯\xa0\x1b[2mrun the tests\x1b[0m")
    monkeypatch.setattr(live, "running", lambda now: ({"s1": {"status": "idle", "pid": 1, "tmux": "main", "pane": "%9"}}, True))
    ask = client().get("/api/v2/sessions/live").json()["sessions"][0]["ask"]
    assert ask["kind"] == "prompt" and ask["answers"] == [] and ask["free"] == "" and ask["suggestion"] == "run the tests"
    sent = client().post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], "text": "run the tests"}, headers=HEADER)
    assert sent.status_code == 200
    assert [args[0] for args, _ in waiting.sent] == ["load-buffer", "paste-buffer", "send-keys"]
    assert waiting.sent[0][1] == b"run the tests" and waiting.sent[2][0][-1] == "Enter"
