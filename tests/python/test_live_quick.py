"""What the prompt hook asks of the running sessions, and walter-worker's own model calls, which are no sessions
(walter-worker-swarm TST-AX, web-dashboard TST-HN)."""
from __future__ import annotations

import json
import os
import time

import pytest

from ww import places
from ww.dashboard import live


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """Claude Code's own files of its processes. No program may be started."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("WW_ANALYTICS_DB", str(tmp_path / "a.db"))
    folder = tmp_path / ".claude" / "sessions"
    folder.mkdir(parents=True)
    places.mkdir(live.live_dir())
    ran = []
    monkeypatch.setattr(live, "_run", lambda *command: ran.append(command[0]) or "")

    def runs(sid, pid=None, cwd="/work/app", **fields):
        pid = pid or os.getpid()
        (folder / f"{sid}.json").write_text(json.dumps(
            {"pid": pid, "sessionId": sid, "cwd": str(cwd), "status": "idle", "startedAt": time.time() * 1000, "name": sid, **fields}))
    runs.ran = ran
    return runs


def _quick():
    return {s["id"]: s for s in live.live_sessions(quick=True)["sessions"] if s["state"] != "ended"}


def test_quick_reads_files_and_starts_no_program(machine):
    machine("one", status="busy")
    machine("two")
    machine("gone", pid=2 ** 22 + 1)
    found = _quick()
    assert set(found) == {"one", "two"} and found["one"]["state"] == "working" and found["two"]["name"] == "two"
    assert machine.ran == []


def test_a_file_that_is_being_written_costs_only_itself(machine, tmp_path):
    machine("one")
    (tmp_path / ".claude" / "sessions" / "half.json").write_text('{"pid": 1, "sess')
    (tmp_path / ".claude" / "sessions" / "odd.json").write_text("[]")
    assert set(_quick()) == {"one"}


def test_quick_asks_ps_only_when_a_teammate_may_run(machine, monkeypatch):
    machine("one")
    (live.live_dir() / "mate").write_text(f"state=idle\nlast={int(time.time())}\n")
    monkeypatch.setattr(live, "_member", lambda sid: ("team", "impl-1", time.time()) if sid == "mate" else None)
    _quick()
    assert machine.ran == ["ps"]


def test_without_the_files_claude_is_asked(machine, tmp_path, monkeypatch):
    (tmp_path / ".claude" / "sessions").rmdir()
    monkeypatch.setattr(live, "_ask_claude", lambda: {"one": {"sessionId": "one", "pid": 1, "status": "idle", "cwd": "/work"}})
    assert set(_quick()) == {"one"}


def test_own_model_calls_are_no_sessions(machine, monkeypatch):
    machine("mine")
    machine("own-call", cwd=places.model_calls(), status="busy")
    assert set(_quick()) == {"mine"}

    entries = [{"sessionId": "mine", "pid": 1, "status": "idle", "cwd": "/work"},
               {"sessionId": "own-call", "pid": 2, "status": "busy", "cwd": str(places.model_calls())}]
    monkeypatch.setattr(live, "_claude", lambda: "claude")
    monkeypatch.setattr(live, "_run", lambda *command: json.dumps(entries) if command[0] == "claude" else "")
    assert set(live._ask_claude()) == {"mine"}


def test_the_model_is_called_from_that_folder(tmp_path, monkeypatch):
    from ww.memory import llm

    monkeypatch.setenv("HOME", str(tmp_path))
    seen = []

    class Done:
        returncode, stdout, stderr = 0, '{"result": "ok"}', ""

    monkeypatch.setattr(llm.subprocess, "run", lambda cmd, **kw: seen.append(kw["cwd"]) or Done)
    client = llm.LLMClient.__new__(llm.LLMClient)
    client._max_retries, client._timeout = 1, 5
    client._call_claude_cli({"model": "haiku"}, [{"role": "user", "content": "x"}], None)
    assert seen == [places.model_calls()] and seen[0].is_dir()
