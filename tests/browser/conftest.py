"""A dashboard with known data, opened in a real browser.

The server is the real app, run in a thread. Its home folder, database, list
of running sessions and lesson store are the test's own, so every figure on a
page is known beforehand and nothing of the developer's is read or written.
"""

from __future__ import annotations

import fcntl
import json
import socket
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from ww import places

# A run that has to test the pages (CI's browser job) must not pass by skipping them.
REQUIRED = places.env("WW_BROWSER_TESTS") == "required"

try:
    import uvicorn
    from playwright.sync_api import sync_playwright
except ImportError:
    if REQUIRED:
        raise
    collect_ignore_glob = ["test_*.py"]


def ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


OLD_DAYS = 151  # shown as "5 mo ago"

SESSIONS = [  # id, agent, project, model, days ago
    ("alpha-1", "claude-code", "alpha", "claude-x", 2),
    ("alpha-2", "claude-code", "alpha", "", 1),
    ("beta-1", "opencode", "beta", "deepseek", 40),
    *[(f"old-{i}", "claude-code", "oldies", "claude-x", OLD_DAYS) for i in range(16)],
]
MESSAGES = [  # session, who, text
    ("alpha-1", "user", "Fix the login bug in the auth module please"),
    ("alpha-1", "assistant", "On it."),
    ("alpha-1", "user", "<task-notification>done</task-notification>"),  # not typed by a person
    ("alpha-1", "user", "See <img src=x onerror=\"window.broken=1\"> is in the page"),
    ("alpha-1", "user", "不对，还是失败"),
    ("alpha-2", "user", "<command-message>feature</command-message>\n<command-name>/feature</command-name>"),
    ("beta-1", "user", "ok"), ("beta-1", "user", "ok"), ("beta-1", "user", "OK"),
]
CALLS = [  # session, tool, arguments, result, failed (None: never recorded), how often
    ("alpha-1", "Edit", {}, "Could not find oldString in /p/alpha/src/x.py line 12", 1, 5),
    ("alpha-1", "Edit", {}, "ok", 0, 20),
    ("alpha-1", "Read", {}, "text", None, 3),
    ("alpha-1", "EnterPlanMode", {}, "", 0, 1),
    ("alpha-1", "mcp__github__get_issue", {}, "{}", 0, 4),
    ("alpha-1", "mcp__pages__open", {}, "{}", 0, 2),
    ("alpha-2", "Skill", {"skill": "feature"}, "", 0, 2),
    ("beta-1", "Bash", {"command": "ww memory search retries --project gamma"}, "No matching memories found.", 0, 1),
    ("beta-1", "WebFetch", {}, "HTTP 403", 1, 1),
    *[(f"old-{i}", "Skill", {"skill": "brainstorming"}, "", 0, 1) for i in range(16)],
]
FILES = [("alpha-1", "edit", "/p/alpha/src/x.py"), ("alpha-1", "edit", "/p/alpha/src/x.py"),
         ("alpha-1", "read", "/p/alpha/README.md"), ("beta-1", "read", "/p/beta/notes.md")]


def fill(path: Path) -> None:
    from ww.analytics.db import SCHEMA

    when = {sid: ago(days) for sid, *_, days in SESSIONS}
    of = {sid: project for sid, _, project, *_ in SESSIONS}
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.executemany(
        "INSERT INTO sessions (id, ide, project, cwd, model, created_at, closed_at) VALUES (?,?,?,?,?,?,?)",
        [(sid, ide, project, f"/p/{project}", model, when[sid], when[sid]) for sid, ide, project, model, _ in SESSIONS])
    conn.execute("UPDATE sessions SET name = 'Login <b>repair</b>' WHERE id = 'alpha-1'")
    conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?,?,?,?,?)",
                     [(sid, n, who, text, when[sid]) for n, (sid, who, text) in enumerate(MESSAGES)])
    calls = [call for call in CALLS for _ in range(call[-1])]
    conn.executemany(
        """INSERT INTO tool_calls (session_id, call_id, tool, tool_type, args, result, duration_ms, seq_before, ts, is_error)
           VALUES (?,?,?,'builtin',?,?,5,?,?,?)""",
        [(sid, f"call-{n}", tool, json.dumps(args), result, n, when[sid], failed)
         for n, (sid, tool, args, result, failed, _) in enumerate(calls)])
    conn.execute("UPDATE tool_calls SET parent_call_id = 'call-0' WHERE tool = 'mcp__pages__open'")
    conn.executemany(
        "INSERT INTO file_ops (session_id, call_id, op, path, file_type, project, seq, ts) VALUES (?,?,?,?,?,?,?,?)",
        [(sid, f"file-{n}", op, at, Path(at).suffix[1:], of[sid], n, when[sid]) for n, (sid, op, at) in enumerate(FILES)])
    conn.executemany(
        """INSERT INTO session_stats (session_id, message_count, tool_count, duration_min, tokens_input, tokens_output,
                                      tokens_cache_read, cost, updated_at) VALUES (?,?,?,?,?,?,?,?,?)""",
        [("alpha-1", 5, 35, 20, 100, 50_000, 900, 0, when["alpha-1"]),
         ("beta-1", 3, 2, 90, 1000, 400, 0, 1.5, when["beta-1"])])
    conn.execute("INSERT INTO session_summaries (session_id, context_to_remember, memory_keywords, generated_at) "
                 "VALUES ('alpha-1', 'remember this', 'k1', ?)", (when["alpha-1"],))
    conn.commit()
    conn.close()


class Lessons:
    """The lesson store. `search` is missing on purpose: a search counts as a use, and the pages only read."""

    broken = False
    rows = [{"id": f"m{i}", "memory": text, "created_at": f"2026-11-0{i}T00:00:00Z",
             "metadata": {"type": kind, "project": project, "topic": "t", "state": "active",
                          "source_session": "alpha-1", "use_count": i, "provenance": "agent"}}
            for i, (text, kind, project) in enumerate([
                ("retry a request three times", "lesson", "alpha"),
                ("name a branch after its ticket", "convention", "alpha"),
                ("close the file after a read", "lesson", "beta")], 1)]

    def list_entries(self, filters=None, top_k=1000, user_id="default"):
        if self.broken:
            raise RuntimeError("the store is locked")
        return self.rows[:top_k]


def _fill_home() -> None:
    own = places.make_folder()
    (own / "memory").mkdir(parents=True)
    (own / "memory" / "audit.log").write_text(
        "2026-11-24T01:00:00Z sync stop a tool=session-end lessons=4 ms=2000 ok\n"
        '2026-11-25T01:00:00Z sync stop b tool=session-end lessons=0 ms=6000 error reason="store is locked"\n')
    skill = own / "skills" / "tidy-imports"
    skill.mkdir(parents=True)
    (skill / "usage.json").write_text(json.dumps({"provenance": "agent", "state": "active"}))
    (skill / "SKILL.md").write_text("---\nname: tidy-imports\ndescription: Sorts imports.\n---\n# tidy-imports\n")
    drafts = own / "pending" / "skills"
    drafts.mkdir(parents=True)
    for name in ("draft-keep", "draft-drop"):
        (drafts / f"{name}.json").write_text(json.dumps({
            "name": name, "description": f"What {name} does, in a sentence.", "tool_call_count": 7,
            "source_session": "alpha-1", "staged_at": ago(1), "status": "pending"}))
    (own / "rules.yaml").write_text(
        "rules:\n- {id: no-force-push, text: Never force push, category: safety, enabled: true}\n"
        "- {id: short-names, text: Keep names short, category: habit, enabled: false}\n")


def _fill_checkout(repo: Path) -> None:
    """A checkout with the feature `search`: five documents, their pages, and the marks the board counts."""
    docs = {
        "prd": "# PRD\n",
        "design": ("# Design\n\n## Open Questions\n\n| ID | Question | Answer so far | Owner | Blocking |\n|---|---|---|---|---|\n"
                   "| QUES-A | Which index? | Not known | user | yes |\n"),
        "decision-history": "# Decisions\n\n| ID | Date | Decision |\n|---|---|---|\n| ARD-A | 2026-12-01 | Use one index |\n",
        "impl-plan": ("# Plan\n\n## IMPL-A — One\n\nStatus: done 2026-12-01 (PR #1)\n\n## IMPL-B — Two\n\n"
                      "Status: in progress\n\n## IMPL-C — Three\n\nStatus: todo\n"),
        "test-plan": ("# Tests\n\n## Test Cases\n\n| ID | Case | Result |\n|---|---|---|\n| TST-A | One | pass 2026-12-01 |\n"
                      "| TST-B | Two | fail 2026-12-01: wrong count |\n"),
    }
    for kind, text in docs.items():
        path = repo / "docs/features/search" / kind / f"search-{kind}.md"
        path.parent.mkdir(parents=True)
        path.write_text(text)
        page = repo / "docs/book/html/search" / kind / f"search-{kind}.html"
        page.parent.mkdir(parents=True)
        page.write_text(f"<html><body><h1>search {kind}</h1></body></html>")
    (repo / "CLAUDE.md").write_text("# Rules\ntwo\nthree\n")
    (repo / "CLAUDE.local.md").write_text("# Own rules\ntwo\n")
    (repo / ".git").mkdir()


class Live:
    """The running sessions: the records the hooks write, and the list Claude Code gives."""

    def __init__(self, folder: Path, repo: Path):
        self.folder, self.repo, self.alive = folder, repo, {}
        folder.mkdir(parents=True)

    def put(self, sid: str, status: str = "busy", name: str = "", **fields) -> None:
        now = int(time.time())
        record = {"state": {"busy": "working"}.get(status, status), "since": now - 60, "last": now - 10, "turn": now - 60,
                  "prompts": 1, "tools": 2, "cwd": str(self.repo), "ready": "", "reply": "", **fields}
        (self.folder / sid).write_text("".join(f"{k}={v}\n" for k, v in record.items()), encoding="utf-8")
        self.alive[sid] = {"status": status, "pid": 1, "name": name or sid, "tmux": fields.get("tmux", "main"), "tab": fields.get("tab"), "cwd": record["cwd"]}

    def close(self, sid: str) -> None:
        del self.alive[sid]


class Asks:
    """The records of the models that sessions asked with `ww ask`, as the command leaves them. A call with a running seat lives."""

    HOUR = 3600
    MODELS = {"codex": "gpt-6.3-astra", "claude": "claude-opus-5-6", "opencode": "glm-5.4"}

    def __init__(self, folder: Path):
        self.folder, self.held, self.count = folder, {}, 0
        folder.mkdir(parents=True)

    def put(self, session: str, ago: float, *seats: tuple, role: str | None = "critic", call: str | None = None, **more) -> str:
        """`seats`: (tool, state, seconds it took, reason, found how long ago), the last three when they are known."""
        now = datetime.now(timezone.utc)
        stamp = lambda seconds: (now - timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        self.count += 1
        call = call or f"{now - timedelta(seconds=ago):%Y%m%dT%H%M%SZ}-{self.count:06x}"
        record = {"call": call, "agent": "claude-code", "session": session, "role": role, "team": None, "about": None, "characters": 31, "started": stamp(ago), "seats": []}
        for n, seat in enumerate(seats):
            tool, state, seconds, reason, found = (*seat, None, None, None)[:5]
            record["seats"].append({
                "seat": f"seat-{n}", "tool": tool, "provider": "p", "model_asked": self.MODELS[tool], "model_answered": None, "level": "xhigh", "state": state, "reason": reason,
                "ended": None if state == "running" or found is not None else stamp(ago - (seconds or 0)), "found": None if found is None else stamp(found),
                "seconds": seconds, "tokens_in": 4711, "tokens_out": 4712, **more})
        if any(seat[1] == "running" for seat in seats):
            if call not in self.held:
                self.held[call] = open(self.folder / f"{call}.lock", "wb")
                fcntl.flock(self.held[call], fcntl.LOCK_EX)
        draft = self.folder / f".{call}.json"
        draft.write_text(json.dumps(record), encoding="utf-8")
        draft.replace(self.folder / f"{call}.json")
        if call in self.held and not any(seat[1] == "running" for seat in seats):
            self.held.pop(call).close()
        return call

    def six(self, live: Live, state: str = "busy") -> None:
        """The six sessions of TST-EK and TST-EN."""
        for sid in "ABCDEF":
            live.put(f"card-{sid}", state)
        for ago in (100, 200, 300, 400):
            self.put("card-A", ago, ("codex", "running"))
        for n in range(10):
            self.put("card-A", 1000 + n, ("claude", "done", 185))
        self.put("card-B", 2 * self.HOUR, ("claude", "failed", 0, "not ready"), ("claude", "done", 1))
        self.put("card-B", 1200, ("opencode", "failed", 0, "not logged in"))
        self.put("card-B", 3000, ("codex", "running"))
        self.put("card-C", 785, ("codex", "done", 185))
        for n in range(12):
            self.put("card-D", 5 * self.HOUR + n, ("claude", "done", 60 + n))
        self.put("card-D", 30 * self.HOUR, ("codex", "failed", 9, "time was up"), ("opencode", "failed", 9, "no such model"))
        self.put("card-D", 50, ("codex", "running"))
        self.put("card-E", 3 * self.HOUR, ("codex", "failed", None, "broken off", 600))


@pytest.fixture
def board(tmp_path, monkeypatch):
    """The running dashboard: its address, and the things a test changes behind it."""
    from ww.analytics import db as analytics, knowledge, outcome
    from ww.dashboard import app as dashboard
    from ww.dashboard import live, queries, queries_evolution, queries_memory_roi, queries_v2
    from ww.analytics import scripted
    from ww.analytics.hooks import pr_mode
    from ww.memory import storage
    from ww.memory.mem0_client import Mem0Client

    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    _fill_home()
    repo = tmp_path / "shop"
    _fill_checkout(repo)
    database = tmp_path / "analytics.db"
    fill(database)

    def connect(*_args, **_kw):
        conn = sqlite3.connect(database)
        conn.row_factory = sqlite3.Row
        return conn

    for module in (analytics, knowledge, outcome, queries, queries_evolution, queries_memory_roi, queries_v2):
        if hasattr(module, "get_db"):
            monkeypatch.setattr(module, "get_db", connect)
    monkeypatch.setenv("WW_ANALYTICS_DB", str(database))  # the search opens the file by itself, for reading only
    lessons = Lessons()
    monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls, **kw: lessons))
    monkeypatch.setattr(storage, "GRAPH_PATH", home / ".ww" / "memory" / "graph.json")  # fixed at import
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(pr_mode.feature_gate, "HOME", str(home))  # fixed at import, as the graph's path
    monkeypatch.setenv("WW_FLAGS_FILE", str(home / ".ww" / "flags.json"))
    monkeypatch.setenv("WW_RULES_FILE", str(home / ".ww" / "rules.yaml"))
    monkeypatch.setenv("WW_WEB_DIR", str(tmp_path / "web"))
    for route in dashboard.app.routes:  # the folder of the spec pages is fixed when the app is made
        if getattr(route, "name", "") == "specs" and hasattr(route, "app"):
            specs = str(tmp_path / "web" / "specs")
            monkeypatch.setattr(route.app, "directory", specs)
            monkeypatch.setattr(route.app, "all_directories", [specs])
    sessions = Live(home / ".ww" / "analytics" / "live", repo)
    monkeypatch.setattr(live, "running", lambda now: (dict(sessions.alive), True))
    monkeypatch.setattr(live, "checkouts", {})
    monkeypatch.setattr(scripted, "TEMPORARY", {"/trials"})  # the test itself runs in a temporary folder
    with serve(dashboard.app) as url:
        yield SimpleNamespace(url=url, database=database, home=home, repo=repo, live=sessions, lessons=lessons, web=tmp_path / "web", asks=Asks(home / ".ww" / "analytics" / "asks"))


class serve:
    """Runs the app on a free local port while the block lasts."""

    def __init__(self, app):
        self.server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="off"))
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))

    def __enter__(self) -> str:
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.socket]}, daemon=True)
        self.thread.start()
        while not self.server.started:
            assert self.thread.is_alive(), "the dashboard did not start"
            time.sleep(0.02)
        return f"http://127.0.0.1:{self.socket.getsockname()[1]}"

    def __exit__(self, *_exc):
        self.server.should_exit = True
        self.thread.join(timeout=10)
        self.socket.close()


@pytest.fixture
def server():
    """For a test that brings its own data. A fixture, because `conftest` names another file in a run of several folders."""
    return serve


# One browser per module: while it is open an event loop runs in this thread,
# and tests of other folders start their own.
@pytest.fixture(scope="module")
def chromium():
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:
            if REQUIRED:
                raise
            pytest.skip(f"no browser: run `playwright install chromium` ({str(e).splitlines()[0]})")
        yield browser
        browser.close()


@pytest.fixture
def page(chromium):
    """A page whose errors fail the test, unless the test empties `page.errors` because it caused them."""
    context = chromium.new_context(viewport={"width": 1600, "height": 1000}, locale="en-US", timezone_id="UTC")
    context.set_default_timeout(8000)
    page = context.new_page()
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(f"script: {e}"))
    page.on("console", lambda m: page.errors.append(f"console: {m.text}") if m.type == "error" else None)
    page.on("response", lambda r: page.errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    yield page
    errors = list(page.errors)
    context.close()
    assert not errors, errors

@pytest.fixture(params=[("claude-code", "codex"), ("opencode", "cursor")])
def client_parity(board, request):
    """The same labeled sessions and stored totals for the browser and terminal."""
    file = Path(__file__).parents[1] / "fixtures" / "claude-codex-parity-v1.json"
    fixture = json.loads(file.read_text(encoding="utf-8"))
    with sqlite3.connect(board.database) as conn:
        for session, ide in zip(fixture["sessions"], request.param, strict=True):
            if session["ide"] != ide:
                session.update(ide=ide, name=f"{ide} parity sample")
            conn.execute("UPDATE sessions SET ide = ?, name = ? WHERE id = ?",
                         (session["ide"], session["name"], session["id"]))
            conn.execute("UPDATE session_stats SET cost = ? WHERE session_id = ?",
                         (session["cost"], session["id"]))
            calls, = conn.execute("SELECT count(*) FROM tool_calls WHERE session_id = ?", (session["id"],)).fetchone()
            assert calls == session["calls"]
    return fixture["sessions"]
