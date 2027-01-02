"""Normalization shared by the importers, and the one-off database repair."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest

from ww.analytics.normalize import canonical_tool, minutes_between, model_name, project_from_cwd, utc_iso


def test_utc_iso_accepts_every_stored_format():
    assert utc_iso("2026-11-24T19:43:02.450Z") == "2026-11-24T19:43:02.450Z"
    assert utc_iso("2026-11-24T00:01:46-0800") == "2026-11-24T08:01:46.000Z"
    assert utc_iso("2026-06-10T17:34:00+08:00") == "2026-06-10T09:34:00.000Z"
    assert utc_iso(1795563034896) == "2026-11-24T23:30:34.896Z"
    assert utc_iso("") == "" and utc_iso(None) == "" and utc_iso("garbage") == ""


@pytest.mark.parametrize("name,shown", [
    ("claude-opus-5-5", "claude-opus-5-5"), ("Anthropic/claude-opus-5-5", "claude-opus-5-5"), ("Kimi/kimi-k3.1-pro", "Kimi/kimi-k3.1-pro"),
    ("anthropic/claude-ccr-h5a2e41492f676c6d2d352e33", "Z.AI/glm-5.3"), ("anthropic/claude-ccr-hff", "anthropic/claude-ccr-hff"),
    ("", ""), (None, "")])
def test_a_model_has_its_own_name(name, shown):
    assert model_name(name) == shown


def test_project_from_cwd():
    home = Path("/home/u")
    assert project_from_cwd("/home/u/project/repo/src", home) == "repo"
    assert project_from_cwd("/home/u", home) == "home"
    assert project_from_cwd("/tmp/x/scratchpad/", home) == "scratchpad"
    assert project_from_cwd("", home) == ""
    # The folder that holds the checkouts of a repository, and any checkout in it, is that repository.
    for cwd in ("repo-worktrees", "repo-worktrees/repo", "repo-worktrees/fix-x/src", "repo-worktree", "repo/.worktrees/x"):
        assert project_from_cwd("/home/u/project/" + cwd, home) == "repo", cwd
    assert project_from_cwd("/home/u/project/-worktrees", home) == "-worktrees"
    assert project_from_cwd("/home/u/project/worktrees-demo", home) == "worktrees-demo"


def test_sessions_recorded_under_the_folder_of_checkouts_join_their_project(tmp_path):
    from ww.analytics.db import get_db

    conn = get_db(tmp_path / "a.db")
    conn.executemany("INSERT INTO sessions (id, ide, project, created_at) VALUES (?, 'claude-code', ?, '2026-12-01')",
                     [("a", "shop"), ("b", "shop-worktrees"), ("c", "vlog-worktree"), ("d", "git-worktree-notes"), ("e", None)])
    conn.execute("INSERT INTO file_ops (session_id, call_id, op, path, project, seq, ts) "
                 "VALUES ('b', '1', 'read', '/p/x', 'shop-worktrees', 1, '2026-12-01')")
    conn.commit()
    conn.close()
    for _ in range(2):  # opening it again changes nothing
        conn = get_db(tmp_path / "a.db")
        assert [r[0] for r in conn.execute("SELECT project FROM sessions ORDER BY id")] == [
            "shop", "shop", "vlog", "git-worktree-notes", None]
        assert conn.execute("SELECT project FROM file_ops").fetchone()[0] == "shop"
        conn.close()


def test_canonical_tool_and_minutes():
    assert canonical_tool("bash") == "Bash" and canonical_tool("github_search") == "github_search"
    assert minutes_between("2026-01-01T00:00:00.000Z", "2026-01-01T01:30:00.000Z") == 90
    assert minutes_between("", "x") is None


def test_repair_removes_seed_and_duplicates_and_keeps_orphans(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    db = tmp_path / "analytics.db"
    conn = init_db(db)
    conn.executescript("""
      INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES
        ('claude-20260610T173400-631', 'claude', 'dotfiles', '/x', '2026-06-10T17:34:00+08:00'),
        ('orphan', 'claude', '-home-u-project-repo', '', '2026-07-01T10:00:00-0700'),
        ('2026-07-02-T143004-ii176n', 'opencode', '', '/tmp', '2026-07-02T21:30:04.208Z'),
        ('2026-07-02-T143004-indep', 'opencode', '', '/tmp', '2026-07-02T21:30:34.208Z'),
        ('ses_a', 'opencode', '', '/tmp', '2026-07-02T21:30:04.208Z'),
        ('2026-07-03-T090000-hooked', '', '', '', ''), ('2026-07-04-T090000-other', '', '', '', '');
      INSERT INTO messages (session_id, seq, type, content, ts) VALUES
        ('orphan', 1, 'user', 'hi', ''),
        ('2026-07-02-T143004-indep', 0, 'user', 'another session running at the same time', '');
      INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES
        ('orphan', 'c1', 'Skill', '{"skill":"commit"}', ''), ('orphan', 'c2', 'bash', '{}', ''),
        ('ses_a', 'c3', 'bash', '{"command":"ls"}', '2026-07-02T21:31:00.000Z'), ('ses_a', 'c4', 'bash', '{}', '2026-07-02T21:32:00.000Z'),
        ('2026-07-02-T143004-ii176n', 'c3', 'bash', '{"command":"ls"}', '2026-07-02T21:31:00.500Z'),
        ('2026-07-02-T143004-indep', 'c9', 'bash', '{}', '2026-07-02T21:31:00.000Z'),
        -- The hooks once wrote neither the agent nor a start. All calls of the first stand in ses_a, not those of the second.
        ('2026-07-03-T090000-hooked', 'c3', 'bash', '{"command":"ls"}', '2026-07-02T21:31:01.000Z'),
        ('2026-07-04-T090000-other', 'c4', 'bash', '{}', '2026-07-02T21:32:01.000Z'),
        ('2026-07-04-T090000-other', 'c5', 'bash', '{}', '2026-07-02T21:33:01.000Z');
      INSERT INTO skills (name, total_calls) VALUES ('seeded', 25);
      INSERT INTO knowledge (title, type, session_id, generated_at) VALUES ('fake', 'best', 'claude-20260610T173400-631', 'x');
    """)
    conn.commit()
    conn.close()
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.executescript("""CREATE TABLE session (id TEXT, parent_id TEXT, directory TEXT, model TEXT,
        cost REAL, tokens_input INT, tokens_output INT, tokens_reasoning INT, tokens_cache_read INT,
        tokens_cache_write INT, time_created INT, time_updated INT, title TEXT);
        CREATE TABLE message (id TEXT, session_id TEXT, time_created INT, data TEXT);
        CREATE TABLE part (id TEXT, message_id TEXT, session_id TEXT, time_created INT, data TEXT);
        INSERT INTO session VALUES ('ses_a', NULL, '/tmp', NULL, 0, 0, 0, 0, 0, 0, 1783027804208, 1783027864208, 'A name');
        INSERT INTO part VALUES ('p1', 'm1', 'ses_a', 1783027860300, '{"type":"tool","callID":"c3","tool":"bash","state":{"input":{"command":"ls"}}}');""")
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")

    report = rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert sorted(r[0] for r in c.execute("SELECT id FROM sessions")) == [
        "2026-07-02-T143004-indep", "2026-07-04-T090000-other", "orphan", "ses_a"]
    assert c.execute("SELECT call_id FROM tool_calls WHERE session_id = '2026-07-02-T143004-indep'").fetchall() == [("c9",)]
    assert c.execute("SELECT content FROM messages WHERE session_id = '2026-07-02-T143004-indep'").fetchall() == [
        ("another session running at the same time",)]
    assert (report["seed_sessions"], report["opencode_duplicates"], report["fake_knowledge"]) == (1, 2, 1)
    assert c.execute("SELECT ide, project, created_at FROM sessions WHERE id='orphan'").fetchone() == (
        "claude-code", "repo", "2026-07-01T17:00:00.000Z")
    assert c.execute("SELECT message_count, tool_count, skill_count FROM session_stats "
                     "WHERE session_id='orphan'").fetchone() == (1, 2, 1)
    assert c.execute("SELECT name, total_calls FROM skills").fetchall() == [("commit", 1)]
    assert sorted(r[0] for r in c.execute("SELECT tool FROM tool_calls WHERE session_id = 'orphan'")) == ["Bash", "Skill"]
    assert Path(report["backup"]).exists()


def _opencode_native_db(path, created_ms):
    oc = sqlite3.connect(path)
    oc.executescript("""CREATE TABLE session (id TEXT, parent_id TEXT, directory TEXT, model TEXT,
        cost REAL, tokens_input INT, tokens_output INT, tokens_reasoning INT, tokens_cache_read INT,
        tokens_cache_write INT, time_created INT, time_updated INT, title TEXT);
        CREATE TABLE message (id TEXT, session_id TEXT, time_created INT, data TEXT);
        CREATE TABLE part (id TEXT, message_id TEXT, session_id TEXT, time_created INT, data TEXT);""")
    oc.execute("INSERT INTO session VALUES ('ses_native', NULL, '/work/proj/repo', NULL, 0, 0, 0, 0, 0, 0, ?, ?, 'Native')",
               (created_ms, created_ms))
    oc.execute("INSERT INTO message VALUES ('m1', 'ses_native', ?, '{\"role\":\"assistant\"}')", (created_ms,))
    oc.execute("INSERT INTO message VALUES ('m2', 'ses_native', ?, '{\"role\":\"user\"}')", (created_ms + 1,))
    oc.execute("INSERT INTO part VALUES ('p1', 'm1', 'ses_native', ?, ?)",
               (created_ms, '{"type":"tool","callID":"call-native","tool":"Bash",'
                            '"state":{"input":{"command":"ls"}}}'))
    oc.execute("INSERT INTO part VALUES ('p2', 'm2', 'ses_native', ?, ?)",
               (created_ms + 1, '{"type":"text","text":"the native prompt"}'))
    oc.commit()
    oc.close()


def _store_native_root(conn, calls=None, created_ms=1783027804208):
    conn.execute("INSERT OR IGNORE INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('ses_native', 'opencode', 'repo', '/work/proj/repo', ?)", (utc_iso(created_ms),))
    if calls is None:
        calls = [("call-native", "Bash", '{"command":"ls"}', created_ms)]
    for call_id, tool, args, ts_ms in calls:
        conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                     "('ses_native', ?, ?, ?, ?)", (call_id, tool, args, utc_iso(ts_ms)))


@pytest.mark.parametrize("seconds", [0, 30, 119])
def test_opencode_hook_duplicates_keep_independent_concurrent_sessions(monkeypatch, tmp_path, seconds):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    _store_native_root(conn)
    created = utc_iso(base_ms + seconds * 1000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'call-other', 'Bash', '{}', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', 'another prompt', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


@pytest.mark.parametrize("seconds,duplicate", [(0, True), (30, True), (119, True), (120, False)])
def test_opencode_hook_duplicates_need_corroborating_identity(monkeypatch, tmp_path, seconds, duplicate):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + seconds * 1000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    created = utc_iso(base_ms + seconds * 1000)
    _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms + seconds * 1000)])
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == (["hook-dup"] if duplicate else [])
    conn.close()


@pytest.mark.parametrize("seconds", [0, 30, 119])
def test_opencode_hook_duplicates_keep_matching_messages_without_shared_call(monkeypatch, tmp_path, seconds):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("INSERT INTO message VALUES ('m3', 'ses_native', ?, '{\"role\":\"assistant\"}')", (base_ms + 2,))
    oc.execute("INSERT INTO message VALUES ('m4', 'ses_native', ?, '{\"role\":\"user\"}')", (base_ms + 3,))
    oc.execute("INSERT INTO part VALUES ('p3', 'm3', 'ses_native', ?, ?)",
               (base_ms + 2, '{"type":"text","text":"native reply"}'))
    oc.execute("INSERT INTO part VALUES ('p4', 'm4', 'ses_native', ?, ?)",
               (base_ms + 3, '{"type":"text","text":"second prompt"}'))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    _store_native_root(conn)
    created = utc_iso(base_ms + seconds * 1000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-dup', 0, 'user', 'the native prompt', ?), "
                 "('hook-dup', 1, 'user', 'second prompt', ?)", (created, created))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_keeps_independent_session_with_same_two_rounds_of_text(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("DELETE FROM part WHERE id = 'p1'")
    oc.execute("UPDATE message SET data = ? WHERE id = 'm1'", ('{"role":"user"}',))
    oc.execute("UPDATE message SET data = ? WHERE id = 'm2'", ('{"role":"assistant"}',))
    oc.execute("UPDATE part SET data = ? WHERE id = 'p2'", ('{"type":"text","text":"继续"}',))
    oc.execute("INSERT INTO message VALUES ('m3', 'ses_native', ?, '{\"role\":\"user\"}')", (base_ms + 2,))
    oc.execute("INSERT INTO part VALUES ('p3', 'm3', 'ses_native', ?, ?)",
               (base_ms + 2, '{"type":"text","text":"确认"}'))
    oc.execute("INSERT INTO message VALUES ('m4', 'ses_native', ?, '{\"role\":\"assistant\"}')", (base_ms + 3,))
    oc.execute("INSERT INTO part VALUES ('p4', 'm4', 'ses_native', ?, ?)",
               (base_ms + 3, '{"type":"text","text":"native only follow-up"}'))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    _store_native_root(conn, calls=[])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', '继续', ?), ('hook-other', 1, 'assistant', '确认', ?)",
                 (created, created))
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert c.execute("SELECT seq, type, content FROM messages WHERE session_id = 'hook-other' "
                     "ORDER BY seq").fetchall() == [(0, "user", "继续"), (1, "assistant", "确认")]
    c.close()


def test_opencode_hook_duplicates_keep_single_identical_prompt(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    _store_native_root(conn)
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-dup', 0, 'user', 'the native prompt', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_keeps_same_message_counts_with_reversed_roles_and_order(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE message SET data = ? WHERE id = 'm2'", ('{"role":"user"}',))
    oc.execute("UPDATE part SET data = ? WHERE id = 'p2'", ('{"type":"text","text":"继续"}',))
    oc.execute("INSERT INTO message VALUES ('m3', 'ses_native', ?, '{\"role\":\"assistant\"}')", (base_ms + 2,))
    oc.execute("INSERT INTO part VALUES ('p3', 'm3', 'ses_native', ?, ?)",
               (base_ms + 2, '{"type":"text","text":"确认"}'))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    _store_native_root(conn, calls=[])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', '确认', ?), ('hook-other', 1, 'assistant', '继续', ?)",
                 (created, created))
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert c.execute("SELECT seq, type, content FROM messages WHERE session_id = 'hook-other' "
                     "ORDER BY seq").fetchall() == [(0, "user", "确认"), (1, "assistant", "继续")]
    c.close()


def test_opencode_hook_duplicates_keep_other_project_with_same_call(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + 30000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    created = utc_iso(base_ms + 30000)
    _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms + 30000)])
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other-project', 'opencode', 'other', '/work/proj/other', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other-project', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_derives_missing_codex_duration_without_overwriting_zero(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair
    from ww.analytics.db import init_db

    db = tmp_path / "analytics.db"
    conn = init_db(db)
    conn.executemany("INSERT INTO sessions (id, ide, created_at, closed_at) VALUES (?, 'codex', ?, ?)", [
        (sid, "2026-07-01T10:00:00Z", "2026-07-01T10:15:00Z") for sid in ("missing", "null", "zero")
    ])
    conn.executemany("INSERT INTO session_stats (session_id, duration_min, updated_at) VALUES (?, ?, '2026-07-01')",
                     [("null", None), ("zero", 0)])
    conn.commit()
    conn.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "absent.db")
    monkeypatch.setattr(auto_import, "run_once", lambda **_: {})

    for _ in range(2):
        repair.repair(db, verbose=False)
        with sqlite3.connect(db) as conn:
            durations = dict(conn.execute("SELECT session_id, duration_min FROM session_stats"))
        assert durations == {"missing": 15, "null": 15, "zero": 0}


def test_repairs_in_the_same_second_preserve_both_codex_backups(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair
    from ww.analytics.db import init_db

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 1, 2, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(repair, "datetime", FixedDatetime)
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "absent.db")
    monkeypatch.setattr(auto_import, "run_once", lambda **_: {})
    db = tmp_path / "analytics.db"

    with closing(init_db(db)) as conn:
        conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES ('codex-a', 'codex', '2027-01-02')")
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) "
                     "VALUES ('codex-a', 1, 'user', 'first', '2027-01-02')")
        conn.commit()
        first = Path(repair.repair(db, verbose=False)["backup"])
        conn.execute("UPDATE messages SET content = 'second' WHERE session_id = 'codex-a'")
        conn.commit()
        second = Path(repair.repair(db, verbose=False)["backup"])

    for backup, expected in ((first, "first"), (second, "second")):
        with closing(sqlite3.connect(f"{backup.as_uri()}?mode=ro", uri=True)) as conn:
            assert conn.execute("SELECT content FROM messages WHERE session_id = 'codex-a'").fetchall() == [(expected,)]
    assert first != second


def test_failed_repair_backup_leaves_codex_data_unchanged(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair
    from ww.analytics.db import init_db

    db = tmp_path / "analytics.db"
    with closing(init_db(db)) as conn:
        conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES ('codex-a', 'codex', '2027-01-02')")
        conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) "
                     "VALUES ('codex-a', 1, 'user', 'original', '2027-01-02')")
        conn.commit()
        source = Mock(wraps=conn)
        source.backup.side_effect = sqlite3.OperationalError("backup failed")
        monkeypatch.setattr(repair, "get_db", lambda path: source)
        reimport = Mock()
        monkeypatch.setattr(auto_import, "run_once", reimport)

        with pytest.raises(sqlite3.OperationalError, match="backup failed"):
            repair.repair(db, verbose=False)

        source.close.assert_called_once_with()
        source.execute.assert_not_called()
        reimport.assert_not_called()

    assert not list(tmp_path.glob("analytics.db.bak-*"))
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT id, ide FROM sessions").fetchall() == [("codex-a", "codex")]
        assert conn.execute("SELECT content FROM messages").fetchall() == [("original",)]


def test_project_from_slug():
    from ww.analytics.normalize import project_from_slug
    home = Path("/home/u")
    # Claude Code names a transcript folder after the cwd with "/" turned into "-".
    assert project_from_slug("-home-u-project-the-super-lab", home) == "the-super-lab"
    assert project_from_slug("-home-u-project-shop-worktrees-shop-fix-x", home) == "shop"
    assert project_from_slug("-home-u-project-shop-worktrees", home) == "shop"
    assert project_from_slug("-home-u", home) == "home"
    assert project_from_slug("-tmp-scratch", home) == "tmp-scratch"  # not under home: keep it readable
    assert project_from_slug("walter-worker", home) == "walter-worker"  # already a name
    assert project_from_slug("", home) == ""


def test_repair_renames_slug_projects_in_file_ops(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    db = tmp_path / "analytics.db"
    conn = init_db(db)
    conn.executescript("""
      INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES
        ('s1', 'claude-code', '-home-u-project-repo', '/home/u/project/repo', '2026-07-01T10:00:00Z');
      INSERT INTO file_ops (session_id, call_id, op, path, project, seq, ts) VALUES
        ('s1', 'c1', 'read', '/home/u/project/repo/a.py', '-home-u-project-repo', 1, '2026-07-01T10:00:01Z'),
        ('s1', 'c2', 'edit', '/home/u/project/repo/b.py', 'repo', 2, '2026-07-01T10:00:02Z');
    """)
    conn.commit()
    conn.close()
    for name in ("OPCODE_DB", "CLAUDE_PROJECTS", "SESSIONS"):
        monkeypatch.setattr(auto_import, name, tmp_path / "none")

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT project FROM sessions").fetchall() == [("repo",)]
    assert c.execute("SELECT DISTINCT project FROM file_ops").fetchall() == [("repo",)]


def test_repair_moves_local_hook_times_to_utc(monkeypatch, tmp_path):
    """The offset the hooks wrote says exactly which rows are local, so nothing is guessed."""
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    db = tmp_path / "analytics.db"
    conn = init_db(db)
    conn.executescript("""
      INSERT INTO sessions (id, ide, cwd, created_at) VALUES ('s1', 'claude-code', '/tmp', '2026-07-01T17:00:00.000Z');
      INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES
        ('s1', 'c1', 'Skill', '{"skill":"one"}', '2026-07-01T10:00:01-0700'),
        ('s1', 'c2', 'Bash', '{}', '2026-07-01T17:00:02.000Z');
      INSERT INTO file_ops (session_id, call_id, op, path, seq, ts) VALUES ('s1', 'c1', 'read', '/a.py', 1, '2026-07-01T10:00:01-0700');
    """)
    conn.commit()
    conn.close()
    for name in ("OPCODE_DB", "CLAUDE_PROJECTS", "SESSIONS"):
        monkeypatch.setattr(auto_import, name, tmp_path / "none")

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert dict(c.execute("SELECT call_id, ts FROM tool_calls")) == {
        "c1": "2026-07-01T17:00:01.000Z", "c2": "2026-07-01T17:00:02.000Z"}
    assert c.execute("SELECT ts FROM file_ops").fetchall() == [("2026-07-01T17:00:01.000Z",)]
    assert c.execute("SELECT first_invoked FROM skills").fetchall() == [("2026-07-01T17:00:01.000Z",)]


def test_opencode_hook_duplicates_keep_conflicting_calls_with_same_message(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET data = ? WHERE id = 'p2'", ('{"type":"text","text":"继续"}',))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    _store_native_root(conn)
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'call-other', 'Bash', '{}', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', '继续', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_keeps_conflicting_concurrent_session_rows(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET data = ? WHERE id = 'p2'", ('{"type":"text","text":"继续"}',))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    _store_native_root(conn)
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'call-other', 'Bash', '{}', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', '继续', ?)", (created,))
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert c.execute("SELECT content FROM messages WHERE session_id = 'hook-other'").fetchall() == [("继续",)]
    assert c.execute("SELECT call_id FROM tool_calls WHERE session_id = 'hook-other'").fetchall() == [("call-other",)]
    c.close()


def test_repair_keeps_exclusive_rows_when_only_the_native_side_has_no_calls(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("DELETE FROM part WHERE id = 'p1'")
    oc.execute("UPDATE part SET data = ? WHERE id = 'p2'", ('{"type":"text","text":"继续"}',))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    _store_native_root(conn, calls=[])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'call-other', 'Bash', '{}', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', '继续', ?), ('hook-other', 1, 'user', 'own task', ?)",
                 (created, created))
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert sorted(r[0] for r in c.execute(
        "SELECT content FROM messages WHERE session_id = 'hook-other'")) == ["own task", "继续"]
    assert c.execute("SELECT call_id FROM tool_calls WHERE session_id = 'hook-other'").fetchall() == [("call-other",)]
    c.close()


def test_repair_keeps_exclusive_rows_when_neither_side_has_calls(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("DELETE FROM part WHERE id = 'p1'")
    oc.execute("UPDATE part SET data = ? WHERE id = 'p2'", ('{"type":"text","text":"继续"}',))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    _store_native_root(conn, calls=[])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', '继续', ?), ('hook-other', 1, 'user', 'own task', ?)",
                 (created, created))
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert sorted(r[0] for r in c.execute(
        "SELECT content FROM messages WHERE session_id = 'hook-other'")) == ["own task", "继续"]
    c.close()


def test_repair_keeps_repeated_candidate_message_without_calls(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("DELETE FROM part WHERE id = 'p1'")
    oc.execute("UPDATE part SET data = ? WHERE id = 'p2'", ('{"type":"text","text":"继续"}',))
    oc.execute("INSERT INTO part VALUES ('p3', 'm3', 'ses_native', ?, ?)",
               (base_ms, '{"type":"text","text":"other message"}'))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    _store_native_root(conn, calls=[])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', '继续', ?), ('hook-other', 1, 'user', '继续', ?)",
                 (created, created))
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert c.execute("SELECT seq FROM messages WHERE session_id = 'hook-other' ORDER BY seq").fetchall() == [(0,), (1,)]
    c.close()


@pytest.mark.parametrize("native_setup", ["missing_message", "missing_role"])
def test_repair_keeps_rows_when_native_role_is_unknown(monkeypatch, tmp_path, native_setup):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    if native_setup == "missing_message":
        oc.execute("DELETE FROM message WHERE id = 'm1'")
        oc.execute("UPDATE part SET data = ? WHERE id = 'p1'", ('{"type":"text","text":"确认"}',))
        oc.execute("UPDATE part SET data = ? WHERE id = 'p2'", ('{"type":"text","text":"继续"}',))
    else:
        oc.execute("UPDATE message SET data = ? WHERE id = 'm1'", ('{"role":"user"}',))
        oc.execute("UPDATE message SET data = '{}' WHERE id = 'm2'")
        oc.execute("UPDATE part SET data = ? WHERE id = 'p1'", ('{"type":"text","text":"继续"}',))
        oc.execute("UPDATE part SET data = ? WHERE id = 'p2'", ('{"type":"text","text":"确认"}',))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    _store_native_root(conn, calls=[])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    rows = ([("hook-other", 0, "assistant", "确认"), ("hook-other", 1, "user", "继续")]
            if native_setup == "missing_message"
            else [("hook-other", 0, "user", "继续"), ("hook-other", 1, "assistant", "确认")])
    conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?,?,?,?,?)",
                     [(sid, seq, typ, text, created) for sid, seq, typ, text in rows])
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert c.execute("SELECT seq, type, content FROM messages WHERE session_id = 'hook-other' "
                     "ORDER BY seq").fetchall() == [(seq, typ, text) for _, seq, typ, text in rows]
    c.close()


def test_opencode_hook_duplicates_do_not_use_part_row_id_as_call(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET data = '{\"type\":\"tool\"}' WHERE id = 'p1'")
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    _store_native_root(conn, calls=[])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'p1', 'Bash', '{}', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_keeps_legacy_session_with_call_matching_part_row_id(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET data = '{\"type\":\"tool\"}' WHERE id = 'p1'")
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")

    db = tmp_path / "analytics.db"
    conn = init_db(db)
    # The importer stores the part row id p1 as the native call id when the
    # part has no callID; a legacy hook session in another folder and later on
    # merely happens to have a call id p1 too.
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('ses_native', 'opencode', 'repo', '/work/proj/repo', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('ses_native', 'p1', 'Bash', '{}', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('2026-07-03-T090000-hooked', '', 'other', '/work/proj/other', '2026-07-03T09:00:00.000Z')")
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('2026-07-03-T090000-hooked', 'p1', 'Bash', '{}', '2026-07-03T09:00:01.000Z')")
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('2026-07-03-T090000-hooked', 0, 'user', 'its own prompt', '2026-07-03T09:00:00.000Z')")
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = '2026-07-03-T090000-hooked'").fetchone() == (1,)
    assert c.execute("SELECT content FROM messages WHERE session_id = '2026-07-03-T090000-hooked'").fetchall() == [
        ("its own prompt",)]
    assert c.execute("SELECT call_id FROM tool_calls WHERE session_id = '2026-07-03-T090000-hooked'").fetchall() == [
        ("p1",)]
    c.close()


@pytest.mark.parametrize("call_id", ['["call-native"]', '{"id":"call-native"}', "123", '""'])
def test_opencode_hook_duplicates_ignore_invalid_call_id(monkeypatch, tmp_path, call_id):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET data = ? WHERE id = 'p1'",
               ('{"type":"tool","callID":%s}' % call_id,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    _store_native_root(conn, calls=[])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_opencode_hook_duplicates_keep_same_call_id_at_different_time(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    created = utc_iso(base_ms + 30000)
    _store_native_root(conn)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_keeps_independent_session_with_same_call_id_at_different_time(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    created = utc_iso(base_ms + 30000)
    _store_native_root(conn)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?), "
                 "('hook-other', 'call-own', 'Bash', '{\"command\":\"ls\"}', ?)", (created, created))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', 'own task', ?), "
                 "('hook-other', 1, 'assistant', 'own reply', ?)", (created, created))
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert sorted(r[0] for r in c.execute(
        "SELECT content FROM messages WHERE session_id = 'hook-other'")) == ["own reply", "own task"]
    assert sorted(r[0] for r in c.execute(
        "SELECT call_id FROM tool_calls WHERE session_id = 'hook-other'")) == ["call-native", "call-own"]
    c.close()


def test_repair_keeps_session_with_extra_call_the_native_one_lacks(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + 30000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    created = utc_iso(base_ms + 30000)
    _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms + 30000)])
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?), "
                 "('hook-other', 'call-own', 'Bash', '{\"command\":\"ls\"}', ?)", (created, created))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', 'own task', ?)", (created,))
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert c.execute("SELECT content FROM messages WHERE session_id = 'hook-other'").fetchall() == [("own task",)]
    assert sorted(r[0] for r in c.execute(
        "SELECT call_id FROM tool_calls WHERE session_id = 'hook-other'")) == ["call-native", "call-own"]
    c.close()


def _opencode_two_native_db(path, base_ms):
    _opencode_native_db(path, base_ms)
    oc = sqlite3.connect(path)
    oc.execute("UPDATE part SET time_created = ?, data = ? WHERE id = 'p1'",
               (base_ms + 30000,
                '{"type":"tool","callID":"c1","tool":"Bash","state":{"input":{"command":"ls"}}}'))
    oc.execute("INSERT INTO session VALUES ('ses_b', NULL, '/work/proj/repo', NULL, 0, 0, 0, 0, 0, 0, ?, ?, 'Second')",
               (base_ms, base_ms))
    oc.execute("INSERT INTO message VALUES ('mb1', 'ses_b', ?, '{\"role\":\"assistant\"}')", (base_ms,))
    oc.execute("INSERT INTO part VALUES ('pb1', 'mb1', 'ses_b', ?, ?)",
               (base_ms + 30200,
                '{"type":"tool","callID":"c2","tool":"Bash","state":{"input":{"command":"pwd"}}}'))
    oc.commit()
    oc.close()


def test_opencode_hook_duplicates_keep_legacy_calls_split_across_native_sessions(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_two_native_db(tmp_path / "opencode.db", base_ms)
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('ses_native', 'opencode', 'repo', '/work/proj/repo', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('ses_b', 'opencode', 'repo', '/work/proj/repo', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('2026-07-03-T090000-hooked', '', '', '', '')")
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('ses_native', 'c1', 'Bash', '{\"command\":\"ls\"}', ?), "
                 "('ses_b', 'c2', 'Bash', '{\"command\":\"pwd\"}', ?)",
                 (utc_iso(base_ms + 30000), utc_iso(base_ms + 30200)))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('2026-07-03-T090000-hooked', 'c1', 'Bash', '{\"command\":\"ls\"}', ?), "
                 "('2026-07-03-T090000-hooked', 'c2', 'Bash', '{\"command\":\"pwd\"}', ?)",
                 (utc_iso(base_ms + 30000), utc_iso(base_ms + 30200)))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_keeps_legacy_session_with_calls_split_across_native_sessions(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_two_native_db(tmp_path / "opencode.db", base_ms)
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('ses_native', 'opencode', 'repo', '/work/proj/repo', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('ses_b', 'opencode', 'repo', '/work/proj/repo', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('2026-07-03-T090000-hooked', '', '', '', '')")
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('ses_native', 'c1', 'Bash', '{\"command\":\"ls\"}', ?), "
                 "('ses_b', 'c2', 'Bash', '{\"command\":\"pwd\"}', ?)",
                 (utc_iso(base_ms + 30000), utc_iso(base_ms + 30200)))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('2026-07-03-T090000-hooked', 'c1', 'Bash', '{\"command\":\"ls\"}', ?), "
                 "('2026-07-03-T090000-hooked', 'c2', 'Bash', '{\"command\":\"pwd\"}', ?)",
                 (utc_iso(base_ms + 30000), utc_iso(base_ms + 30200)))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('2026-07-03-T090000-hooked', 0, 'user', 'its own prompt', '2026-07-03T09:00:00.000Z')")
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = '2026-07-03-T090000-hooked'").fetchone() == (1,)
    assert c.execute("SELECT content FROM messages WHERE session_id = '2026-07-03-T090000-hooked'").fetchall() == [
        ("its own prompt",)]
    assert sorted(r[0] for r in c.execute(
        "SELECT call_id FROM tool_calls WHERE session_id = '2026-07-03-T090000-hooked'")) == ["c1", "c2"]
    c.close()


def test_opencode_hook_duplicates_treat_empty_cwd_as_unknown(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + 30000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    created = utc_iso(base_ms + 30000)
    _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms + 30000)])
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', '', '', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == ["hook-dup"]
    conn.close()


@pytest.mark.parametrize("ide", ["opencode", ""])
def test_opencode_hook_duplicates_keep_copy_when_native_not_stored(monkeypatch, tmp_path, ide):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + 30000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', ?, ?, ?, ?)",
                 (ide, "repo" if ide else "", "/work/proj/repo" if ide else "", created))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_keeps_session_when_opencode_support_is_off(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + 30000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: False)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-dup', 0, 'user', 'own task', ?)", (created,))
    conn.commit()
    conn.close()

    report = rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert report["opencode_duplicates"] == 0
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-dup'").fetchone() == (1,)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'ses_native'").fetchone() is None
    assert c.execute("SELECT content FROM messages WHERE session_id = 'hook-dup'").fetchall() == [("own task",)]
    assert c.execute("SELECT call_id FROM tool_calls WHERE session_id = 'hook-dup'").fetchall() == [("call-native",)]
    c.close()


@pytest.mark.parametrize("stored_root", [True, False])
def test_opencode_hook_duplicates_accept_native_session_whose_root_is_stored(monkeypatch, tmp_path, stored_root):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("INSERT INTO session VALUES ('ses_child', 'ses_native', '/work/proj/repo', NULL, 0, 0, 0, 0, 0, 0, ?, ?, 'Child')",
               (base_ms, base_ms))
    oc.execute("INSERT INTO message VALUES ('mc1', 'ses_child', ?, '{\"role\":\"assistant\"}')", (base_ms,))
    oc.execute("INSERT INTO part VALUES ('pc1', 'mc1', 'ses_child', ?, ?)",
               (base_ms + 30000, '{"type":"tool","callID":"call-sub","tool":"Bash",'
                                 '"state":{"input":{"command":"ls"}}}'))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    created = utc_iso(base_ms + 30000)
    if stored_root:
        _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms),
                                        ("call-sub", "Bash", '{"command":"ls"}', base_ms + 30000)])
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-sub', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == (["hook-dup"] if stored_root else [])
    conn.close()


@pytest.mark.parametrize("tool,args,duplicate", [
    ("Bash", '{"command":"ls"}', True),
    ("Read", '{"command":"ls"}', False),
    ("Bash", '{"command":"pwd"}', False),
])
def test_opencode_hook_duplicates_compare_tool_and_args_of_shared_call(monkeypatch, tmp_path, tool, args, duplicate):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ?, data = ? WHERE id = 'p1'",
               (base_ms + 30000,
                '{"type":"tool","callID":"call-native","tool":"bash","state":{"input":{"command":"ls"}}}'))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    created = utc_iso(base_ms + 30000)
    _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms + 30000)])
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', ?, ?, ?)", (tool, args, created))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == (["hook-dup"] if duplicate else [])
    conn.close()


@pytest.mark.parametrize("native_data,candidate_tool,candidate_args", [
    ('{"type":"tool","callID":"call-native"}', "Bash", '{"command":"ls"}'),
    ('{"type":"tool","callID":"call-native","tool":"Bash"}', "Bash", '{"command":"ls"}'),
    ('{"type":"tool","callID":"call-native","state":{"input":{"command":"ls"}}}', "Bash", '{"command":"ls"}'),
    ('{"type":"tool","callID":"call-native","tool":"Bash","state":{"input":{"command":"ls"}}}', "", ""),
    ('{"type":"tool","callID":"call-native","tool":"Bash","state":{"input":{"command":"ls"}}}', "Bash", ""),
])
def test_opencode_hook_duplicates_keep_call_with_missing_fields(
        monkeypatch, tmp_path, native_data, candidate_tool, candidate_args):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ?, data = ? WHERE id = 'p1'",
               (base_ms + 30000, native_data))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    created = utc_iso(base_ms + 30000)
    _store_native_root(conn, calls=[])
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', ?, ?, ?)", (candidate_tool, candidate_args, created))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_keeps_concurrent_session_with_same_call_id_without_fields(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ?, data = ? WHERE id = 'p1'",
               (base_ms + 30000, '{"type":"tool","callID":"call-native"}'))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('ses_native', 'opencode', 'repo', '/work/proj/repo', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-other', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-other', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-other', 0, 'user', 'own task', ?)", (created,))
    conn.commit()
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-other'").fetchone() == (1,)
    assert c.execute("SELECT content FROM messages WHERE session_id = 'hook-other'").fetchall() == [("own task",)]
    assert c.execute("SELECT call_id FROM tool_calls WHERE session_id = 'hook-other'").fetchall() == [
        ("call-native",)]
    c.close()


def test_repair_keeps_unnamed_session_in_other_folder(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + 30000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms + 30000)])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('legacy-other', '', 'other', '/work/proj/other', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('legacy-other', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('legacy-other', 0, 'user', 'own task', ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()

    rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'legacy-other'").fetchone() == (1,)
    assert c.execute("SELECT content FROM messages WHERE session_id = 'legacy-other'").fetchall() == [("own task",)]
    assert c.execute("SELECT call_id FROM tool_calls WHERE session_id = 'legacy-other'").fetchall() == [("call-native",)]
    c.close()


@pytest.mark.parametrize("mode", ["off", "fail"])
def test_repair_keeps_hook_session_when_stored_native_row_is_empty(monkeypatch, tmp_path, mode):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + 30000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: mode == "fail")
    if mode == "fail":
        monkeypatch.setattr(auto_import, "import_opencode", lambda *a, **k: 0)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('ses_native', 'opencode', 'repo', '/work/proj/repo', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-dup', 0, 'user', 'own task', ?)", (created,))
    conn.commit()
    conn.close()

    report = rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert report["opencode_duplicates"] == 0
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-dup'").fetchone() == (1,)
    assert c.execute("SELECT content FROM messages WHERE session_id = 'hook-dup'").fetchall() == [("own task",)]
    assert c.execute("SELECT call_id FROM tool_calls WHERE session_id = 'hook-dup'").fetchall() == [("call-native",)]
    c.close()


def test_repair_removes_hook_duplicate_after_import_fills_empty_native_row(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + 30000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('ses_native', 'opencode', 'repo', '/work/proj/repo', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (created,))
    conn.execute("INSERT INTO messages (session_id, seq, type, content, ts) VALUES "
                 "('hook-dup', 0, 'user', 'own task', ?)", (created,))
    conn.commit()
    conn.close()

    report = rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert report["opencode_duplicates"] == 1
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-dup'").fetchone() is None
    assert c.execute("SELECT call_id FROM tool_calls WHERE session_id = 'ses_native'").fetchall() == [
        ("call-native",)]
    assert c.execute("SELECT content FROM messages WHERE session_id = 'ses_native'").fetchall() == [
        ("the native prompt",)]
    c.close()


def test_opencode_hook_duplicates_keep_session_with_empty_call_id(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("UPDATE part SET time_created = ? WHERE id = 'p1'", (base_ms + 30000,))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms + 30000)])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?), "
                 "('hook-dup', '', 'Bash', '{\"command\":\"ls\"}', ?)", (created, created))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == []
    conn.close()


def test_repair_removes_hook_copy_with_calls_of_root_and_subagent(monkeypatch, tmp_path):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("INSERT INTO session VALUES ('ses_child', 'ses_native', '/work/proj/repo', NULL, 0, 0, 0, 0, 0, 0, ?, ?, 'Child')",
               (base_ms, base_ms))
    oc.execute("INSERT INTO message VALUES ('mc1', 'ses_child', ?, '{\"role\":\"assistant\"}')", (base_ms,))
    oc.execute("INSERT INTO part VALUES ('pc1', 'mc1', 'ses_child', ?, ?)",
               (base_ms + 30000, '{"type":"tool","callID":"call-sub","tool":"Bash",'
                                 '"state":{"input":{"command":"ls"}}}'))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")
    db = tmp_path / "analytics.db"
    conn = init_db(db)
    _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms),
                                    ("call-sub", "Bash", '{"command":"ls"}', base_ms + 30000)])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?), "
                 "('hook-dup', 'call-sub', 'Bash', '{\"command\":\"ls\"}', ?)",
                 (utc_iso(base_ms), utc_iso(base_ms + 30000)))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == ["hook-dup"]
    conn.close()

    report = rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert report["opencode_duplicates"] == 1
    assert c.execute("SELECT 1 FROM sessions WHERE id = 'hook-dup'").fetchone() is None
    assert sorted(r[0] for r in c.execute(
        "SELECT call_id FROM tool_calls WHERE session_id = 'ses_native'")) == ["call-native", "call-sub"]
    c.close()


@pytest.mark.parametrize("full_match", [True, False])
def test_opencode_hook_duplicates_treat_empty_arguments_as_neutral(monkeypatch, tmp_path, full_match):
    from ww.analytics import auto_import, repair as rep
    from ww.analytics.db import init_db

    base_ms = 1783027804208
    _opencode_native_db(tmp_path / "opencode.db", base_ms)
    oc = sqlite3.connect(tmp_path / "opencode.db")
    oc.execute("INSERT INTO part VALUES ('p3', 'm2', 'ses_native', ?, ?)",
               (base_ms + 30000, '{"type":"tool","callID":"call-empty","tool":"Bash",'
                                 '"state":{"input":{}}}'))
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    conn = init_db(tmp_path / "analytics.db")
    _store_native_root(conn, calls=[("call-native", "Bash", '{"command":"ls"}', base_ms),
                                    ("call-empty", "Bash", '{}', base_ms + 30000)])
    created = utc_iso(base_ms + 30000)
    conn.execute("INSERT INTO sessions (id, ide, project, cwd, created_at) VALUES "
                 "('hook-dup', 'opencode', 'repo', '/work/proj/repo', ?)", (created,))
    if full_match:
        conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                     "('hook-dup', 'call-native', 'Bash', '{\"command\":\"ls\"}', ?)", (utc_iso(base_ms),))
    conn.execute("INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES "
                 "('hook-dup', 'call-empty', 'Bash', NULL, ?)", (created,))
    conn.commit()

    assert rep._opencode_hook_duplicates(conn) == (["hook-dup"] if full_match else [])
    conn.close()


@pytest.mark.parametrize("candidate_args,native_args", [
    ({"flag": True}, {"flag": 1}),
    ({"flag": 1}, {"flag": True}),
    ({"flag": False}, {"flag": 0}),
    ({"flag": 0}, {"flag": False}),
    ({"nested": {"flag": True}}, {"nested": {"flag": 1}}),
    ({"nested": [True, {"x": False}]}, {"nested": [1, {"x": 0}]}),
])
def test_call_match_tells_json_booleans_from_numbers(candidate_args, native_args):
    from ww.analytics import repair as rep

    candidate = {"ts": 100.0, "tool": "read", "args": candidate_args}
    native = {"ts": 100.0, "tool": "read", "args": native_args}
    assert rep._call_match(candidate, native) is None


def test_call_match_keeps_full_match_for_equal_arguments_and_empty_semantics():
    from ww.analytics import repair as rep

    candidate = {"ts": 100.0, "tool": "read", "args": {"flag": True, "nested": [1, {"x": "y"}]}}
    native = {"ts": 100.0, "tool": "read", "args": {"flag": True, "nested": [1, {"x": "y"}]}}
    assert rep._call_match(candidate, native) == "full"
    assert rep._call_match(
        {"ts": 100.0, "tool": "read", "args": None},
        {"ts": 100.0, "tool": "read", "args": {}}) == "empty"
    assert rep._call_match(
        {"ts": 100.0, "tool": "read", "args": {"flag": True}},
        {"ts": 100.0, "tool": "read", "args": {}}) is None
