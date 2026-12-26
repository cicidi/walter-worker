"""Answering a waiting session from the Live page (analytics-dashboard TST-EW to TST-FB).

The screens under fixtures/live_answers were captured from Claude Code 2.1.348
in a tmux pane on 2026-12-16; the folder in them was renamed.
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

from coworker.dashboard import answers, live
from coworker.dashboard import app as dashboard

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


def test_a_permission_prompt_leaves_its_command_out():
    ask = answers.read_dialog(screen("perm"))
    assert ask["kind"] == "permission"
    assert ask["question"] == "Bash command · Create probe-two.txt and print the token line · Do you want to proceed?"
    assert [a["key"] for a in ask["answers"]] == ["1", "2", "3", "4"] and ask["answers"][3]["label"] == "No"
    assert ask["free"] == "4"  # "No", then what Claude should do instead
    assert "SECRET_TOKEN" not in repr(ask)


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
    """Stands in for tmux: shows one screen and keeps what is sent."""

    def __init__(self, shown: str):
        self.shown, self.sent = shown, []

    def __call__(self, *args, data=None):
        if args[0] == "capture-pane":
            return subprocess.CompletedProcess(args, 0, self.shown.encode(), b"")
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


def mark_now() -> str:
    return answers.read_dialog(screen("choice1"))["mark"]


def test_only_a_request_from_this_machine_may_send(waiting, monkeypatch):
    monkeypatch.delenv("COWORKER_DASHBOARD_PASSWORD", raising=False)
    body = client().get("/api/v2/sessions/live").json()
    assert body["can_send"] is True
    assert body["sessions"][0]["ask"]["question"] == "Which database should the demo use?"
    assert client(peer="::1").get("/api/v2/sessions/live", headers={"Host": "[::1]:8099"}).json()["can_send"] is True
    assert client().get("/api/v2/sessions/live", headers={"X-Forwarded-For": "10.0.0.5"}).json()["can_send"] is False
    monkeypatch.setenv("COWORKER_DASHBOARD_PASSWORD", "pw")  # another machine comes in with the password
    auth = ("coworker", "pw")
    assert client(host="192.168.1.20", peer="192.168.1.30").get("/api/v2/sessions/live", auth=auth).json()["can_send"] is False
    assert client(host="evil.example", peer="127.0.0.1").get("/api/v2/sessions/live", auth=auth).json()["can_send"] is False


def test_the_answer_route_refuses_what_it_must(waiting, monkeypatch):
    monkeypatch.delenv("COWORKER_DASHBOARD_PASSWORD", raising=False)
    good = {"mark": mark_now(), "key": "2"}
    assert client().post("/api/v2/sessions/s1/answer", json=good).status_code == 403  # no header
    monkeypatch.setenv("COWORKER_DASHBOARD_PASSWORD", "pw")
    far = client(host="192.168.1.20", peer="192.168.1.30").post("/api/v2/sessions/s1/answer", json=good, headers=HEADER, auth=("coworker", "pw"))
    assert far.status_code == 403
    monkeypatch.delenv("COWORKER_DASHBOARD_PASSWORD")
    here = client()
    assert here.post("/api/v2/sessions/s1/answer", json={**good, "mark": "old"}, headers=HEADER).status_code == 409
    assert here.post("/api/v2/sessions/s1/answer", json={"mark": good["mark"], "text": "x" * 2001}, headers=HEADER).status_code == 422
    assert here.post("/api/v2/sessions/s1/answer", json={"mark": good["mark"]}, headers=HEADER).status_code == 422
    assert here.post("/api/v2/sessions/s1/answer", json={**good, "key": "9"}, headers=HEADER).status_code == 409
    assert here.post("/api/v2/sessions/nope/answer", json=good, headers=HEADER).status_code == 409
    assert waiting.sent == []  # nothing reached a pane


def test_each_kind_of_answer_presses_its_keys(waiting, monkeypatch, caplog):
    monkeypatch.delenv("COWORKER_DASHBOARD_PASSWORD", raising=False)
    here = client()
    caplog.set_level("INFO")
    assert here.post("/api/v2/sessions/s1/answer", json={"mark": mark_now(), "key": "2"}, headers=HEADER).json() == {"sent": True}
    assert waiting.sent == [(("send-keys", "-t", "%9", "-l", "2"), None)]
    waiting.sent.clear()
    secret = 'Use "Redis" $(rm -rf x)\nand say why'
    assert here.post("/api/v2/sessions/s1/answer", json={"mark": mark_now(), "text": secret}, headers=HEADER).status_code == 200
    kinds = [args[0] for args, _ in waiting.sent]
    assert kinds == ["send-keys", "load-buffer", "paste-buffer", "send-keys"]
    assert waiting.sent[0][0][-1] == "4" and waiting.sent[1][1] == secret.encode()  # "Type something else", then the text
    assert "-p" in waiting.sent[2][0] and waiting.sent[3][0][-1] == "Enter"
    assert secret not in caplog.text and "rm -rf" not in caplog.text and "answer to session s1: text, sent" in caplog.text


def test_a_text_question_is_answered_at_the_prompt(waiting, monkeypatch):
    monkeypatch.delenv("COWORKER_DASHBOARD_PASSWORD", raising=False)
    waiting.shown = screen("textq")
    record = {"sessions": [{"id": "s1", "state": "waiting", "question": None}]}
    ask = answers.read("%9", "Which option do you want? A. Keep the cache (recommended) B. Drop the cache. Reply with A or B.")
    record["sessions"][0]["ask"] = ask
    monkeypatch.setattr(live, "live_sessions", lambda now=None: record)
    assert ask["kind"] == "text" and [a["key"] for a in ask["answers"]] == ["A", "B"]
    assert client().post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], "key": "B"}, headers=HEADER).status_code == 200
    assert [args for args, _ in waiting.sent] == [("send-keys", "-t", "%9", "-l", "B"), ("send-keys", "-t", "%9", "Enter")]


# ---- TST-FB: keys reach a real pane ------------------------------------------------------------

STAND_IN = r"""
import os, sys, tty
out = open(sys.argv[1], "wb")
fd = sys.stdin.fileno()
tty.setraw(fd)
os.write(sys.stdout.fileno(), b"\x1b[?2004h")  # asks for bracketed paste, as Claude Code does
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
    monkeypatch.delenv("COWORKER_DASHBOARD_PASSWORD", raising=False)
    waiting.shown = at_prompt("\x1b[39m❯\xa0\x1b[2mrun the tests\x1b[0m")
    monkeypatch.setattr(live, "running", lambda now: ({"s1": {"status": "idle", "pid": 1, "tmux": "main", "pane": "%9"}}, True))
    ask = client().get("/api/v2/sessions/live").json()["sessions"][0]["ask"]
    assert ask["kind"] == "prompt" and ask["answers"] == [] and ask["free"] == "" and ask["suggestion"] == "run the tests"
    sent = client().post("/api/v2/sessions/s1/answer", json={"mark": ask["mark"], "text": "run the tests"}, headers=HEADER)
    assert sent.status_code == 200
    assert [args[0] for args, _ in waiting.sent] == ["load-buffer", "paste-buffer", "send-keys"]
    assert waiting.sent[0][1] == b"run the tests" and waiting.sent[2][0][-1] == "Enter"
