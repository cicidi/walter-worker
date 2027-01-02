"""The redesigned dashboard: /api/v2 queries, the memory evidence, and the page files.

The rules under test are the ones a reader of the dashboard relies on:
a prompt is something a person typed; error rates ignore calls with no
recorded outcome; filters narrow every figure; reading memory never counts
as using it.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from importlib.resources import files as resource_files

import pytest
from ww import places
from ww.analytics.db import SCHEMA
from ww.dashboard import queries_memory_roi as roi
from ww.dashboard import queries_v2 as v2
from ww.dashboard.app import app
from ww.dashboard.queries_v2 import Filters
from ww.memory import claude_memory
from fastapi.testclient import TestClient


def _ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "analytics.db"

    def connect():
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        return conn

    conn = connect()
    conn.executescript(SCHEMA)
    conn.executemany(
        "INSERT INTO sessions (id, ide, project, cwd, model, created_at, closed_at) VALUES (?,?,?,?,?,?,?)",
        [("a", "claude-code", "alpha", "/p/alpha", "claude-x", _ago(2), _ago(2)),
         ("b", "opencode", "beta", "/p/beta", "deepseek", _ago(40), _ago(40)),
         ("c", "claude-code", "alpha", "/p/alpha", "", _ago(1), _ago(1))])
    conn.executemany(
        "INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?,?,?,?,?)",
        [("a", 1, "user", "Fix the login bug in the auth module please", _ago(2)),
         ("a", 2, "assistant", "On it.", _ago(2)),
         ("a", 3, "user", "<task-notification>done</task-notification>", _ago(2)),  # injected, not a prompt
         ("a", 4, "user", "\n", _ago(2)),                                            # empty, not a prompt
         ("a", 5, "user", "不对，还是失败", _ago(2)),                                  # a correction
         ("b", 1, "user", "ok", _ago(40)), ("b", 2, "user", "ok", _ago(40)), ("b", 3, "user", "OK", _ago(40)),
         ("c", 1, "user", "<command-name>/loop</command-name>", _ago(1))])
    conn.executemany(
        """INSERT INTO tool_calls (session_id, call_id, tool, tool_type, args, result, duration_ms,
                                   seq_before, ts, is_error) VALUES (?,?,?,?,?,?,?,?,?,?)""",
        [("a", "1", "Edit", "builtin", "{}", "Could not find oldString in /home/u/p/x.py line 12", 5, 1, _ago(2), 1),
         ("a", "2", "Edit", "builtin", "{}", "Could not find oldString in /home/u/p/y.py line 99", 5, 2, _ago(2), 1),
         ("a", "3", "Edit", "builtin", "{}", "ok", 5, 3, _ago(2), 0),
         ("a", "4", "Read", "builtin", "{}", "text", 5, 4, _ago(2), None),  # outcome never recorded
         ("a", "5", "EnterPlanMode", "builtin", "{}", "", 5, 5, _ago(2), 0),
         ("b", "6", "Bash", "builtin", '{"command": "ww memory query retries"}', "", 9, 1, _ago(40), 0),
         ("b", "7", "WebFetch", "builtin", "{}", "HTTP 403", 9, 2, _ago(40), 1),
         ("c", "8", "Agent", "builtin", "{}", "", 9, 1, _ago(1), 0)])
    conn.executemany(
        "INSERT INTO file_ops (session_id, call_id, op, path, file_type, project, seq, ts) VALUES (?,?,?,?,?,?,?,?)",
        [("a", "1", "edit", "/p/alpha/src/x.py", "py", "alpha", 1, _ago(2)),
         ("a", "4", "read", "/p/alpha/src/x.py", "py", "alpha", 2, _ago(2)),
         ("b", "6", "read", "/p/beta/README.md", "md", "beta", 1, _ago(40))])
    conn.executemany(
        """INSERT INTO session_stats (session_id, message_count, tool_count, duration_min, tokens_input,
                                      tokens_output, tokens_cache_read, cost, updated_at) VALUES (?,?,?,?,?,?,?,?,?)""",
        [("a", 5, 5, 20, 100, 50, 900, 0, _ago(2)), ("b", 3, 2, 90, 1000, 400, 0, 1.5, _ago(40))])
    conn.execute(
        "INSERT INTO session_summaries (session_id, context_to_remember, memory_keywords, generated_at) "
        "VALUES ('a', 'remember this', 'k1', ?)", (_ago(2),))
    conn.commit()
    conn.close()
    monkeypatch.setattr(v2, "get_db", connect)
    monkeypatch.setattr(roi, "get_db", connect)
    return connect


# ── Filters and counting rules ───────────────────────────────────────────────

class TestPulse:
    def test_counts_only_prompts_a_person_typed(self, db):
        k = v2.pulse(Filters())["kpis"]
        assert k["sessions"] == 3
        assert k["prompts"] == 5  # 2 in a, 3 in b; injected, empty and command blocks are not prompts
        assert k["tool_calls"] == 8

    def test_error_rate_ignores_calls_without_an_outcome(self, db):
        k = v2.pulse(Filters())["kpis"]
        assert (k["errors"], k["calls_known"]) == (3, 7)
        assert k["error_rate"] == round(3 / 7, 4)

    @pytest.mark.parametrize("f,sessions", [
        (Filters(ide="claude-code"), 2), (Filters(ide="opencode"), 1), (Filters(project="alpha"), 2),
        (Filters(model="unknown"), 1), (Filters(days=7), 2), (Filters(ide="opencode", days=7), 0)])
    def test_filters_narrow_the_figures(self, db, f, sessions):
        assert v2.pulse(f)["kpis"]["sessions"] == sessions

    def test_daily_series_is_zero_filled_and_ends_today(self, db):
        daily = v2.pulse(Filters(days=7))["daily"]
        assert len(daily) == 7
        assert sum(d["sessions"] for d in daily) == 2


class TestSessionNotes:
    """What `ww knowledge summarize` stored was shown nowhere, and the pages said there was no summary (TST-HM)."""

    def test_the_session_page_gets_them_and_health_counts_them_apart(self, db, monkeypatch):
        from fastapi.testclient import TestClient

        from ww.analytics import knowledge
        from ww.dashboard.app import app

        monkeypatch.setattr(knowledge, "get_db", db)
        client = TestClient(app, base_url="http://localhost")
        notes = client.get("/api/sessions/a/notes").json()
        assert notes["context_to_remember"] == "remember this" and notes["memory_keywords"] == "k1" and notes["generated_at"]
        assert client.get("/api/sessions/b/notes").json() is None
        checks = {c["name"]: c["covered"] for c in v2.health()["checks"]}
        assert (checks["Session notes"], checks["Session summary"]) == (1, 0)


class TestUsageByPeriod:
    """Today, the last 7 and 30 days, and all time, side by side (PRD 2026-12-23 P2-4)."""

    @pytest.fixture
    def today(self, db):
        conn = db()
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('a', 6, 'user', 'one more today', ?)", (_ago(0),))
        conn.executemany(
            "INSERT INTO tool_calls (session_id, call_id, tool, tool_type, args, result, duration_ms, seq_before, ts, is_error) "
            "VALUES ('a', ?, ?, 'builtin', ?, '', 5, ?, ?, 0)",
            [("9", "Skill", '{"skill": "plan"}', 9, _ago(0)), ("10", "mcp__github__get_issue", "{}", 10, _ago(0))])
        conn.commit()
        conn.close()

    def test_each_period_counts_what_happened_in_it(self, today):
        rows = {r["key"]: r for r in v2.usage(Filters())["periods"]}
        assert list(rows) == ["today", "7d", "30d", "all"]
        figures = ("sessions", "prompts", "tool_calls", "skill_uses", "mcp_calls")
        assert [rows["today"][k] for k in figures] == [1, 1, 2, 1, 1], "a session begun two days ago still counts today"
        assert [rows["7d"][k] for k in figures] == [2, 3, 8, 1, 1], "c had a tool call and no prompt: it was active"
        assert [rows["30d"][k] for k in figures] == [2, 3, 8, 1, 1], "b is 40 days old"
        assert [rows["all"][k] for k in figures] == [3, 6, 10, 1, 1]

    def test_all_time_agrees_with_the_overview(self, today):
        everything, k = v2.usage(Filters())["periods"][-1], v2.pulse(Filters())["kpis"]
        assert (everything["prompts"], everything["tool_calls"]) == (k["prompts"], k["tool_calls"])

    def test_the_other_filters_narrow_it_and_the_time_range_does_not(self, today):
        beta = {r["key"]: r for r in v2.usage(Filters(project="beta"))["periods"]}
        assert (beta["today"]["prompts"], beta["30d"]["tool_calls"]) == (0, 0)
        assert (beta["all"]["sessions"], beta["all"]["prompts"], beta["all"]["tool_calls"]) == (1, 3, 2)
        assert v2.usage(Filters(days=7)) == v2.usage(Filters())

    def test_the_page_can_ask_for_it(self, today):
        found = TestClient(app).get("/api/v2/usage", params={"project": "alpha"})
        assert found.status_code == 200
        assert found.json()["periods"][0] == {"key": "today", "label": "Today", "sessions": 1, "prompts": 1,
                                              "tool_calls": 2, "skill_uses": 1, "mcp_calls": 1}


class TestFriction:
    def test_rates_and_immediate_retries(self, db):
        fr = v2.friction(Filters())
        edit = next(t for t in fr["tools"] if t["tool"] == "Edit")
        assert (edit["errors"], edit["known"], edit["rate"]) == (2, 3, round(2 / 3, 4))
        assert edit["retries"] == 2  # both failed Edits were followed by another Edit
        assert fr["unknown_outcome"] == 1

    def test_reasons_group_across_paths_and_numbers(self, db):
        d = v2.friction_tool("Edit", Filters())
        assert d["failed"] == 2
        assert d["reasons"] == [{"reason": "Could not find oldString in <path> line N", "count": 2}]

    def test_filter_applies(self, db):
        assert [t["tool"] for t in v2.friction(Filters(ide="opencode"))["tools"]] == ["WebFetch"]


def _count(rows, key="count", **where) -> int:
    return sum(r[key] or 0 for r in rows if all(r[k] == v for k, v in where.items()))


#: Each route with figures: one figure of its answer, over all sessions and without session a.
FIGURES = [
    ("filters", lambda d: (_count(d["projects"]), d["left_out"]), (3, 0), (2, 1)),
    ("pulse", lambda d: (d["kpis"]["sessions"], d["kpis"]["prompts"], len(d["recent"])), (3, 5, 3), (2, 3, 2)),
    ("friction", lambda d: [t["tool"] for t in d["tools"]], ["Edit", "WebFetch"], ["WebFetch"]),
    ("friction/tool?tool=Edit", lambda d: d["failed"], 2, 0),
    ("adoption", lambda d: d["total_sessions"], 3, 2),
    ("adoption/sessions?key=plan", len, 1, 0),
    ("prompts", lambda d: d["total"], 5, 3),
    ("shape", lambda d: _count(d["durations"], "sessions"), 2, 1),
    ("cost", lambda d: (d["sessions"], d["sessions_with_tokens"]), (3, 2), (2, 1)),
    ("sessions", lambda d: (d["total"], len(d["rows"])), (3, 3), (2, 2)),
    ("usage", lambda d: d["periods"][-1]["sessions"], 3, 2),
    ("tools", lambda d: _count(d["tools"], "calls"), 8, 3),
    ("tools/sessions?tool=Edit", len, 1, 0),
    ("files", lambda d: d["totals"]["files"], 2, 1),
    ("projects", lambda d: _count(d, "sessions", project="alpha"), 2, 1),
    ("health", lambda d: d["checks"][0]["total"], 3, 2),
    ("memory-roi", lambda d: (d["funnel"][0]["value"], d["recall"]["of"], d["capture"]["attempts"], d["store"]["total"],
                              d["summaries"]["notes"]), (3, 3, 3, 2, 1), (2, 2, 1, 1, 0)),
    ("memories", lambda d: d["total"], 2, 1),
    ("../evolution/overview", lambda d: (d["skill_reuse_rate"], d["auto_trained_experiences"]), (0.3333, 2), (0, 1)),
    ("../evolution/skills", lambda d: (d[0]["total_calls"], d[0]["sessions_invoked"]), (1, 1), (0, 0)),
]


class TestWhatAScriptRan:
    """TST-HH: every figure counts it, and "Only mine" leaves it out everywhere."""

    @pytest.fixture
    def client(self, db, memory_home, monkeypatch):
        from ww.dashboard import queries_evolution
        from ww.memory.mem0_client import Mem0Client

        skill = memory_home / ".ww" / "skills" / "made"
        skill.mkdir(parents=True)
        (skill / "usage.json").write_text('{"provenance": "agent", "state": "active"}')
        conn = db()
        conn.execute("UPDATE tool_calls SET tool = 'Skill', args = '{\"skill\": \"made\"}' WHERE call_id = '4'")
        conn.commit()
        conn.close()
        store = FakeMem0([_lesson(1), _lesson(2, source_session="b")])
        monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls, **kw: store))
        monkeypatch.setattr(queries_evolution, "get_db", db)
        monkeypatch.setenv("HOME", str(memory_home))
        return TestClient(app)

    @pytest.mark.parametrize("route,figure,every,mine", FIGURES, ids=[f[0] for f in FIGURES])
    def test_a_figure_counts_it_and_only_mine_leaves_it_out(self, client, monkeypatch, route, figure, every, mine):
        def not_needed():
            raise AssertionError("the transcripts are read only for \"Only mine\"")

        url = f"/api/v2/{route}".replace("/v2/../", "/")
        monkeypatch.setattr(v2, "ran_by_script", not_needed)
        assert figure(client.get(url).json()) == every
        monkeypatch.setattr(v2, "ran_by_script", lambda: ("a", "gone"))
        assert figure(client.get(url + ("&" if "?" in url else "?") + "mine=true").json()) == mine

    def test_the_number_left_out_follows_the_other_filters(self, db):
        assert v2.filter_options(Filters(ran=("a", "gone")))["left_out"] == 1
        assert v2.filter_options(Filters(ran=("a", "gone"), ide="opencode"))["left_out"] == 0

    def test_the_sessions_of_a_tool_follow_the_filters(self, db):
        assert [(r["id"], r["invocations"]) for r in v2.tool_sessions("Edit", Filters(project="alpha"))] == [("a", 3)]
        assert v2.tool_sessions("Edit", Filters(project="beta")) == []


class TestAdoption:
    def test_share_of_sessions_per_feature(self, db):
        feats = {f["key"]: f for f in v2.adoption(Filters())["features"]}
        assert feats["plan"]["sessions"] == 1 and feats["plan"]["share"] == round(1 / 3, 4)
        assert feats["subagents"]["sessions"] == 1
        assert feats["memory"]["sessions"] == 1  # `ww memory query` through Bash
        assert feats["workflows"]["sessions"] == 0

    def test_sessions_drilldown_and_unknown_key(self, db):
        assert [r["id"] for r in v2.adoption_sessions("plan", Filters())] == ["a"]
        assert v2.adoption_sessions("no-such-feature", Filters()) == []


class TestPrompts:
    def test_habits(self, db):
        pr = v2.prompts(Filters())
        assert pr["total"] == 5 and sum(b["count"] for b in pr["histogram"]) == 5
        assert pr["short_repeats"][0] == {"text": "ok", "count": 3, "sessions": 1}
        assert pr["corrections_total"] == 1
        assert pr["commands"] == [{"command": "/loop", "count": 1, "sessions": 1}]

    def test_sessions_grouped_by_opening_prompt(self, db):
        by = {r["bucket"]: r for r in v2.prompts(Filters())["by_opening"]}
        assert by["20–79"]["sessions"] == 1 and by["20–79"]["avg_turns"] == 2.0
        assert by["under 20"]["sessions"] == 1


class TestWhatTheUserSaid:
    """Requests inside tags are the user's words; the summary after a compaction is not."""

    LOOP = ("<command-message>loop</command-message>\n<command-name>/loop</command-name>\n"
            "<command-args>15 min check the dashboard</command-args>")
    SAID = [LOOP, '<pasted_content id="x1">\nthe log\n</pasted_content id="x1">\nwhy does it fail?']
    NOT_SAID = ["This session is being continued from a previous conversation that ran out of context.",
                "<pastedXcontent>demo</pastedXcontent>",
                "<command-message>commit</command-message>\n<command-name>/commit</command-name>\n<command-args></command-args>",
                "<command-name>/model</command-name>\n<command-message>model</command-message>\n<command-args>opus</command-args>",
                "<local-command-stdout>ok</local-command-stdout>", " \n<task-notification>x</task-notification>",
                "[Request interrupted by user]", "[Request interrupted by user for tool use]\n",
                "[Request interrupted: the session ended before this agent finished. Nobody asked it to stop.]",
                "Another Claude session sent a message:\n<message>done</message>"]

    @pytest.fixture
    def told(self, db, monkeypatch):
        from ww.dashboard import queries
        monkeypatch.setattr(queries, "get_db", v2.get_db)
        conn = v2.get_db()
        conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('c', ?, 'user', ?, ?)",
                         [(100 + n, text, _ago(1)) for n, text in enumerate(self.SAID + self.NOT_SAID)])
        conn.commit()
        conn.close()
        return queries

    def test_history_counts_and_opens_with_the_request(self, told):
        row = next(r for r in v2.sessions(Filters())["rows"] if r["id"] == "c")
        assert row["prompts"] == 2 and row["first_prompt"] == "/loop 15 min check the dashboard"
        assert v2.session_totals(["c"])["c"]["last_prompt"] == "the log\n\nwhy does it fail?"

    def test_a_model_name_a_launcher_sent_first_is_not_a_prompt(self, db):
        """"claude-proxy deepseek" handed "deepseek" on to claude: the opening prompt of 67 sessions."""
        conn = v2.get_db()
        conn.execute("DELETE FROM messages WHERE session_id = 'c'")
        conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('c', ?, 'user', ?, ?)",
                         [(1, "DeepSeek\n", _ago(1)), (2, "fix the login", _ago(1)), (3, "deepseek", _ago(1))])
        conn.commit()
        conn.close()
        row = next(r for r in v2.sessions(Filters())["rows"] if r["id"] == "c")
        assert (row["prompts"], row["first_prompt"]) == (2, "fix the login")  # asked which model, "deepseek" is an answer

    def test_the_name_on_claude_codes_own_messages_is_no_model(self, db):
        conn = v2.get_db()
        conn.execute("UPDATE sessions SET model = '<synthetic>' WHERE id = 'c'")
        conn.commit()
        conn.close()
        assert next(r for r in v2.sessions(Filters())["rows"] if r["id"] == "c")["model"] == "unknown"
        assert "<synthetic>" not in [o["value"] for o in v2.filter_options()["models"]]

    def test_timeline_marks_the_users_words(self, told):
        said = [e["prompt"] for e in told.query_session_timeline("c") if e["prompt"]]
        assert said == ["/loop 15 min check the dashboard", "the log\n\nwhy does it fail?"]

    def test_every_figure_leaves_out_the_note_of_a_stopped_turn(self, told):
        """Interrupting a turn wrote the two most frequent "prompts" of a real database."""
        assert v2.pulse(Filters())["kpis"]["prompts"] == 5 + len(self.SAID)
        assert not [r for r in v2.prompts(Filters())["short_repeats"] if r["text"].startswith("[")]
        conn = v2.get_db()
        conn.execute("INSERT INTO session_stats (session_id, turn_count, updated_at) VALUES ('c', 13, '')")  # every message
        conn.execute("UPDATE sessions SET model = 'claude-x' WHERE id = 'c'")  # a model with one session is left out
        conn.commit()
        conn.close()
        assert [r["avg_turns"] for r in v2.shape(Filters())["by_model"]] == [2.0]  # two in a, two in c

    @pytest.mark.parametrize("text", [
        "[Request interrupted by user] stands in my list, why?", "[Request interrupted by user]\nsee [1]",
        "[WIP] fix the login", "[Request a review]", "Another Claude session sent a message to me, what now?"])
    def test_typed_text_with_a_bracket_is_a_prompt(self, db, text):
        conn = v2.get_db()
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('c', 100, 'user', ?, ?)", (text, _ago(1)))
        conn.commit()
        conn.close()
        assert v2.session_totals(["c"])["c"]["last_prompt"] == text


class TestOtherPages:
    def test_sessions_sorted_by_failures(self, db):
        d = v2.sessions(Filters(), sort="errors")
        assert d["total"] == 3 and d["rows"][0]["id"] == "a"
        assert d["rows"][0]["errors"] == 2 and d["rows"][0]["prompts"] == 2
        assert d["rows"][0]["first_prompt"].startswith("Fix the login")

    def test_an_unknown_sort_falls_back_instead_of_reaching_sql(self, db):
        assert v2.sessions(Filters(), sort="1; DROP TABLE sessions")["total"] == 3

    def test_tool_families(self):
        assert v2._family("Bash") == "Built-in"
        assert v2._family("mcp__github__search_code") == "MCP: github"
        assert v2._family("MCP:search_code") == "MCP: server not recorded"  # Cursor's spelling
        assert v2._family("mcp__plugin_playwright_playwright__browser_click") == "MCP: playwright"

    def test_files_and_cost_and_shape(self, db):
        f = v2.files(Filters())
        assert f["totals"] == {"files": 2, "reads": 2, "writes": 1}
        models = {m["model"]: m for m in v2.cost(Filters())["models"]}
        assert models["claude-x"]["cache_share"] == 0.9
        assert models["unknown"]["sessions_with_tokens"] is None  # no stats row: not recorded, not zero
        assert models["deepseek"]["sessions_with_cost"] == 1 and models["claude-x"]["sessions_with_cost"] is None
        assert sum(d["sessions"] for d in v2.shape(Filters())["durations"]) == 2

    def test_tokens_stand_under_the_model_that_used_them(self, db):
        """A session that changed its model gave all its tokens to the last one: 22% of them stood under the wrong model."""
        conn = db()
        conn.executemany("INSERT INTO replies (session_id, reply_id, ts, model, tokens_input, tokens_output, cost) VALUES ('a', ?, '', ?, ?, ?, ?)",
                         [("r1", "claude-x", 60, 30, None), ("r2", "other", 40, 20, 0.5)])
        conn.commit()
        models = {m["model"]: m for m in v2.cost(Filters())["models"]}
        assert [(models[m]["output"], models[m]["sessions"], models[m]["cost"]) for m in ("claude-x", "other")] == [(30, 1, None), (20, 1, 0.5)]
        b = next(m for m in models.values() if m["output"] == 400)  # its replies are not stored, so its totals count
        assert b["cost"] == 1.5 and v2.cost(Filters())["sessions_with_tokens"] == 2

    def test_health_reports_coverage(self, db):
        checks = {c["name"]: c for c in v2.health()["checks"]}
        assert (checks["Model recorded"]["covered"], checks["Model recorded"]["total"]) == (2, 3)
        assert (checks["Tool call outcome known"]["covered"], checks["Tool call outcome known"]["total"]) == (7, 8)

    def test_health_tells_an_open_gap_from_an_old_one(self, db):
        """Session a is of this month, b of the month before; c has no start, so it is in no period."""
        conn = db()
        conn.execute("UPDATE tool_calls SET duration_ms = CASE session_id WHEN 'b' THEN 5 END")
        conn.execute("UPDATE sessions SET created_at = ? WHERE id = 'b'", (_ago(40),))
        conn.execute("UPDATE sessions SET created_at = '' WHERE id = 'c'")
        conn.commit()
        took = {c["name"]: c for c in v2.health()["checks"]}["Tool call duration"]
        assert took["covered"] == 2 and took["recent"] == 0 and took["recent_total"] == 6 and took["recent_share"] == 0
        assert {c["name"]: c for c in v2.health()["checks"]}["Start time recorded"]["recent_share"] is None
        own = {c["name"]: c for c in v2.health(ran=("b", "c"))["checks"]}
        assert own["Token counts"]["total"] == 1 and own["Tool call duration"]["covered"] == 0


def test_a_prompt_says_how_long_it_was_worked_on(db, monkeypatch):
    """Until the last event before the next prompt; a background task that ended an hour later is no work."""
    from ww.dashboard import queries

    monkeypatch.setattr(queries, "get_db", db)
    conn = db()
    conn.execute("INSERT INTO sessions (id, ide, project, created_at) VALUES ('t', 'claude-code', 'alpha', '2026-12-01T10:00:00Z')")
    conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('t', ?, ?, ?, ?)", [
        (1, "user", "do it", "2026-12-01T10:00:00Z"), (2, "assistant", "On it.", "2026-12-01T10:03:00Z"),
        (4, "user", "<task-notification>done</task-notification>", "2026-12-01T11:30:00Z"),
        (5, "user", "thanks", "2026-12-01T11:40:00Z")])
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, seq_before, ts) VALUES ('t', 't3', 'Edit', 3, '2026-12-01T10:05:00Z')")
    conn.commit()
    events = queries.query_session_timeline("t")
    assert [(e["prompt"], e["seconds"]) for e in events if e["prompt"]] == [("do it", 300), ("thanks", 0)]
    assert all("seconds" not in e for e in events if not e["prompt"])


# ── Memory evidence ──────────────────────────────────────────────────────────

class FakeMem0:
    def __init__(self, entries):
        self.entries = entries

    def search(self, *a, **kw):
        raise AssertionError("search() bumps use_count; reading for the dashboard must not call it")

    def list_entries(self, filters=None, top_k=1000, user_id="default"):
        return self.entries[:top_k]


def _lesson(i, **meta):
    base = {"type": "lesson", "project": "alpha", "topic": "t", "state": "active",
            "source_session": "a", "use_count": i}
    return {"id": f"m{i}", "memory": f"lesson {i} about retries", "created_at": f"2026-11-0{i}T00:00:00Z",
            "metadata": {**base, **meta}}


@pytest.fixture
def memory_home(tmp_path):
    mem = tmp_path / ".ww" / "memory"
    mem.mkdir(parents=True)
    (tmp_path / ".ww" / places.MARKER).touch()
    (mem / "audit.log").write_text(
        "2026-11-24T01:00:00Z sync stop a tool=session-end lessons=4 ms=2000 ok\n"
        "2026-11-24T02:00:00Z sync stop a tool=session-end lessons=2 ms=4000 ok\n"
        '2026-11-25T01:00:00Z sync stop b tool=session-end lessons=0 ms=6000 error reason="store is locked"\n'
        "garbage line\n")
    (mem / "MEMORY.md").write_text("# MEMORY.md\n> Generated: 2026-11-24 06:29:58 UTC\n> Total entries: 976\n")
    (tmp_path / "CLAUDE.local.md").write_text(
        "# notes\n<!-- MEMORY:alpha START -->\n<!-- No stored memories yet -->\n<!-- MEMORY:alpha END -->\n")
    return tmp_path


class TestMemoryRoi:
    def run(self, home, entries=None):
        client = FakeMem0(entries if entries is not None else [_lesson(1), _lesson(2, source_session="b", use_count=0)])
        return roi.memory_roi(mem0_client=client, memory_dir=home / ".ww" / "memory", home=home)

    def test_capture_comes_from_the_audit_log(self, db, memory_home):
        c = self.run(memory_home)["capture"]
        assert (c["attempts"], c["ok"], c["errors"], c["lessons"]) == (3, 2, 1, 6)
        assert c["error_rate"] == round(1 / 3, 4) and c["unparsed_lines"] == 1
        assert c["error_reasons"] == [{"reason": "store is locked", "count": 1}]
        assert [d["day"] for d in c["daily"]] == ["2026-11-24", "2026-11-25"]

    def test_funnel_and_recall(self, db, memory_home):
        r = self.run(memory_home)
        assert [s["value"] for s in r["funnel"]] == [3, 2, 1]
        assert r["recall"]["calls"] == 1 and r["recall"]["recent"][0]["args"] == "retries"

    def test_every_figure_counts_the_same_sessions(self, db, memory_home):
        """One sentence said 82 of 598 sessions, the next 33 of 458: what a script ran was in the first only."""
        lessons = FakeMem0([_lesson(1), _lesson(2, source_session="b"), _lesson(3, source_session="never-recorded")])
        r = roi.memory_roi(mem0_client=lessons, memory_dir=memory_home, home=memory_home, ran=("b",))
        assert [s["value"] for s in r["funnel"]][:2] == [2, 1] and r["recall"]["of"] == 2
        assert r["verdicts"][0]["text"] == "2 lessons are stored. 1 of 2 sessions produced some."

    def test_what_followed_a_lookup(self, db, memory_home, monkeypatch):
        """Found and enough, found and then read anyway, found nothing; a script's lookups stay out."""
        monkeypatch.setattr(roi, "MIN_TURNS", 1)
        conn = db()
        conn.execute("INSERT INTO sessions (id, ide, project, model, created_at) VALUES ('d', 'claude-code', 'alpha', 'claude-x', '2026-12-01T10:00:00Z')")
        conn.execute("INSERT INTO sessions (id, ide, project, model, created_at) VALUES ('script', 'claude-code', 'x', 'claude-x', '2026-12-01T10:00:00Z')")
        for seq, minute in ((0, 0), (10, 10), (20, 20), (30, 59)):
            conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('d', ?, 'user', 'do it', ?)",
                         (seq, f"2026-12-01T10:{minute:02}:00Z"))
        ask = json.dumps({"command": "ww memory search 'tabs'"})
        for sid, seq, at, tool, args, result in (
                ("d", 1, "10:01", "Bash", ask, "tabs (lesson, active)"), ("d", 2, "10:04", "Edit", "{}", None),
                ("d", 11, "10:11", "Bash", ask, "tabs (lesson, active)"), ("d", 12, "10:12", "Read", "{}", None),
                ("d", 21, "10:21", "Bash", ask[:-2] + " --project alpha-worktrees\"}", "No matching memories found."), ("d", 22, "10:58", "Grep", "{}", None),
                ("d", 31, "11:05", "Edit", "{}", None),
                ("script", 1, "10:01", "Bash", ask, "No matching memories found.")):
            conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, result, seq_before, ts) VALUES (?,?,?,?,?,?,?)",
                         (sid, f"{sid}{seq}", tool, args, result, seq, f"2026-12-01T{at}:00Z"))
        conn.executemany("INSERT INTO replies (session_id, reply_id, seq, ts, tokens_input, tokens_output, tokens_cache_read) VALUES ('d',?,?,?,?,?,?)", [
            ("r1", 1, "2026-12-01T10:01:00Z", 5, 100, 1000), ("r2", 2, "2026-12-01T10:04:00Z", 5, 50, 2000),
            ("r3", 12, "2026-12-01T10:12:00Z", 10, 70, 500)])  # the third turn recorded none
        # OpenCode numbers its calls apart from its messages: the call numbered 0 belongs to the second prompt.
        conn.execute("INSERT INTO sessions (id, ide, project, model, created_at) VALUES ('o', 'opencode', 'x', 'glm', '2026-12-01T10:00:00Z')")
        conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('o', ?, 'user', 'do it', ?)",
                         [(0, "2026-12-01T10:00:00Z"), (1, "2026-12-01T10:20:00Z")])
        for seq, at, tool, args in ((0, "10:21", "mcp__memory__search", '{"query": "glm"}'), (1, "10:22", "Read", "{}")):
            conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, result, seq_before, ts) VALUES ('o',?,?,?,'[]',?,?)",
                         (f"o{seq}", tool, args, seq, f"2026-12-01T{at}:00Z"))
        conn.commit()
        r = roi.memory_roi(mem0_client=FakeMem0([_lesson(1)]), memory_dir=memory_home, home=memory_home, ran=("script",))
        c = r["recall"]
        assert (c["calls"], c["sessions"], c["of"]) == (5, 3, 5)
        assert (c["found"], c["enough"], c["nothing"], c["unknown"]) == (2, 1, 2, 1)
        assert sorted((m["args"], m["opened"]) for m in c["missed"]) == [("glm", 1), ("tabs", 1)]
        # The notes of alpha are under alpha: a search in alpha-worktrees asked nobody.
        assert {m["args"]: m["no_notes"] for m in c["missed"]} == {"glm": [], "tabs": ["alpha-worktrees"]}
        turns = {(t["model"], t["asked"]): t for t in c["turns"]}
        assert turns["claude-x", True]["turns"] == 3 and turns["claude-x", True]["minutes"] == 2  # 4, 2, and 1: 37 idle minutes left out
        t = turns["claude-x", True]
        assert (t["written"], t["read"], t["with_tokens"]) == (110, 1760, 2)  # 150 and 70, 3,010 and 510
        conn.execute("UPDATE replies SET model = 'claude-y' WHERE session_id = 'd'")
        conn.commit()
        turns = roi.memory_roi(mem0_client=FakeMem0([]), memory_dir=memory_home, home=memory_home, ran=("script",))["recall"]["turns"]
        assert not [t for t in turns if t["model"] == "claude-x" and t["with_tokens"]]  # a turn stands under the model that answered
        assert "Memory returned something for 2 of 4 lookups." in " ".join(v["text"] for v in r["verdicts"])

    def test_a_placeholder_block_counts_as_no_lessons(self, db, memory_home):
        r = self.run(memory_home)
        assert r["inject"]["snapshot_lines"] == 0
        assert r["inject"]["export"]["entries"] == 976
        assert "CLAUDE.local.md" not in " ".join(v["text"] for v in r["verdicts"])  # sessions get notes another way

    def test_only_a_session_that_never_got_through_is_lost(self, db, memory_home):
        log = memory_home / ".ww" / "memory" / "audit.log"

        def verdict():
            return next(v for v in self.run(memory_home)["verdicts"] if "captured" in v["text"])
        assert verdict() == {"tone": "bad", "text": "The lessons of 1 of 2 sessions were never captured: every attempt failed."}
        log.write_text(log.read_text() + "2026-11-26T01:00:00Z sync stop b tool=session-end lessons=1 ms=9 ok\n")
        assert verdict()["tone"] == "good" and "1 of them after a failed attempt." in verdict()["text"]

    def test_the_notes_a_new_session_is_handed(self, db, memory_home):
        own = memory_home / ".ww"
        (own / "features").mkdir()
        for name, rest in (("with", "projects: [{name: alpha}]"), ("bare", "projects: []"), ("gone", "status: archived"), ("torn", "{")):
            (own / "features" / f"{name}.yaml").write_text(f"name: {name}\n{rest}\n")
        notes = own / "memory" / "feature-notes"
        notes.mkdir()
        (notes / "with.md").write_text("<!-- MEMORY:with START -->\n## Notes\n" + "- [lesson] x\n" * 7)
        r = self.run(memory_home)
        assert [(f["feature"], f["notes"], f["projects"]) for f in r["inject"]["notes"]["features"]] == [("with", 5, 1), ("bare", 0, 0)]
        assert {"tone": "good", "text": "New sessions of 1 of 2 active features are handed notes from earlier sessions."} in r["verdicts"]
        (notes / "off").touch()
        assert "Handing notes to new sessions is switched off." in [v["text"] for v in self.run(memory_home)["verdicts"]]

    def test_a_filled_block_is_counted(self, db, memory_home):
        (memory_home / "CLAUDE.local.md").write_text(
            "<!-- MEMORY:alpha START -->\n## Memory Snapshot\n- one\n- two\n<!-- MEMORY:alpha END -->\n")
        assert self.run(memory_home)["inject"]["snapshot_lines"] == 3

    def test_a_summary_is_the_one_the_session_shows(self, db, memory_home):
        """Session a holds only notes of `knowledge summarize`: its row says "No summary yet"."""
        r = self.run(memory_home)
        assert (r["summaries"]["count"], r["summaries"]["notes"]) == (0, 1)
        assert not any("summary" in v["text"] for v in r["verdicts"])
        conn = roi.get_db()
        conn.execute("UPDATE session_summaries SET outcome = 'Fixed the retries.', outcome_at = '2026-12-14T10:00:00.000Z'")
        conn.commit()
        r = self.run(memory_home)
        assert (r["summaries"]["count"], r["summaries"]["last"][:10], r["summaries"]["notes"]) == (1, "2026-12-14", 1)
        assert any(v["text"] == "1 of 3 sessions have a summary; the newest is from 2026-12-14." for v in r["verdicts"])

    def test_an_unreadable_store_is_reported_not_zeroed(self, db, memory_home):
        class Broken:
            def list_entries(self, **kw):
                raise RuntimeError("Storage folder is already accessed")

        r = roi.memory_roi(mem0_client=Broken(), memory_dir=memory_home / ".ww" / "memory", home=memory_home)
        assert r["store"] is None and "already accessed" in r["store_error"]
        assert r["funnel"][1]["value"] is None

    def test_browse_filters_and_never_searches(self):
        client = FakeMem0([_lesson(1), _lesson(2, type="convention"), _lesson(3, project="beta")])
        assert roi.memories(mem0_client=client)["total"] == 3
        assert [r["id"] for r in roi.memories(type_="convention", mem0_client=client)["rows"]] == ["m2"]
        assert [r["id"] for r in roi.memories(project="beta", mem0_client=client)["rows"]] == ["m3"]
        assert roi.memories(q="LESSON 3", mem0_client=client)["rows"][0]["id"] == "m3"
        assert [r["id"] for r in roi.memories(mem0_client=client)["rows"]] == ["m3", "m2", "m1"]  # newest first


class TestClaudesOwnNotes:
    """web-dashboard DSGN-EM, TST-HS."""

    @pytest.fixture
    def notes(self, db, tmp_path, monkeypatch):
        """Notes of two projects, written at 20:00 local time in a zone behind UTC; and the client that asks for them."""
        monkeypatch.setattr(claude_memory, "claude_dir", lambda _: tmp_path / "claude")
        monkeypatch.setenv("TZ", "XXX8")
        time.tzset()
        for day, folder, name, kind, says, session in (
                (10, "-home-u-project-shop", "refund-window", "project", "Refunds are allowed for 30 days", "a"),
                (12, "-home-u-project-shop", "release-memories", "feedback", "Release on Fridays", "b"),
                (11, "-home-u-code-ledger", "invoice-numbers", "project", "<b>Invoices</b> count from 1", "c")):
            path = tmp_path / "claude" / "projects" / folder / "memory" / f"{name}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'---\nname: {name}\ndescription: "{says}"\nmetadata:\n  type: {kind}\n  originSessionId: {session}\n---\n\n'
                            f"The whole text of {name}.\n", encoding="utf-8")
            at = datetime(2026, 3, day, 20).timestamp()
            os.utime(path, (at, at))
        yield lambda **asked: TestClient(app).get("/api/v2/memory/own", params=asked)
        monkeypatch.undo()
        time.tzset()

    def names(self, answer):
        return [n["name"] for n in answer.json()["rows"]]

    def test_every_note_with_its_project_type_file_and_local_date(self, notes, tmp_path):
        d = notes().json()
        assert [(n["name"], n["project"], n["type"], n["changed"]) for n in d["rows"]] == [
            ("release-memories", "shop", "feedback", "2026-03-12"), ("invoice-numbers", "ledger", "project", "2026-03-11"),
            ("refund-window", "shop", "project", "2026-03-10")]
        assert d["rows"][2]["memory"] == "Refunds are allowed for 30 days" and d["rows"][2]["text"] == "The whole text of refund-window."
        assert d["rows"][2]["file"] == str(tmp_path / "claude/projects/-home-u-project-shop/memory/refund-window.md")
        assert (d["total"], d["unread"]) == (3, []) and d["by_project"] == [{"value": "shop", "count": 2}, {"value": "ledger", "count": 1}]
        assert d["by_type"] == [{"value": "project", "count": 2}, {"value": "feedback", "count": 1}]

    @pytest.mark.parametrize("question", ["memory", "refund window", "invoice", "apple pie", "release invoices"])
    def test_a_question_finds_what_the_command_finds(self, notes, question):
        assert self.names(notes(q=question)) == [n["name"] for n in claude_memory.find(question)[0]]

    def test_the_choices_narrow_the_notes(self, notes):
        assert self.names(notes(project="ledger")) == ["invoice-numbers"]
        assert self.names(notes(type="feedback")) == ["release-memories"]
        assert self.names(notes(q="refund", type="feedback")) == [] == self.names(notes(q="refund", project="ledger"))
        d = notes(limit=1).json()
        assert (len(d["rows"]), d["total"]) == (1, 3) and notes(limit=0).status_code == 422

    def test_only_mine_leaves_out_what_a_script_s_session_wrote(self, notes, monkeypatch):
        monkeypatch.setattr("ww.dashboard.app._ran", lambda mine: ("b",) if mine else ())
        assert self.names(notes(mine=True)) == ["invoice-numbers", "refund-window"] and len(self.names(notes())) == 3

    def test_a_file_that_cannot_be_read_is_named(self, notes, tmp_path):
        gone = tmp_path / "claude/projects/-home-u-project-shop/memory/gone.md"
        gone.symlink_to("nowhere.md")
        assert notes().json()["unread"] == [str(gone)] and len(self.names(notes())) == 3

    def test_a_note_with_a_strange_head_costs_only_itself(self, notes, tmp_path):
        for n, head in enumerate(["created: 2026-02-30", "tags: " + "[" * 5000, 'name: "\\ud800"', 'metadata: {type: "\\ud800"}']):
            (tmp_path / f"claude/projects/-home-u-project-shop/memory/bad{n}.md").write_text(f"---\n{head}\n---\nvoucher\n", encoding="utf-8")
        assert notes().status_code == 200 and len(self.names(notes())) == 7

    def test_a_long_note_is_cut_and_says_so(self, notes, tmp_path):
        (tmp_path / "claude/projects/-home-u-project-shop/memory/long.md").write_text("voucher " * 1_000_000, encoding="utf-8")
        answer = notes()
        row = next(n for n in answer.json()["rows"] if n["name"] == "long")
        assert len(answer.content) < 100_000 and row["cut"] and row["text"].startswith("voucher voucher")
        assert not any(n["cut"] for n in answer.json()["rows"] if n["name"] != "long")

    def test_a_link_out_of_the_memory_folders_is_not_followed(self, notes, tmp_path):
        folder = tmp_path / "claude/projects/-home-u-project-shop/memory"
        (tmp_path / "private.md").write_text("voucher secret", encoding="utf-8")
        (folder / "link.md").symlink_to(tmp_path / "private.md")
        (folder / "again.md").symlink_to(tmp_path / "claude/projects/-home-u-code-ledger/memory/invoice-numbers.md")
        d = notes()
        assert "secret" not in d.text and d.json()["unread"] == [str(folder / "link.md")] and len(self.names(d)) == 3
        assert [n["name"] for n in claude_memory.find("voucher")[0]] == ["link"], "the command follows it: the user can open the file"

    def test_a_memory_folder_that_is_a_link_is_read(self, notes, tmp_path):
        (tmp_path / "kept").mkdir()
        (tmp_path / "kept" / "voucher.md").write_text("voucher rules", encoding="utf-8")
        (tmp_path / "claude/projects/-home-u-project-kept").mkdir()
        (tmp_path / "claude/projects/-home-u-project-kept/memory").symlink_to(tmp_path / "kept")
        assert "voucher" in self.names(notes()) and notes().json()["unread"] == []

    def test_a_request_reads_each_note_once_however_many_names_were_asked_for(self, notes, memory_home, monkeypatch):
        conn = roi.get_db()
        conn.executemany("INSERT INTO tool_calls (session_id, call_id, tool, tool_type, args, result, seq_before, ts, is_error) VALUES (?,?,?,?,?,?,?,?,?)",
                         [("a", f"q{n}", "Bash", "builtin", json.dumps({"command": f"ww memory search tabs --project {name}"}),
                           "No matching memories found.", 90 + n, _ago(2), 0) for n, name in enumerate(["ledger", "shop", "nobody", "somebody", "home"])])
        conn.commit()
        read, real = Counter(), claude_memory._read
        monkeypatch.setattr(claude_memory, "_read", lambda path, *rest: read.update([path.name]) or real(path, *rest))
        missed = TestMemoryRoi().run(memory_home)["recall"]["missed"]
        nothing = {m["searched_in"][0]: bool(m["no_notes"]) for m in missed if m["searched_in"]}
        assert nothing["ledger"] is False and nothing["nobody"] is nothing["home"] is True
        assert len(read) == 3 and max(read.values()) == 1
        read.clear()
        notes(q="refund", limit=1)
        assert len(read) == 3 and max(read.values()) == 1

    def test_who_may_read_the_lessons_may_read_the_notes_and_nobody_else(self, notes, monkeypatch):
        monkeypatch.delenv("WW_DASHBOARD_PASSWORD", raising=False)
        for path in ("/api/v2/memories", "/api/v2/memory/own"):
            answer = TestClient(app, base_url="http://evil.example").get(path)
            assert answer.status_code == 403 and "Refunds" not in answer.text
        monkeypatch.setenv("WW_DASHBOARD_PASSWORD", "s3cret")
        for path in ("/api/v2/memories", "/api/v2/memory/own"):
            answer = TestClient(app).get(path)
            assert answer.status_code == 401 and "Refunds" not in answer.text
        assert TestClient(app).get("/api/v2/memory/own", auth=("coworker", "s3cret")).json()["total"] == 3

    def test_a_project_of_these_notes_is_no_name_without_notes(self, notes, memory_home):
        conn = roi.get_db()
        conn.executemany("INSERT INTO tool_calls (session_id, call_id, tool, tool_type, args, result, seq_before, ts, is_error) VALUES (?,?,?,?,?,?,?,?,?)",
                         [("a", f"q{n}", "Bash", "builtin", json.dumps({"command": f"ww memory search tabs --project {name}"}),
                           "No matching memories found.", 90 + n, _ago(2), 0) for n, name in enumerate(["ledger", "nobody"])])
        conn.commit()
        missed = TestMemoryRoi().run(memory_home)["recall"]["missed"]
        no_notes = {name: m["no_notes"] for m in missed for name in m["searched_in"]}
        assert no_notes["ledger"] == [] and no_notes["nobody"] == ["nobody"]


# ── Routes and page files ────────────────────────────────────────────────────

V2_ROUTES = ["/api/v2/filters", "/api/v2/pulse?ide=claude-code&days=30", "/api/v2/friction",
             "/api/v2/friction/tool?tool=Edit", "/api/v2/adoption", "/api/v2/adoption/sessions?key=plan",
             "/api/v2/prompts", "/api/v2/shape", "/api/v2/cost", "/api/v2/sessions?sort=errors&limit=5",
             "/api/v2/tools", "/api/v2/files", "/api/v2/projects?project=alpha", "/api/v2/health"]


@pytest.mark.parametrize("route", V2_ROUTES)
def test_every_v2_route_answers(db, route):
    r = TestClient(app).get(route)
    assert r.status_code == 200, r.text


def test_memory_routes_use_the_injected_store(db, memory_home, monkeypatch):
    from ww.memory.mem0_client import Mem0Client
    monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls, **kw: FakeMem0([_lesson(1)])))
    monkeypatch.setenv("HOME", str(memory_home))
    client = TestClient(app)
    assert client.get("/api/v2/memory-roi").json()["store"]["total"] == 1
    assert client.get("/api/v2/memories?q=retries").json()["total"] == 1


def test_a_skill_counts_when_it_is_typed_and_once_when_resumed(db, monkeypatch):
    monkeypatch.setattr(v2, "_installed_skills", lambda: {"feature"})
    conn = db()
    typed = "<command-message>{0}</command-message>\n<command-name>/{0}</command-name>"
    conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?,?,?,?,?)", [
        ("a", 11, "user", typed.format("feature"), "2026-12-01T00:00:01Z"),  # installed, never loaded by the agent
        ("a", 12, "user", typed.format("commit"), "2026-12-01T00:00:02Z"),
        ("c", 12, "user", typed.format("commit"), "2026-12-01T00:00:02Z"),  # the same one, in the resumed session
        ("a", 13, "user", typed.format("plug:in"), "2026-12-01T00:00:03Z"),
        ("a", 14, "user", typed.format("clear"), "2026-12-01T00:00:04Z"),  # Claude Code's own command
        ("a", 15, "user", "What does <command-name>/commit</command-name> do?", "2026-12-01T00:00:05Z")])
    conn.executemany("INSERT INTO tool_calls (session_id, call_id, tool, args, seq_before, ts) VALUES (?,?,?,?,?,?)", [
        ("a", "s1", "Skill", '{"skill": "commit"}', 20, "2026-12-03T00:00:00Z"),
        ("c", "s1", "Skill", '{"skill": "commit"}', 20, "2026-12-03T00:00:00Z"),  # the resumed session's copy
        ("b", "s2", "Skill", '{"name": "commit"}', 20, "2026-12-02T00:00:00Z")])
    conn.commit()
    conn.close()
    skills = {s.pop("skill"): s for s in v2.tools(Filters())["skills"]}
    assert len(skills["commit"].pop("trend")) == v2.TREND_WEEKS  # the weeks are counted by test_the_trend_of_a_skill_goes_by_week
    assert skills["commit"] == {"calls": 3, "loaded": 2, "typed": 1, "sessions": 2, "last_used": "2026-12-03T00:00:00Z"}
    assert skills["feature"]["typed"] == 1 and skills["plug:in"]["typed"] == 1
    assert set(skills) == {"commit", "feature", "plug:in"}
    # The filters narrow what is counted, not what is known to be a skill.
    assert [s["skill"] for s in v2.tools(Filters(ide="opencode"))["skills"]] == ["commit"]


def test_the_trend_of_a_skill_goes_by_week():
    """The wave after "Last used": uses in each 7 days over the last 13 weeks, the last 7 days last."""
    from datetime import datetime, timezone
    now = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
    assert v2._week("2026-12-16T01:00:00Z", now) == 12 and v2._week("2026-12-09T00:00:00Z", now) == 11
    assert v2._week("2026-09-17T00:00:00Z", now) == 0  # 13 weeks back, less a day
    assert v2._week("2026-09-15T00:00:00Z", now) is None and v2._week("2027-01-01T00:00:00Z", now) is None
    assert v2._week("", now) is None and v2._week("2026-12-16T01:00:00", now) == 12  # no zone: taken as UTC


def test_a_call_of_another_agent_is_no_retry(db):
    """Two sub-agents work at the same time: their calls stand between each other in the session."""
    conn = db()
    conn.executemany("INSERT INTO tool_calls (session_id, call_id, tool, args, parent_call_id, seq_before, ts, is_error) "
                     "VALUES ('a', ?, 'Par', '{}', ?, ?, '', ?)",
                     [("p1", "x", 900, 1), ("p2", "y", 901, 0), ("p3", "y", 902, 1), ("p4", "x", 903, 0)])
    conn.commit()
    conn.close()
    par = next(t for t in v2.friction(Filters())["tools"] if t["tool"] == "Par")
    assert (par["errors"], par["retries"]) == (2, 1)  # p1 and p4 are of one agent; p3 is the last of its own


def test_the_time_of_a_tool_is_the_median_of_the_calls_that_have_one(db):
    conn = db()
    conn.executemany("INSERT INTO tool_calls (session_id, call_id, tool, args, duration_ms, ts) VALUES ('a', ?, 'Timed', '{}', ?, '')",
                     [("t1", 0), ("t2", None), ("t3", 100), ("t4", 300), ("night", 9_000_000)])
    conn.commit()
    conn.close()
    assert next(t for t in v2.tools(Filters())["tools"] if t["tool"] == "Timed")["median_ms"] == 300


class TestPageFiles:
    static = resource_files("ww.dashboard") / "static"

    def sources(self):
        return {f.name: f.read_text() for f in (self.static / "app").iterdir() if f.name.endswith(".js")}

    def test_index_loads_the_module_entry_and_stylesheet(self):
        html = (self.static / "dashboard" / "index.html").read_text()
        assert 'type="module" src="/app/main.js' in html and "/app.css" in html

    def test_the_navigation_groups_the_pages(self):
        main = (self.static / "app" / "main.js").read_text()
        pages = main[main.index("const PAGES = ["):main.index("\n];", main.index("const PAGES = ["))]
        rows = re.findall(r'path: "(\w*)", label: "([^"]+)".*?(?:group: "(\w+)")? }', pages)
        groups = {}
        for path, label, group in rows:
            groups.setdefault(group, []).append(label)
        assert list(groups.items()) == [
            ("", ["Overview"]), ("Session", ["Live", "Session history"]),
            ("Analysis", ["Memory", "Tools and skills", "Files", "Projects", "Rules", "Settings", "Data health"]),
            ("Insight", ["Insights", "Evolution"])]
        paths = {label: path for path, label, _ in rows}
        assert paths["Live"] == "live" and paths["Session history"] == "sessions"  # an old address still opens
        assert main.index('href: site.specs }, sign(SHEET), "Spec"') > main.index("PAGES.filter((p) => p.group === group)")

    def test_a_figure_keeps_its_distance_from_the_next_column(self):
        # 16 sessions, last used "5 mo ago", read as "165 mo ago" when the two touched.
        assert "td.num + td:not(.num) { padding-left: 1.8rem; }" in (self.static / "app.css").read_text()

    def test_a_long_model_id_cannot_widen_the_session_tables(self):
        # A router-wrapped model id is one unbreakable word of 68 characters.
        # Unbounded, it widened the table and pushed Cost out of its wrapper.
        # Wrapped at 14rem it still made Model the second-widest column, so it is
        # now one line the width of an ordinary id, with the full id on hover.
        assert 'h("span", { class: "model-id", title: r.model }, r.model)' in self.sources()["pages-core.js"]
        css = (self.static / "app.css").read_text()
        rule = css[css.index(".model-id {"):].split("}")[0]
        assert "max-width: 8.5rem" in rule
        for part in ("white-space: nowrap", "overflow: hidden", "text-overflow: ellipsis"):
            assert part in rule

    def test_the_sessions_table_has_columns_the_user_can_drag(self):
        # Only the Session history opts in, with its list and its finds; the shared table stays as it was elsewhere.
        src = self.sources()
        assert 'resize: "sessions"' in src["pages-core.js"] and 'resize: "search"' in src["pages-core.js"]
        assert sum(text.count("resize:") for text in src.values()) == 2
        ui = src["ui.js"]
        assert "if (resize) resizable(tbl, head, cols, resize);" in ui
        assert "if (!moved) return;" in ui, "a click on a column edge must not count as a resize"
        css = (self.static / "app.css").read_text()
        assert "table.is-resized { table-layout: fixed; }" in css and ".col-grip {" in css

    def test_every_import_resolves(self):
        src = self.sources()
        for name, text in src.items():
            for target in re.findall(r'from "\./([\w\-]+\.js)"', text):
                assert target in src, f"{name} imports missing {target}"

    def test_pages_never_parse_recorded_text_as_markup(self):
        # Prompts, tool arguments and file paths are shown verbatim.
        for name, text in self.sources().items():
            assert "innerHTML" not in text.replace("never innerHTML", ""), f"{name} uses innerHTML"
            assert "insertAdjacentHTML" not in text and "document.write" not in text

    def test_requests_are_built_from_the_origin(self):
        # A page opened as http://user:password@host/ cannot make relative
        # requests; every fetch must start from location.origin.
        main = self.sources()["main.js"]
        assert 'const API = location.origin + "/api/";' in main
        assert main.count("fetch(") == main.count("fetch(API + ") == 1
        for name, text in self.sources().items():
            if name != "main.js":
                assert "fetch(" not in text, f"{name} must call api() or post(), not fetch()"

    def test_static_files_must_be_revalidated(self):
        r = TestClient(app).get("/app/ui.js")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"


def _live_record(folder, name, **fields):
    (folder / name).write_text("".join(f"{k}={v}\n" for k, v in fields.items()), encoding="utf-8")


def _live_folder(tmp_path, monkeypatch, alive=None, watched=False):
    """A folder of state records, and what Claude Code's list of running sessions answers."""
    from ww.dashboard import live

    folder = tmp_path / "live"
    folder.mkdir()
    monkeypatch.setattr(live, "live_dir", lambda: folder)
    monkeypatch.setattr(live, "running", lambda now: (alive, watched))
    return live, folder


def test_live_sessions_add_what_happened_since_the_last_stop(db, tmp_path, monkeypatch):
    live, folder = _live_folder(tmp_path, monkeypatch)  # the list cannot be asked
    now = 2_000_000_000
    _live_record(folder, "a", state="working", since=now - 30, last=now - 5, turn=now - 120,
                 prompts=1, tools=3, tmux="main", cwd="/p/alpha")
    # Never imported, and silent for an hour while "waiting": the terminal may be gone.
    _live_record(folder, "fresh", state="waiting", since=now - 3700, last=now - 3600, turn="",
                 prompts=1, tools=0, tmux="", cwd="/p/gamma")
    _live_record(folder, "old", state="idle", since=now - 200_000, last=now - 200_000)
    _live_record(folder, ".a.123", state="working", last=now)  # a record being written

    body = live.live_sessions(now=now)
    by_id = {s["id"]: s for s in body["sessions"]}
    assert body["now"] == now and set(by_id) == {"a", "fresh"}

    a = by_id["a"]  # the database has 2 prompts, 5 tool calls and 20 active minutes for it
    assert (a["state"], a["since"], a["tmux"], a["project"]) == ("working", now - 30, "main", "alpha")
    assert (a["prompts"], a["tool_count"], a["active_min"]) == (3, 8, 22)

    fresh = by_id["fresh"]
    assert (fresh["state"], fresh["since"], fresh["tmux"], fresh["project"]) == ("unknown", now - 3600, None, "gamma")
    assert (fresh["prompts"], fresh["tool_count"], fresh["active_min"]) == (1, 0, None)


def test_a_session_that_left_the_running_list_is_closed(db, tmp_path, monkeypatch):
    """No hook fires when a process is killed; Claude Code's own list says it is gone."""
    now = 2_000_000_000
    live, folder = _live_folder(tmp_path, monkeypatch, alive={}, watched=True)
    _live_record(folder, "killed", state="working", since=now - 900, last=now - 600, prompts=1, tools=4,
                 tmux="main", cwd="/p/alpha", tool="Bash", detail="Run the tests")
    _live_record(folder, "new", state="idle", since=now - 2, last=now - 2, cwd="/p/alpha")
    _live_record(folder, "left", state="ended", since=now - 50, last=now - 50, cwd="/p/alpha")

    by_id = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    # The list was asked a moment ago and held it then, so it closed now.
    assert (by_id["killed"]["state"], by_id["killed"]["since"], by_id["killed"]["tool"]) == ("ended", now, None)
    assert by_id["killed"]["tool_count"] == 4 and by_id["killed"]["tmux"] == "main"
    assert by_id["new"]["state"] == "idle"  # the list may not hold a session this new yet
    assert (by_id["left"]["state"], by_id["left"]["since"]) == ("ended", now - 50)

    # The record keeps the time, so it does not move at the next request.
    again = {s["id"]: s for s in live.live_sessions(now=now + 30)["sessions"]}
    assert (again["killed"]["state"], again["killed"]["since"]) == ("ended", now)
    assert not list(folder.glob(".*")), "a half-written record was left"


def test_closing_a_session_does_not_undo_a_newer_event(tmp_path):
    """A hook can write the record between the moment it is read and the moment it is closed."""
    from ww.dashboard import live

    _live_record(tmp_path, "a", state="working", last=1)
    read = live._read(tmp_path / "a")
    _live_record(tmp_path, "a", state="idle", last=2)
    live._close(tmp_path / "a", read, 5)
    assert live._read(tmp_path / "a")["state"] == "idle"
    live._close(tmp_path / "a", live._read(tmp_path / "a"), 5)
    assert live._read(tmp_path / "a")["state"] == "ended"


def test_a_session_found_closed_later_keeps_the_time_of_its_last_event(db, tmp_path, monkeypatch):
    now = 2_000_000_000
    live, folder = _live_folder(tmp_path, monkeypatch, alive={}, watched=False)  # nobody was looking
    _live_record(folder, "killed", state="idle", since=now - 900, last=now - 600, cwd="/p/alpha")
    (session,) = live.live_sessions(now=now)["sessions"]
    assert (session["state"], session["since"]) == ("ended", now - 600)


def test_the_running_list_gives_the_state_and_the_sessions_no_hook_recorded(db, tmp_path, monkeypatch):
    now = 2_000_000_000
    alive = {
        "a": {"sessionId": "a", "pid": 11, "status": "waiting", "waitingFor": "input needed", "name": "Fix the build"},
        "bare": {"sessionId": "bare", "pid": 12, "status": "busy", "cwd": "/p/beta", "name": "Photo fix"},
    }
    live, folder = _live_folder(tmp_path, monkeypatch, alive=alive)
    # The hook last saw a tool start; Claude Code says it now waits for the user.
    _live_record(folder, "a", state="working", since=now - 300, last=now - 40, cwd="/p/alpha", tool="Bash", detail="ls")

    by_id = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    a = by_id["a"]
    assert (a["state"], a["since"], a["waiting_for"], a["name"]) == ("waiting", now - 40, "input needed", "Fix the build")
    assert (a["tool"], a["detail"]) == ("Bash", "ls")
    bare = by_id["bare"]
    assert (bare["state"], bare["since"], bare["project"], bare["name"]) == ("working", None, "beta", "Photo fix")
    assert (bare["prompts"], bare["tool_count"], bare["waiting_for"]) == (None, None, None)  # not counted, which is not 0
    assert sorted(p.name for p in folder.iterdir()) == ["a"]  # nothing is written for a running session


def test_the_running_list_is_read_from_claude_code(tmp_path, monkeypatch):
    from ww.dashboard import live

    fake = tmp_path / "claude"
    fake.write_text("""#!/bin/sh
[ "$1 $2" = "agents --json" ] || exit 2
echo '[{"sessionId": "run", "pid": 7, "status": "busy"}, {"sessionId": "stopped", "state": "blocked"}, 3]'
""", encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setattr(live, "_claude", lambda: str(fake))
    assert list(live._ask_claude()) == ["run"]  # a stopped background session has no process

    fake.write_text("#!/bin/sh\necho not json\n", encoding="utf-8")
    assert live._ask_claude() is None
    monkeypatch.setattr(live, "_claude", lambda: None)
    assert live._ask_claude() is None


def test_a_session_whose_reply_ended_with_a_question_waits_for_the_user(db, tmp_path, monkeypatch):
    """Claude Code calls it idle once the reply is finished; the record holds the question it ended with."""
    now = 2_000_000_000
    alive = {"asked": {"sessionId": "asked", "status": "idle"}, "done": {"sessionId": "done", "status": "idle"},
             "busy": {"sessionId": "busy", "status": "busy"}}
    live, folder = _live_folder(tmp_path, monkeypatch, alive=alive, watched=True)
    _live_record(folder, "asked", state="idle", since=now - 300, last=now - 300, cwd="/p/alpha",
                 question="Should I merge PR #76 = and restart?")
    _live_record(folder, "done", state="idle", since=now - 300, last=now - 300, cwd="/p/alpha", question="",
                 reply="Merged and deployed.")
    _live_record(folder, "busy", state="idle", since=now - 300, last=now - 300, cwd="/p/alpha", question="An old one?",
                 reply="Said before this turn.")
    _live_record(folder, "gone", state="idle", since=now - 300, last=now - 300, cwd="/p/alpha", question="Too late?")

    by_id = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    asked = by_id["asked"]
    assert (asked["state"], asked["since"], asked["question"]) == ("waiting", now - 300, "Should I merge PR #76 = and restart?")
    assert (by_id["done"]["state"], by_id["done"]["question"]) == ("idle", None)
    # What Claude said last: the question, or how its reply ended, also while the next turn runs.
    assert (by_id["done"]["reply"], asked["reply"]) == ("Merged and deployed.", asked["question"])
    assert by_id["busy"]["reply"] == "Said before this turn."
    assert (by_id["busy"]["state"], by_id["busy"]["question"]) == ("working", None)  # it is at work again
    assert (by_id["gone"]["state"], by_id["gone"]["question"]) == ("ended", None)  # nobody is left to answer


def test_a_program_in_the_background_does_not_hide_that_the_session_waits(db, tmp_path, monkeypatch):
    """Claude Code lists a session as busy as long as a program it started runs, also when its turn has ended."""
    now = 2_000_000_000
    alive = {sid: {"sessionId": sid, "status": "busy", "background": True} for sid in ("asked", "merge", "copies")}
    live, folder = _live_folder(tmp_path, monkeypatch, alive=alive, watched=True)
    common = {"state": "idle", "since": now - 5000, "last": now - 5000, "turn": now - 5060, "cwd": "/p/alpha"}
    _live_record(folder, "asked", **common, question="Which one?", reply="Which one?", ready="")
    _live_record(folder, "merge", **common, question="Shall I merge it?", reply="Shall I merge it?", ready="merge")
    _live_record(folder, "copies", **common, question="", reply="The copy runs.", ready="")

    by_id = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    assert (by_id["asked"]["state"], by_id["asked"]["since"], by_id["asked"]["question"]) == ("waiting", now - 5000, "Which one?")
    assert (by_id["merge"]["state"], by_id["merge"]["ready_for"]) == ("ready", "merge")
    assert (by_id["copies"]["state"], by_id["copies"]["background"]) == ("working", True)
    assert not by_id["copies"]["active_min"]  # the program's time is not the session's


def test_a_program_in_the_background_is_told_from_a_turn(tmp_path, monkeypatch):
    from ww.dashboard import live

    monkeypatch.setenv("HOME", str(tmp_path))
    own = tmp_path / ".claude" / "sessions"
    own.mkdir(parents=True)
    for pid, sid, status in ((1, "program", "shell"), (2, "turn", "busy"), (3, "before", "shell")):
        (own / f"{pid}.json").write_text(json.dumps({"sessionId": sid, "status": status}), encoding="utf-8")
    (own / "5.json").write_text("{ half", encoding="utf-8")
    listed = [{"sessionId": sid, "pid": pid, "status": "busy"} for pid, sid in
              ((1, "program"), (2, "turn"), (3, "now"), (4, "no-file"), (5, "half"))]
    monkeypatch.setattr(live, "_claude", lambda: "claude")
    monkeypatch.setattr(live, "_run", lambda *command: json.dumps(listed) if command[0] == "claude" else "")
    # 3 belonged to another session before; without a readable file the list's word stands
    assert [sid for sid, e in live._ask_claude().items() if e["background"]] == ["program"]


def test_a_session_whose_work_is_finished_is_ready(db, tmp_path, monkeypatch):
    from ww.analytics.db import get_db

    now = 2_000_000_000
    alive = {sid: {"sessionId": sid, "status": status} for sid, status in
             (("merge", "idle"), ("done", "idle"), ("busy", "busy"), ("a", "idle"))}
    live, folder = _live_folder(tmp_path, monkeypatch, alive=alive, watched=True)
    common = {"state": "idle", "since": now - 300, "last": now - 300, "cwd": "/p/alpha"}
    _live_record(folder, "merge", **common, question="Shall I merge it?", reply="Shall I merge it?", ready="merge")
    _live_record(folder, "done", **common, question="", reply="All deployed.", ready="done")
    _live_record(folder, "busy", **common, question="Shall I merge it?", reply="Shall I merge it?", ready="merge")
    # Its last Stop was before the hooks recorded this: the reply is read from the database.
    _live_record(folder, "a", **common, question="")
    conn = get_db()
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('a', 9, 'assistant', ?, 'x')",
                 ("Tests pass.\n\n❓ Shall I commit it?",))
    conn.commit()
    conn.close()

    by_id = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    got = {sid: (s["state"], s["ready_for"], s["question"], s["reply"]) for sid, s in by_id.items()}
    assert got == {
        "merge": ("ready", "merge", "Shall I merge it?", "Shall I merge it?"),
        "done": ("ready", "done", None, "All deployed."),
        "busy": ("working", None, None, "Shall I merge it?"),
        "a": ("ready", "commit", "❓ Shall I commit it?", "❓ Shall I commit it?"),
    }


def test_the_context_of_a_session_is_read_from_the_end_of_its_transcript(tmp_path, monkeypatch):
    """The status line's number: the tokens of the last reply's request, as a share of the model's window."""
    from ww.dashboard import live

    monkeypatch.setattr(live.Path, "home", lambda: tmp_path)
    folder = tmp_path / ".claude" / "projects" / "-p-alpha"
    folder.mkdir(parents=True)

    def reply(read, model="claude-opus-5-5", **more):
        return {"type": "assistant", "message": {"model": model, "usage": {
            "input_tokens": 2, "cache_read_input_tokens": read, "cache_creation_input_tokens": 1000, "output_tokens": 9}}, **more}

    def context(*lines):
        with (folder / "s1.jsonl").open("a") as file:
            file.writelines(json.dumps(line) + "\n" for line in lines)
        return live._context("s1")

    assert live._context("s1") is None  # no transcript
    assert context({"type": "user", "message": {"content": "x" * live.TAIL_BYTES}}) is None  # no reply yet
    assert context(reply(100_000), reply(223_738)) == {"tokens": 224_740, "percent": 22}
    # A subagent's reply and a message with no request behind it are not the session's context.
    assert context(reply(5, isSidechain=True), {"type": "assistant", "message": {"usage": {"input_tokens": 0}}})["tokens"] == 224_740
    assert context({"type": "system", "compactMetadata": {"preTokens": 370_000}}) == {
        "tokens": None, "percent": None, "compacted": 370_000}  # no reply since
    # What is written after it can be longer than the piece that is read first.
    assert context({"type": "user", "message": {"content": "x" * live.TAIL_BYTES}})["compacted"] == 370_000
    assert context(reply(9_000, model="some-model")) == {"tokens": 10_002, "percent": None}


def test_a_live_session_gives_the_last_prompt_and_the_question_of_a_choice(db, tmp_path, monkeypatch):
    now = 2_000_000_000
    alive = {"a": {"sessionId": "a", "status": "waiting", "waitingFor": "input needed"},
             "c": {"sessionId": "c", "status": "busy"}}
    live, folder = _live_folder(tmp_path, monkeypatch, alive=alive, watched=True)
    # A turn that runs: the record has its prompt, and the choice the session has put before the user.
    _live_record(folder, "a", state="working", since=now - 60, last=now - 5, prompts=1, cwd="/p/alpha",
                 prompt="Which port = free?", tool="AskUserQuestion", detail="Which port? — 8099 / 8100")
    # No prompt since the hooks were installed: the database has the last one before the last Stop.
    _live_record(folder, "c", state="working", since=now - 60, last=now - 5, cwd="/p/alpha",
                 tool="AskUserQuestion", detail="Not shown while it works")

    by_id = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    a = by_id["a"]
    assert (a["state"], a["prompt"], a["question"]) == ("waiting", "Which port = free?", "Which port? — 8099 / 8100")
    assert a["prompts"] == 3  # the turn it is on: two in the database and the one that runs
    assert (by_id["c"]["state"], by_id["c"]["question"]) == ("working", None)

    (folder / "a").unlink()
    again = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    assert again["a"]["prompt"] == "不对，还是失败"  # injected and empty messages are not prompts
    assert again["c"]["reply"] is None  # nothing is known of what it said



def test_a_session_silent_for_two_days_is_taken_as_closed(db, tmp_path, monkeypatch):
    """A window left open and forgotten: its process runs, and it is no longer listed."""
    now = 2_000_000_000
    hours = 3600
    alive = {sid: {"sessionId": sid, "status": "idle", "pid": 1, "startedAt": (now - started * hours) * 1000}
             for sid, started in (("forgotten", 100), ("open", 100), ("old-bare", 50), ("new-bare", 47))}
    live, folder = _live_folder(tmp_path, monkeypatch, alive=alive, watched=True)
    _live_record(folder, "forgotten", state="idle", since=now - 49 * hours, last=now - 49 * hours, cwd="/p/alpha")
    _live_record(folder, "open", state="idle", since=now - 47 * hours, last=now - 47 * hours, cwd="/p/alpha")

    by_id = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    # No hook has written a record for the bare ones: the time they started is all that is known.
    assert set(by_id) == {"open", "new-bare"}
    assert by_id["open"]["state"] == "idle"  # open in its window, so it stays, however long it has been idle
    assert "state=idle" in (folder / "forgotten").read_text(encoding="utf-8")  # the record is left as it is

    # It comes back with its next event.
    _live_record(folder, "forgotten", state="working", since=now, last=now, cwd="/p/alpha")
    assert "forgotten" in {s["id"] for s in live.live_sessions(now=now)["sessions"]}


@pytest.mark.parametrize(("base", "first"), [(0, True), (1, False)])
def test_a_running_session_says_which_tmux_pane_it_is_in(db, tmp_path, monkeypatch, base, first):
    """The user goes to that pane to carry on, so it comes from the process, not from the last hook event."""
    from ww.dashboard import live

    answers = {
        "claude": json.dumps([{"sessionId": "solo", "pid": 300}, {"sessionId": "paired", "pid": 410},
                              {"sessionId": "bare", "pid": 500}]),
        # One tmux session with one pane, one with two, with tmux base indices and the first-window flag.
        "tmux": (f"100\tmain\t{base}.{base}\t%1\t/dev/pts/1\t{base}\t{base}\t1\n"
                 f"200\twork\t{base}.{base}\t%2\t/dev/pts/2\t{base}\t{base}\t1\n"
                 f"400\twork\t{base * 2}.{base + 1}\t%3\t/dev/pts/3\t{base}\t{base}\t{int(first)}\n"),
        # claude 300 runs in a shell that the shell of pane 100 started; 500 is in no pane.
        "ps": "".join(f"  {pid}  {parent} {terminal} 10:00 x\n" for pid, parent, terminal in (
            (100, 1, "pts/1"), (250, 100, "pts/1"), (300, 250, "pts/1"), (400, 1, "pts/3"), (410, 400, "pts/3"), (500, 1, "?"))),
    }
    monkeypatch.setattr(live, "_claude", lambda: "claude")
    monkeypatch.setattr(live, "_run", lambda *command: answers.get(command[0], ""))  # a machine with WezTerm asks that too
    target = f"work:{base * 2}.{base + 1}"
    alive = live._ask_claude()
    assert {sid: e["tmux"] for sid, e in alive.items()} == {"solo": "main", "paired": target, "bare": None}
    assert {sid: e["pane"] for sid, e in alive.items()} == {"solo": "%1", "paired": "%3", "bare": None}  # where keys go

    _, folder = _live_folder(tmp_path, monkeypatch, alive=alive)
    # The last event recorded another name: the tmux session was renamed since.
    _live_record(folder, "solo", state="idle", since=1, last=2_000_000_000 - 60, tmux="old-name", cwd="/p/alpha")
    _live_record(folder, "gone", state="ended", since=1, last=2_000_000_000 - 60, tmux="main", cwd="/p/alpha")
    by_id = {s["id"]: s for s in live.live_sessions(now=2_000_000_000)["sessions"]}
    assert (by_id["solo"]["tmux"], by_id["paired"]["tmux"], by_id["bare"]["tmux"]) == ("main", target, None)
    assert by_id["paired"]["tmux_position"] == (base + 1, 2, first)
    assert all(by_id[sid]["tmux_position"] is None for sid in ("solo", "bare", "gone"))
    assert by_id["gone"]["tmux"] == "main"  # closed: the name its last event recorded

    answers["tmux"] = ""  # no tmux server, or no tmux
    assert [e["tmux"] if "tmux" in e else None for e in live._ask_claude().values()] == [None, None, None]


def test_the_running_list_is_asked_once_for_several_pages(monkeypatch):
    from ww.dashboard import live

    asked = []
    monkeypatch.setattr(live, "_ask_claude", lambda: asked.append(1) or {"a": {}})
    monkeypatch.setattr(live, "_list", {"at": 0.0, "before": 0.0, "sessions": None})
    assert live.running(1000.0) == ({"a": {}}, False)  # the first look after a long time
    assert live.running(1001.0) == ({"a": {}}, False) and len(asked) == 1
    assert live.running(1003.0) == ({"a": {}}, True) and len(asked) == 2


def test_a_live_session_names_its_feature(db, tmp_path, monkeypatch):
    """The spec in the state record, written since the last Stop, comes before the one the database knows."""
    now = 1_000_000
    live, folder = _live_folder(tmp_path, monkeypatch)
    monkeypatch.setattr(live, "checkouts", {})
    for feature in ("old", "new"):
        path = tmp_path / "repo/docs/features" / feature / "design"
        path.mkdir(parents=True)
        (path / f"{feature}-design.md").write_text("# Design\n", encoding="utf-8")
    (tmp_path / "repo/CLAUDE.md").write_text("one\ntwo\n", encoding="utf-8")
    base = f"{tmp_path}/repo/docs/features"
    conn = db()
    conn.executemany("INSERT INTO file_ops (session_id, call_id, op, path, seq, ts) VALUES (?,?,?,?,?,?)", [
        ("a", "e1", "edit", f"{base}/old/design/old-design.md", 31, "2026-12-01T00:00:01Z"),
        ("a", "e2", "read", f"{base}/new/design/new-design.md", 32, "2026-12-01T00:00:02Z"),  # only read
        ("a", "e3", "write", f"{base}/new/raw/notes.md", 33, "2026-12-01T00:00:03Z")])  # no spec document
    conn.commit()
    conn.close()
    _live_record(folder, "a", state="idle", since=now - 9, last=now - 9, cwd="/p/alpha")
    _live_record(folder, "c", state="idle", since=now - 9, last=now - 9, cwd="/p/alpha")

    by_id = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    assert (by_id["a"]["spec"]["feature"], by_id["a"]["spec"]["stage"]) == ("old", "design")
    assert by_id["a"]["rules"] == {"local": None, "name": "CLAUDE.local.md", "folder": f"{tmp_path}/repo", "url": "/local/repo/"}
    assert by_id["c"]["spec"] is None
    _live_record(folder, "a", state="working", since=now - 9, last=now - 9, cwd="/p/alpha", spec=f"{base}/new")
    by_id = {s["id"]: s for s in live.live_sessions(now=now)["sessions"]}
    assert by_id["a"]["spec"]["feature"] == "new"


def test_the_live_route_answers_before_any_hook_has_run(db, tmp_path, monkeypatch):
    from ww.dashboard import live

    monkeypatch.setattr(live, "live_dir", lambda: tmp_path / "never-made")
    monkeypatch.setattr(live, "running", lambda now: (None, False))
    r = TestClient(app).get("/api/v2/sessions/live")
    assert r.status_code == 200 and r.json()["sessions"] == []


def test_the_sessions_page_watches_the_live_states():
    static = resource_files("ww.dashboard") / "static"
    page = (static / "app" / "pages-core.js").read_text(encoding="utf-8")
    css = (static / "app.css").read_text(encoding="utf-8")
    assert 'api("v2/sessions/live")' in page
    assert 'liveSlot("tmux", r.id)' in page  # each row of the table says where its session runs
    # A row of the board: the user's last prompt, the question it waits on, and the turn it is on.
    assert 'liveSlot("prompt", id)' in page and '["🔄", "turns", "prompts"]' in page
    # What each side said last, each in its own color, with the one who spoke last below.
    assert 'liveSlot("reply", id)' in page and '(AGENT_CHIP[s.agent] || "Claude").toLowerCase() + ": " + plain(s.reply)' in page and '"you: " + s.prompt' in page
    assert ".live-you { -webkit-line-clamp: 2; color: var(--you); " in css and "--you: #ffffff;" in css
    assert ".live-claude { -webkit-line-clamp: 3; color: var(--claude-ink); " in css
    assert 'classList.toggle("is-answered", s.state === "working")' in page
    # Two views: one group per project, or one column per state whatever the project; the choice is kept.
    assert 'const COLUMNS = ["idle", "working", "waiting", "ready"];' in page and "localStorage.setItem(VIEW_KEY, key)" in page
    assert ".live-board.by-state { grid-template-columns: repeat(4, minmax(0, 1fr))" in css
    assert '"data-live": "spec"' in page  # the feature, its spec's counts, and the rule files' lengths
    # The status line's items, each a slot of its own: the context and the project among them.
    assert 'liveSlot(field, id)' in page and '["💭", "ctx", "context"]' in page and '["📁", "project", "project"]' in page
    for state, color in (("working", "sky"), ("waiting", "crayon"), ("idle", "ink-3"), ("ready", "forest")):
        assert f".live-{state} {{ color: var(--{color}); }}" in css
    # The page sends nothing to a session but an answer (PRD-CH, ARD-DB): one call, to the answer route. The other call asks
    # for the rest of a typed text, and its route reaches no session (test_completion.py).
    part = page[page.index("// ── Live states"):page.index("// ── Tools and skills")]
    assert part.count("post(") == 2 and "post(`v2/sessions/${encodeURIComponent(s.id)}/answer`" in part
    assert "post(`v2/sessions/${encodeURIComponent(sid)}/completion`" in part
    assert ".live-working .live-figure { animation: live-type " in css and "@keyframes live-type " in css
    # Every movement has its keyframes, and none plays for a user who asked for less motion.
    moves = {"is-new": "live-enter", "is-changed": "live-flash", "is-fresh": "live-fresh",
             "is-bumped": "live-bump", "is-leaving": "live-leave"}
    still = css.split("@media (prefers-reduced-motion: reduce) { .live-dot")[1].split("}")[0]
    for cls, frames in moves.items():
        assert f'"{cls}"' in page and f"animation: {frames} " in css and f"@keyframes {frames} " in css
        assert f".{cls}" in still


def test_the_branch_is_read_from_the_checkout(tmp_path):
    """TST-EJ: a plain checkout, a worktree, a checkout on no branch, and a folder outside git."""
    from ww.dashboard.live import _branch

    plain = tmp_path / "repo"
    (plain / ".git").mkdir(parents=True)
    (plain / ".git/HEAD").write_text("ref: refs/heads/feat/74-card\n")
    (plain / "src/deep").mkdir(parents=True)
    assert _branch(str(plain / "src/deep")) == "feat/74-card"  # read from the folder above
    other = plain / ".git/worktrees/other"
    other.mkdir(parents=True)
    (other / "HEAD").write_text("ref: refs/heads/fix/path\n")
    tree = tmp_path / "other"
    tree.mkdir()
    (tree / ".git").write_text(f"gitdir: {other}\n")
    assert _branch(str(tree)) == "fix/path"
    (other / "HEAD").write_text("0123456789abcdef0123456789abcdef01234567\n")
    assert _branch(str(tree)) == "01234567"  # no branch: the start of the commit
    assert _branch(str(tmp_path / "nowhere")) is None
    assert _branch(None) is None
