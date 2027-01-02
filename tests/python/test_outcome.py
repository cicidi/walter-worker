"""The outcome summary of a session (analytics-dashboard DSGN-G, DSGN-H, DSGN-L)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ww import llm_queue, places, settings
from ww.analytics import knowledge, outcome
from ww.analytics.db import get_db
from ww.dashboard.app import app

HEADER = {"X-Coworker-Dashboard": "1"}
GOOD = {"outcome": "Fixed the cart.", "offers": [{"name": "Cart check", "question": "Keep it as a skill?", "method": "Adds up the cart twice."}]}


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
    monkeypatch.setenv("WW_ANALYTICS_DB", str(tmp_path / "a.db"))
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
    for name in ("outcome", "offers", "outcome_model", "outcome_at", "outcome_input_hash"):
        conn.execute(f"ALTER TABLE session_summaries DROP COLUMN {name}")
    conn.commit()
    conn.close()
    conn = get_db(tmp_path / "old.db")
    assert conn.execute("SELECT outcome, offers, outcome_model, outcome_at, outcome_input_hash FROM session_summaries").fetchall() == []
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
    assert made["offers"] == [{**GOOD["offers"][0], "state": None}]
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
    monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr("ww.memory.llm.LLMClient", lambda **_: Model(reply))
    assert TestClient(app).post("/api/sessions/s1/summary", headers=HEADER).status_code == 502
    assert outcome.read("s1") == before


def test_the_answers_of_the_endpoint(db):
    web = TestClient(app)
    assert web.get("/api/sessions/s1/summary").json() is None
    assert web.post("/api/sessions/s1/summary").status_code == 403
    for sid in ("nobody", "empty"):
        assert web.post(f"/api/sessions/{sid}/summary", headers=HEADER).status_code == 404
    r = web.post("/api/sessions/s1/summary", headers=HEADER)
    assert r.status_code == 503 and "model is not available" in r.json()["detail"]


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


@pytest.mark.parametrize("previously_saved", [False, True])
def test_regenerate_resolves_a_concurrent_save_when_both_snapshots_are_stale(db, tmp_path, monkeypatch, previously_saved):
    transcript = tmp_path / "rollout.jsonl"
    transcript.touch()
    earlier_started, save_earlier = threading.Event(), threading.Event()

    def import_prompt(seq, content):
        with closing(get_db()) as conn, conn:
            conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) "
                         "VALUES ('s1', ?, 'user', ?, '2026-12-02')", (seq, content))

    class Earlier(Model):
        def chat(self, messages, **kwargs):
            assert "Check refunds" not in messages[-1]["content"]
            earlier_started.set()
            assert save_earlier.wait(5)
            return super().chat(messages, **kwargs)

    class Regenerate(Model):
        def chat(self, messages, **kwargs):
            assert "Check refunds" in messages[-1]["content"]
            assert "Check shipping" not in messages[-1]["content"]
            save_earlier.set()
            earlier.result(timeout=5)
            import_prompt(9, "Check shipping")
            return super().chat(messages, **kwargs)

    monkeypatch.setattr("ww.memory.llm.model_available", lambda: True)
    monkeypatch.setattr("ww.memory.llm.LLMClient", lambda **_: Regenerate({"outcome": "Checked refunds."}))
    url = "/api/sessions/s1/summary"
    if previously_saved:
        outcome.generate("s1", Model({"outcome": "Original summary."}))
    with ThreadPoolExecutor() as pool:
        # Represent a separate process without sharing the web server's in-flight guard.
        earlier = pool.submit(outcome._generate, "s1", Earlier(GOOD), None)
        assert earlier_started.wait(5)
        import_prompt(8, "Check refunds")
        with TestClient(app) as web:
            response = web.post(url, headers=HEADER)
            assert response.status_code == 200
            assert response.json() == web.get(url).json()
            if previously_saved:
                assert response.json()["outcome"] == "Checked refunds."
            else:
                assert response.json() == earlier.result(timeout=5)

    assert outcome.due("s1", transcript)


@pytest.mark.parametrize("cloud, asked", [("off", ["claude"]),
                                          ("deepseek", ["claude", "deepseek"]), ("gemini", ["claude", "gemini"])])
def test_only_claude_then_the_allowed_cloud_model_are_asked(monkeypatch, set_cloud_llm, cloud, asked):
    """Keys alone turn nothing on: the cloud_llm option names the one backup (install-and-uninstall DSGN-D)."""
    from ww.memory.llm import LLMClient

    monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: "/bin/claude")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    set_cloud_llm(cloud)
    assert [p["provider"] for p in LLMClient()._build_provider_list()] == asked


# ── Written when a session ends (DSGN-CY) ────────────────────────────────────

@pytest.fixture
def ended(db, tmp_path, monkeypatch):
    """The home folder with a transcript for s1, the session that ends."""
    monkeypatch.setenv("HOME", str(tmp_path))
    return lambda sid="s1", entry="cli": _transcript(tmp_path, sid, entry)


def _transcript(home, sid, entry):
    path = home / ".claude/projects/p" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"entrypoint": entry}, separators=(",", ":")) + "\n")
    return path


def test_a_session_that_ends_gets_its_summary_once(ended):
    path = ended()
    assert outcome.after_end("s1", path, Model(GOOD)) == ["s1: summarised by deepseek-test"]
    assert outcome.after_end("s1", path, Model(GOOD)) == ["s1: nothing to summarise"]
    conn = get_db()  # it is resumed, and ends again
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('s1', 9, 'user', 'more', '2099-01-01')")
    conn.commit()
    conn.close()
    assert outcome.after_end("s1", path, Model({"outcome": "More."})) == ["s1: summarised by deepseek-test"]


@pytest.mark.parametrize("second", ["00", "01"])
def test_codex_messages_added_during_summary_stay_due(db, tmp_path, monkeypatch, second):
    path = tmp_path / "rollout.jsonl"
    path.touch()
    conn = get_db()
    conn.execute("UPDATE sessions SET ide = 'codex' WHERE id = 's1'")
    conn.execute("UPDATE messages SET ts = '2026-12-01T10:00:00.000Z' WHERE session_id = 's1'")
    conn.commit()
    conn.close()

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 1, 10, 0, 2, tzinfo=tz)

    class AppendDuringChat(Model):
        def chat(self, messages, **kwargs):
            conn = get_db()
            conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('s1', 8, 'user', 'Check refunds', ?)",
                         (f"2026-12-01T10:00:{second}.000Z",))
            conn.commit()
            conn.close()
            return super().chat(messages, **kwargs)

    monkeypatch.setattr(outcome, "datetime", Clock)
    first = AppendDuringChat(GOOD)
    before = outcome.generate("s1", first)
    assert "Check refunds" not in first.asked[-1]["content"]
    assert before["at"] == "2026-12-01T10:00:02.000Z"
    assert outcome.due("s1", path)
    with pytest.raises(outcome.Failed):
        outcome.generate("s1", Model(RuntimeError()))
    assert outcome.read("s1") == before
    assert outcome.due("s1", path)
    retry = Model({"outcome": "Checked refunds."})
    outcome.generate("s1", retry)
    assert "Check refunds" in retry.asked[-1]["content"]
    assert not outcome.due("s1", path)


def test_summary_retry_stays_queued_when_codex_messages_arrive_during_generation(db, tmp_path, monkeypatch):
    from ww.memory import llm

    transcript = tmp_path / "rollout.jsonl"
    transcript.touch()
    conn = get_db()
    conn.execute("UPDATE sessions SET ide = 'codex' WHERE id = 's1'")
    conn.commit()
    conn.close()

    class AppendDuringChat(Model):
        def chat(self, messages, **kwargs):
            conn = get_db()
            conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) "
                         "VALUES ('s1', 8, 'user', 'Check refunds', '2026-12-01')")
            conn.commit()
            conn.close()
            return super().chat(messages, **kwargs)

    stale = AppendDuringChat(GOOD)
    current = Model({"outcome": "Checked refunds."})
    replies = iter([stale, current])
    monkeypatch.setattr(llm, "model_available", lambda: True)
    monkeypatch.setattr(llm, "LLMClient", lambda **_: next(replies))
    monkeypatch.setattr(llm_queue, "queue_dir", lambda: tmp_path / "queue")
    job = llm_queue.put("summary", "s1", {"session_id": "s1", "transcript": str(transcript)})
    before = json.loads(job.read_text())

    assert llm_queue.retry() == []
    assert "Check refunds" not in stale.asked[-1]["content"]
    assert json.loads(job.read_text()) == before
    assert outcome.read("s1")["outcome"] == GOOD["outcome"]
    assert outcome.due("s1", transcript)

    assert [line.split()[2:] for line in llm_queue.retry()] == [["done", "summary-s1"]]
    assert "Check refunds" in current.asked[-1]["content"]
    assert outcome.read("s1")["outcome"] == "Checked refunds."
    assert not outcome.due("s1", transcript)
    assert not job.exists()


def test_summary_retry_keeps_a_new_request_after_the_final_due_check(db, tmp_path, monkeypatch):
    from ww.memory import llm

    transcript = tmp_path / "rollout.jsonl"
    transcript.touch()
    conn = get_db()
    conn.execute("UPDATE sessions SET ide = 'codex' WHERE id = 's1'")
    conn.commit()
    conn.close()
    monkeypatch.setattr(llm_queue, "queue_dir", lambda: tmp_path / "queue")
    monkeypatch.setattr(llm, "model_available", lambda: True)
    current = Model({"outcome": "Checked refunds."})
    models = iter([Model(GOOD), current])
    monkeypatch.setattr(llm, "LLMClient", lambda **_: next(models))
    job = llm_queue.put("summary", "s1", {"session_id": "s1", "transcript": str(transcript)})
    original = llm_queue.HANDLERS["summary"]

    def produce_after_check(payload):
        assert original(payload) is True
        conn = get_db()
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) "
                     "VALUES ('s1', 8, 'user', 'Check refunds', '2026-12-01')")
        conn.commit()
        conn.close()
        unavailable = Model(llm.ModelUnavailable("fixture outage", retry_later=True))
        assert outcome._one("s1", transcript, unavailable).endswith("queued")
        return True

    monkeypatch.setitem(llm_queue.HANDLERS, "summary", produce_after_check)
    assert llm_queue.retry() == []
    assert outcome.due("s1", transcript)
    assert json.loads(job.read_text())["attempts"] == 0

    monkeypatch.setitem(llm_queue.HANDLERS, "summary", original)
    assert [line.split()[2:] for line in llm_queue.retry()] == [["done", "summary-s1"]]
    assert "Check refunds" in current.asked[-1]["content"]
    assert not outcome.due("s1", transcript)
    assert not job.exists()


def test_a_late_summary_cannot_overwrite_a_newer_snapshot_saved_by_another_process(db, tmp_path, monkeypatch):
    transcript = tmp_path / "rollout.jsonl"
    transcript.touch()
    queue = tmp_path / "queue"
    monkeypatch.setattr(llm_queue, "queue_dir", lambda: queue)
    job = llm_queue.put("summary", "s1", {"session_id": "s1", "transcript": str(transcript)})

    retry = """
import sys
from pathlib import Path
from types import SimpleNamespace
from ww import llm_queue
from ww.memory import llm

llm_queue.queue_dir = lambda: Path(sys.argv[1])
llm.model_available = lambda: True
def chat(messages, **kwargs):
    assert "Check refunds" in messages[-1]["content"]
    return SimpleNamespace(content='{"outcome": "Checked refunds."}', model="fixture")
llm.LLMClient = lambda **kwargs: SimpleNamespace(chat=chat)
assert [line.split()[2:] for line in llm_queue.retry()] == [["done", "summary-s1"]]
"""

    class FinishAfterRetry(Model):
        def chat(self, messages, **kwargs):
            assert "Check refunds" not in messages[-1]["content"]
            conn = get_db()
            conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) "
                         "VALUES ('s1', 8, 'user', 'Check refunds', '2026-12-01')")
            conn.commit()
            conn.close()
            env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}
            subprocess.run([sys.executable, "-c", retry, str(queue)], env=env, timeout=20, check=True)
            assert not job.exists()
            return super().chat(messages, **kwargs)

    assert outcome.generate("s1", FinishAfterRetry(GOOD))["outcome"] == "Checked refunds."
    assert outcome.read("s1")["outcome"] == "Checked refunds."
    assert not outcome.due("s1", transcript)


def test_legacy_summary_keeps_its_time_check_until_regenerated(ended):
    path = ended()
    outcome.generate("s1", Model(GOOD))
    conn = get_db()
    conn.execute("UPDATE session_summaries SET outcome_input_hash = NULL, outcome_at = '2026-12-02'")
    conn.commit()
    assert not outcome.due("s1", path)
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('s1', 8, 'user', 'more', '2026-12-03')")
    conn.commit()
    conn.close()
    assert outcome.due("s1", path)
    outcome.generate("s1", Model(GOOD))
    assert not outcome.due("s1", path)


def test_a_session_a_script_ran_in_a_temporary_folder_gets_its_summary(ended):
    conn = get_db()
    conn.execute("UPDATE sessions SET cwd = '/tmp/smoke' WHERE id = 's1'")
    conn.commit()
    conn.close()
    assert outcome.after_end("s1", ended(entry="sdk-cli"), Model(GOOD)) == ["s1: summarised by deepseek-test"]


def test_no_summary_for_a_session_nobody_wrote_in(ended):
    asked = Model(GOOD)
    assert outcome.after_end("empty", ended("empty"), asked) == ["empty: nothing to summarise"]
    assert asked.asked is None


def test_without_a_key_the_end_of_a_session_only_says_so(ended):
    assert outcome.after_end("s1", ended()) == ["s1: no summary, NoKey"]
    assert outcome.read("s1") is None


def test_the_chosen_model_is_asked(db, monkeypatch):
    made = {}
    monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr("ww.memory.llm.LLMClient", lambda **kw: made.update(kw) or Model(GOOD))
    outcome.generate("s1")
    assert "model" not in made and "fallback" not in made  # the cloud_llm rule decides the backup


def test_a_killed_session_gets_its_summary_when_another_ends(ended, tmp_path):
    now = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
    conn = get_db()
    for sid, closed in (("killed", now), ("open", now), ("unknown", now), ("long-ago", "2020-01-01T00:00:00")):
        conn.execute("INSERT INTO sessions (id, ide, created_at, closed_at) VALUES (?, 'claude-code', ?, ?)", (sid, closed, closed))
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?, 1, 'user', 'Do it', ?)", (sid, closed))
        ended(sid)
    conn.commit()
    conn.close()
    with subprocess.Popen(["sleep", "30"]) as alive:
        started = subprocess.run(["ps", "-o", "lstart=", "-p", str(alive.pid)], capture_output=True, text=True,
                                 env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}).stdout.strip()
        gone = f"999999999 {started}"
        for sid, process in (("killed", gone), ("open", f"{alive.pid} {started}"), ("long-ago", gone)):
            folder = tmp_path / ".ww/analytics/sessions" / sid
            places.mkdir(folder)
            (folder / "process").write_text(process)
        lines = outcome.after_end("s1", ended(), Model(GOOD))
        alive.kill()
    assert lines == ["s1: summarised by deepseek-test", "killed: summarised by deepseek-test"]


# ── An offer is accepted (DSGN-L) ────────────────────────────────────────────

@pytest.fixture
def drafts(db, tmp_path, monkeypatch):
    from ww.memory import pending

    monkeypatch.setattr(pending, "DEFAULT_PENDING_DIR", str(tmp_path / "pending"))
    return pending


def test_the_summary_and_the_method_of_an_offer_are_in_the_language_chosen(db):
    """The method becomes the description of a skill draft, which the owner reads (memory-platform ARD-T, ARD-Y)."""
    assert "in the language of the outcome" in outcome.TASK.split("method:")[1].split(".")[0]
    asked = []

    class Asked(Model):
        def chat(self, messages, **kw):
            asked.append(messages[0]["content"])
            return super().chat(messages, **kw)

    outcome.generate("s1", Asked(GOOD))
    settings.set_user("output.language", "Simplified Chinese")
    outcome.generate("s1", Asked(GOOD))
    assert "one paragraph, in the language most of the user's messages are written in," in asked[0]
    assert "one paragraph, in Simplified Chinese," in asked[1]


def test_an_accepted_offer_waits_for_approval(drafts):
    outcome.generate("s1", Model(GOOD))
    web = TestClient(app)
    at = "/api/sessions/s1/offers?name=Cart%20check"
    assert web.post(at).status_code == 403
    assert web.post("/api/sessions/s1/offers?name=other", headers=HEADER).status_code == 404
    for _ in range(2):  # a second press changes nothing
        assert web.post(at, headers=HEADER).json()["state"] == "pending"
    (draft,) = drafts.list_pending()
    assert (draft["name"], draft["description"], draft["source_session"]) == ("Cart check", "Adds up the cart twice.", "s1")
    drafts.reject("cart-check")
    assert outcome.read("s1")["offers"][0]["state"] == "rejected"


def test_an_offer_does_not_replace_the_draft_of_another_session(drafts):
    drafts.stage_skill("Cart check", "older", 1, "other")
    outcome.generate("s1", Model(GOOD))
    assert outcome.read("s1")["offers"][0]["state"] is None
    assert TestClient(app).post("/api/sessions/s1/offers?name=Cart%20check", headers=HEADER).status_code == 409
    assert drafts.list_pending()[0]["description"] == "older"


def test_the_name_of_an_offer_stays_in_the_folder_of_drafts(drafts, tmp_path):
    outcome.generate("s1", Model({"outcome": "x", "offers": [{"name": "../../evil; rm", "question": "Keep?"}]}))
    outcome.accept("s1", "../../evil; rm")
    assert [p.name for p in (tmp_path / "pending").iterdir()] == ["evil-rm.json"]


def test_the_limit_on_automatic_drafts_does_not_bind_the_user(drafts):
    for n in range(5):
        drafts.stage_skill(f"draft {n}", "x", 1, "s1", by_user=True)
    assert len(drafts.list_pending()) == 5


def test_an_offer_named_in_another_script_can_be_kept(drafts):
    """A skill's name holds small letters, digits and dashes (core-cli PRD-AG); the model names one in the user's language."""
    names = ["核对数据", "同步数据", "核对 cart", "a_b"]
    outcome.generate("s1", Model({"outcome": "x", "offers": [{"name": n, "question": "Keep?"} for n in names]}))
    for name in names:
        assert outcome.accept("s1", name)["state"] == "pending", name
    assert len(drafts.list_pending()) == 4
