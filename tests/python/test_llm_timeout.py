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
SESSIONS = ("s1", "s2", "s3", "s4", "s5")
LONG = "please fix the login of the shop " * 30


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A home of its own with five recorded sessions, and a stand-in for `claude` that waits before it answers."""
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
    for n, sid in enumerate(SESSIONS):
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
    assert type(gone.value.__cause__).__name__ == "TimeoutError" and time.monotonic() - began < 10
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
def test_a_capture_has_time_for_all_three_tries(machine, monkeypatch, timeout, limit):
    """At the limit a capture ends with an error and is not queued, so a longer wait would have lost the session."""
    settings.set_user("llm.timeout", timeout)
    assert capture.run_limit() == limit > 3 * timeout + 3
    alarms = []
    monkeypatch.setattr(capture.signal, "alarm", alarms.append)
    capture.capture_session("s1", "")
    assert alarms == [limit, 0]


def test_training_queues_a_session_the_model_gave_no_answer_for(machine):
    machine.answers_after(5)
    settings.set_user("llm.timeout", 1)
    said = train("--limit", "1")
    assert "1 session waits in the queue" in said and "error" not in said and "stopped" not in said
    job = machine.queued()["capture-s1"]
    assert (job["kind"], job["attempts"]) == ("capture", 0)
    assert job["payload"] == {"session_id": "s1", "transcript_path": "", "project": "shop"}

    # Haiku answers again: the next session start or end takes the notes, from the text the database holds.
    machine.answers_after(0)
    assert [line.split()[2:] for line in llm_queue.retry()] == [["done", "capture-s1"]]
    assert machine.queued() == {} and [(note["run_id"], note["memory"]) for note in machine.stored] == [("s1", "Run the migration twice.")]
    assert machine.stored[0]["metadata"]["project"] == "shop", "as training itself stores it"
    assert "s1 please fix the login" in machine.asked()


def test_a_session_that_waits_is_neither_queued_twice_nor_trained(machine):
    waiting = {"session_id": "s1", "transcript_path": "/the/capture/of/its/end.jsonl", "cwd": ""}
    llm_queue.put("capture", "s1", waiting)
    said = train("--limit", "1")
    assert "1 session waits in the queue" in said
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


def test_when_every_session_waits_a_second_run_says_so(machine):
    for sid in SESSIONS:
        llm_queue.put("capture", sid, {"session_id": sid, "transcript_path": "", "project": "shop"})
    said = train()
    assert "0 sessions" in said and "5 sessions wait in the queue" in said and machine.asked() == ""


def test_with_capture_switched_off_a_session_is_not_queued_and_the_person_is_told(machine, caplog):
    """The queue drops a capture then, so the session is not trained, and the run says so and why."""
    machine.answers_after(5)
    settings.set_user("llm.timeout", 1)
    settings.set_user("memory.capture", False)
    said = train("--limit", "1")
    assert machine.queued() == {} and "waits in the queue;" not in said
    assert "s1 was not trained: the model gave no answer, and with memory.capture off no session waits in the queue" in said
    assert "no answer within 1 second" in caplog.text
    assert "summarizing" not in caplog.text and "system-prompt" not in caplog.text, "the command holds the whole system prompt"


def test_with_capture_switched_off_a_session_that_waits_is_trained(machine):
    """The queue is going to drop it."""
    settings.set_user("memory.capture", False)
    llm_queue.put("capture", "s1", {"session_id": "s1", "transcript_path": "", "project": "shop"})
    train("--limit", "1")
    assert [note["run_id"] for note in machine.stored] == ["s1"]


def test_a_session_a_cloud_model_could_have_taken_is_not_queued(machine, monkeypatch):
    """As at the end of a session: with a cloud model allowed, no text waits here to be sent later."""
    monkeypatch.setattr(llm.LLMClient, "_build_provider_list", lambda self: [{"provider": "claude"}, {"provider": "deepseek"}])

    def down(self, *a):
        raise TimeoutError("down")

    monkeypatch.setattr(llm.LLMClient, "_call_provider", down)
    said = train("--limit", "1")
    assert machine.queued() == {} and "s1 was not trained: the model gave no answer, and with a cloud model allowed no" in said


@pytest.mark.parametrize("kept, queued", [(True, 3), (False, 0)])
def test_training_stops_when_the_model_is_away(machine, kept, queued):
    """Hundreds of sessions were each tried for minutes, and each put into the queue."""
    machine.answers_after(5)
    settings.set_user("llm.timeout", 1)
    settings.set_user("memory.capture", kept)
    said = train()
    assert len(machine.queued()) == queued
    assert "3 sessions, 0 lessons" in said and "no answer for 3 sessions in a row, so training stopped" in said


def test_a_model_that_answers_in_between_is_not_away(machine, monkeypatch):
    chat, turns = llm.LLMClient._call_claude_cli, iter((0, 0, 1, 0, 0))

    def sometimes(self, *a):
        if next(turns):
            return chat(self, *a)
        raise TimeoutError("slow")

    monkeypatch.setattr(llm.LLMClient, "_call_claude_cli", sometimes)
    said = train()
    assert "stopped" not in said and len(machine.queued()) == 4


def test_another_fault_in_between_is_no_silence(machine, monkeypatch):
    """The model answered then; storing its answer failed."""
    turns = iter((0, 0, 1, 0, 0))

    def extract(*a, **kw):
        raise RuntimeError("store") if next(turns) else llm.ModelUnavailable("no", retry_later=True)

    monkeypatch.setattr("ww.memory.engine.extract_and_store", extract)
    said = train()
    assert "stopped" not in said and len(machine.queued()) == 4 and "1 error" in said


def test_a_run_of_the_queue_starts_no_job_after_its_time(machine, monkeypatch):
    """The hook of a session's end runs it; a training run can leave hundreds of jobs."""
    now = [1000.0]
    monkeypatch.setattr(llm_queue.time, "monotonic", lambda: now[0])
    done = []

    def slow(payload):
        done.append(payload["session_id"])
        now[0] += llm_queue.RUN_SECONDS / 2

    monkeypatch.setitem(llm_queue.HANDLERS, "capture", slow)
    for sid in SESSIONS:
        llm_queue.put("capture", sid, {"session_id": sid})
    assert len(llm_queue.retry()) == 2 and llm_queue.count() == 3
    assert len(llm_queue.retry()) == 2 and len(llm_queue.retry()) == 1 and sorted(done) == list(SESSIONS)


@pytest.mark.parametrize("timeout, waits", [(60, 60), (120, 120), (3600, 300)])
def test_a_request_of_the_dashboard_is_not_held_for_an_hour(machine, monkeypatch, timeout, waits):
    from fastapi.testclient import TestClient

    from ww.dashboard.app import app

    settings.set_user("llm.timeout", timeout)
    waited = []

    def chat(self, *a, **kw):
        waited.append(self._timeout)
        raise llm.ModelUnavailable("no")

    monkeypatch.setattr(llm.LLMClient, "chat", chat)
    answer = TestClient(app, base_url="http://localhost").post("/api/sessions/s1/summary", headers={"X-Coworker-Dashboard": "1"})
    assert answer.status_code == 503 and waited == [waits]


def test_a_session_that_is_gone_from_the_database_is_a_failure(machine):
    llm_queue.put("capture", "gone", {"session_id": "gone", "transcript_path": "", "cwd": ""})
    llm_queue.retry()
    assert machine.queued()["capture-gone"]["attempts"] == 1 and machine.asked() == ""
