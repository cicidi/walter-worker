"""Tests for the coworker.dashboard module: queries and FastAPI endpoints."""

from __future__ import annotations

import re
import json
import sqlite3

import pytest

from coworker.analytics.db import SCHEMA
from coworker.dashboard import (
    queries,
    queries_analytics,
    queries_evolution,
    queries_memory_roi,
    queries_v2,
)
from coworker.dashboard.app import app
from fastapi.testclient import TestClient


def _patch_get_db(monkeypatch):
    """Point every dashboard module's get_db at the shared in-memory database.

    Each module does `from ..analytics.db import get_db`, binding the name in
    its own namespace, and queries.py imports _get_db_conn from
    queries_evolution. Patching only queries.get_db therefore left the 14
    queries that run through _get_db_conn - query_projects, query_daily_sessions,
    query_session_errors and others - reading the developer's real
    ~/.coworker/analytics/analytics.db, so their tests passed or failed
    depending on local data.
    """
    for mod in (queries, queries_analytics, queries_evolution, queries_v2, queries_memory_roi):
        monkeypatch.setattr(mod, "get_db", _make_shared_conn)


# ---------------------------------------------------------------------------
# DB fixtures
# ---------------------------------------------------------------------------

def _make_shared_conn():
    """Create a new connection to the shared in-memory database."""
    conn = sqlite3.connect("file:test_dashboard?mode=memory&cache=shared", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@pytest.fixture
def test_db(monkeypatch):
    """Create a shared in-memory DB, seed it, and patch get_db.

    Returns the anchor connection that keeps shared memory alive.
    """
    conn = _make_shared_conn()
    conn.executescript(SCHEMA)
    _seed_all(conn)
    conn.commit()

    _patch_get_db(monkeypatch)

    yield conn
    conn.close()


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------

def _seed_all(conn: sqlite3.Connection) -> None:
    """Populate every table with representative test data."""
    _seed_sessions(conn)
    _seed_messages(conn)
    _seed_tool_calls(conn)
    _seed_file_ops(conn)
    _seed_session_stats(conn)
    _seed_skills(conn)
    _seed_knowledge(conn)
    _seed_session_summaries(conn)


def _seed_sessions(conn: sqlite3.Connection) -> None:
    rows = [
        ("s1", "claude", "test-project", "/tmp/proj", "claude-3", "my-feature",
         "feat/test", "2025-01-01T10:00:00", "2025-01-01T10:30:00"),
        ("s2", "opencode", "other-project", "/tmp/other", "gpt-4", None,
         "fix/bug", "2025-01-02T12:00:00", None),
        ("s3", "claude", "test-project", "/tmp/proj", "claude-3", "my-feature",
         "feat/test2", "2025-01-03T08:00:00", "2025-01-03T09:00:00"),
    ]
    conn.executemany(
        """INSERT INTO sessions (id, ide, project, cwd, model, feature, branch, created_at, closed_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )


def _seed_messages(conn: sqlite3.Connection) -> None:
    rows = [
        ("s1", 1, "user", "Hello, write some code", "2025-01-01T10:00:01"),
        ("s1", 2, "assistant", "Sure, here is the code", "2025-01-01T10:00:05"),
        ("s1", 3, "user", "Now fix the bug", "2025-01-01T10:10:00"),
        ("s2", 1, "user", "Review this PR", "2025-01-02T12:00:01"),
        ("s2", 2, "assistant", "LGTM", "2025-01-02T12:05:00"),
    ]
    conn.executemany(
        "INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, ?, ?)",
        rows,
    )


def _seed_tool_calls(conn: sqlite3.Connection) -> None:
    rows = [
        ("s1", "call-1", "Read", "builtin", None, None, None,
         '{"file_path":"/tmp/test.py"}', '"content..."', 150, 1, 2,
         "2025-01-01T10:00:02"),
        ("s1", "call-2", "Skill", "api", None, None, "my-skill",
         '{"args":"value"}', '"result"', 500, 2, 3,
         "2025-01-01T10:00:06"),
        ("s1", "call-3", "Write", "builtin", None, "call-2", None,
         '{"file_path":"/tmp/test.py"}', '"ok"', 200, None, None,
         "2025-01-01T10:00:07"),
        ("s2", "call-4", "Bash", "builtin", None, None, None,
         '{"command":"ls"}', '"file list"', 300, 1, 2,
         "2025-01-02T12:00:02"),
        ("s2", "call-5", "Skill", "api", None, None, "other-skill",
         '{"args":"x"}', '"done"', 100, None, None,
         "2025-01-02T12:03:00"),
    ]
    conn.executemany(
        """INSERT INTO tool_calls
           (session_id, call_id, tool, tool_type, server_name, parent_call_id,
            parent_skill, args, result, duration_ms, seq_before, seq_after, ts)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )


def _seed_file_ops(conn: sqlite3.Connection) -> None:
    rows = [
        ("s1", "call-1", "read",  "/tmp/test.py",     "py", "test-project", None,       1, "2025-01-01T10:00:02"),
        ("s1", "call-3", "write", "/tmp/test.py",     "py", "test-project", "my-skill", 2, "2025-01-01T10:00:07"),
        ("s1", "call-3", "read",  "/tmp/config.json",  "json", "test-project", "my-skill", 3, "2025-01-01T10:00:08"),
        ("s2", "call-4", "read",  "/tmp/other.py",    "py", "other-project", None,       1, "2025-01-02T12:00:03"),
        ("s2", "call-5", "write", "/tmp/other.py",    "py", "other-project", "other-skill", 2, "2025-01-02T12:04:00"),
    ]
    conn.executemany(
        """INSERT INTO file_ops (session_id, call_id, op, path, file_type, project, skill_name, seq, ts)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )


def _seed_session_stats(conn: sqlite3.Connection) -> None:
    rows = [
        ("s1", 3, 3, 1, 2, 1, 0, 30, "2025-01-01T10:30:00"),
        ("s2", 2, 2, 1, 1, 1, 1, 5, "2025-01-02T12:05:00"),
    ]
    conn.executemany(
        """INSERT INTO session_stats
           (session_id, message_count, tool_count, skill_count,
            read_count, write_count, bash_count, duration_min, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )


def _seed_skills(conn: sqlite3.Connection) -> None:
    rows = [
        ("my-skill",   2, "2025-01-03T08:00:00", "2025-01-01T10:00:06"),
        ("other-skill", 1, "2025-01-02T12:03:00", "2025-01-02T12:03:00"),
    ]
    conn.executemany(
        "INSERT INTO skills (name, total_calls, last_invoked, first_invoked) VALUES (?, ?, ?, ?)",
        rows,
    )


def _seed_knowledge(conn: sqlite3.Connection) -> None:
    rows = [
        ("How to write tests", "pattern", "s1", "test-project", "my-skill",
         "Use pytest with fixtures", "evidence...", "2025-01-01T10:30:00", None),
        ("Deploy checklist", "checklist", "s2", "other-project", "other-skill",
         "Run CI before merge", "evidence2", "2025-01-02T12:05:00", "merged-to-x"),
    ]
    conn.executemany(
        """INSERT INTO knowledge
           (title, type, session_id, project, skills, summary, evidence, generated_at, merged_to_skill)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )


def _seed_session_summaries(conn: sqlite3.Connection) -> None:
    rows = [
        ("s1", "workflow1", "remember this", "ops1", "pitfall1",
         "waste1", "bottleneck1", "tip1", 8.5, 0.7, 0.1, 2, 5.0,
         "keyword1,keyword2", "2025-01-01T10:30:00"),
    ]
    conn.executemany(
        """INSERT INTO session_summaries
           (session_id, sop_workflows, context_to_remember, effective_operations,
            pitfalls_and_fixes, wasted_actions, bottlenecks, efficiency_tip,
            efficiency_score, think_action_ratio, edit_redundancy, loop_count,
            user_wait_minutes, memory_keywords, generated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )


# ===================================================================
# Part 1: Query function tests
# ===================================================================

class TestQuerySessions:
    def test_returns_all_sessions_ordered_by_created_at_desc(self, test_db):
        result = queries.query_sessions()
        assert len(result) == 3
        assert result[0]["id"] == "s3"  # most recent first
        assert result[1]["id"] == "s2"
        assert result[2]["id"] == "s1"
        # s1 has stats
        assert result[2]["message_count"] == 3
        assert result[2]["tool_count"] == 3
        assert result[2]["skill_count"] == 1
        assert result[2]["duration_min"] == 30

    def test_respects_limit(self, test_db):
        result = queries.query_sessions(limit=1)
        assert len(result) == 1
        assert result[0]["id"] == "s3"


class TestQuerySessionDetail:
    def test_returns_full_detail_for_existing_session(self, test_db):
        result = queries.query_session_detail("s1")
        assert result["session"]["id"] == "s1"
        assert result["session"]["project"] == "test-project"
        assert len(result["messages"]) == 3
        assert len(result["tool_calls"]) == 3
        assert len(result["file_ops"]) == 3
        assert result["summary"]["session_id"] == "s1"
        assert result["stats"]["session_id"] == "s1"
        # messages ordered by seq
        assert result["messages"][0]["seq"] == 1
        assert result["messages"][0]["type"] == "user"

    def test_returns_none_session_for_missing_id(self, test_db):
        result = queries.query_session_detail("nonexistent")
        assert result["session"] is None
        assert result["messages"] == []
        assert result["tool_calls"] == []
        assert result["file_ops"] == []
        assert result["summary"] is None
        assert result["stats"] is None


class TestQuerySkills:
    def test_returns_all_skills_ordered_by_total_calls(self, test_db):
        result = queries.query_skills()
        assert len(result) == 2
        assert result[0]["name"] == "my-skill"
        assert result[0]["total_calls"] == 2
        assert result[1]["name"] == "other-skill"
        assert result[1]["total_calls"] == 1


class TestQueryTools:
    def test_returns_aggregated_tool_stats(self, test_db):
        result = queries.query_tools()
        # 4 distinct tools: Read, Skill, Write, Bash
        # Wait - actually Skill appears twice (call-2 and call-5), Read once, Write once, Bash once
        # So 4 tools with Skill having 2 calls
        tools_by_name = {r["tool"]: r for r in result}
        assert len(result) >= 3
        assert tools_by_name["Skill"]["calls"] == 2
        assert tools_by_name["Read"]["calls"] == 1
        assert tools_by_name["Write"]["calls"] == 1
        assert tools_by_name["Bash"]["calls"] == 1

    def test_includes_avg_and_max_duration(self, test_db):
        result = queries.query_tools()
        skill = next(r for r in result if r["tool"] == "Skill")
        assert skill["avg_ms"] == 300.0  # (500 + 100) / 2
        assert skill["max_ms"] == 500


class TestQueryFiles:
    def test_returns_all_file_ops_by_default(self, test_db):
        result = queries.query_files()
        assert len(result) == 5

    def test_filters_by_project(self, test_db):
        result = queries.query_files(project="test-project")
        assert len(result) == 3
        for r in result:
            assert r["project"] == "test-project"

    def test_filters_by_file_type(self, test_db):
        result = queries.query_files(file_type="json")
        assert len(result) == 1
        assert result[0]["path"] == "/tmp/config.json"

    def test_filters_by_both_project_and_file_type(self, test_db):
        result = queries.query_files(project="test-project", file_type="py")
        assert len(result) == 2
        for r in result:
            assert r["project"] == "test-project"
            assert r["file_type"] == "py"

    def test_respects_limit(self, test_db):
        result = queries.query_files(limit=2)
        assert len(result) == 2


class TestQueryKnowledge:
    def test_returns_all_knowledge_entries(self, test_db):
        result = queries.query_knowledge()
        assert len(result) == 2
        assert result[0]["title"] == "Deploy checklist"  # most recent first
        assert result[1]["title"] == "How to write tests"

    def test_includes_merged_to_skill_when_set(self, test_db):
        result = queries.query_knowledge()
        entry = next(r for r in result if r["title"] == "Deploy checklist")
        assert entry["merged_to_skill"] == "merged-to-x"


class TestQueryProjectsIdeBreakdown:
    """The per-IDE breakdown must count sessions per IDE, not per project.

    ide_list only records *which* IDEs appear for a project, never how many
    sessions each has. Deriving the breakdown from it credited every IDE with
    the project's whole session count, so a project with 78 sessions across
    3 IDEs reported 78 for each - plausible-looking numbers that summed to 3x
    the truth. The shared seed data has one IDE per project, which is why the
    existing tests never caught it.
    """

    def _add_multi_ide_project(self, conn):
        conn.executemany(
            """INSERT INTO sessions
               (id, ide, project, cwd, model, feature, branch, created_at, closed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                ("m1", "claude",   "multi-ide", "/tmp/m", "m", None, "main", "2025-02-01T00:00:00", None),
                ("m2", "claude",   "multi-ide", "/tmp/m", "m", None, "main", "2025-02-01T00:00:01", None),
                ("m3", "opencode", "multi-ide", "/tmp/m", "m", None, "main", "2025-02-01T00:00:02", None),
                ("m4", "gemini",   "multi-ide", "/tmp/m", "m", None, "main", "2025-02-01T00:00:03", None),
            ],
        )
        conn.commit()

    def test_each_ide_reports_its_own_count(self, test_db):
        self._add_multi_ide_project(test_db)

        row = next(
            r for r in queries.query_projects() if r["project_name"] == "multi-ide"
        )
        assert row["session_count"] == 4
        assert row["ides"] == {"claude": 2, "opencode": 1, "gemini": 1}, (
            "each IDE must get its own count, not the project total"
        )

    def test_breakdown_never_exceeds_project_total(self, test_db):
        self._add_multi_ide_project(test_db)

        for r in queries.query_projects():
            assert sum(r["ides"].values()) <= r["session_count"], (
                f"{r['project_name']}: per-IDE counts exceed the project total"
            )


class TestQueryProjectsHomeFolder:
    """A session started in the home folder is project "home" on any system.

    The query matched '/home/%', so on macOS, where home is /Users/<name>, such
    sessions were labelled "Users-<name>" (DSGN-I).
    """

    @pytest.mark.parametrize("mod", [queries, queries_analytics])
    def test_the_real_home_folder_is_home(self, test_db, monkeypatch, mod):
        monkeypatch.setattr(mod.Path, "home", lambda: mod.Path("/Users/alice"))
        test_db.executemany(
            """INSERT INTO sessions (id, ide, project, cwd, model, feature, branch, created_at, closed_at)
               VALUES (?, 'claude', '', ?, 'm', NULL, 'main', '2025-02-01T00:00:00', NULL)""",
            [("h1", "/Users/alice"), ("h2", "/home/bob")],
        )
        test_db.commit()

        names = {r["project_name"] for r in mod.query_projects()}
        assert "home" in names
        assert "Users-alice" not in names
        assert "home-bob" in names, "another folder is not this user's home"


class TestQueryFeatures:
    def test_returns_features_with_counts(self, test_db):
        result = queries.query_features()
        assert len(result) == 1  # only "my-feature"
        assert result[0]["feature"] == "my-feature"
        assert result[0]["session_count"] == 2
        # s1 has 3 tool calls, s3 has 0 → 3 distinct call_ids
        assert result[0]["tool_count"] == 3


class TestQueryOverview:
    def test_returns_comprehensive_aggregates(self, test_db):
        result = queries.query_overview()
        assert result["total_sessions"] == 3
        assert result["total_messages"] == 5
        assert result["total_tools"] == 5
        assert result["total_skills"] == 2
        assert result["total_knowledge"] == 2
        # Active means an event in the last 30 minutes; every fixture session
        # is from 2025. "closed_at is NULL" counted 644 of 785 real sessions.
        assert result["active_sessions"] == 0
        assert len(result["recent_sessions"]) == 3
        assert len(result["tool_distribution"]) > 0
        # Zero-filled calendar days, newest first.
        assert len(result["daily_sessions"]) == 14

    def test_tool_distribution_correct(self, test_db):
        result = queries.query_overview()
        td = {r["tool"]: r["c"] for r in result["tool_distribution"]}
        assert td["Skill"] == 2
        assert td["Read"] == 1


class TestQuerySessionTimeline:
    def test_returns_interleaved_timeline(self, test_db):
        result = queries.query_session_timeline("s1")
        assert len(result) > 0
        kinds = {r["kind"] for r in result}
        assert kinds == {"message", "tool_call", "file_op"}

    def test_messages_have_subtype_and_detail(self, test_db):
        result = queries.query_session_timeline("s1")
        msgs = [r for r in result if r["kind"] == "message"]
        assert len(msgs) == 3
        assert msgs[0]["subtype"] == "user"
        assert msgs[0]["detail"] == "Hello, write some code"

    def test_tool_calls_have_subtype_and_detail(self, test_db):
        result = queries.query_session_timeline("s1")
        calls = [r for r in result if r["kind"] == "tool_call"]
        assert len(calls) == 3
        # Tool calls have tool name as subtype, args as detail
        read_call = next(r for r in calls if r["subtype"] == "Read")
        assert read_call["tool"] == "Read"
        assert "test.py" in read_call["detail"]

    def test_file_ops_have_subtype_and_detail(self, test_db):
        result = queries.query_session_timeline("s1")
        ops = [r for r in result if r["kind"] == "file_op"]
        assert len(ops) == 3
        assert ops[0]["subtype"] == "read"
        assert ops[0]["detail"] == "/tmp/test.py"

    def test_ordered_by_ts_and_seq(self, test_db):
        result = queries.query_session_timeline("s1")
        for i in range(len(result) - 1):
            assert result[i]["ts"] <= result[i + 1]["ts"]

    def test_empty_for_unknown_session(self, test_db):
        result = queries.query_session_timeline("nonexistent")
        assert result == []


class TestQuerySkillSessions:
    def test_returns_skill_sessions_with_join(self, test_db):
        result = queries.query_skill_sessions()
        # Only call-2 (s1) and call-5 (s2) have tool='Skill'
        # GROUP BY session_id, tool → one row per session, both with tool='Skill'
        assert len(result) == 2
        sessions_in_result = {r["session_id"] for r in result}
        assert sessions_in_result == {"s1", "s2"}

    def test_includes_project_and_created_at(self, test_db):
        result = queries.query_skill_sessions()
        s1_row = next(r for r in result if r["session_id"] == "s1")
        assert s1_row["project"] == "test-project"
        assert s1_row["created_at"] == "2025-01-01T10:00:00"
        assert s1_row["invocations"] == 1


class TestQueryFileStats:
    def test_returns_file_stats_grouped_by_path_and_op(self, test_db):
        result = queries.query_file_stats()
        # /tmp/test.py: read + write = 2 rows
        # /tmp/config.json: read = 1 row
        # /tmp/other.py: read + write = 2 rows
        assert len(result) == 5

    def test_includes_op_type_and_ops_count(self, test_db):
        result = queries.query_file_stats()
        by_path_op = {(r["file_path"], r["op_type"]): r for r in result}
        assert by_path_op[("/tmp/test.py", "write")]["ops"] == 1
        assert by_path_op[("/tmp/test.py", "read")]["ops"] == 1


class TestQueryTopFiles:
    def test_returns_files_ranked_by_total_ops(self, test_db):
        result = queries.query_top_files()
        assert len(result) == 3
        # test.py: 2 ops, other.py: 2 ops, config.json: 1 op
        assert result[0]["file_path"] in ("/tmp/other.py", "/tmp/test.py")
        assert result[0]["total_ops"] == 2

    def test_includes_read_write_breakdown(self, test_db):
        result = queries.query_top_files()
        test_py = next(r for r in result if r["file_path"] == "/tmp/test.py")
        assert test_py["reads"] == 1
        assert test_py["writes"] == 1

    def test_respects_limit(self, test_db):
        result = queries.query_top_files(limit=1)
        assert len(result) == 1

    def test_includes_projects_concatenated(self, test_db):
        result = queries.query_top_files()
        test_py = next(r for r in result if r["file_path"] == "/tmp/test.py")
        assert "test-project" in test_py["projects"]


# ===================================================================
# Part 2: FastAPI endpoint tests
# ===================================================================

@pytest.fixture
def client(monkeypatch):
    """TestClient with get_db patched to use the shared in-memory database."""
    # Ensure the shared DB is seeded before any FastAPI request
    conn = _make_shared_conn()
    conn.executescript(SCHEMA)
    _seed_all(conn)
    conn.commit()

    _patch_get_db(monkeypatch)

    with TestClient(app) as tc:
        yield tc

    # Drop tables so the next test fixture gets a clean slate
    conn.executescript("""
        DROP TABLE IF EXISTS session_summaries;
        DROP TABLE IF EXISTS knowledge;
        DROP TABLE IF EXISTS skills;
        DROP TABLE IF EXISTS session_stats;
        DROP TABLE IF EXISTS file_ops;
        DROP TABLE IF EXISTS tool_calls;
        DROP TABLE IF EXISTS messages;
        DROP TABLE IF EXISTS sessions;
    """)
    conn.commit()
    conn.close()


class TestApiOverview:
    def test_returns_200_with_aggregates(self, client):
        resp = client.get("/api/overview")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_sessions"] == 3
        assert data["total_messages"] == 5
        assert "recent_sessions" in data
        assert "tool_distribution" in data
        assert "daily_sessions" in data


class TestApiSessions:
    def test_returns_200_with_session_list(self, client):
        resp = client.get("/api/sessions")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3

    def test_respects_limit_query_param(self, client):
        resp = client.get("/api/sessions?limit=1")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1


class TestApiSessionDetail:
    def test_returns_200_with_full_detail(self, client):
        resp = client.get("/api/sessions/s1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["session"]["id"] == "s1"
        assert len(data["messages"]) == 3
        assert len(data["tool_calls"]) == 3
        assert len(data["file_ops"]) == 3

    def test_returns_200_with_null_session_for_missing_id(self, client):
        resp = client.get("/api/sessions/nonexistent")
        assert resp.status_code == 200
        data = resp.json()
        assert data["session"] is None


class TestApiSessionTimeline:
    def test_returns_200_with_interleaved_timeline(self, client):
        resp = client.get("/api/sessions/s1/timeline")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) > 0
        kinds = {item["kind"] for item in data}
        assert kinds == {"message", "tool_call", "file_op"}

    def test_empty_array_for_unknown_session(self, client):
        resp = client.get("/api/sessions/nonexistent/timeline")
        assert resp.status_code == 200
        data = resp.json()
        assert data == []


class TestApiSkills:
    def test_returns_200_with_skills(self, client):
        resp = client.get("/api/skills")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["name"] == "my-skill"


class TestApiTools:
    def test_returns_200_with_tool_stats(self, client):
        resp = client.get("/api/tools")
        assert resp.status_code == 200
        data = resp.json()
        tools = {r["tool"]: r for r in data}
        assert "Skill" in tools
        assert tools["Skill"]["calls"] == 2


class TestApiFiles:
    def test_returns_200_with_all_files(self, client):
        resp = client.get("/api/files")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 5

    def test_filters_by_project(self, client):
        resp = client.get("/api/files?project=test-project")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3
        for item in data:
            assert item["project"] == "test-project"

    def test_filters_by_file_type(self, client):
        resp = client.get("/api/files?file_type=json")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["file_type"] == "json"


class TestApiKnowledge:
    def test_returns_200_with_knowledge_entries(self, client):
        resp = client.get("/api/knowledge")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2


class TestApiFeatures:
    def test_returns_200_with_features(self, client):
        resp = client.get("/api/features")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["feature"] == "my-feature"


class TestApiSkillSessions:
    def test_returns_200_with_skill_sessions(self, client):
        resp = client.get("/api/skill-sessions")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        sessions_in_result = {r["session_id"] for r in data}
        assert sessions_in_result == {"s1", "s2"}


class TestApiTopFiles:
    def test_returns_200_with_ranked_files(self, client):
        resp = client.get("/api/top-files")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 3

    def test_respects_limit_query_param(self, client):
        resp = client.get("/api/top-files?limit=1")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1


class TestApiFileStats:
    def test_returns_200_with_file_stats(self, client):
        resp = client.get("/api/file-stats")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 5
        # Each row should have file_path, op_type, ops
        for item in data:
            assert "file_path" in item
            assert "op_type" in item
            assert "ops" in item


def test_every_route_answers_on_a_new_database(monkeypatch, tmp_path):
    """The first start of the dashboard: no database, and nothing under the home folder."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("COWORKER_ANALYTICS_DB", str(tmp_path / "new.db"))
    required = {"/api/skill-timeline": "?name=x", "/api/tool-sessions": "?tool=x", "/api/skill-session-ids": "?name=x",
                "/api/skill-mentions": "?name=x", "/api/v2/adoption/sessions": "?key=plan", "/api/v2/friction/tool": "?tool=x",
                "/api/v2/tools/sessions": "?tool=x", "/api/v2/memory/graph-answer": "?q=x"}
    asked = {}
    with TestClient(app, raise_server_exceptions=False) as web:
        for route in app.routes:
            if route.path.startswith("/api/") and "GET" in route.methods:
                path = re.sub(r"{knowledge_id}", "1", route.path)
                asked[route.path] = web.get(re.sub(r"{[^}]+}", "none", path) + required.get(route.path, "")).status_code
    assert len(asked) > 40
    assert {path: code for path, code in asked.items() if code not in (200, 404)} == {}


@pytest.mark.parametrize("path", [
    "/api/sessions?", "/api/top-files?", "/api/hotspots?", "/api/session-errors?", "/api/tool-sessions?tool=Bash&",
    "/api/file-detail?", "/api/v2/memories?"])
def test_a_limit_below_one_is_refused(client, path):
    """SQLite reads LIMIT -1 as no limit, so it returned every row."""
    assert client.get(path + "limit=-1").status_code == 422


def test_a_draft_that_fails_the_safety_check_says_so(client, monkeypatch, tmp_path):
    """It answered 404 "not found", though the draft was there and had just been rejected."""
    from coworker.memory import pending

    monkeypatch.setattr(pending, "_pending_dir", lambda: tmp_path)
    monkeypatch.setattr(pending, "_sandbox_check", lambda data: ["runs rm -rf"])
    (tmp_path / "bad.json").write_text('{"status": "pending"}')
    header = {"X-Coworker-Dashboard": "1"}
    r = client.post("/api/evolution/approve/bad", headers=header)
    assert r.status_code == 409 and "runs rm -rf" in r.json()["detail"]
    assert client.post("/api/evolution/approve/none", headers=header).status_code == 404


class TestEveryRouteAnswers:
    """Sweep every GET route instead of a hand-picked sample.

    test_e2e_setup.py lists seven endpoints by hand, so routes added later are
    never exercised. Five of them - /api/cost-analytics, /api/models,
    /api/model-usage, /api/efficiency and /api/data-quality - returned 500 for
    two commits: queries.py re-exports their handlers for app.py, an
    unused-import sweep removed that re-export because the names are unused
    *within queries.py*, and nothing hit the routes to notice.
    """

    def test_no_get_route_returns_5xx(self, client, tmp_path, monkeypatch):
        from coworker.dashboard.app import app

        # /specs/ links every project of the home folder into the spec folder: not into this checkout.
        for route in app.routes:
            if getattr(route, "name", "") == "specs":
                monkeypatch.setattr(route.app, "directory", str(tmp_path / "specs"))
        routes = [
            r.path for r in app.routes
            if "GET" in getattr(r, "methods", set()) and "{" not in r.path
        ]
        assert routes, "no GET routes found to check"

        failures = []
        for path in sorted(routes):
            response = client.get(path)
            if response.status_code >= 500:
                failures.append((path, response.status_code))

        assert not failures, f"GET routes returning 5xx: {failures}"

    def test_the_five_that_broke_are_covered(self, client):
        """Name them explicitly — a sweep that silently stops covering them
        would pass while they are broken again."""
        for path in (
            "/api/cost-analytics",
            "/api/models",
            "/api/model-usage",
            "/api/efficiency",
            "/api/data-quality",
        ):
            assert client.get(path).status_code < 500, path


class TestSkillSessionIds:
    """The predicate compared one column to two different values.

        WHERE tool = 'Skill' AND tool = ?

    No row can satisfy that, so the endpoint always returned []. dashboard.js
    builds its per-skill session counts from it, which is why the Skills table
    showed "—" for every skill and the green sessions badge never appeared.
    Its sibling /api/skill-mentions matched args and worked, which is how the
    difference went unnoticed.
    """

    def test_a_skill_that_exists_has_sessions(self, client):
        r = client.get("/api/skill-session-ids", params={"name": "my-skill"})

        assert r.status_code == 200
        assert r.json(), "a skill present in the fixture must report its sessions"

    def test_an_unknown_skill_has_none(self, client):
        r = client.get("/api/skill-session-ids", params={"name": "no-such-skill"})

        assert r.status_code == 200
        assert r.json() == []

    def test_it_agrees_with_the_sibling_endpoint(self, client):
        """They answer the same question and must not drift apart."""
        a = client.get("/api/skill-session-ids", params={"name": "my-skill"}).json()
        b = client.get("/api/skill-mentions", params={"name": "my-skill"}).json()

        assert sorted(a) == sorted(b)


class TestEvolutionCountsRealUse:
    """Any skill counted as reuse of an agent's own, so the page said 29% where it was 1%."""

    def test_only_an_agents_own_skills_count(self, tmp_path, monkeypatch):
        import sqlite3

        from coworker.analytics.db import SCHEMA
        monkeypatch.setenv("HOME", str(tmp_path))
        for name, usage in (("mine", {"provenance": "manual"}), ("made", {"provenance": "agent", "state": "active"}),
                            ("idle", {"provenance": "agent", "state": "active", "total_calls": 1})):
            folder = tmp_path / ".coworker" / "skills" / name
            folder.mkdir(parents=True)
            (folder / "usage.json").write_text(json.dumps(usage))
        commands = tmp_path / ".claude" / "commands"
        commands.mkdir(parents=True)
        (commands / "made.md").write_text("x")
        path = tmp_path / "a.db"
        conn = sqlite3.connect(path)
        conn.executescript(SCHEMA)
        conn.executemany("INSERT INTO sessions (id, ide, created_at) VALUES (?, 'claude-code', '1')", [("a",), ("b",), ("c",), ("d",)])
        conn.executemany("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES (?, ?, 'Skill', ?, ?)",
                         [("a", "k1", '{"skill": "mine"}', "1"), ("b", "k2", '{"skill": "made"}', "2"),
                          ("b", "k3", '{"name": "made"}', "3")])
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('c', 1, 'user', "
                     "'<command-message>made</command-message>\n<command-name>/made</command-name>', '4')")
        conn.commit()
        conn.close()
        monkeypatch.setattr(queries_evolution, "get_db", lambda *a, **k: sqlite3.connect(path))

        assert queries_evolution.evolution_inputs()[1:] == (2, 4)
        assert queries_evolution.query_evolution_overview()["evolution_score"] == 25  # half of 40, and one skill in use
        rows = {s["name"]: s for s in queries_evolution.query_evolution_skills()}
        assert (rows["made"]["total_calls"], rows["made"]["sessions_invoked"], rows["made"]["last_used"]) == (3, 2, "4")
        assert (rows["idle"]["total_calls"], rows["idle"]["last_used"]) == (0, "")
        assert rows["made"]["installed"] and not rows["idle"]["installed"]


class TestEvolutionScoreCanBeZero:
    """The dashboard score had an unconditional +30.

    A brand-new install with an empty database reported 30/100 — the agent had
    evolved 30% before doing anything, and the score could never read lower.
    Six unused skills on disk pushed it to 60 with still no sessions, so it was
    partly measuring the filesystem. Reported by a tester checking each figure
    against its source of truth rather than against "not empty".
    """

    def test_an_empty_database_scores_zero(self):
        from coworker.dashboard.queries_evolution import _compute_evolution_score

        assert _compute_evolution_score([], 0, 0) == 0

    def test_skills_alone_do_not_raise_the_score(self):
        from coworker.dashboard.queries_evolution import _compute_evolution_score

        ten_unused = [{"state": "active"}] * 10
        assert _compute_evolution_score(ten_unused, 0, 0) == 0

    def test_reuse_still_moves_it(self):
        from coworker.dashboard.queries_evolution import _compute_evolution_score

        assert _compute_evolution_score([], 5, 10) > 0


class TestWriteEndpointsRefuseForeignPages:
    """Every state-changing endpoint took a bare POST.

    A cross-origin form POST needs no preflight, so any page the user visited
    could approve skills, rewrite ~/CLAUDE.local.md or reset the circuit breaker
    on their localhost dashboard. The response would be unreadable to that page,
    but the side effect is the point. Binding to loopback does not help: the
    attacker is the user's own browser, which is on loopback.

    The endpoints require X-Coworker-Dashboard now, which forces a preflight
    this server does not answer.
    """

    WRITES = [
        "/api/evolution/approve/anything",
        "/api/evolution/reject/anything",
        "/api/evolution/skills/anything/status?status=active",
        "/api/memory/refresh-snapshot",
        "/api/memory/reset-circuit",
    ]

    def test_a_bare_post_is_refused(self, client):
        for url in self.WRITES:
            r = client.post(url)
            assert r.status_code == 403, f"{url} accepted an unmarked POST"
            assert "X-Coworker-Dashboard" in r.text

    def test_the_header_lets_it_through(self, client):
        """The guard must not break the dashboard's own calls."""
        r = client.post(
            "/api/memory/reset-circuit",
            headers={"X-Coworker-Dashboard": "1"},
        )

        assert r.status_code == 200, r.text

    def test_the_dashboards_own_js_sends_the_header(self):
        from importlib.resources import files as resource_files

        app_dir = resource_files("coworker.dashboard") / "static" / "app"
        sources = {f.name: f.read_text() for f in app_dir.iterdir() if f.name.endswith(".js")}

        # Every state-changing call goes through post() in main.js, which is
        # the one place that sets the header.
        posts = sum(src.count('method: "POST"') for src in sources.values())
        assert posts == 1, "POSTs must go through the single post() helper in main.js"
        assert sources["main.js"].count("X-Coworker-Dashboard") == posts, (
            "every POST must carry the header, or the guard breaks the page it protects"
        )


class TestQueryRegressions:
    """Bugs found by checking the dashboard against analytics.db by hand."""

    def test_skill_detail_matches_name_in_args(self, test_db):
        test_db.execute(
            "INSERT INTO tool_calls (session_id, call_id, tool, args, ts) "
            "VALUES ('s1', 'sk', 'Skill', '{\"skill\": \"commit\"}', '2025-01-01T10:00:09')")
        test_db.commit()
        rows = queries.query_skill_detail("commit")
        assert [(r["skill_name"], r["session_id"]) for r in rows] == [("commit", "s1")]
        assert [r["session_id"] for r in queries.query_skill_timeline("commit")] == ["s1"]

    def test_models_sums_are_not_multiplied_by_tool_calls(self, test_db):
        test_db.execute("UPDATE session_stats SET cost = 1.0 WHERE session_id = 's1'")
        test_db.commit()
        claude = next(m for m in queries.query_models() if m["model_group"] == "claude-3")
        # s1 has three tool calls; the old join reported 3.0.
        assert claude["total_cost"] == 1.0
        assert claude["request_count"] == 3

    def test_file_summary_counts_every_op(self, test_db):
        assert queries.query_file_summary() == {"files": 3, "reads": 3, "writes": 2}

    def test_errors_use_the_error_flag_not_the_text(self, test_db):
        test_db.execute("UPDATE tool_calls SET result = 'no errors found', is_error = 0")
        test_db.execute("UPDATE tool_calls SET is_error = 1 WHERE call_id = 'call-4'")
        test_db.commit()
        assert [(e["tool"], e["error_count"]) for e in queries.query_error_patterns()] == [("Bash", 1)]
