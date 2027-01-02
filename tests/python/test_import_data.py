"""Tests for analytics/import_data.py — session import from hooks directories."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_jsonl(path: Path, lines: list[dict]) -> Path:
    path.write_text("\n".join(json.dumps(obj) for obj in lines))
    return path


# ---------------------------------------------------------------------------
# DB fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def import_db(monkeypatch):
    """In-memory SQLite with full schema, patched get_db."""
    from ww.analytics import import_data as id_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    monkeypatch.setattr(id_mod, "get_db", lambda _path=None: conn)
    yield conn
    conn.close()


# ===================================================================
# parse_session_yaml
# ===================================================================


def test_parse_session_yaml_basic(tmp_path):
    from ww.analytics.import_data import parse_session_yaml

    d = tmp_path / "sess"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "abc-123"\nproject: my-proj\ncwd: /tmp/proj\n'
        "model: claude-3\nfeature: my-init\nbranch: feat/x\n"
        "created: 2025-01-01T10:00:00\nclosed: 2025-01-01T10:30:00\n"
    )
    data = parse_session_yaml(d)
    assert data["session_id"] == "abc-123"
    assert data["project"] == "my-proj"
    assert data["cwd"] == "/tmp/proj"
    assert data["model"] == "claude-3"
    assert data["feature"] == "my-init"
    assert data["branch"] == "feat/x"
    assert data["created"] == "2025-01-01T10:00:00"
    assert data["closed"] == "2025-01-01T10:30:00"


def test_parse_session_yaml_file_not_exists(tmp_path):
    from ww.analytics.import_data import parse_session_yaml

    d = tmp_path / "no-yaml"
    d.mkdir()
    assert parse_session_yaml(d) == {}


def test_parse_session_yaml_empty_file(tmp_path):
    from ww.analytics.import_data import parse_session_yaml

    d = tmp_path / "empty-yaml"
    d.mkdir()
    (d / "session.yaml").write_text("")
    assert parse_session_yaml(d) == {}


def test_parse_session_yaml_no_colon_lines(tmp_path):
    from ww.analytics.import_data import parse_session_yaml

    d = tmp_path / "bad-yaml"
    d.mkdir()
    (d / "session.yaml").write_text("this line has no colon\nneither does this\n")
    assert parse_session_yaml(d) == {}


# ===================================================================
# import_session
# ===================================================================


def test_import_session_basic(import_db, tmp_path):
    """Import a complete session with messages, tools, and skills."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess1"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-001"\nproject: my-proj\ncwd: /tmp/proj\n'
        "model: claude-3\nfeature: my-init\nbranch: feat/x\n"
        "created: 2025-01-01T10:00:00\nclosed: 2025-01-01T10:30:00\n"
    )
    _make_jsonl(d / "messages.jsonl", [
        {"seq": 1, "type": "user", "content": "hello", "ts": "2025-01-01T10:00:00"},
        {"seq": 2, "type": "assistant", "content": "hi there", "ts": "2025-01-01T10:29:05"},
    ])
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "call-1", "tool": "Read", "tool_type": "builtin",
            "phase": "before", "seq": 1,
            "args": {"file_path": "/tmp/test.py"},
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "call-1", "tool": "Read", "tool_type": "builtin",
            "phase": "after", "seq": 2,
            "result": "content here", "duration_ms": 150,
            "ts": "2025-01-01T10:00:02",
        },
    ])

    import_session(d, import_db)

    # session
    s = import_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("sess-001",)
    ).fetchone()
    assert s is not None
    assert s["project"] == "my-proj"
    assert s["cwd"] == "/tmp/proj"
    assert s["model"] == "claude-3"
    assert s["feature"] == "my-init"
    assert s["branch"] == "feat/x"
    from ww.analytics.normalize import utc_iso
    assert s["created_at"] == utc_iso("2025-01-01T10:00:00")
    assert s["closed_at"] == utc_iso("2025-01-01T10:30:00")

    # messages
    msgs = import_db.execute(
        "SELECT * FROM messages WHERE session_id = ? ORDER BY seq", ("sess-001",)
    ).fetchall()
    assert len(msgs) == 2
    assert msgs[0]["type"] == "user"
    assert msgs[0]["content"] == "hello"
    assert msgs[1]["type"] == "assistant"

    # tool_calls
    tc = import_db.execute(
        "SELECT * FROM tool_calls WHERE session_id = ?", ("sess-001",)
    ).fetchall()
    assert len(tc) == 1
    assert tc[0]["tool"] == "Read"
    assert tc[0]["tool_type"] == "builtin"
    assert tc[0]["result"] == "content here"
    assert tc[0]["duration_ms"] == 150

    # file_ops
    fo = import_db.execute(
        "SELECT * FROM file_ops WHERE session_id = ?", ("sess-001",)
    ).fetchall()
    assert len(fo) == 1
    assert fo[0]["op"] == "read"
    assert fo[0]["path"] == "/tmp/test.py"
    assert fo[0]["file_type"] == "py"

    # stats
    stats = import_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("sess-001",)
    ).fetchone()
    assert stats is not None
    assert stats["message_count"] == 2
    assert stats["tool_count"] == 1
    assert stats["skill_count"] == 0
    assert stats["read_count"] == 1
    assert stats["write_count"] == 0
    assert stats["bash_count"] == 0
    assert stats["duration_min"] == 29  # from the first event to the last


def test_the_calls_of_hook_records_are_stored_in_utc(import_db, tmp_path):
    """The hooks write local time with an offset; times are compared as text, so every table holds UTC."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-utc"
    d.mkdir()
    (d / "session.yaml").write_text('session_id: "sess-utc"\ncwd: /tmp/proj\ncreated: "2026-12-01T09:00:00-0800"\n')
    _make_jsonl(d / "tools.jsonl", [
        {"call_id": "c1", "tool": "Read", "phase": "before", "seq": 1, "args": {"file_path": "/tmp/a.py"},
         "ts": "2026-12-01T09:00:01-0800"},
        {"call_id": "c2", "tool": "Skill", "phase": "before", "seq": 2, "args": {"skill": "one"},
         "ts": "2026-12-01T09:00:02-0800"},
        {"call_id": "c3", "tool": "Bash", "phase": "after", "seq": 3, "ts": "no time"},
    ])

    import_session(d, import_db)

    calls = dict(import_db.execute("SELECT call_id, ts FROM tool_calls").fetchall())
    assert calls == {"c1": "2026-12-01T17:00:01.000Z", "c2": "2026-12-01T17:00:02.000Z", "c3": "no time"}
    assert import_db.execute("SELECT ts FROM file_ops").fetchone()[0] == "2026-12-01T17:00:01.000Z"
    skill = import_db.execute("SELECT first_invoked, last_invoked FROM skills").fetchone()
    assert tuple(skill) == ("2026-12-01T17:00:00.000Z",) * 2


def test_import_session_no_yaml(import_db, tmp_path):
    """Session without session.yaml — uses directory name as session_id."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "dir-name-sess"
    d.mkdir()

    import_session(d, import_db)

    s = import_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("dir-name-sess",)
    ).fetchone()
    assert s is not None


def test_import_session_with_empty_messages_empty_tools(import_db, tmp_path):
    """Empty messages and tools files should not crash."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-empty-files"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-empty"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    (d / "messages.jsonl").write_text("")
    (d / "tools.jsonl").write_text("")

    import_session(d, import_db)

    stats = import_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("sess-empty",)
    ).fetchone()
    assert stats is not None
    assert stats["message_count"] == 0
    assert stats["tool_count"] == 0


def test_import_session_no_message_or_tool_files(import_db, tmp_path):
    """Session without messages.jsonl or tools.jsonl should not crash."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-no-files"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-no-files"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )

    import_session(d, import_db)

    s = import_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("sess-no-files",)
    ).fetchone()
    assert s is not None

    stats = import_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("sess-no-files",)
    ).fetchone()
    assert stats["message_count"] == 0
    assert stats["tool_count"] == 0


def test_import_session_with_bad_json_messages(import_db, tmp_path):
    """Messages with bad JSON lines should be skipped."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-bad-msg"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-bad-msg"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    (d / "messages.jsonl").write_text(
        "not valid json\n"
        + json.dumps({"seq": 1, "type": "user", "content": "hello", "ts": "2025-01-01T10:00:00"})
        + "\n"
    )
    # Also provide tools.jsonl to avoid the UnboundLocalError path
    (d / "tools.jsonl").write_text("")

    import_session(d, import_db)

    msgs = import_db.execute(
        "SELECT * FROM messages WHERE session_id = ?", ("sess-bad-msg",)
    ).fetchall()
    assert len(msgs) == 1  # only the valid line


def test_import_session_with_bad_json_tools(import_db, tmp_path):
    """Tools with bad JSON lines should be skipped."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-bad-tool"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-bad-tool"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    (d / "tools.jsonl").write_text(
        "bad json\n"
        + json.dumps({
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "before", "seq": 1,
            "args": {"file_path": "/tmp/x.py"},
            "ts": "2025-01-01T10:00:01",
        })
        + "\n"
    )

    import_session(d, import_db)

    tc = import_db.execute(
        "SELECT * FROM tool_calls WHERE session_id = ?", ("sess-bad-tool",)
    ).fetchall()
    assert len(tc) == 1


def test_import_session_blank_lines_skipped(import_db, tmp_path):
    """Blank lines in messages and tools files should be skipped."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-blank"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-blank"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    (d / "messages.jsonl").write_text(
        "\n"
        + json.dumps({"seq": 1, "type": "user", "content": "hello", "ts": "2025-01-01T10:00:00"})
        + "\n\n"
    )
    (d / "tools.jsonl").write_text(
        "\n"
        + json.dumps({
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "before", "seq": 1,
            "args": {"file_path": "/tmp/x.py"},
            "ts": "2025-01-01T10:00:01",
        })
        + "\n  \n"
    )

    import_session(d, import_db)

    msgs = import_db.execute(
        "SELECT * FROM messages WHERE session_id = ?", ("sess-blank",)
    ).fetchall()
    assert len(msgs) == 1

    tc = import_db.execute(
        "SELECT * FROM tool_calls WHERE session_id = ?", ("sess-blank",)
    ).fetchall()
    assert len(tc) == 1


def test_import_session_file_ops_with_different_keys(import_db, tmp_path):
    """File ops with filePath and path keys."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-file-keys"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-file-keys"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "before", "seq": 1,
            "args": {"filePath": "/tmp/camel.py"},
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "after", "seq": 2,
            "result": "ok", "ts": "2025-01-01T10:00:02",
        },
        {
            "call_id": "c2", "tool": "Write", "tool_type": "builtin",
            "phase": "before", "seq": 3,
            "args": {"path": "/tmp/snake.py"},
            "ts": "2025-01-01T10:00:03",
        },
        {
            "call_id": "c2", "tool": "Write", "tool_type": "builtin",
            "phase": "after", "seq": 4,
            "result": "ok", "ts": "2025-01-01T10:00:04",
        },
    ])

    import_session(d, import_db)

    file_ops = import_db.execute(
        "SELECT * FROM file_ops WHERE session_id = ? ORDER BY seq",
        ("sess-file-keys",),
    ).fetchall()
    assert len(file_ops) == 2
    assert file_ops[0]["path"] == "/tmp/camel.py"
    assert file_ops[0]["op"] == "read"
    assert file_ops[1]["path"] == "/tmp/snake.py"
    assert file_ops[1]["op"] == "write"


def test_import_session_with_edit_and_glob_ops(import_db, tmp_path):
    """Edit and Glob operations should create file_ops entries."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-edit-glob"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-eg"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c-edit", "tool": "Edit", "tool_type": "builtin",
            "phase": "before", "seq": 1,
            "args": {"file_path": "/tmp/edit.py"},
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c-edit", "tool": "Edit", "tool_type": "builtin",
            "phase": "after", "seq": 2,
            "result": "ok", "ts": "2025-01-01T10:00:02",
        },
        {
            "call_id": "c-glob", "tool": "Glob", "tool_type": "builtin",
            "phase": "before", "seq": 3,
            "args": {"file_path": "/tmp/*.py"},
            "ts": "2025-01-01T10:00:03",
        },
        {
            "call_id": "c-glob", "tool": "Glob", "tool_type": "builtin",
            "phase": "after", "seq": 4,
            "result": "ok", "ts": "2025-01-01T10:00:04",
        },
    ])

    import_session(d, import_db)

    file_ops = import_db.execute(
        "SELECT op FROM file_ops WHERE session_id = ? ORDER BY seq",
        ("sess-eg",),
    ).fetchall()
    ops = [r["op"] for r in file_ops]
    assert "edit" in ops
    assert "glob" in ops

    stats = import_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("sess-eg",)
    ).fetchone()
    # Glob has op='glob', not 'read' — only Read counts as read
    assert stats["read_count"] == 0
    assert stats["write_count"] == 1  # Edit counts as write
    # tool_count counts total tool calls in tool_calls table
    assert stats["tool_count"] == 2  # 2 unique call_ids (c-edit, c-glob)


def test_import_session_with_skill_calls(import_db, tmp_path):
    """Skill invocations should increment skills table."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-skills"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-skills"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Skill", "tool_type": "api",
            "phase": "before", "seq": 1,
            "args": {"skill": "my-skill"},
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c1", "tool": "Skill", "tool_type": "api",
            "phase": "after", "seq": 2,
            "result": "done", "ts": "2025-01-01T10:00:02",
        },
        {
            "call_id": "c2", "tool": "Skill", "tool_type": "api",
            "phase": "before", "seq": 3,
            "args": {"name": "other-skill"},
            "ts": "2025-01-01T10:00:03",
        },
        {
            "call_id": "c2", "tool": "Skill", "tool_type": "api",
            "phase": "after", "seq": 4,
            "result": "done", "ts": "2025-01-01T10:00:04",
        },
    ])

    import_session(d, import_db)

    # skills table
    skills = import_db.execute("SELECT * FROM skills ORDER BY name").fetchall()
    assert len(skills) == 2
    names = {r["name"] for r in skills}
    assert names == {"my-skill", "other-skill"}
    for s_row in skills:
        assert s_row["total_calls"] == 1

    # stats skill_count
    stats = import_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("sess-skills",)
    ).fetchone()
    assert stats["skill_count"] == 2


def _skill_calls(names: list[str]) -> list[dict]:
    """One "before" line per Skill call, with the key Claude Code sends."""
    return [
        {"call_id": f"c{i}", "tool": "Skill", "tool_type": "api", "phase": "before",
         "seq": i, "args": {"skill": name}, "ts": f"2025-01-01T10:00:{i:02d}"}
        for i, name in enumerate(names, start=1)
    ]


def _skill_totals(conn) -> dict[str, int]:
    return {r["name"]: r["total_calls"] for r in conn.execute("SELECT name, total_calls FROM skills")}


def test_import_session_counts_every_skill_call(import_db, tmp_path):
    """Three calls of one skill in a session are three uses, not one."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-repeat"
    d.mkdir()
    (d / "session.yaml").write_text('session_id: "sess-repeat"\nproject: p\ncreated: 2025-01-01T10:00:00\n')
    _make_jsonl(d / "tools.jsonl", _skill_calls(["research", "research", "research", "commit"]))

    import_session(d, import_db)

    assert _skill_totals(import_db) == {"research": 3, "commit": 1}


def test_import_session_again_adds_only_new_skill_calls(import_db, tmp_path):
    """Importing the same folder again counts nothing twice; a call made since then is counted once."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-again"
    d.mkdir()
    (d / "session.yaml").write_text('session_id: "sess-again"\nproject: p\ncreated: 2025-01-01T10:00:00\n')
    _make_jsonl(d / "tools.jsonl", _skill_calls(["research", "research"]))

    import_session(d, import_db)
    import_session(d, import_db)
    assert _skill_totals(import_db) == {"research": 2}

    _make_jsonl(d / "tools.jsonl", _skill_calls(["research", "research", "research"]))
    import_session(d, import_db)
    assert _skill_totals(import_db) == {"research": 3}


def test_import_session_skill_args_as_json_string(import_db, tmp_path):
    """Skill args may be a JSON string instead of a dict."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-skill-str"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-skill-str"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Skill", "tool_type": "api",
            "phase": "before", "seq": 1,
            "args": json.dumps({"name": "json-string-skill"}),
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c1", "tool": "Skill", "tool_type": "api",
            "phase": "after", "seq": 2,
            "result": "ok", "ts": "2025-01-01T10:00:02",
        },
    ])

    import_session(d, import_db)

    skill = import_db.execute(
        "SELECT * FROM skills WHERE name = ?", ("json-string-skill",)
    ).fetchone()
    assert skill is not None
    assert skill["total_calls"] == 1


def test_import_session_skill_args_bad_json_string(import_db, tmp_path):
    """Bad JSON string in skill args should be handled gracefully."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-skill-bad"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-skill-bad"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Skill", "tool_type": "api",
            "phase": "before", "seq": 1,
            "args": "not valid json for skill",
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c1", "tool": "Skill", "tool_type": "api",
            "phase": "after", "seq": 2,
            "result": "ok", "ts": "2025-01-01T10:00:02",
        },
    ])

    import_session(d, import_db)

    # Should not crash — no skill should be added
    skills = import_db.execute("SELECT * FROM skills").fetchall()
    assert len(skills) == 0


def test_import_session_file_op_args_as_json_string(import_db, tmp_path):
    """File op args as a JSON string should be parsed."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-fo-str"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-fo-str"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "before", "seq": 1,
            "args": json.dumps({"file_path": "/tmp/from-string.py"}),
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "after", "seq": 2,
            "result": "ok", "ts": "2025-01-01T10:00:02",
        },
    ])

    import_session(d, import_db)

    fo = import_db.execute(
        "SELECT * FROM file_ops WHERE session_id = ?", ("sess-fo-str",)
    ).fetchone()
    assert fo is not None
    assert fo["path"] == "/tmp/from-string.py"


def test_import_session_file_op_bad_json_string(import_db, tmp_path):
    """Bad JSON string for file op args should be handled gracefully."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-fo-bad"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-fo-bad"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "before", "seq": 1,
            "args": "this is not json",
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "after", "seq": 2,
            "result": "ok", "ts": "2025-01-01T10:00:02",
        },
    ])

    import_session(d, import_db)

    # Should not crash — no file_op with empty path is inserted
    file_ops = import_db.execute(
        "SELECT * FROM file_ops WHERE session_id = ?", ("sess-fo-bad",)
    ).fetchall()
    assert len(file_ops) == 0


def test_import_session_duration_invalid_timestamps(import_db, tmp_path):
    """Invalid created/closed timestamps should not crash duration calc."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-bad-ts"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-bad-ts"\nproject: p\n'
        "created: not-a-date\nclosed: also-not-a-date\n"
    )

    import_session(d, import_db)

    stats = import_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("sess-bad-ts",)
    ).fetchone()
    assert stats is not None
    assert stats["duration_min"] is None


def test_import_session_duration_missing_closed(import_db, tmp_path):
    """Missing closed_at should give None duration."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-no-closed"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-no-closed"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )

    import_session(d, import_db)

    stats = import_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("sess-no-closed",)
    ).fetchone()
    assert stats["duration_min"] is None


def test_import_session_with_bash_tool(import_db, tmp_path):
    """Bash tool calls should be counted in bash_count."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-bash"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-bash"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Bash", "tool_type": "builtin",
            "phase": "before", "seq": 1,
            "args": {"command": "ls"},
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c1", "tool": "Bash", "tool_type": "builtin",
            "phase": "after", "seq": 2,
            "result": "file list", "ts": "2025-01-01T10:00:02",
        },
    ])

    import_session(d, import_db)

    stats = import_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("sess-bash",)
    ).fetchone()
    assert stats["bash_count"] == 1
    assert stats["tool_count"] == 1


def test_import_session_missing_args_handled(import_db, tmp_path):
    """Tool calls with no args should be handled gracefully."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-no-args"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-no-args"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "before", "seq": 1,
            # No 'args' key at all
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "phase": "after", "seq": 2,
            "result": "ok", "ts": "2025-01-01T10:00:02",
        },
    ])

    import_session(d, import_db)

    # No file_op because Read has no args at all
    file_ops = import_db.execute(
        "SELECT * FROM file_ops WHERE session_id = ?", ("sess-no-args",)
    ).fetchall()
    assert len(file_ops) == 0


def test_import_session_post_has_no_args(import_db, tmp_path):
    """Post-phase only tool call; no args, so no file_op."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-post-only"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-post-only"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "call-only-post", "tool": "Read", "tool_type": "builtin",
            "phase": "after", "seq": 2,
            "result": "ok", "ts": "2025-01-01T10:00:02",
        },
    ])

    import_session(d, import_db)

    # Tool call from post phase uses post.get("tool") etc.
    tc = import_db.execute(
        "SELECT * FROM tool_calls WHERE session_id = ?", ("sess-post-only",)
    ).fetchone()
    assert tc is not None
    assert tc["tool"] == "Read"

    # No file_op because post phase has no args, and pre is empty
    file_ops = import_db.execute(
        "SELECT * FROM file_ops WHERE session_id = ?", ("sess-post-only",)
    ).fetchall()
    assert len(file_ops) == 0


def test_import_session_tool_no_phase(import_db, tmp_path):
    """Tool call without a phase field is not added to pre_calls or post_calls,
    so it won't appear in all_call_ids. It's effectively skipped."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-no-phase"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-no-phase"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Read", "tool_type": "builtin",
            "seq": 1,
            "args": {"filePath": "/tmp/nop.py"},
            "ts": "2025-01-01T10:00:01",
        },
    ])

    import_session(d, import_db)

    # No phase → not added to pre_calls or post_calls → not in all_call_ids
    tc_count = import_db.execute(
        "SELECT COUNT(*) FROM tool_calls WHERE session_id = ?", ("sess-no-phase",)
    ).fetchone()[0]
    assert tc_count == 0


# ===================================================================
# import_all
# ===================================================================


def test_import_all_no_sessions_dir(monkeypatch, tmp_path, capsys):
    """When SESSIONS directory does not exist, print message and return."""
    from ww.analytics import import_data as id_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    monkeypatch.setattr(id_mod, "get_db", lambda _path=None: conn)
    monkeypatch.setattr(id_mod, "SESSIONS", tmp_path / "nonexistent_sessions")

    id_mod.import_all()
    captured = capsys.readouterr()
    assert "No sessions directory found" in captured.out
    conn.close()


def test_import_all_with_sessions(monkeypatch, tmp_path, capsys):
    from ww.analytics import import_data as id_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    monkeypatch.setattr(id_mod, "get_db", lambda _path=None: conn)

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    d = sessions_dir / "sess-a"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-a"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )

    monkeypatch.setattr(id_mod, "SESSIONS", sessions_dir)

    id_mod.import_all()
    captured = capsys.readouterr()
    assert "Importing sess-a" in captured.out
    assert "Done." in captured.out
    # import_all closes the connection internally


def test_import_all_skips_dot_dirs(monkeypatch, tmp_path, capsys):
    from ww.analytics import import_data as id_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    monkeypatch.setattr(id_mod, "get_db", lambda _path=None: conn)

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    dot_dir = sessions_dir / ".hidden-sess"
    dot_dir.mkdir()
    (dot_dir / "session.yaml").write_text(
        'session_id: "hidden"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )

    monkeypatch.setattr(id_mod, "SESSIONS", sessions_dir)

    id_mod.import_all()
    captured = capsys.readouterr()
    assert "Done." in captured.out
    # Hidden directory should be skipped — no "Importing" for it
    assert "Importing .hidden-sess" not in captured.out


def test_import_all_skips_no_yaml(monkeypatch, tmp_path, capsys):
    from ww.analytics import import_data as id_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    monkeypatch.setattr(id_mod, "get_db", lambda _path=None: conn)

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    no_yaml = sessions_dir / "no-yaml-dir"
    no_yaml.mkdir()

    monkeypatch.setattr(id_mod, "SESSIONS", sessions_dir)

    id_mod.import_all()
    captured = capsys.readouterr()
    assert "Done." in captured.out
    # No yaml → not imported → no "Importing" for this dir
    assert "Importing no-yaml-dir" not in captured.out


def test_import_all_skips_files_not_dirs(monkeypatch, tmp_path, capsys):
    from ww.analytics import import_data as id_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    monkeypatch.setattr(id_mod, "get_db", lambda _path=None: conn)

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    (sessions_dir / "not-a-dir.txt").write_text("hello")

    monkeypatch.setattr(id_mod, "SESSIONS", sessions_dir)

    id_mod.import_all()
    captured = capsys.readouterr()
    assert "Done." in captured.out
    # import_all closes the connection internally


def test_import_all_multiple_sessions(monkeypatch, tmp_path, capsys):
    from ww.analytics import import_data as id_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    monkeypatch.setattr(id_mod, "get_db", lambda _path=None: conn)

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    for name in ("sess-1", "sess-2", "sess-3"):
        d = sessions_dir / name
        d.mkdir()
        (d / "session.yaml").write_text(
            f'session_id: "{name}"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
        )

    monkeypatch.setattr(id_mod, "SESSIONS", sessions_dir)

    id_mod.import_all()
    captured = capsys.readouterr()
    assert "Importing sess-1" in captured.out
    assert "Importing sess-2" in captured.out
    assert "Importing sess-3" in captured.out
    assert "Done." in captured.out


def test_import_session_with_ide_field(import_db, tmp_path):
    """Session yaml with an 'ide' field."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-ide"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-ide"\nide: claude-code\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )

    import_session(d, import_db)

    s = import_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("sess-ide",)
    ).fetchone()
    assert s is not None
    assert s["ide"] == "claude-code"


def test_import_session_message_without_all_fields(import_db, tmp_path):
    """Messages missing some fields should still be inserted with defaults."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-partial-msg"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-partial-msg"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "messages.jsonl", [
        {"seq": 1, "type": "user"},  # no content, no ts
    ])

    import_session(d, import_db)

    msg = import_db.execute(
        "SELECT * FROM messages WHERE session_id = ?", ("sess-partial-msg",)
    ).fetchone()
    assert msg is not None
    assert msg["type"] == "user"
    assert msg["content"] == ""
    assert msg["ts"] == ""


def test_import_session_pre_and_post_merge(import_db, tmp_path):
    """Pre-phase tool call provides args, post-phase provides result/duration."""
    from ww.analytics.import_data import import_session
    from ww.analytics.normalize import utc_iso

    d = tmp_path / "sess-merged"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-merged"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c-merged", "tool": "Bash", "tool_type": "builtin",
            "server_name": "test-server",
            "phase": "before", "seq": 1,
            "args": {"command": "pytest"},
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c-merged", "tool": "Bash", "tool_type": "builtin",
            "server_name": "test-server",
            "phase": "after", "seq": 2,
            "result": "10 passed", "duration_ms": 5000,
            "ts": "2025-01-01T10:00:06",
        },
    ])

    import_session(d, import_db)

    tc = import_db.execute(
        "SELECT * FROM tool_calls WHERE session_id = ?", ("sess-merged",)
    ).fetchone()
    assert tc is not None
    assert tc["tool"] == "Bash"
    assert tc["tool_type"] == "builtin"
    assert tc["server_name"] == "test-server"
    assert tc["result"] == "10 passed"
    assert tc["duration_ms"] == 5000
    assert tc["seq_before"] == 1
    assert tc["seq_after"] == 2
    assert tc["ts"] == utc_iso("2025-01-01T10:00:01")  # pre-phase ts

    args = json.loads(tc["args"])
    assert args["command"] == "pytest"


def test_import_session_multiple_skill_calls_same_name(import_db, tmp_path):
    """Multiple calls to the same skill: total_calls goes up once per call."""
    from ww.analytics.import_data import import_session

    d = tmp_path / "sess-multi-skill"
    d.mkdir()
    (d / "session.yaml").write_text(
        'session_id: "sess-multi-skill"\nproject: p\ncreated: 2025-01-01T10:00:00\n'
    )
    _make_jsonl(d / "tools.jsonl", [
        {
            "call_id": "c1", "tool": "Skill", "tool_type": "api",
            "phase": "before", "seq": 1,
            "args": {"name": "repeat-skill"},
            "ts": "2025-01-01T10:00:01",
        },
        {
            "call_id": "c1", "tool": "Skill", "tool_type": "api",
            "phase": "after", "seq": 2,
            "result": "ok", "ts": "2025-01-01T10:00:02",
        },
        {
            "call_id": "c2", "tool": "Skill", "tool_type": "api",
            "phase": "before", "seq": 3,
            "args": {"name": "repeat-skill"},
            "ts": "2025-01-01T10:00:03",
        },
        {
            "call_id": "c2", "tool": "Skill", "tool_type": "api",
            "phase": "after", "seq": 4,
            "result": "ok", "ts": "2025-01-01T10:00:04",
        },
    ])

    import_session(d, import_db)

    skill = import_db.execute(
        "SELECT * FROM skills WHERE name = ?", ("repeat-skill",)
    ).fetchone()
    assert skill is not None
    # Two calls of the same skill are two uses.
    assert skill["total_calls"] == 2


def test_import_session_keeps_long_raw_message_whole(import_db, tmp_path, monkeypatch):
    """Messages from the raw transcript were cut at 10,000 characters. The
    owner wants the full text kept; the database is local."""
    from ww.analytics.import_data import import_session

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    raw_dir = tmp_path / ".claude" / "projects" / "-work-proj"
    raw_dir.mkdir(parents=True)
    _make_jsonl(raw_dir / "long-1.jsonl", [{
        "type": "user", "promptSource": "typed", "timestamp": "t",
        "message": {"role": "user", "content": "y" * 25000},
    }])
    d = tmp_path / "sess"
    d.mkdir()
    (d / "session.yaml").write_text('session_id: "long-1"\ncwd: /work/proj\ncreated: t\n')

    import_session(d, import_db)
    assert import_db.execute(
        "SELECT length(content) FROM messages WHERE session_id='long-1'").fetchone()[0] == 25000


def test_import_session_keeps_queued_prompt(import_db, tmp_path, monkeypatch):
    """A prompt written while a turn ran is "queued", not "typed"; it is still the user's."""
    from ww.analytics.import_data import import_session

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    raw_dir = tmp_path / ".claude" / "projects" / "-work-proj"
    raw_dir.mkdir(parents=True)
    _make_jsonl(raw_dir / "q-1.jsonl", [
        {"type": "user", "promptSource": "queued", "timestamp": "t", "message": {"content": "mid-turn"}},
        {"type": "user", "promptSource": "system", "timestamp": "t", "message": {"content": "<task-notification>"}},
    ])
    d = tmp_path / "sess"
    d.mkdir()
    (d / "session.yaml").write_text('session_id: "q-1"\ncwd: /work/proj\ncreated: t\n')
    import_session(d, import_db)
    assert [r[0] for r in import_db.execute("SELECT content FROM messages WHERE session_id='q-1'")] == ["mid-turn"]


def test_import_session_replaces_a_slug_project_with_the_cwd_name(tmp_path):
    """session.yaml can record the transcript-folder slug as the project."""
    from ww.analytics.db import init_db
    from ww.analytics.import_data import import_session

    session_dir = tmp_path / "s-slug"
    session_dir.mkdir()
    (session_dir / "session.yaml").write_text(
        'session_id: s-slug\nproject: "-home-u-project-repo"\ncwd: /home/u/project/repo\n')
    conn = init_db(tmp_path / "analytics.db")

    import_session(session_dir, conn)

    assert conn.execute("SELECT project FROM sessions WHERE id = 's-slug'").fetchone()[0] == "repo"


def test_a_damaged_line_of_the_hook_records_costs_only_itself(import_db, tmp_path):
    from ww.analytics.import_data import import_session

    d = tmp_path / "s1"
    d.mkdir()
    (d / "session.yaml").write_bytes(b'session_id: "s1"\nproject: "caf\xc3"\n')
    (d / "messages.jsonl").write_bytes(
        b'{"seq": 1, "type": "user", "content": "one"}\nnull\n{"seq": 2, "type": "user", "content": "\xff two"}\n'
        b'{"seq": 3, "type": "user", "content": "cut \\ud83d"}\n')
    (d / "tools.jsonl").write_bytes(
        b'[]\n{"seq": 4, "phase": "before", "call_id": "a", "tool": "Read", "args": ["x"]}\n'
        b'{"seq": 5, "phase": "before", "call_id": "b", "tool": "Read", "args": {"file_path": "/x.py"}}\n')
    import_session(d, import_db)
    assert [r[0] for r in import_db.execute("SELECT content FROM messages ORDER BY seq")] == ["one", "\ufffd two", "cut ?"]
    assert [r[0] for r in import_db.execute("SELECT call_id FROM tool_calls ORDER BY call_id")] == ["a", "b"]
    assert [r[0] for r in import_db.execute("SELECT path FROM file_ops")] == ["/x.py"]


def test_a_session_without_a_folder_gets_no_branch_or_feature_of_the_current_one(import_db, tmp_path, monkeypatch):
    import subprocess
    from ww.analytics.import_data import import_session

    here = tmp_path / "other"
    here.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "feat/other-work", str(here)], check=True)
    (here / "CLAUDE.local.md").write_text("## Active Feature: other-work\n")
    monkeypatch.chdir(here)
    d = tmp_path / "s1"
    d.mkdir()
    (d / "session.yaml").write_text('session_id: "s1"\nproject: "repo"\n')
    import_session(d, import_db)
    assert tuple(import_db.execute("SELECT branch, feature FROM sessions").fetchone()) == ("", "")


@pytest.mark.parametrize("field", ["", "session_id:", "session_id:   ", 'session_id: ""', 'session_id: "   "'])
def test_codex_import_keeps_sessions_with_blank_ids_separate(tmp_path, import_db, field):
    from ww.analytics.import_data import import_session

    for name in ("fixture-a", "fixture-b"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "session.yaml").write_text(f"{field}\nide: codex\n")
        import_session(folder, import_db)
        import_session(folder, import_db)

    rows = import_db.execute("SELECT id FROM sessions WHERE ide = 'codex' ORDER BY id")
    assert [row["id"] for row in rows] == ["fixture-a", "fixture-b"]


def test_codex_import_preserves_recorded_id(tmp_path, import_db):
    from ww.analytics.import_data import import_session

    (tmp_path / "session.yaml").write_text('session_id: "thread-123"\nide: codex\n')
    import_session(tmp_path, import_db)
    assert import_db.execute("SELECT id FROM sessions").fetchone()["id"] == "thread-123"


@pytest.mark.parametrize(("agent", "expected"), [("codex", "codex"), ("claude", "claude-code")])
def test_quoted_hook_metadata_keeps_one_session(tmp_path, import_db, agent, expected):
    from ww.analytics.auto_import import _hook_ide, _parse_session_id
    from ww.analytics.import_data import import_session, parse_session_yaml

    for quote in ("", '"', "'"):
        (tmp_path / "session.yaml").write_text(
            f"session_id: {quote}demo{quote}\nide: {quote}{agent}{quote}\n"
            "project: 'owner''s repo'\ncreated: 2025-01-01T10:00:00\n"
        )
        assert parse_session_yaml(tmp_path)["session_id"] == "demo"
        assert _parse_session_id(tmp_path) == "demo"
        assert _hook_ide(tmp_path) == agent
        import_session(tmp_path, import_db)
        rows = import_db.execute("SELECT id, ide, project FROM sessions")
        assert list(map(tuple, rows)) == [("demo", expected, "owner's repo")]


@pytest.mark.parametrize(("indent", "field", "expected"), [
    ("", "session_id: fixture-id", "fixture-id"),
    ("  ", "session_id: fixture-id", "fixture-id"),
    ("  ", 'session_id: "fixture-id"', "fixture-id"),
    ("  ", "session_id : 'fixture-id'", "fixture-id"),
    ("  ", "session_id:", "fixture-dir"),
    ("  ", 'session_id: "  "', "fixture-dir"),
    ("  ", "", "fixture-dir"),
])
def test_codex_hook_dedup_matches_imported_id(tmp_path, import_db, indent, field, expected):
    from ww.analytics.auto_import import _hook_ide, _parse_session_id
    from ww.analytics.import_data import import_session

    folder = tmp_path / "fixture-dir"
    folder.mkdir()
    (folder / "session.yaml").write_text(f"{indent}ide: codex\n{indent}{field}\n")
    import_session(folder, import_db)
    row = import_db.execute("SELECT id, ide FROM sessions").fetchone()
    assert row["id"] == expected
    assert _parse_session_id(folder) == row["id"]
    assert _hook_ide(folder) == row["ide"] == "codex"


@pytest.mark.parametrize("agent", ["codex", "claude"])
@pytest.mark.parametrize("private_file", ["AGENTS.local.md", "CLAUDE.local.md"])
def test_hook_reimport_keeps_historical_feature(tmp_path, import_db, agent, private_file):
    from ww.analytics.import_data import import_session

    def load(sid, recorded=""):
        (tmp_path / "session.yaml").write_text(
            f"session_id: {sid}\nide: {agent}\ncwd: {tmp_path}\nbranch: feat/fallback\nfeature: {recorded}\n"
        )
        import_session(tmp_path, import_db)
        return import_db.execute("SELECT feature FROM sessions WHERE id = ?", (sid,)).fetchone()[0]

    local = tmp_path / private_file
    local.write_text("## Active Feature: alpha\n")
    assert load("first") == "alpha"
    local.write_text("## Active Feature: beta\n")
    assert load("first") == "alpha"
    assert load("second") == "beta"
    assert load("first", "recorded") == "recorded"
    local.unlink()
    assert load("first") == "recorded"
    assert load("third") == "fallback"


@pytest.mark.parametrize("stored", ["", None])
def test_hook_reimport_preserves_an_unknown_feature(tmp_path, import_db, stored):
    from ww.analytics.import_data import import_session

    (tmp_path / "session.yaml").write_text(
        f"session_id: first\nide: codex\ncwd: {tmp_path}\nbranch: main\n"
    )
    import_session(tmp_path, import_db)
    import_db.execute("UPDATE sessions SET feature = ? WHERE id = 'first'", (stored,))
    (tmp_path / "CLAUDE.local.md").write_text("## Active Feature: beta\n")

    import_session(tmp_path, import_db)

    assert import_db.execute("SELECT feature FROM sessions WHERE id = 'first'").fetchone()[0] == stored


def test_full_hook_import_preserves_feature_committed_during_inference(tmp_path, monkeypatch):
    from ww.analytics.db import get_db
    from ww.analytics.import_data import import_session

    hooks = tmp_path / "hooks"
    hooks.mkdir()
    (hooks / "session.yaml").write_text(f"session_id: race\nide: codex\ncwd: {tmp_path}\nbranch: main\n")
    local = tmp_path / "CLAUDE.local.md"
    local.write_text("## Active Feature: alpha\n")
    db = tmp_path / "analytics.db"
    read_text = Path.read_text

    def switch_after_other_import(path, *args, **kwargs):
        if path == local:
            monkeypatch.setattr(Path, "read_text", read_text)
            with closing(get_db(db)) as writer:
                import_session(hooks, writer)
                assert writer.execute("SELECT feature FROM sessions WHERE id = 'race'").fetchone()[0] == "alpha"
            local.write_text("## Active Feature: beta\n")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", switch_after_other_import)
    with closing(get_db(db)) as competing:
        import_session(hooks, competing)
        assert competing.execute("SELECT feature FROM sessions WHERE id = 'race'").fetchone()[0] == "alpha"


@pytest.mark.parametrize("captured", ["alpha", ""])
def test_codex_hook_import_prefers_the_start_snapshot(tmp_path, import_db, monkeypatch, captured):
    from ww import places
    from ww.analytics.import_data import import_session

    box = tmp_path / "ww"
    monkeypatch.setattr(places, "folder", lambda: box)
    hooks = box / "analytics" / "sessions" / "first"
    hooks.mkdir(parents=True)
    (hooks / "feature-at-start").write_text(captured)
    (hooks / "session.yaml").write_text(
        f"session_id: first\nide: codex\ncwd: {tmp_path}\nbranch: feat/fallback\n"
    )
    (tmp_path / "CLAUDE.local.md").write_text("## Active Feature: beta\n")

    for _ in range(2):
        import_session(hooks, import_db)
        assert import_db.execute("SELECT feature FROM sessions WHERE id = 'first'").fetchone()[0] == captured
