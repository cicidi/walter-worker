"""Tests for the coworker.dashboard module: queries and FastAPI endpoints."""

from __future__ import annotations

import re
import json
import sqlite3

import pytest

from coworker import places
from coworker.analytics.db import SCHEMA
from coworker.dashboard import (
    queries,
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
    queries_evolution. Patching only queries.get_db therefore left the
    queries that run through _get_db_conn reading the developer's real
    ~/.ww/analytics/analytics.db, so their tests passed or failed
    depending on local data.
    """
    for mod in (queries, queries_evolution, queries_v2, queries_memory_roi):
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


def test_every_route_answers_on_a_new_database(monkeypatch, tmp_path):
    """The first start of the dashboard: no database, and nothing under the home folder."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("WW_ANALYTICS_DB", str(tmp_path / "new.db"))
    required = {"/api/v2/adoption/sessions": "?key=plan", "/api/v2/friction/tool": "?tool=x",
                "/api/v2/tools/sessions": "?tool=x", "/api/v2/memory/graph-answer": "?q=x"}
    asked = {}
    with TestClient(app, raise_server_exceptions=False) as web:
        for route in app.routes:
            if route.path.startswith("/api/") and "GET" in route.methods:
                asked[route.path] = web.get(re.sub(r"{[^}]+}", "none", route.path) + required.get(route.path, "")).status_code
    assert len(asked) > 30
    assert {path: code for path, code in asked.items() if code not in (200, 404)} == {}


@pytest.mark.parametrize("path", ["/api/v2/memories?"])
def test_a_limit_below_one_is_refused(client, path):
    """SQLite reads LIMIT -1 as no limit, so it returned every row."""
    assert client.get(path + "limit=-1").status_code == 422


def test_a_draft_that_fails_the_safety_check_says_so(client, monkeypatch, tmp_path):
    """It answered 404 "not found", though the draft was there and had just been rejected."""
    from coworker.memory import pending

    monkeypatch.setattr(pending, "_pending_dir", lambda: tmp_path)
    monkeypatch.setattr(pending, "_sandbox_check", lambda data: ["runs rm -rf"])
    (tmp_path / "bad.json").write_text('{"name": "bad", "status": "pending"}')
    header = {"X-Coworker-Dashboard": "1"}
    r = client.post("/api/evolution/approve/bad", headers=header)
    assert r.status_code == 409 and "runs rm -rf" in r.json()["detail"]
    assert client.post("/api/evolution/approve/none", headers=header).status_code == 404


class TestEveryRouteAnswers:
    """Sweep every GET route instead of a hand-picked sample.

    A list written by hand never exercises routes added later. Five routes
    once returned 500 for two commits: queries.py re-exports handlers for
    app.py, an unused-import sweep removed that re-export because the names are
    unused *within queries.py*, and nothing hit the routes to notice.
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


class TestEvolutionCountsRealUse:
    """Any skill counted as reuse of an agent's own, so the page said 29% where it was 1%."""

    def test_only_an_agents_own_skills_count(self, tmp_path, monkeypatch):
        import sqlite3

        from coworker.analytics.db import SCHEMA
        monkeypatch.setenv("HOME", str(tmp_path))
        for name, usage in (("mine", {"provenance": "manual"}), ("made", {"provenance": "agent", "state": "active"}),
                            ("idle", {"provenance": "agent", "state": "active", "total_calls": 1})):
            folder = places.folder() / "skills" / name
            places.mkdir(folder)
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
    ]

    def test_a_bare_post_is_refused(self, client):
        for url in self.WRITES:
            r = client.post(url)
            assert r.status_code == 403, f"{url} accepted an unmarked POST"
            assert "X-Coworker-Dashboard" in r.text

    def test_the_header_lets_it_through(self, client, monkeypatch, tmp_path):
        """The guard must not break the dashboard's own calls."""
        from coworker.memory import pending

        monkeypatch.setattr(pending, "_pending_dir", lambda: tmp_path)
        r = client.post(
            "/api/evolution/reject/anything",
            headers={"X-Coworker-Dashboard": "1"},
        )

        # Past the guard, the handler answers: no draft of this name waits.
        assert r.status_code == 404, r.text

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
