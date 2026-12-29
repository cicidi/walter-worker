"""Sessions of OpenCode on the Live page (cicidi/walter-worker#273).

The requests under fixtures/live_opencode were recorded on 2026-12-28 from OpenCode 1.19.5 on Linux, with a stand-in for
the model that made each call. Their folder names were replaced. The record of a session is what the plugin's script
writes; tests/hooks/opencode-live.bats has the plugin itself.
"""

import os
import subprocess
import time
from pathlib import Path

import pytest

from ww.dashboard import live

SID = "ses_d40185078ffeXaiLWT8dR1JDZp"


class Machine:
    """A home folder with sessions of OpenCode. This test's process stands in for OpenCode: it runs."""

    def __init__(self, home: Path):
        self.home = home
        self.started = subprocess.run(["ps", "-o", "lstart=", "-p", str(os.getpid())], capture_output=True, text=True,
                                      env={**os.environ, "LC_ALL": "C"}).stdout.strip()

    def session(self, sid: str = SID, state: str = "waiting", process: str | None = None, **fields) -> None:
        now = int(time.time())
        record = {"state": state, "since": now - 60, "last": now - 60, "tmux": "oc", "cwd": "/home/me/project/app",
                  "tool": "bash", "detail": "what it is for", "prompt": "fix it", "reply": "", "ready": "", "agent": "opencode", **fields}
        path = self.home / ".ww" / "analytics" / "live" / sid
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"{k}={v}\n" for k, v in record.items()))
        file = self.home / ".ww" / "analytics" / "sessions" / sid / "process"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text((process or f"{os.getpid()} {self.started}") + "\n")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
    (tmp_path / ".ww").mkdir()
    (tmp_path / ".ww" / ".walter-worker").touch()
    monkeypatch.setattr(live, "running", lambda now: ({}, True))  # Claude Code runs nothing
    return Machine(tmp_path)


def shown(sid: str = SID) -> dict:
    return next(s for s in live.live_sessions()["sessions"] if s["id"] == sid)


# ---- the card (IMPL-EL) --------------------------------------------------------------------------

def test_the_card_shows_what_the_record_holds(machine):
    machine.session(state="working")
    card = shown()
    assert {k: card[k] for k in ("agent", "state", "prompt", "tool", "detail", "cwd", "tmux", "ask")} == {
        "agent": "opencode", "state": "working", "prompt": "fix it", "tool": "bash", "detail": "what it is for",
        "cwd": "/home/me/project/app", "tmux": "oc", "ask": None}
    machine.session(state="waiting", tool="question", detail="Which way?")
    assert shown()["question"] == "Which way?" and shown()["ask"]["answers"] == [] and shown()["ask"]["flag"]
    machine.session(state="idle", tool="", question="Shall I go on?", reply="Shall I go on?")
    assert shown()["state"] == "waiting" and shown()["ask"]["question"] == "Shall I go on?" and shown()["ask"]["free"] is None
    machine.session(state="idle", tool="", reply="Done.")
    assert shown()["state"] == "idle" and shown()["reply"] == "Done." and shown()["ask"] is None


@pytest.mark.parametrize("state", ["working", "waiting", "idle"])
def test_a_session_whose_process_is_gone_has_ended(machine, state):
    ended = subprocess.Popen(["true"])
    ended.wait()
    machine.session("ses_gone", state=state, process=f"{ended.pid} {machine.started}")
    machine.session("ses_later", state=state, process=f"{os.getpid()} Mon Jan  1 00:00:00 2024")  # the number belongs to another one now
    machine.session(state=state)
    assert (shown("ses_gone")["state"], shown("ses_later")["state"]) == ("ended", "ended")
    assert shown()["state"] == state


def test_the_importer_passes_the_folder_over(machine, monkeypatch):
    from ww.analytics import auto_import

    machine.session()
    sessions = machine.home / ".ww" / "analytics" / "sessions"
    (sessions / SID / "messages.jsonl").write_text('{"content": "x"}\n')  # it would count with this, were there a session.yaml
    for name, value in {"SESSIONS": sessions, "CLAUDE_PROJECTS": machine.home / "none", "OPCODE_DB": machine.home / "none.db"}.items():
        monkeypatch.setattr(auto_import, name, value)
    monkeypatch.setattr(auto_import, "get_db", lambda: live.queries_v2.get_db())
    stats = auto_import.run_once()
    assert stats["claude_hooks"] == 0 and stats["skipped"] == 0
