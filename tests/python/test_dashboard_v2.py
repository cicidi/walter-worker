"""The redesigned dashboard: /api/v2 queries, the memory evidence, and the page files.

The rules under test are the ones a reader of the dashboard relies on:
a prompt is something a person typed; error rates ignore calls with no
recorded outcome; filters narrow every figure; reading memory never counts
as using it.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from importlib.resources import files as resource_files

import pytest
from coworker.analytics.db import SCHEMA
from coworker.dashboard import queries_memory_roi as roi
from coworker.dashboard import queries_v2 as v2
from coworker.dashboard.app import app
from coworker.dashboard.queries_v2 import Filters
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
         ("b", "6", "Bash", "builtin", '{"command": "coworker memory query retries"}', "", 9, 1, _ago(40), 0),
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


class TestAdoption:
    def test_share_of_sessions_per_feature(self, db):
        feats = {f["key"]: f for f in v2.adoption(Filters())["features"]}
        assert feats["plan"]["sessions"] == 1 and feats["plan"]["share"] == round(1 / 3, 4)
        assert feats["subagents"]["sessions"] == 1
        assert feats["memory"]["sessions"] == 1  # `coworker memory query` through Bash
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
        assert v2._family("mcp__plugin_playwright_playwright__browser_click") == "MCP: playwright"

    def test_files_and_cost_and_shape(self, db):
        f = v2.files(Filters())
        assert f["totals"] == {"files": 2, "reads": 2, "writes": 1}
        models = {m["model"]: m for m in v2.cost(Filters())["models"]}
        assert models["claude-x"]["cache_share"] == 0.9
        assert models["unknown"]["sessions_with_tokens"] is None  # no stats row: not recorded, not zero
        assert sum(d["sessions"] for d in v2.shape(Filters())["durations"]) == 2

    def test_health_reports_coverage(self, db):
        checks = {c["name"]: c for c in v2.health()["checks"]}
        assert (checks["Model recorded"]["covered"], checks["Model recorded"]["total"]) == (2, 3)
        assert (checks["Tool call outcome known"]["covered"], checks["Tool call outcome known"]["total"]) == (7, 8)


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
    mem = tmp_path / ".coworker" / "memory"
    mem.mkdir(parents=True)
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
        return roi.memory_roi(mem0_client=client, memory_dir=home / ".coworker" / "memory", home=home)

    def test_capture_comes_from_the_audit_log(self, db, memory_home):
        c = self.run(memory_home)["capture"]
        assert (c["attempts"], c["ok"], c["errors"], c["lessons"]) == (3, 2, 1, 6)
        assert c["error_rate"] == round(1 / 3, 4) and c["unparsed_lines"] == 1
        assert c["error_reasons"] == [{"reason": "store is locked", "count": 1}]
        assert [d["day"] for d in c["daily"]] == ["2026-11-24", "2026-11-25"]

    def test_funnel_and_recall(self, db, memory_home):
        r = self.run(memory_home)
        assert [s["value"] for s in r["funnel"]] == [3, 2, 2, 1]
        assert r["recall"]["calls"] == 1 and r["recall"]["recent"][0]["args"] == "coworker memory query retries"

    def test_a_placeholder_block_counts_as_no_lessons(self, db, memory_home):
        r = self.run(memory_home)
        assert r["inject"]["snapshot_lines"] == 0
        assert r["inject"]["export"]["entries"] == 976
        text = " ".join(v["text"] for v in r["verdicts"] if v["tone"] == "bad")
        assert "holds 0 lessons" in text

    def test_a_filled_block_is_counted(self, db, memory_home):
        (memory_home / "CLAUDE.local.md").write_text(
            "<!-- MEMORY:alpha START -->\n## Memory Snapshot\n- one\n- two\n<!-- MEMORY:alpha END -->\n")
        assert self.run(memory_home)["inject"]["snapshot_lines"] == 3

    def test_summaries_coverage(self, db, memory_home):
        s = self.run(memory_home)["summaries"]
        assert (s["count"], s["sessions"], s["coverage"]) == (1, 3, round(1 / 3, 4))
        filled = {f["field"]: f["filled"] for f in s["fields"]}
        assert filled["context_to_remember"] == 1 and filled["efficiency_score"] == 0

    def test_an_unreadable_store_is_reported_not_zeroed(self, db, memory_home):
        class Broken:
            def list_entries(self, **kw):
                raise RuntimeError("Storage folder is already accessed")

        r = roi.memory_roi(mem0_client=Broken(), memory_dir=memory_home / ".coworker" / "memory", home=memory_home)
        assert r["store"] is None and "already accessed" in r["store_error"]
        assert r["funnel"][2]["value"] is None

    def test_browse_filters_and_never_searches(self):
        client = FakeMem0([_lesson(1), _lesson(2, type="convention"), _lesson(3, project="beta")])
        assert roi.memories(mem0_client=client)["total"] == 3
        assert [r["id"] for r in roi.memories(type_="convention", mem0_client=client)["rows"]] == ["m2"]
        assert [r["id"] for r in roi.memories(project="beta", mem0_client=client)["rows"]] == ["m3"]
        assert roi.memories(q="LESSON 3", mem0_client=client)["rows"][0]["id"] == "m3"
        assert [r["id"] for r in roi.memories(mem0_client=client)["rows"]] == ["m3", "m2", "m1"]  # newest first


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
    from coworker.memory.mem0_client import Mem0Client
    monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls, **kw: FakeMem0([_lesson(1)])))
    monkeypatch.setenv("HOME", str(memory_home))
    client = TestClient(app)
    assert client.get("/api/v2/memory-roi").json()["store"]["total"] == 1
    assert client.get("/api/v2/memories?q=retries").json()["total"] == 1


class TestPageFiles:
    static = resource_files("coworker.dashboard") / "static"

    def sources(self):
        return {f.name: f.read_text() for f in (self.static / "app").iterdir() if f.name.endswith(".js")}

    def test_index_loads_the_module_entry_and_stylesheet(self):
        html = (self.static / "dashboard" / "index.html").read_text()
        assert 'type="module" src="/app/main.js' in html and "/app.css" in html

    def test_sessions_is_the_second_page_in_the_navigation(self):
        main = (self.static / "app" / "main.js").read_text()
        pages = main[main.index("const PAGES = ["):main.index("];", main.index("const PAGES = ["))]
        labels = [part.split('"')[0] for part in pages.split('label: "')[1:]]
        assert labels[:2] == ["Overview", "Sessions"]
        assert (self.static / "app.css").is_file()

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
        # Only the Sessions page opts in; the shared table stays as it was elsewhere.
        src = self.sources()
        assert 'resize: "sessions"' in src["pages-core.js"]
        assert sum(text.count("resize:") for text in src.values()) == 1
        ui = src["ui.js"]
        assert "if (resize) resizable(tbl, head, cols, resize);" in ui
        assert "if (!moved) return;" in ui, "a click on a column edge must not count as a resize"
        css = (self.static / "app.css").read_text()
        assert "table.is-resized { table-layout: fixed; }" in css and ".col-grip {" in css

    def test_every_import_resolves(self):
        import re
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
        assert main.count("fetch(") == main.count("fetch(API + ") == 2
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
    from coworker.dashboard import live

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
    assert (bare["prompts"], bare["tool_count"], bare["waiting_for"]) == (0, 0, None)
    assert sorted(p.name for p in folder.iterdir()) == ["a"]  # nothing is written for a running session


def test_the_running_list_is_read_from_claude_code(tmp_path, monkeypatch):
    from coworker.dashboard import live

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
    assert (by_id["done"]["reply"], asked["reply"]) == ("Merged and deployed.", None)  # what Claude said last
    assert (by_id["busy"]["state"], by_id["busy"]["question"]) == ("working", None)  # it is at work again
    assert by_id["busy"]["reply"] is None
    assert (by_id["gone"]["state"], by_id["gone"]["question"]) == ("ended", None)  # nobody is left to answer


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


def _choice(tmp_path, monkeypatch, **entry):
    """A session waiting on a choice of three answers, and the tmux commands that were run."""
    now = 2_000_000_000
    alive = {"ask": {"sessionId": "ask", "status": "waiting", "pid": 9, "tmux": "main", "pane": "%7", **entry}}
    live, folder = _live_folder(tmp_path, monkeypatch, alive=alive, watched=True)
    _live_record(folder, "ask", state="waiting", since=now - 30, last=now - 30, cwd="/p/alpha", tool="AskUserQuestion",
                 detail="Which fruit? — Apple / Banana / Cherry", choices='["Apple", "Banana", "Cherry"]')
    monkeypatch.setattr(live.time, "time", lambda: now)
    sent = []

    def run(command, **_):
        sent.append(command)
        return type("Done", (), {"returncode": 0})()

    monkeypatch.setattr(live.subprocess, "run", run)
    return live, folder, sent, now


def test_the_answers_of_a_choice_are_listed_while_its_dialog_is_open(db, tmp_path, monkeypatch):
    live, folder, _, now = _choice(tmp_path, monkeypatch)
    ask = live.live_sessions(now=now)["sessions"][0]
    assert (ask["state"], ask["question"], ask["choices"]) == (
        "waiting", "Which fruit? — Apple / Banana / Cherry", ["Apple", "Banana", "Cherry"])

    # Several questions, or several answers to one: the hook records no answers, and none are offered.
    _live_record(folder, "ask", state="waiting", since=now - 30, last=now - 30, tool="AskUserQuestion",
                 detail="Which fruit?", choices="")
    assert live.live_sessions(now=now)["sessions"][0]["choices"] is None
    _live_record(folder, "ask", state="waiting", since=now - 30, last=now - 30, tool="AskUserQuestion",
                 detail="Which fruit?", choices="not json")
    assert live.live_sessions(now=now)["sessions"][0]["choices"] is None


def test_a_choice_is_not_offered_outside_a_tmux_pane(db, tmp_path, monkeypatch):
    live, _, sent, now = _choice(tmp_path, monkeypatch, tmux=None, pane=None)
    assert live.live_sessions(now=now)["sessions"][0]["choices"] is None  # there is no pane to press a key in
    assert live.answer("ask", 1, "Which fruit? — Apple / Banana / Cherry") and not sent


def test_an_answer_presses_the_key_of_its_number_and_nothing_else(db, tmp_path, monkeypatch):
    live, folder, sent, now = _choice(tmp_path, monkeypatch)
    question = "Which fruit? — Apple / Banana / Cherry"

    # What is refused: another question than the one on the page, a number with no answer, another session.
    assert live.answer("ask", 1, "Which port?") == "The session has moved on to another question."
    assert live.answer("ask", 3, question) == "The choice has no such answer."
    assert live.answer("ask", -1, question) == "The choice has no such answer."
    assert live.answer("other", 1, question) == "This session is not waiting on a choice."
    assert not sent

    assert live.answer("ask", 1, question) == ""
    assert sent == [["tmux", "send-keys", "-t", "%7", "-l", "2"]]  # Banana: one literal key, and no Enter

    # Answered: the hook ends the choice, and a second click reaches nothing.
    _live_record(folder, "ask", state="working", since=now, last=now, tool="AskUserQuestion", detail=question, choices="")
    assert live.answer("ask", 1, question) == "This session is not waiting on a choice."
    assert len(sent) == 1


def test_a_choice_is_answered_only_from_this_machine(db, tmp_path, monkeypatch):
    """The server listens on every interface; the one request that reaches a terminal is taken from loopback only."""
    live, _, sent, now = _choice(tmp_path, monkeypatch)
    question = "Which fruit? — Apple / Banana / Cherry"
    mark = {"X-Coworker-Dashboard": "1"}
    url, params = "/api/v2/sessions/ask/answer", {"choice": 0, "question": question}

    def answers(client, **headers):
        return client.get("/api/v2/sessions/live", headers=headers).json()["sessions"][0]["choices"]

    here = TestClient(app, base_url="http://127.0.0.1:8099", client=("127.0.0.1", 50000))
    away = TestClient(app, base_url="http://192.168.1.20:8099", client=("192.168.1.77", 50000))
    assert answers(here) == ["Apple", "Banana", "Cherry"]
    assert answers(away) is None  # another machine reads the question and cannot answer it
    assert away.post(url, params=params, headers=mark).status_code == 403
    # Passed on by a proxy on this machine, or sent to a foreign name that points here.
    assert here.post(url, params=params, headers={**mark, "X-Forwarded-For": "203.0.113.9"}).status_code == 403
    assert answers(here, **{"X-Forwarded-For": "203.0.113.9"}) is None
    renamed = TestClient(app, base_url="http://evil.example:8099", client=("127.0.0.1", 50000))
    assert renamed.post(url, params=params, headers=mark).status_code == 403
    # A page of another site, in this machine's browser, cannot set the header.
    assert here.post(url, params=params).status_code == 403
    assert not sent

    assert here.post(url, params={"choice": 9, "question": question}, headers=mark).status_code == 409
    assert here.post(url, params={"choice": "ls; rm", "question": question}, headers=mark).status_code == 422
    assert not sent
    done = here.post(url, params=params, headers=mark)
    assert (done.status_code, done.json()) == (200, {"sent": True})
    assert sent == [["tmux", "send-keys", "-t", "%7", "-l", "1"]]
    local = TestClient(app, base_url="http://localhost:8099", client=("::1", 50000))
    assert local.post(url, params=params, headers=mark).status_code == 200
    assert local.post(url, params=params, headers={**mark, "Host": "[::1]:8099"}).status_code == 200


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


def test_a_running_session_says_which_tmux_pane_it_is_in(db, tmp_path, monkeypatch):
    """The user goes to that pane to carry on, so it comes from the process, not from the last hook event."""
    from coworker.dashboard import live

    answers = {
        "claude": json.dumps([{"sessionId": "solo", "pid": 300}, {"sessionId": "paired", "pid": 410},
                              {"sessionId": "bare", "pid": 500}]),
        # One tmux session with one pane, one with two, as `pane_pid name window.pane pane_id`.
        "tmux": "100\tmain\t0.0\t%1\n200\twork\t0.0\t%2\n400\twork\t0.1\t%3\n",
        # claude 300 runs in a shell that the shell of pane 100 started; 500 is in no pane.
        "ps": "  100     1\n  250   100\n  300   250\n  400     1\n  410   400\n  500     1\n",
    }
    monkeypatch.setattr(live, "_claude", lambda: "claude")
    monkeypatch.setattr(live, "_run", lambda *command: answers[command[0]])
    alive = live._ask_claude()
    assert {sid: e["tmux"] for sid, e in alive.items()} == {"solo": "main", "paired": "work:0.1", "bare": None}
    assert {sid: e["pane"] for sid, e in alive.items()} == {"solo": "%1", "paired": "%3", "bare": None}

    _, folder = _live_folder(tmp_path, monkeypatch, alive=alive)
    # The last event recorded another name: the tmux session was renamed since.
    _live_record(folder, "solo", state="idle", since=1, last=2_000_000_000 - 60, tmux="old-name", cwd="/p/alpha")
    _live_record(folder, "gone", state="ended", since=1, last=2_000_000_000 - 60, tmux="main", cwd="/p/alpha")
    by_id = {s["id"]: s for s in live.live_sessions(now=2_000_000_000)["sessions"]}
    assert (by_id["solo"]["tmux"], by_id["paired"]["tmux"], by_id["bare"]["tmux"]) == ("main", "work:0.1", None)
    assert by_id["gone"]["tmux"] == "main"  # closed: the name its last event recorded

    answers["tmux"] = ""  # no tmux server, or no tmux
    assert [e["tmux"] if "tmux" in e else None for e in live._ask_claude().values()] == [None, None, None]


def test_the_running_list_is_asked_once_for_several_pages(monkeypatch):
    from coworker.dashboard import live

    asked = []
    monkeypatch.setattr(live, "_ask_claude", lambda: asked.append(1) or {"a": {}})
    monkeypatch.setattr(live, "_list", {"at": 0.0, "before": 0.0, "sessions": None})
    assert live.running(1000.0) == ({"a": {}}, False)  # the first look after a long time
    assert live.running(1001.0) == ({"a": {}}, False) and len(asked) == 1
    assert live.running(1003.0) == ({"a": {}}, True) and len(asked) == 2


def test_the_live_route_answers_before_any_hook_has_run(db, tmp_path, monkeypatch):
    from coworker.dashboard import live

    monkeypatch.setattr(live, "live_dir", lambda: tmp_path / "never-made")
    monkeypatch.setattr(live, "running", lambda now: (None, False))
    r = TestClient(app).get("/api/v2/sessions/live")
    assert r.status_code == 200 and r.json()["sessions"] == []


def test_the_sessions_page_watches_the_live_states():
    static = resource_files("coworker.dashboard") / "static"
    page = (static / "app" / "pages-core.js").read_text(encoding="utf-8")
    css = (static / "app.css").read_text(encoding="utf-8")
    assert 'api("v2/sessions/live")' in page
    assert 'liveSlot("tmux", r.id)' in page  # each row of the table says where its session runs
    # A row of the board: the user's last prompt, the question it waits on, and the turn it is on.
    assert 'liveSlot("prompt", id)' in page and '"turn ", liveSlot("prompts", id)' in page
    assert 's.question ? [s.question, s.choices ? liveChoices(s) : ""]' in page
    assert ".is-question { white-space: normal" in css
    assert '"claude: " + s.reply' in page and ".is-reply { display: -webkit-box; -webkit-line-clamp: 2" in css
    # A click sends the number of an answer and the question it answers, and nothing the user typed.
    assert 'post("v2/sessions/" + encodeURIComponent(s.id) + "/answer", { choice: String(i), question: s.question })' in page
    assert "<input" not in page and "textarea" not in page
    assert "if (!root.isConnected) return clearInterval(timer);" in page  # stops when the user leaves
    assert "animation: live-blink 1s" in css and "@keyframes live-blink" in css
    # Every movement has its keyframes, and none plays for a user who asked for less motion.
    moves = {"is-new": "live-enter", "is-changed": "live-flash", "is-fresh": "live-fresh",
             "is-bumped": "live-bump", "is-leaving": "live-leave"}
    still = css.split("@media (prefers-reduced-motion: reduce) { .live-dot")[1].split("}")[0]
    for cls, frames in moves.items():
        assert f'"{cls}"' in page and f"animation: {frames} " in css and f"@keyframes {frames} " in css
        assert f".{cls}" in still
