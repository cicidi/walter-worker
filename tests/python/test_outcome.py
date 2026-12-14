"""The outcome summary of a session (analytics-dashboard DSGN-G, DSGN-H, DSGN-L)."""

from __future__ import annotations

import json
import threading
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from coworker.analytics import knowledge, outcome
from coworker.analytics.db import get_db
from coworker.dashboard.app import app

HEADER = {"X-Coworker-Dashboard": "1"}
GOOD = {"outcome": "Fixed the cart.", "offers": [{"name": "Cart check", "question": "Keep it as a skill?"}]}


class Model:
    def __init__(self, reply):
        self.reply, self.asked = reply, None

    def chat(self, messages, **_):
        self.asked = messages
        if isinstance(self.reply, Exception):
            raise self.reply
        content = self.reply if isinstance(self.reply, str) else json.dumps(self.reply)
        return SimpleNamespace(content=content, model="deepseek-test")


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("COWORKER_ANALYTICS_DB", str(tmp_path / "a.db"))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    conn = get_db()
    conn.executemany("INSERT INTO sessions (id, ide, created_at) VALUES (?, 'claude-code', '2026-12-01')", [("s1",), ("empty",)])
    conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('s1', ?, ?, ?, '2026-12-01')", [
        (1, "user", "The cart is broken.\nFix it, the key is sk-abcdefghijklmnopqrstuv"),
        (2, "assistant", "Found the fault. It was in the total."),
        (3, "user", "<task-notification>\nnoise"),
        (4, "user", "This session is being continued from a previous conversation. noise"),
        (5, "user", "<command-name>/model</command-name>\n<command-args></command-args>"),
        (6, "user", "<command-message>loop</command-message>\n<command-name>/loop</command-name>\n<command-args>check it</command-args>"),
        (7, "user", '<pasted_content id="1">a log</pasted_content>'),
    ])
    conn.commit()
    conn.close()


def test_a_database_from_before_the_summary_gets_its_columns(tmp_path):
    get_db(tmp_path / "old.db").close()
    conn = get_db(tmp_path / "old.db")
    for name in ("outcome", "offers", "outcome_model", "outcome_at"):
        conn.execute(f"ALTER TABLE session_summaries DROP COLUMN {name}")
    conn.commit()
    conn.close()
    conn = get_db(tmp_path / "old.db")
    assert conn.execute("SELECT outcome, offers, outcome_model, outcome_at FROM session_summaries").fetchall() == []
    conn.close()


@pytest.mark.parametrize("text, first", [
    ("修好了。接着测试", "修好了。"), ("Done in v1.2 today. More", "Done in v1.2 today."), ("Is it? Yes", "Is it?"),
    ("## Result\nbody", "## Result"), ("\n no mark at all ", "no mark at all"), ("", "")])
def test_the_first_sentence_of_a_reply(text, first):
    assert outcome.first_sentence(text) == first


def test_the_model_reads_every_prompt_whole_and_one_sentence_of_each_reply(db):
    model = Model(GOOD)
    outcome.generate("s1", model)
    sent = model.asked[1]["content"]
    assert "Fix it" in sent and "Found the fault." in sent
    assert "total" not in sent and "noise" not in sent and "/model" not in sent
    assert "[user] /loop check it" in sent and "[user] a log" in sent
    assert "sk-abc" not in sent  # a key never leaves the machine


def test_the_outcome_and_the_older_summary_live_in_one_row(db):
    knowledge.write_summary("s1", {"efficiency_tip": "tip"})
    made = outcome.generate("s1", Model(GOOD))
    assert made["outcome"] == "Fixed the cart." and made["model"] == "deepseek-test" and made["at"]
    assert made["offers"] == GOOD["offers"]
    knowledge.write_summary("s1", {"efficiency_tip": "newer"})
    assert outcome.read("s1") == made
    conn = get_db()
    assert conn.execute("SELECT efficiency_tip FROM session_summaries").fetchone()[0] == "newer"
    conn.close()


def test_a_new_one_replaces_the_old_with_its_offers(db):
    outcome.generate("s1", Model(GOOD))
    assert outcome.generate("s1", Model({"outcome": "Second.", "offers": ["bad", {"name": "x"}]}))["offers"] == []
    assert outcome.read("s1")["outcome"] == "Second."


@pytest.mark.parametrize("reply", [TimeoutError(), "no json", {"outcome": " "}, {"outcome": ["x"]}])
def test_a_failure_leaves_the_stored_summary(db, monkeypatch, reply):
    before = outcome.generate("s1", Model(GOOD))
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    monkeypatch.setattr("coworker.memory.llm.LLMClient", lambda **_: Model(reply))
    assert TestClient(app).post("/api/sessions/s1/summary", headers=HEADER).status_code == 502
    assert outcome.read("s1") == before


def test_the_answers_of_the_endpoint(db):
    web = TestClient(app)
    assert web.get("/api/sessions/s1/summary").json() is None
    assert web.post("/api/sessions/s1/summary").status_code == 403
    for sid in ("nobody", "empty"):
        assert web.post(f"/api/sessions/{sid}/summary", headers=HEADER).status_code == 404
    r = web.post("/api/sessions/s1/summary", headers=HEADER)
    assert r.status_code == 503 and "DEEPSEEK_API_KEY" in r.json()["detail"]


def test_a_second_press_is_refused_while_the_first_runs(db):
    started, go_on = threading.Event(), threading.Event()

    class Slow(Model):
        def chat(self, *a, **k):
            started.set()
            go_on.wait(5)
            return super().chat(*a, **k)

    first = threading.Thread(target=outcome.generate, args=("s1", Slow(GOOD)))
    first.start()
    assert started.wait(5)
    assert TestClient(app).post("/api/sessions/s1/summary", headers=HEADER).status_code == 409
    go_on.set()
    first.join()
    assert outcome.read("s1")["outcome"] == "Fixed the cart."


def test_only_deepseek_is_asked(monkeypatch):
    from coworker.memory.llm import LLMClient

    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    names = [p["provider"] for p in LLMClient(fallback=False)._build_provider_list()]
    assert names == ["deepseek"] and len(LLMClient()._build_provider_list()) == 2
