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
        ('ses_a', 'opencode', '', '/tmp', '2026-07-02T21:30:04.208Z'),
        ('2026-07-03-T090000-hooked', '', '', '', ''), ('2026-07-04-T090000-other', '', '', '', '');
      INSERT INTO messages (session_id, seq, type, content, ts) VALUES ('orphan', 1, 'user', 'hi', '');
      INSERT INTO tool_calls (session_id, call_id, tool, args, ts) VALUES
        ('orphan', 'c1', 'Skill', '{"skill":"commit"}', ''), ('orphan', 'c2', 'bash', '{}', ''),
        ('ses_a', 'c3', 'bash', '{}', '2026-07-02T21:31:00.000Z'), ('ses_a', 'c4', 'bash', '{}', '2026-07-02T21:32:00.000Z'),
        -- The hooks once wrote neither the agent nor a start. All calls of the first stand in ses_a, not those of the second.
        ('2026-07-03-T090000-hooked', 'c3', 'bash', '{}', '2026-07-02T21:31:01.000Z'),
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
        INSERT INTO session VALUES ('ses_a', NULL, '/tmp', NULL, 0, 0, 0, 0, 0, 0, 1783027804208, 1783027864208, 'A name');""")
    oc.commit()
    oc.close()
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "opencode.db")
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: True)
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "none")

    report = rep.repair(db, verbose=False)

    c = sqlite3.connect(db)
    assert sorted(r[0] for r in c.execute("SELECT id FROM sessions")) == ["2026-07-04-T090000-other", "orphan", "ses_a"]
    assert (report["seed_sessions"], report["opencode_duplicates"], report["fake_knowledge"]) == (1, 2, 1)
    assert c.execute("SELECT ide, project, created_at FROM sessions WHERE id='orphan'").fetchone() == (
        "claude-code", "repo", "2026-07-01T17:00:00.000Z")
    assert c.execute("SELECT message_count, tool_count, skill_count FROM session_stats "
                     "WHERE session_id='orphan'").fetchone() == (1, 2, 1)
    assert c.execute("SELECT name, total_calls FROM skills").fetchall() == [("commit", 1)]
    assert sorted(r[0] for r in c.execute("SELECT tool FROM tool_calls WHERE session_id = 'orphan'")) == ["Bash", "Skill"]
    assert Path(report["backup"]).exists()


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
