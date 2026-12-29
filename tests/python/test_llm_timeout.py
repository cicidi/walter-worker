"""TST-BA: how long a model may take is a setting, and training puts off a session whose model gave no answer."""
from __future__ import annotations

import json
import os
import time
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from ww import config, llm_queue, places, settings
from ww.analytics.db import get_db
from ww.cli import main
from ww.memory import capture, llm
from ww.memory.mem0_client import BriefClient, Mem0Client

LESSON = {"lessons": [{"memory": "Run the migration twice.", "topic": "migration"}]}
LONG = "please fix the login of the shop " * 30


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A home of its own with two recorded sessions, and a stand-in for `claude` that waits before it answers."""
    monkeypatch.setenv("HOME", str(tmp_path))
    places.make_folder()
    monkeypatch.setattr(config, "GLOBAL_DIR", tmp_path / ".ww")
    monkeypatch.setattr(config, "GLOBAL_CONFIG", tmp_path / ".ww/coworker.yaml")
    monkeypatch.setenv("WW_ANALYTICS_DB", str(tmp_path / "a.db"))
    program = tmp_path / "bin/claude"
    program.parent.mkdir()
    monkeypatch.setenv("PATH", f"{program.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(llm, "claude_cli", lambda: str(program))
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)

    asked = tmp_path / "asked"

    def answers_after(seconds: float) -> None:
        reply = json.dumps({"result": json.dumps(LESSON)})
        program.write_text(f"#!/bin/sh\ncat >> '{asked}'\n[ {seconds} = 0 ] || sleep {seconds} >/dev/null 2>&1\ncat <<'E'\n{reply}\nE\n")
        program.chmod(0o755)

    stored = []
    store = SimpleNamespace(search=lambda **kw: [], add=lambda **kw: stored.append(kw), close=lambda: None)
    monkeypatch.setattr(Mem0Client, "from_config", lambda **kw: store)
    for name in ("search", "add"):
        monkeypatch.setattr(BriefClient, name, lambda self, _name=name, **kw: getattr(store, _name)(**kw), raising=False)

    conn = get_db()
    for n, sid in enumerate(("s1", "s2")):
        conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES (?, 'claude-code', 'shop', ?, ?)",
                     (sid, str(tmp_path / "shop"), f"2026-12-0{n + 1}"))
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?, 1, 'user', ?, '2026-12-01')", (sid, f"{sid} {LONG}"))
    conn.commit()
    conn.close()
    answers_after(0)
    return SimpleNamespace(answers_after=answers_after, stored=stored,
                           asked=lambda: asked.read_text() if asked.exists() else "",
                           queued=lambda: {p.stem: json.loads(p.read_text()) for p in llm_queue.queue_dir().glob("*.json")})


def train(*args) -> str:
    done = CliRunner().invoke(main, ["memory", "train", *args])
    assert done.exit_code == 0, done.output
    return " ".join(done.output.split())


def test_the_client_waits_as_long_as_the_setting_says(machine):
    assert llm.LLMClient()._timeout == 120
    machine.answers_after(2)
    settings.set_user("llm.timeout", 1)
    began = time.monotonic()
    with pytest.raises(llm.ModelUnavailable) as gone:
        llm.LLMClient(max_retries=1).chat([{"role": "user", "content": "x"}])
    assert type(gone.value.__cause__).__name__ == "TimeoutExpired" and time.monotonic() - began < 10
    settings.set_user("llm.timeout", 20)
    assert json.loads(llm.LLMClient(max_retries=1).chat([{"role": "user", "content": "x"}]).content) == LESSON


def test_the_summary_and_the_handoff_wait_that_long_too(machine, monkeypatch, tmp_path):
    from ww import handoff
    from ww.analytics import outcome

    settings.set_user("llm.timeout", 300)
    waited = []

    def chat(self, *a, **kw):
        waited.append(self._timeout)
        raise llm.ModelUnavailable("no")

    monkeypatch.setattr(llm.LLMClient, "chat", chat)
    talk = tmp_path / "t.jsonl"
    talk.write_text(json.dumps({"type": "user", "message": {"content": "fix it"}}))
    for ask in (lambda: outcome.generate("s1"),
                lambda: handoff._summary("f", [{"path": "/x", "checkout": "/", "transcript": str(talk)}], "s1", str(talk), None)):
        with pytest.raises(llm.ModelUnavailable):
            ask()
    assert waited == [300, 300]


@pytest.mark.parametrize("timeout, limit", [(30, 600), (120, 600), (300, 1140)])
def test_a_capture_has_time_for_all_three_tries(machine, timeout, limit):
    """At the limit a capture ends with an error and is not queued, so a longer wait would have lost the session."""
    settings.set_user("llm.timeout", timeout)
    assert capture.run_limit() == limit > 3 * timeout + 3


def test_training_queues_a_session_the_model_gave_no_answer_for(machine):
    machine.answers_after(5)
    settings.set_user("llm.timeout", 1)
    said = train("--limit", "1")
    assert "1 session waits for the model" in said and "error" not in said
    job = machine.queued()["capture-s1"]
    assert (job["kind"], job["attempts"], job["payload"]["session_id"]) == ("capture", 0, "s1")

    # Haiku answers again: the next session start or end takes the notes, from the text the database holds.
    machine.answers_after(0)
    assert [line.split()[2:] for line in llm_queue.retry()] == [["done", "capture-s1"]]
    assert machine.queued() == {} and [(note["run_id"], note["memory"]) for note in machine.stored] == [("s1", "Run the migration twice.")]
    assert "s1 please fix the login" in machine.asked()


def test_a_session_that_waits_is_neither_queued_twice_nor_trained(machine):
    waiting = {"session_id": "s1", "transcript_path": "/the/capture/of/its/end.jsonl", "cwd": ""}
    llm_queue.put("capture", "s1", waiting)
    assert "1 sessions" in train()
    assert "s1 please" not in machine.asked() and "s2 please" in machine.asked()
    assert {name: job["payload"] for name, job in machine.queued().items()} == {"capture-s1": waiting}


def test_a_session_that_always_takes_too_long_is_dropped_in_the_end(machine, monkeypatch):
    machine.answers_after(5)
    settings.set_user("llm.timeout", 1)
    train("--limit", "1")
    for day, left in ((1, 1), (2, 1), (3, 0)):
        monkeypatch.setattr(llm_queue, "_today", lambda: f"2026-12-0{day}")
        lines = llm_queue.retry()
        assert llm_queue.count() == left
    assert "dropped capture-s1 after 3 failed attempts" in lines[0]


def test_with_capture_switched_off_nothing_is_left_for_the_queue(machine):
    """The queue drops a capture then, so the run says that the session is lost."""
    machine.answers_after(5)
    settings.set_user("llm.timeout", 1)
    settings.set_user("memory.capture", False)
    said = train("--limit", "1")
    assert machine.queued() == {} and "1 errors" in said and "waits" not in said


def test_a_session_that_is_gone_from_the_database_is_a_failure(machine):
    llm_queue.put("capture", "gone", {"session_id": "gone", "transcript_path": "", "cwd": ""})
    llm_queue.retry()
    assert machine.queued()["capture-gone"]["attempts"] == 1 and machine.asked() == ""
