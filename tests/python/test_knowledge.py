"""Tests for analytics/knowledge.py — knowledge extraction, dedup, and storage."""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone

import pytest


# ── Pure function tests ────────────────────────────────────────────────────────


@pytest.mark.parametrize("prefix", ["", "Model notes: "])
def test_parse_summary_rejects_oversized_integers(prefix):
    from ww.analytics.knowledge import _parse_summary

    previous_limit = sys.get_int_max_str_digits()
    limit = sys.int_info.str_digits_check_threshold
    sys.set_int_max_str_digits(limit)
    try:
        oversized = '{"n":' + "9" * (limit + 1) + "}"
        assert _parse_summary(prefix + oversized) == {}
        assert _parse_summary(prefix + '{"n":42}') == {"n": 42}
        assert _parse_summary(prefix + '{"n":}') == {}
    finally:
        sys.set_int_max_str_digits(previous_limit)


def test_semantic_key_basic():
    from ww.analytics.knowledge import _semantic_key

    card = {"title": "Test Function", "summary": "A test summary", "type": "pattern"}
    key = _semantic_key(card)
    assert isinstance(key, str)
    assert len(key) == 12  # md5 hex[:12]


def test_semantic_key_missing_fields():
    from ww.analytics.knowledge import _semantic_key

    card = {}
    key = _semantic_key(card)
    assert isinstance(key, str)
    assert len(key) == 12


def test_semantic_key_deterministic():
    from ww.analytics.knowledge import _semantic_key

    card = {"title": "X", "summary": "Y", "type": "Z"}
    assert _semantic_key(card) == _semantic_key(card)


def test_semantic_key_different_cards():
    from ww.analytics.knowledge import _semantic_key

    # Use words longer than 3 characters so the >3 filter keeps them
    a = {"title": "First Unique Concept", "summary": "alpha beta", "type": "pattern"}
    b = {"title": "Different Second Idea", "summary": "gamma delta", "type": "pattern"}
    assert _semantic_key(a) != _semantic_key(b)


def test_levenshtein_identical():
    from ww.analytics.knowledge import _levenshtein
    assert _levenshtein("hello", "hello") == 0


def test_levenshtein_empty():
    from ww.analytics.knowledge import _levenshtein
    assert _levenshtein("", "") == 0
    assert _levenshtein("abc", "") == 3
    assert _levenshtein("", "abc") == 3


def test_levenshtein_one_edit():
    from ww.analytics.knowledge import _levenshtein
    assert _levenshtein("cat", "bat") == 1  # substitution
    assert _levenshtein("cat", "cats") == 1  # insertion
    assert _levenshtein("cats", "cat") == 1  # deletion


def test_levenshtein_multiple_edits():
    from ww.analytics.knowledge import _levenshtein
    assert _levenshtein("kitten", "sitting") == 3


# ── Dedup tests ────────────────────────────────────────────────────────────────


def test_is_duplicate_empty_existing():
    from ww.analytics.knowledge import _is_duplicate

    card = {"title": "Test", "type": "pattern", "summary": "test"}
    assert not _is_duplicate(card, [])


def test_is_duplicate_semantic_key_no_match():
    from ww.analytics.knowledge import _is_duplicate

    card = {"title": "Unique Function", "type": "pattern", "summary": "unique"}
    existing = [{"title": "Other", "type": "pattern", "summary": "different"}]
    assert not _is_duplicate(card, existing)


def test_is_duplicate_exact_title_match():
    from ww.analytics.knowledge import _is_duplicate

    card = {"title": "Same Pattern", "type": "pattern", "summary": "A"}
    existing = [
        {
            "title": "Same Pattern",
            "type": "pattern",
            "summary": "A",
        }
    ]
    assert _is_duplicate(card, existing)


def test_is_duplicate_close_title_same_type(monkeypatch):
    from ww.analytics import knowledge

    # Titles share the same set of words > 3 chars (Code, Review),
    # same type, and LD ≤ 3 → should match before reaching LLM
    card = {"title": "Code Review abc", "type": "pattern", "summary": "shared"}
    existing = [{"title": "Code Review xyz", "type": "pattern", "summary": "shared"}]

    assert knowledge._is_duplicate(card, existing)


def test_is_duplicate_llm_yes(monkeypatch):
    from ww.analytics import knowledge

    # Same semantic key, same type, LD ≤ 3 → levenshtein path matches
    card2 = {"title": "Code Review abc", "type": "pattern", "summary": "shared"}
    existing2 = [
        {"title": "Code Review xyz", "type": "pattern", "summary": "shared"}
    ]
    # Levenshtein = 3, same type → should return True
    assert knowledge._is_duplicate(card2, existing2)


def test_is_duplicate_llm_fallback_yes(monkeypatch):
    from ww.analytics import knowledge

    def mock_ask_llm(new, candidates):
        return True

    monkeypatch.setattr(knowledge, "_ask_llm_is_duplicate", mock_ask_llm)

    # Same semantic key (both share Code, Review, Pattern, Note, shared),
    # different types → levenshtein skipped → falls through to LLM mock
    card3 = {"title": "Code Review Pattern", "type": "note", "summary": "shared"}
    existing3 = [{"title": "Code Review Note", "type": "pattern", "summary": "shared"}]
    assert knowledge._is_duplicate(card3, existing3)


def test_is_duplicate_llm_fallback_no(monkeypatch):
    from ww.analytics import knowledge

    def mock_ask_llm(new, candidates):
        return False

    monkeypatch.setattr(knowledge, "_ask_llm_is_duplicate", mock_ask_llm)

    # Same semantic key, different types → skips levenshtein → LLM mock returns False
    card = {"title": "Code Review Pattern", "type": "note", "summary": "shared"}
    existing = [{"title": "Code Review Note", "type": "pattern", "summary": "shared"}]
    assert not knowledge._is_duplicate(card, existing)


# ── LLM dedup tests ────────────────────────────────────────────────────────────


def _fake_llm(monkeypatch, reply):
    """Stand in for LLMClient: answer `reply`, or raise it when it is an exception."""
    from types import SimpleNamespace

    class FakeLLM:
        def __init__(self, **kwargs):
            pass

        def chat(self, **kwargs):
            if isinstance(reply, Exception):
                raise reply
            return SimpleNamespace(content=reply)

    monkeypatch.setattr("ww.memory.llm.LLMClient", FakeLLM)


def test_ask_llm_no_provider(monkeypatch):
    """With neither the claude command nor DEEPSEEK_API_KEY, returns False."""
    from ww.analytics.knowledge import _ask_llm_is_duplicate

    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert not _ask_llm_is_duplicate({"title": "X"}, [{"title": "Y"}])


def test_ask_llm_yes_response(monkeypatch):
    """When LLM returns YES, function returns True."""
    from ww.analytics.knowledge import _ask_llm_is_duplicate

    _fake_llm(monkeypatch, "YES")
    assert _ask_llm_is_duplicate({"title": "X"}, [{"title": "Y"}])


def test_ask_llm_no_response(monkeypatch):
    """When LLM returns NO, function returns False."""
    from ww.analytics.knowledge import _ask_llm_is_duplicate

    _fake_llm(monkeypatch, "NO")
    assert not _ask_llm_is_duplicate({"title": "X"}, [{"title": "Y"}])


def test_ask_llm_exception_returns_false(monkeypatch):
    """When the LLM call fails, function returns False."""
    from ww.analytics.knowledge import _ask_llm_is_duplicate

    _fake_llm(monkeypatch, RuntimeError("API crash"))
    assert not _ask_llm_is_duplicate({"title": "X"}, [{"title": "Y"}])


# ── DB-backed function tests ───────────────────────────────────────────────────


@pytest.fixture
def knowledge_db(monkeypatch):
    """In-memory SQLite with full schema, patched get_db.

    Uses a shared-cache in-memory database so that functions which
    call get_db() and then close their connection don't invalidate
    the test's own anchor connection.
    """
    import ww.analytics.knowledge as k_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect("file:test_knowledge?mode=memory&cache=shared", uri=True)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    def _get_shared_db():
        c = sqlite3.connect("file:test_knowledge?mode=memory&cache=shared", uri=True)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        return c

    monkeypatch.setattr(k_mod, "get_db", _get_shared_db)
    yield conn
    conn.close()


def test_get_session_data_not_found(knowledge_db):
    from ww.analytics.knowledge import get_session_data
    assert get_session_data("nonexistent") is None


def test_get_session_data_found(knowledge_db):
    from ww.analytics.knowledge import get_session_data

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
        ("s1", "claude", "2025-01-01"),
    )
    knowledge_db.execute(
        "INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, ?, ?)",
        ("s1", 1, "user", "hello", "2025-01-01T00:00:00"),
    )
    knowledge_db.execute(
        "INSERT INTO tool_calls (session_id, call_id, tool, ts) VALUES (?, ?, ?, ?)",
        ("s1", "c1", "Bash", "2025-01-01T00:00:01"),
    )
    knowledge_db.commit()

    data = get_session_data("s1")
    assert data is not None
    assert data["id"] == "s1"
    assert len(data["messages"]) == 1
    assert data["messages"][0]["content"] == "hello"
    assert len(data["tool_calls"]) == 1
    assert data["tool_calls"][0]["tool"] == "Bash"


def test_build_summary_prompt():
    from ww.analytics.knowledge import build_summary_prompt

    data = {
        "project": "walter-worker",
        "feature": "test-coverage",
        "messages": [{"role": "user"}],
        "tool_calls": [{"tool": "Bash"}],
    }
    prompt = build_summary_prompt(data)
    assert "walter-worker" in prompt
    assert "test-coverage" in prompt
    assert "Messages: 1" in prompt
    assert "Tool calls: 1" in prompt


def test_build_summary_prompt_minimal():
    from ww.analytics.knowledge import build_summary_prompt

    data = {}
    prompt = build_summary_prompt(data)
    assert "Project: " in prompt
    assert "Messages: 0" in prompt


def test_write_summary(knowledge_db):
    from ww.analytics.knowledge import write_summary

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
        ("s1", "claude", "2025-01-01"),
    )
    knowledge_db.commit()

    write_summary("s1", {
        "context_to_remember": "ctx",
        "efficiency_tip": "tip",
        "memory_keywords": "kw",
        "efficiency_score": 0.8,
        "last_guide_attempt": "guide",
    })

    row = knowledge_db.execute(
        "SELECT * FROM session_summaries WHERE session_id = ?", ("s1",)
    ).fetchone()
    assert row is not None
    assert row["context_to_remember"] == "ctx"
    assert row["efficiency_tip"] == "tip"
    assert row["memory_keywords"] == "kw"


def test_write_summary_upsert(knowledge_db):
    from ww.analytics.knowledge import write_summary

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
        ("s1", "claude", "2025-01-01"),
    )
    knowledge_db.commit()

    write_summary("s1", {"context_to_remember": "first"})
    write_summary("s1", {"context_to_remember": "second"})

    row = knowledge_db.execute(
        "SELECT * FROM session_summaries WHERE session_id = ?", ("s1",)
    ).fetchone()
    assert row["context_to_remember"] == "second"


def test_write_knowledge_basic(knowledge_db, monkeypatch):
    from ww.analytics.knowledge import write_knowledge

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
        ("s1", "claude", "2025-01-01"),
    )
    knowledge_db.commit()

    cards = [
        {
            "session_id": "s1",
            "title": "Test Pattern",
            "type": "pattern",
            "project": "test",
            "skills": ["python"],
            "summary": "A test pattern",
            "evidence": ["file.py"],
        }
    ]
    write_knowledge(cards)

    rows = knowledge_db.execute("SELECT * FROM knowledge").fetchall()
    assert len(rows) == 1
    assert rows[0]["title"] == "Test Pattern"
    assert json.loads(rows[0]["skills"]) == ["python"]
    assert json.loads(rows[0]["evidence"]) == ["file.py"]


def test_write_knowledge_skips_duplicate(knowledge_db, monkeypatch):
    from ww.analytics import knowledge as k_mod

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
        ("s1", "claude", "2025-01-01"),
    )
    knowledge_db.commit()

    cards = [
        {
            "session_id": "s1",
            "title": "Same Pattern",
            "type": "pattern",
            "project": "test",
            "skills": [],
            "summary": "A",
            "evidence": [],
        }
    ]
    assert k_mod.write_knowledge(cards) == 1
    # Write again — should skip duplicate, and count nothing
    assert k_mod.write_knowledge(cards) == 0

    rows = knowledge_db.execute("SELECT * FROM knowledge").fetchall()
    assert len(rows) == 1
    links = knowledge_db.execute("SELECT knowledge_id, session_id FROM knowledge_sessions").fetchall()
    assert [tuple(r) for r in links] == [(rows[0]["id"], "s1")]


@pytest.mark.parametrize("kind", ["tip", "pattern"])
@pytest.mark.parametrize("first,second", [
    (("DNS", "TTL"), ("CPU", "RAM")),
    (("网络", "缓存"), ("磁盘", "读写")),
    (("DNS", "TTL"), ("DNS", "TCP")),
    (("DNS", "Check TTL"), ("CPU", "Check RAM")),
    (("缓存", "用 Redis 存"), ("队列", "用 Redis 排")),
    (("Run npm", "Check npm"), ("Run git", "Check git")),
], ids=["acronyms", "chinese", "same-title", "shared-word", "shared-word-chinese", "short-title-edit-limit"])
def test_codex_knowledge_keeps_distinct_short_cards(knowledge_db, monkeypatch, kind, first, second):
    from ww.analytics import knowledge

    monkeypatch.setattr(knowledge, "_ask_llm_is_duplicate", lambda *_: False)

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES ('codex-short', 'codex', '2027-01-02')"
    )
    knowledge_db.commit()
    cards = [
        {"session_id": "codex-short", "type": kind, "title": title, "summary": summary}
        for title, summary in (first, second)
    ]

    assert knowledge.write_knowledge(cards) == 2
    assert knowledge.write_knowledge(cards) == 0
    rows = knowledge_db.execute(
        "SELECT title, summary FROM knowledge WHERE session_id = 'codex-short' ORDER BY id"
    )
    assert [tuple(row) for row in rows] == [first, second]


@pytest.mark.parametrize(("first", "second"), [
    ("Retry 3 times", "Retry 9 times"),
    ("Retry 0 times", "Retry 1 times"),
    ("Wait 2ms before retrying", "Wait 5ms before retrying"),
    ("Wait 5 s before retrying", "Wait 5 min before retrying"),
    ("Wait 5-10 s before retrying", "Wait 5-10 min before retrying"),
    ("Wait ~5 s before retrying", "Wait ~5 min before retrying"),
    ("Wait `5` s before retrying", "Wait `5` min before retrying"),
    ("Wait 1e3 s before retrying", "Wait 1e3 min before retrying"),
    ("5 °C", "5 °F"),
    ("5 m/s", "5 m/h"),
    ("5 %", "5 ‰"),
    ("Use threshold -5.", "Use threshold 5."),
    ("Use threshold .5", "Use threshold 5"),
    ("Retry 2 times after 5 failures", "Retry 5 times after 2 failures"),
    (
        " ".join(f"common{letter}" for letter in "abcdefghijklmnopqrst") + " wait z200ms",
        " ".join(f"common{letter}" for letter in "abcdefghijklmnopqrst") + " wait z300ms",
    ),
], ids=[
    "short-count", "zero", "measurement", "separate-unit", "range-unit", "approximate-unit", "code-unit",
    "scientific-unit", "temperature-unit", "speed-unit", "ratio-unit", "negative", "decimal", "swapped-counts", "beyond-word-limit",
])
def test_codex_knowledge_keeps_distinct_numeric_facts(knowledge_db, monkeypatch, first, second):
    from ww.analytics import knowledge

    monkeypatch.setattr(knowledge, "_ask_llm_is_duplicate", lambda *_: False)
    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES ('codex-numeric', 'codex', '2027-01-02')"
    )
    knowledge_db.commit()
    cards = [
        {"session_id": "codex-numeric", "type": "rule", "title": "Retry policy", "summary": summary}
        for summary in (first, second)
    ]

    assert knowledge.write_knowledge(cards) == 2
    assert knowledge.write_knowledge(cards) == 0
    rows = knowledge_db.execute(
        "SELECT summary FROM knowledge WHERE session_id = 'codex-numeric' ORDER BY id"
    )
    assert [row["summary"] for row in rows] == [first, second]


@pytest.mark.parametrize(("first", "second"), [
    ("1 mW", "1 MW"),
    ("1mW", "1MW"),
    ("1E3 mW", "1E3 MW"),
    ("1E3mW", "1E3MW"),
    ("1-2 mW", "1-2 MW"),
    ("10 MB/s", "10 Mb/s"),
    ("<1mW", "<1MW"),
    (">10MB/s", ">10Mb/s"),
    ("limit=10MB", "limit=10Mb"),
    ("1kB", "1kb"),
])
def test_codex_knowledge_keeps_case_sensitive_measurement_units(knowledge_db, first, second):
    from ww.analytics import knowledge

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES ('codex-units', 'codex', '2027-01-02')"
    )
    knowledge_db.commit()
    card = {"session_id": "codex-units", "type": "measurement", "title": "Power budget", "summary": first}
    other = {**card, "summary": second}

    assert knowledge._semantic_key(card) != knowledge._semantic_key(other)
    assert knowledge.write_knowledge([card, other]) == 2
    assert knowledge.write_knowledge([card, other]) == 0
    assert knowledge.write_knowledge([{**card, "summary": first.replace("1E3", "1e3")}]) == 0


@pytest.mark.parametrize(("field", "first", "second"), [
    ("title", "Keep 3 Backups", "Keep 3 backups"),
    ("title", "3-Step Plan", "3-step Plan"),
    ("summary", "Allow 3 Retries", "Allow 3 retries"),
])
def test_codex_knowledge_deduplicates_count_word_case(knowledge_db, field, first, second):
    from ww.analytics import knowledge

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES ('codex-count', 'codex', '2027-01-02')"
    )
    knowledge_db.commit()
    card = {"session_id": "codex-count", "type": "rule", "title": "Retry policy", field: first}

    assert knowledge.write_knowledge([card]) == 1
    assert knowledge.write_knowledge([{**card, field: second}]) == 0


@pytest.mark.parametrize("value", ["3", "-3", "1200"])
def test_codex_knowledge_deduplicates_numeric_summary_punctuation(knowledge_db, value):
    from ww.analytics import knowledge

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES ('codex-punctuation', 'codex', '2027-01-02')"
    )
    knowledge_db.commit()
    card = {
        "session_id": "codex-punctuation", "type": "rule", "title": "Retry policy",
        "summary": f"The retry limit is {value}.",
    }

    assert knowledge.write_knowledge([card]) == 1
    assert knowledge.write_knowledge([{**card, "summary": card["summary"].removesuffix(".")}]) == 0


def test_write_knowledge_empty_list(knowledge_db):
    from ww.analytics.knowledge import write_knowledge
    write_knowledge([])  # should not error
    rows = knowledge_db.execute("SELECT * FROM knowledge").fetchall()
    assert len(rows) == 0


@pytest.fixture
def zone(monkeypatch):
    """Sets the clock of this machine to a time zone."""
    def go(name):
        monkeypatch.setenv("TZ", name)
        time.tzset()
    yield go
    monkeypatch.undo()
    time.tzset()


@pytest.mark.parametrize("name", ["Asia/Shanghai", "UTC", "America/Los_Angeles"])
def test_a_window_is_the_days_of_this_machines_clock(knowledge_db, zone, name):
    """The local date was compared with times in UTC, and `yesterday` held today's sessions too (QUES-Y)."""
    from ww.analytics.knowledge import get_all_sessions_since

    zone(name)
    today = datetime.now().replace(minute=0, second=0, microsecond=0)
    day = timedelta(days=1)
    for sid, at in (("today-01", today.replace(hour=1)), ("yesterday-01", today.replace(hour=1) - day),
                    ("yesterday-23", today.replace(hour=23) - day), ("before-23", today.replace(hour=23) - 2 * day)):
        knowledge_db.execute("INSERT INTO sessions (id, ide, created_at) VALUES (?, 'claude', ?)",
                             (sid, at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")))
    knowledge_db.commit()

    assert get_all_sessions_since("today") == ["today-01"]
    assert get_all_sessions_since("yesterday") == ["yesterday-01", "yesterday-23"]
    assert get_all_sessions_since("2 days ago") == ["before-23", "yesterday-01", "yesterday-23", "today-01"]
    assert get_all_sessions_since((today - day).strftime("%Y-%m-%d")) == ["yesterday-01", "yesterday-23", "today-01"]
    assert get_all_sessions_since((today.replace(hour=22) - day).strftime("%Y-%m-%dT%H:%M:%S")) == ["yesterday-23", "today-01"]


def test_a_session_with_only_an_outcome_has_no_notes(knowledge_db):
    from ww.analytics.knowledge import sessions_with_notes

    for sid, notes in (("noted", "keep this"), ("outcome-only", None), ("empty", "")):
        knowledge_db.execute("INSERT INTO sessions (id, ide, created_at) VALUES (?, 'claude', '')", (sid,))
        knowledge_db.execute("INSERT INTO session_summaries (session_id, context_to_remember, generated_at) VALUES (?, ?, '')", (sid, notes))
    knowledge_db.commit()

    assert sessions_with_notes() == {"noted"}


def test_summarize_counts_only_the_cards_it_stored(knowledge_db):
    from ww.analytics.knowledge import summarize_session

    _seed_session(knowledge_db)
    llm = _FakeLLM('{"context_to_remember": "x", "cards": [{"type": "trap", "title": "a lock"}]}')
    assert [summarize_session("s1", llm=llm)["cards"] for _ in range(2)] == [1, 0]


def test_get_all_sessions_since_all(knowledge_db):
    from ww.analytics.knowledge import get_all_sessions_since

    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
        ("s1", "claude", "2025-01-01"),
    )
    knowledge_db.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
        ("s2", "claude", "2025-01-02"),
    )
    knowledge_db.commit()

    ids = get_all_sessions_since("all")
    assert ids == ["s1", "s2"]


def test_build_summary_prompt_carries_the_transcript():
    """The prompt held only counts — the model was asked to summarise a session
    it was never shown, so any summary it produced was invented."""
    from ww.analytics.knowledge import build_summary_prompt

    data = {
        "project": "walter-worker",
        "feature": "test-coverage",
        "messages": [
            {"type": "user", "content": "the deploy broke at midnight"},
            {"type": "assistant", "content": "checking the migration order"},
        ],
        "tool_calls": [
            {"tool": "Bash", "args": '{"command": "pytest"}', "duration_ms": 1200},
        ],
    }
    prompt = build_summary_prompt(data)

    assert "the deploy broke at midnight" in prompt
    assert "checking the migration order" in prompt
    assert "Bash" in prompt
    assert "pytest" in prompt
    # The counts line the older tests pin must survive alongside the content.
    assert "Messages: 2" in prompt
    assert "Tool calls: 1" in prompt


def test_build_summary_prompt_is_bounded():
    """A long session must not build a prompt that cannot be sent."""
    from ww.analytics.knowledge import MAX_PROMPT_CHARS, build_summary_prompt

    data = {
        "messages": [{"type": "user", "content": "x" * 5000} for _ in range(50)],
        "tool_calls": [],
    }
    prompt = build_summary_prompt(data)
    assert len(prompt) <= MAX_PROMPT_CHARS


@pytest.mark.parametrize("messages, calls", [(8, 1), (50, 1), (0, 500), (50, 500)])
def test_a_long_session_is_sent_with_its_whole_instruction(messages, calls):
    """PRD-AE: the end of the prompt was cut, and the instruction stands at the end."""
    from ww.analytics.knowledge import _SUMMARY_FIELDS, MAX_PROMPT_CHARS, build_summary_prompt

    data = {"project": "shop", "messages": [{"type": "user", "content": "x" * 5000}] * messages,
            "tool_calls": [{"tool": "Bash", "args": "pytest " + "y" * 300}] * calls}
    prompt = build_summary_prompt(data)
    assert len(prompt) <= MAX_PROMPT_CHARS
    assert prompt.startswith("Project: shop") and prompt.endswith(f"Reply with JSON only:\n{_SUMMARY_FIELDS}\n")
    assert "## Task\nSummarise the session above. Write every text in the language most of the user's messages are written in." in prompt
    assert "[tool] Bash pytest" in prompt
    assert not messages or prompt.count("x") > 5000, "the conversation keeps at least half of the room"


class _FakeLLM:
    """Stands in for LLMClient — records the messages it was handed."""

    def __init__(self, reply: str):
        self.reply = reply
        self.seen: list[dict] = []

    def chat(self, messages, **kw):
        self.seen = messages
        from ww.memory.llm import LLMResponse

        return LLMResponse(content=self.reply, model="fake", provider="fake")


def _seed_session(conn, session_id="s1"):
    conn.execute(
        "INSERT INTO sessions (id, ide, created_at, project) VALUES (?, ?, ?, ?)",
        (session_id, "claude", "2025-01-01", "walter-worker"),
    )
    conn.execute(
        "INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, ?, ?)",
        (session_id, 1, "user", "the deploy broke at midnight", "2025-01-01T00:00:00"),
    )
    conn.commit()


def test_summarize_session_writes_the_summary(knowledge_db):
    from ww.analytics.knowledge import summarize_session

    _seed_session(knowledge_db)
    llm = _FakeLLM(json.dumps({
        "context_to_remember": "deploys are fragile at midnight",
        "efficiency_tip": "run the migration tests first",
        "memory_keywords": "deploy,migration",
        "efficiency_score": 0.5,
    }))

    result = summarize_session("s1", llm=llm)

    assert result["session_id"] == "s1"
    # The model must have been shown the transcript, not just its length.
    assert "the deploy broke at midnight" in llm.seen[0]["content"]

    row = knowledge_db.execute(
        "SELECT context_to_remember, memory_keywords FROM session_summaries WHERE session_id = 's1'"
    ).fetchone()
    assert row["context_to_remember"] == "deploys are fragile at midnight"
    assert row["memory_keywords"] == "deploy,migration"


def test_summarize_session_unknown_id_returns_none(knowledge_db):
    from ww.analytics.knowledge import summarize_session

    assert summarize_session("nope", llm=_FakeLLM("{}")) is None


BAD_ANSWERS = ["", "Sure! Here you go:", "{}", "[]", '{"context_to_remember": " ", "efficiency_tip": "", "memory_keywords": ""}']


@pytest.mark.parametrize("answer", BAD_ANSWERS)
def test_an_answer_without_notes_leaves_the_stored_ones_and_is_a_failure(knowledge_db, monkeypatch, answer):
    """PRD-AE: such an answer replaced good notes with empty ones, and was reported as a success."""
    from click.testing import CliRunner

    from ww.analytics.knowledge import summarize_session
    from ww.cli import main

    _seed_session(knowledge_db)
    summarize_session("s1", llm=_FakeLLM('{"context_to_remember": "good"}'))
    monkeypatch.setattr("ww.memory.llm.LLMClient", lambda **_: _FakeLLM(answer))
    said = CliRunner().invoke(main, ["knowledge", "summarize", "s1"])
    assert said.exit_code == 1 and "stored notes stay" in said.output and "summarized" not in said.output
    assert [r[0] for r in knowledge_db.execute("SELECT context_to_remember FROM session_summaries")] == ["good"]


def test_a_batch_reports_the_bad_answer_and_goes_on(knowledge_db, monkeypatch):
    from click.testing import CliRunner

    from ww.cli import main

    for sid in ("s1", "s2"):
        _seed_session(knowledge_db, sid)
    replies = iter(["no json", '{"context_to_remember": "good"}'])
    client = _FakeLLM("")
    ask = client.chat
    monkeypatch.setattr(client, "chat", lambda *a, **k: setattr(client, "reply", next(replies)) or ask(*a, **k))
    monkeypatch.setattr("ww.memory.llm.LLMClient", lambda **_: client)
    monkeypatch.setattr("ww.memory.llm.model_available", lambda: True)
    said = CliRunner().invoke(main, ["knowledge", "analyze", "--all"])
    assert said.exit_code == 0 and "summarized 1/2 sessions" in said.output and "s1: " in said.output
    assert [tuple(r) for r in knowledge_db.execute("SELECT session_id, context_to_remember FROM session_summaries")] == [("s2", "good")]


def test_an_answer_with_cards_alone_is_kept(knowledge_db):
    from ww.analytics.knowledge import summarize_session

    _seed_session(knowledge_db)
    assert summarize_session("s1", llm=_FakeLLM('{"cards": [{"type": "trap", "title": "a lock"}]}'))["cards"] == 1


def test_summarize_session_writes_knowledge_cards(knowledge_db):
    from ww.analytics.knowledge import summarize_session

    _seed_session(knowledge_db)
    llm = _FakeLLM(json.dumps({
        "context_to_remember": "x",
        "cards": [{
            "type": "trap",
            "title": "midnight deploys break",
            "summary": "the migration lock is held",
            "evidence": ["s1"],
        }],
    }))

    result = summarize_session("s1", llm=llm)

    assert result["cards"] == 1
    row = knowledge_db.execute(
        "SELECT title, type, project FROM knowledge WHERE session_id = 's1'"
    ).fetchone()
    assert row["title"] == "midnight deploys break"
    assert row["type"] == "trap"
    assert row["project"] == "walter-worker"


def test_get_all_sessions_since_honours_an_iso_date(knowledge_db):
    """`--since 2026-07-01` used yesterday's date for every value but "all",
    so the documented form silently returned a single day."""
    from ww.analytics.knowledge import get_all_sessions_since

    for sid, when in (
        ("s_ancient", "2020-01-01T00:00:00.000Z"),
        ("s_at_edge", "2026-07-02T00:00:00.000Z"),
        ("s_after", "2026-07-15T00:00:00.000Z"),
    ):
        knowledge_db.execute(
            "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
            (sid, "claude", when),
        )
    knowledge_db.commit()

    ids = get_all_sessions_since("2026-07-01")

    assert "s_at_edge" in ids
    assert "s_after" in ids
    assert "s_ancient" not in ids


def test_get_all_sessions_since_rejects_nonsense(knowledge_db):
    """Better to refuse than to quietly answer a different question."""
    from ww.analytics.knowledge import get_all_sessions_since

    with pytest.raises(ValueError):
        get_all_sessions_since("last tuesday")


# ── keys and passwords go before anything is cut ───────────────────────────────

_KEY = ("-----BEGIN RSA PRIVATE KEY-----\n" + "\n".join("MIIEow" + "A1b2C3d4" * 7 for _ in range(27))
        + "\n-----END RSA PRIVATE KEY-----")


@pytest.mark.parametrize("said", ["here is my key\n" + _KEY, "what does -----BEGIN PRIVATE KEY----- mean?"])
def test_a_private_key_costs_only_its_own_message(said):
    """The cut took the key's last line, so everything after it, the instruction too, was taken out as key."""
    from ww.analytics.knowledge import build_summary_prompt
    from ww.redact import redact

    data = {"messages": [{"type": "user", "content": said}, {"type": "user", "content": "fix the login bug"}],
            "tool_calls": [{"tool": "Write", "args": json.dumps({"content": _KEY})}, {"tool": "Bash", "args": "pytest"}]}
    sent = redact(build_summary_prompt(data))
    assert "A1b2C3d4" not in sent
    assert "fix the login bug" in sent and "[tool] Bash pytest" in sent and "## Task" in sent


def test_a_token_that_the_cut_shortens_is_not_sent():
    from ww.analytics.knowledge import build_summary_prompt
    from ww.redact import redact

    token = "sk-ant-api03-" + "Zz9" * 30
    sent = redact(build_summary_prompt({"messages": [{"type": "user", "content": "x" * 1475 + " " + token}]}))
    assert "sk-ant" not in sent


# ── what the model answers, and what it is asked about ─────────────────────────


def test_values_of_another_kind_are_stored_as_text_and_a_number(knowledge_db):
    from ww.analytics.knowledge import summarize_session

    _seed_session(knowledge_db)
    summarize_session("s1", llm=_FakeLLM(json.dumps({
        "context_to_remember": ["one", "two"], "memory_keywords": ["deploy", "login"], "efficiency_tip": None,
        "efficiency_score": "high", "cards": [{"title": "T", "type": "trap", "summary": ["a", "b"], "session_id": "other"}]})))
    row = knowledge_db.execute("SELECT context_to_remember, memory_keywords, efficiency_tip, efficiency_score "
                               "FROM session_summaries").fetchone()
    assert tuple(row) == ("one, two", "deploy, login", "", 0.0)
    assert tuple(knowledge_db.execute("SELECT session_id, summary FROM knowledge").fetchone()) == ("s1", "a, b")


def test_a_session_that_holds_nothing_is_not_sent(knowledge_db, monkeypatch):
    """The model was asked to summarise a header, and what it made up was stored as notes."""
    from click.testing import CliRunner

    from ww.cli import main

    _seed_session(knowledge_db)
    knowledge_db.execute("INSERT INTO sessions (id, ide, created_at) VALUES ('empty', 'claude', '2025-01-02')")
    knowledge_db.commit()
    client = _FakeLLM('{"context_to_remember": "made up"}')
    monkeypatch.setattr("ww.memory.llm.LLMClient", lambda **_: client)
    monkeypatch.setattr("ww.memory.llm.model_available", lambda: True)
    one = CliRunner().invoke(main, ["knowledge", "summarize", "empty"])
    assert one.exit_code == 1 and "nothing to summarize" in one.output and not client.seen
    batch = CliRunner().invoke(main, ["knowledge", "analyze", "--all"])
    assert batch.exit_code == 0 and "summarized 1/1 sessions" in batch.output
    assert "1 session holds nothing to summarize" in batch.output
    assert [r[0] for r in knowledge_db.execute("SELECT session_id FROM session_summaries")] == ["s1"]


def test_one_day_ago_is_understood():
    from ww.analytics.knowledge import _window

    assert _window("1 day ago") == _window("1 days ago")


def test_the_prompt_asks_for_cards():
    from ww.analytics.knowledge import build_summary_prompt

    assert '"cards"' in build_summary_prompt({"messages": [], "tool_calls": []}).split("## Task")[1]
