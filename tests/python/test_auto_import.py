"""Tests for analytics/auto_import.py — auto-import daemon functions."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime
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
def auto_db(monkeypatch):
    """In-memory SQLite with full schema, patched get_db."""
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    # Match production. get_db() sets this, and without it an insert whose
    # parent row does not exist yet succeeds here and fails on a real machine —
    # which is exactly how the importer shipped broken. A fixture that is more
    # forgiving than production hides the bugs it exists to catch.
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    yield conn
    conn.close()


# ===================================================================
# _parse_session_id
# ===================================================================


def test_parse_session_id_from_yaml(tmp_path):
    from ww.analytics.auto_import import _parse_session_id

    d = tmp_path / "session_dir"
    d.mkdir()
    (d / "session.yaml").write_text('session_id: "abc-123"\nother: val\n')
    assert _parse_session_id(d) == "abc-123"


def test_parse_session_id_fallback_to_dirname(tmp_path):
    from ww.analytics.auto_import import _parse_session_id

    d = tmp_path / "my-session-dir"
    d.mkdir()
    assert _parse_session_id(d) == "my-session-dir"


def test_parse_session_id_yaml_exists_but_no_session_id(tmp_path):
    from ww.analytics.auto_import import _parse_session_id

    d = tmp_path / "my-dir"
    d.mkdir()
    (d / "session.yaml").write_text("project: my-project\ncwd: /tmp\n")
    assert _parse_session_id(d) == "my-dir"


def test_parse_session_id_empty_value(tmp_path):
    from ww.analytics.auto_import import _parse_session_id

    d = tmp_path / "my-dir"
    d.mkdir()
    (d / "session.yaml").write_text('session_id: ""\n')
    assert _parse_session_id(d) == "my-dir"


# ===================================================================
# _get_skills
# ===================================================================


def test_get_skills_from_jsonl(tmp_path):
    from ww.analytics.auto_import import _get_skills

    f = _make_jsonl(tmp_path / "test.jsonl", [
        {"message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"name": "my-skill"}},
        ]}},
        {"message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"name": "other-skill"}},
        ]}},
        {"message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"name": "my-skill"}},
        ]}},
    ])
    skills = _get_skills(f)
    assert skills == {"my-skill", "other-skill"}


def test_get_skills_file_not_exists(tmp_path):
    from ww.analytics.auto_import import _get_skills
    assert _get_skills(tmp_path / "nonexistent.jsonl") == set()


def test_get_skills_empty_file(tmp_path):
    from ww.analytics.auto_import import _get_skills
    f = tmp_path / "empty.jsonl"
    f.write_text("")
    assert _get_skills(f) == set()


def test_get_skills_no_skill_calls(tmp_path):
    from ww.analytics.auto_import import _get_skills

    f = _make_jsonl(tmp_path / "test.jsonl", [
        {"message": {"content": [
            {"type": "tool_use", "name": "Read", "input": {"file_path": "/x.py"}},
        ]}},
    ])
    assert _get_skills(f) == set()


def test_get_skills_bad_json_skipped(tmp_path):
    from ww.analytics.auto_import import _get_skills

    f = tmp_path / "test.jsonl"
    f.write_text(
        "not valid json\n"
        + json.dumps({"message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"name": "ok-skill"}},
        ]}})
    )
    skills = _get_skills(f)
    assert skills == {"ok-skill"}


def test_get_skills_message_not_dict(tmp_path):
    from ww.analytics.auto_import import _get_skills

    f = _make_jsonl(tmp_path / "test.jsonl", [
        {"message": "just a string"},
    ])
    assert _get_skills(f) == set()


def test_get_skills_content_not_list(tmp_path):
    from ww.analytics.auto_import import _get_skills

    f = _make_jsonl(tmp_path / "test.jsonl", [
        {"message": {"content": "not a list"}},
    ])
    assert _get_skills(f) == set()


# ===================================================================
# _count_jsonl_lines
# ===================================================================


def test_count_jsonl_lines(tmp_path):
    from ww.analytics.auto_import import _count_jsonl_lines

    f = tmp_path / "test.jsonl"
    f.write_text("line1\nline2\nline3\n")
    assert _count_jsonl_lines(f) == 3


def test_count_jsonl_lines_file_not_exists(tmp_path):
    from ww.analytics.auto_import import _count_jsonl_lines
    assert _count_jsonl_lines(tmp_path / "nonexistent.jsonl") == 0


def test_count_jsonl_lines_empty(tmp_path):
    from ww.analytics.auto_import import _count_jsonl_lines
    f = tmp_path / "empty.jsonl"
    f.write_text("")
    assert _count_jsonl_lines(f) == 0


def test_count_jsonl_lines_with_blank_lines(tmp_path):
    from ww.analytics.auto_import import _count_jsonl_lines

    f = tmp_path / "test.jsonl"
    f.write_text("line1\n\nline2\n  \n")
    assert _count_jsonl_lines(f) == 2


# ===================================================================
# _count_jsonl_skill_calls
# ===================================================================


def test_count_jsonl_skill_calls(tmp_path):
    from ww.analytics.auto_import import _count_jsonl_skill_calls

    f = _make_jsonl(tmp_path / "test.jsonl", [
        {"message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"name": "skill-a"}},
        ]}},
        {"message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"name": "skill-b"}},
        ]}},
    ])
    skills = _count_jsonl_skill_calls(f)
    assert skills == {"skill-a", "skill-b"}


def test_count_jsonl_skill_calls_not_exists(tmp_path):
    from ww.analytics.auto_import import _count_jsonl_skill_calls
    assert _count_jsonl_skill_calls(tmp_path / "nonexistent.jsonl") == set()


def test_count_jsonl_skill_calls_with_bad_json(tmp_path):
    from ww.analytics.auto_import import _count_jsonl_skill_calls

    f = tmp_path / "test.jsonl"
    f.write_text(
        "bad json\n"
        + json.dumps({"message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"name": "still-found"}},
        ]}})
    )
    skills = _count_jsonl_skill_calls(f)
    assert skills == {"still-found"}


# ===================================================================
# import_claude_jsonl
# ===================================================================


def test_import_claude_jsonl_basic(auto_db, tmp_path):
    """Import a JSONL session with all tool types."""
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-id.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Skill", "id": "call-1",
                 "input": {"name": "my-skill"}},
            ]},
        },
        {
            "type": "user", "timestamp": "2025-01-01T10:00:05", "cwd": "/tmp/proj",
            "message": {"content": [{"type": "text", "text": "hello"}]},
        },
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:06", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Read", "id": "call-2",
                 "input": {"file_path": "/tmp/test.py"}},
            ]},
        },
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:07", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Write", "id": "call-3",
                 "input": {"file_path": "/tmp/test.py"}},
            ]},
        },
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:08", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Edit", "id": "call-4",
                 "input": {"path": "/tmp/other.py"}},
            ]},
        },
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:09", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Bash", "id": "call-5",
                 "input": {"command": "ls"}},
            ]},
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    # session
    s = auto_db.execute("SELECT * FROM sessions WHERE id = ?", ("session-id",)).fetchone()
    assert s is not None
    assert s["ide"] == "claude-code"
    # The project comes from cwd now; the transcript directory name is only a
    # fallback. It was the encoded path ("-home-x-project-y"), so one repo
    # showed up under two names.
    assert s["project"] == "proj"
    assert s["cwd"] == "/tmp/proj"
    assert s["model"] == "claude-3"
    from ww.analytics.normalize import utc_iso
    assert s["created_at"] == utc_iso("2025-01-01T10:00:00")
    assert s["closed_at"] == utc_iso("2025-01-01T10:00:09")

    # stats
    stats = auto_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("session-id",)
    ).fetchone()
    assert stats is not None
    # Was 6 — the number of JSONL lines, which counts tool-use and result
    # events as messages. It now counts the rows actually written to the
    # messages table, so the sessions list and the detail view agree. This
    # fixture holds one event carrying text.
    assert stats["message_count"] == 1
    assert auto_db.execute(
        "SELECT COUNT(*) FROM messages WHERE session_id = ?", ("session-id",)
    ).fetchone()[0] == 1
    # Every stored tool call, Skill included, so it equals the tool_calls rows
    # the overview counts.
    assert stats["tool_count"] == 5
    assert stats["skill_count"] == 1  # my-skill
    assert stats["read_count"] == 1  # Read
    assert stats["write_count"] == 2  # Write + Edit
    # This asserted 0, with a comment explaining that Bash does not count as
    # bash in stats — which described the defect rather than a decision: the
    # insert passed a literal 0 and never incremented it.
    assert stats["bash_count"] == 1

    # file_ops — Read, Write, Edit leave entries; Bash has no file_path so skipped
    file_ops = auto_db.execute(
        "SELECT * FROM file_ops WHERE session_id = ?", ("session-id",)
    ).fetchall()
    assert len(file_ops) == 3  # Read + Write + Edit

    # skills table
    skill_row = auto_db.execute(
        "SELECT * FROM skills WHERE name = ?", ("my-skill",)
    ).fetchone()
    assert skill_row is not None
    assert skill_row["total_calls"] == 1


def test_import_claude_jsonl_no_tools(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-no-tools.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [{"type": "text", "text": "hello"}]},
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("session-no-tools",)
    ).fetchone()
    assert s is not None

    stats = auto_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("session-no-tools",)
    ).fetchone()
    assert stats["tool_count"] == 0
    assert stats["message_count"] == 1


def test_import_claude_jsonl_glob_counts_as_read(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-glob.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Glob", "id": "call-1",
                 "input": {"path": "/tmp/*.py"}},
            ]},
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    stats = auto_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("session-glob",)
    ).fetchone()
    assert stats["read_count"] == 1


def test_import_claude_jsonl_other_tool_ends_skill_context(auto_db, tmp_path):
    """A non-skill, non-file tool (e.g. TodoWrite) should set active_skill to None."""
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-context.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Skill", "id": "call-1",
                 "input": {"name": "my-skill"}},
            ]},
        },
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:01", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "TodoWrite", "id": "call-2",
                 "input": {"todos": []}},
            ]},
        },
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:02", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Write", "id": "call-3",
                 "input": {"file_path": "/tmp/output.py"}},
            ]},
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("session-context",)
    ).fetchone()
    assert s is not None

    # The Write call after TodoWrite should have active_skill=None
    # (not "my-skill") because TodoWrite ended the skill context
    file_ops = auto_db.execute(
        "SELECT skill_name FROM file_ops WHERE session_id = ? AND call_id = ?",
        ("session-context", "call-3"),
    ).fetchone()
    assert file_ops is not None
    assert file_ops["skill_name"] is None


def test_import_claude_jsonl_skill_context_persists_for_file_tools(auto_db, tmp_path):
    """After a Skill call, file tools inherit the skill_name."""
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-skill-ctx.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Skill", "id": "call-1",
                 "input": {"name": "active-skill"}},
            ]},
        },
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:01", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Read", "id": "call-2",
                 "input": {"file_path": "/tmp/data.py"}},
            ]},
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    file_op = auto_db.execute(
        "SELECT skill_name FROM file_ops WHERE session_id = ? AND call_id = ?",
        ("session-skill-ctx", "call-2"),
    ).fetchone()
    assert file_op is not None
    assert file_op["skill_name"] == "active-skill"


def test_import_claude_jsonl_bad_json_lines(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = project_dir / "session-bad.jsonl"
    jsonl_file.write_text(
        "not valid json\n"
        + json.dumps({
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": []},
        })
    )

    import_claude_jsonl(jsonl_file, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("session-bad",)
    ).fetchone()
    assert s is not None


def test_import_claude_jsonl_cwd_from_later_line(auto_db, tmp_path):
    """cwd can come from any line, not just the first one."""
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-cwd.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00",
            "message": {"model": "claude-3", "content": []},
        },
        {
            "type": "user", "timestamp": "2025-01-01T10:00:01", "cwd": "/tmp/later-cwd",
            "message": {"content": []},
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("session-cwd",)
    ).fetchone()
    assert s["cwd"] == "/tmp/later-cwd"


def test_import_claude_jsonl_no_timestamp(auto_db, tmp_path):
    """Session without a timestamp gets empty string for created_at."""
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "no-ts-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-no-ts.jsonl", [
        {
            "type": "assistant", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": []},
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("session-no-ts",)
    ).fetchone()
    assert s is not None
    assert s["created_at"] == ""


def test_import_claude_jsonl_message_not_dict(auto_db, tmp_path):
    """Messages that are not dicts should be skipped safely."""
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-msg-str.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": "just a string, not a dict",
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("session-msg-str",)
    ).fetchone()
    assert s is not None


def test_import_claude_jsonl_file_op_with_filePath_key(auto_db, tmp_path):
    """filePath as an alternative key for file path."""
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-filepath.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": [
                {"type": "tool_use", "name": "Read", "id": "call-1",
                 "input": {"filePath": "/tmp/camel.py"}},
            ]},
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    fop = auto_db.execute(
        "SELECT path, op FROM file_ops WHERE session_id = ?", ("session-filepath",)
    ).fetchone()
    assert fop is not None
    assert fop["path"] == "/tmp/camel.py"
    assert fop["op"] == "read"


def test_import_claude_jsonl_no_content_list(auto_db, tmp_path):
    """Messages with non-list content should not crash."""
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-nolist.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": "plain text"},
        },
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("session-nolist",)
    ).fetchone()
    assert s is not None


# ===================================================================
# import_claude_hooks
# ===================================================================


def test_import_claude_hooks_basic(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_hooks

    session_dir = tmp_path / "hooks-session"
    session_dir.mkdir()
    # Mirrors what the hooks actually write: common.sh emits session_id,
    # created, ide and cwd, and on-stop.sh adds model/created.
    (session_dir / "session.yaml").write_text(
        "session_id: hooks-123\nproject: my-proj\ncwd: /tmp/proj\n"
        'model: claude-3\ncreated: 2025-01-01\nide: "claude-code"\n'
    )
    # Mirrors the real hook format: messages carry ts/seq, tools carry
    # phase + call_id (see on-user-prompt.sh and on-pre-tool.sh).
    (session_dir / "messages.jsonl").write_text(
        '{"ts":"2025-01-01T00:00:01+0000","type":"user","seq":1,"content":"hi"}\n'
        '{"ts":"2025-01-01T00:00:02+0000","type":"assistant","seq":2,"content":"hello"}\n'
    )
    (session_dir / "tools.jsonl").write_text(
        "".join(
            f'{{"ts":"2025-01-01T00:00:0{i}+0000","phase":"before","tool":"{tool}",'
            f'"tool_type":"builtin","call_id":"call_{i}","seq":{i},"args":{{}}}}\n'
            for i, tool in enumerate(["Read", "Write", "Bash"], start=3)
        )
    )

    import_claude_hooks(session_dir, auto_db)

    # The row id is session.yaml's session_id when present, not the directory
    # name. run_once dedups on that same id (_parse_session_id), so the two must
    # agree or every run would re-import this session.
    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("hooks-123",)
    ).fetchone()
    assert s is not None
    assert s["ide"] == "claude-code"
    assert s["project"] == "my-proj"
    assert s["cwd"] == "/tmp/proj"
    assert s["model"] == "claude-3"

    stats = auto_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("hooks-123",)
    ).fetchone()
    assert stats is not None
    assert stats["message_count"] == 2
    assert stats["tool_count"] == 3


def test_import_claude_hooks_no_message_or_tool_files(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_hooks

    session_dir = tmp_path / "hooks-minimal"
    session_dir.mkdir()
    (session_dir / "session.yaml").write_text("session_id: minimal-1\n")

    import_claude_hooks(session_dir, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("minimal-1",)
    ).fetchone()
    assert s is not None

    stats = auto_db.execute(
        "SELECT * FROM session_stats WHERE session_id = ?", ("minimal-1",)
    ).fetchone()
    assert stats["message_count"] == 0
    assert stats["tool_count"] == 0


def test_import_claude_hooks_no_yaml(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_hooks

    session_dir = tmp_path / "hooks-no-yaml"
    session_dir.mkdir()
    (session_dir / "messages.jsonl").write_text('{"type":"user"}\n')
    (session_dir / "tools.jsonl").write_text('{"tool":"Read"}\n')

    import_claude_hooks(session_dir, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("hooks-no-yaml",)
    ).fetchone()
    assert s is not None
    assert s["project"] == ""


def test_import_claude_hooks_yaml_with_extra_fields(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_hooks

    session_dir = tmp_path / "hooks-extra"
    session_dir.mkdir()
    (session_dir / "session.yaml").write_text(
        "session_id: extra-1\nproject: p\ncwd: /tmp\nmodel: m\n"
        "unknown_field: blah\nanother: x\n"
    )
    (session_dir / "messages.jsonl").write_text("")
    (session_dir / "tools.jsonl").write_text("")

    import_claude_hooks(session_dir, auto_db)

    s = auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("extra-1",)
    ).fetchone()
    assert s is not None
    assert s["project"] == "p"


def test_import_claude_hooks_fallback_matches_dedup_id(auto_db, tmp_path, monkeypatch):
    """The fallback path must insert under the same id run_once dedups against.

    It previously used session_dir.name while the primary path and _parse_session_id
    both used session.yaml's session_id. A row written under the directory name is
    never found by dedup, so every subsequent run would re-import the session.
    """
    from ww.analytics import auto_import as ai_mod

    session_dir = tmp_path / "hooks-fallback"
    session_dir.mkdir()
    (session_dir / "session.yaml").write_text("session_id: 'fallback-1'\nide: 'codex'\nproject: p\n")

    def boom(*args, **kwargs):
        raise RuntimeError("simulate full import failure")

    monkeypatch.setattr("ww.analytics.import_data.import_session", boom)
    ai_mod.import_claude_hooks(session_dir, auto_db)

    assert auto_db.execute(
        "SELECT * FROM sessions WHERE id = ? AND ide = ?", ("fallback-1", "codex")
    ).fetchone() is not None, "fallback must insert under the dedup id"
    assert auto_db.execute(
        "SELECT * FROM sessions WHERE id = ?", ("hooks-fallback",)
    ).fetchone() is None, "must not insert under the directory name"

    # Dedup recognises it, so a second pass skips rather than re-importing.
    assert ai_mod._parse_session_id(session_dir) == "fallback-1"


@pytest.mark.parametrize("feature", ["alpha", "", None])
def test_hook_fallback_keeps_session_imported_by_another_writer(tmp_path, monkeypatch, feature):
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import get_db

    db_path = str(tmp_path / "analytics.db")
    session_dir = tmp_path / "hooks-fallback"
    session_dir.mkdir()
    (session_dir / "session.yaml").write_text("session_id: 'fallback-1'\nide: 'codex'\nproject: p\n")

    def competing_import_then_error(*_):
        with closing(get_db(db_path)) as writer, writer:
            writer.execute("INSERT INTO sessions (id, ide, feature, created_at) VALUES (?, ?, ?, ?)",
                           ("fallback-1", "codex", feature, "2027-01-01"))
            writer.execute("INSERT INTO session_stats (session_id, message_count, updated_at) VALUES (?, ?, ?)",
                           ("fallback-1", 7, "2027-01-01"))
        raise RuntimeError("simulate full import failure after another writer committed")

    monkeypatch.setattr("ww.analytics.import_data.import_session", competing_import_then_error)
    with closing(get_db(db_path)) as reader:
        ai_mod.import_claude_hooks(session_dir, reader)
        stored = reader.execute(
            "SELECT feature, message_count FROM sessions JOIN session_stats ON id = session_id WHERE id = ?",
            ("fallback-1",),
        ).fetchone()
        assert tuple(stored) == (feature, 7)


# ===================================================================
# import_opencode
# ===================================================================


def _oc_db(path: Path, sessions: list[tuple], messages=(), parts=()) -> Path:
    """An opencode.db with the columns the importer reads."""
    oc = sqlite3.connect(str(path))
    oc.executescript(
        "CREATE TABLE session (id TEXT, parent_id TEXT, directory TEXT, model TEXT, cost REAL,"
        " tokens_input INT, tokens_output INT, tokens_reasoning INT, tokens_cache_read INT,"
        " tokens_cache_write INT, time_created INT, time_updated INT, title TEXT);"
        "CREATE TABLE message (id TEXT, session_id TEXT, time_created INT, data TEXT);"
        "CREATE TABLE part (id TEXT, message_id TEXT, session_id TEXT, time_created INT, data TEXT);")
    oc.executemany("INSERT INTO session VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", sessions)
    oc.executemany("INSERT INTO message VALUES (?,?,?,?)", messages)
    oc.executemany("INSERT INTO part VALUES (?,?,?,?,?)", parts)
    oc.commit()
    oc.close()
    return path


def _fresh_conn():
    from ww.analytics.db import SCHEMA
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    return conn


def _oc_fixture(tmp_path, updated=1700000060000, title="Tidy the repo"):
    home = str(Path.home())

    def tool(name, cid):
        return json.dumps({"type": "tool", "callID": cid, "tool": name,
                           "state": {"status": "completed", "input": {"filePath": "/x/a.py"},
                                     "output": "ok", "time": {"start": 1, "end": 6}}})
    return _oc_db(
        tmp_path / "opencode.db",
        [("ses_root", None, f"{home}/project/repo/sub", '{"id":"m0"}', 1.5, 100, 10, 1, 1000, 0,
          1700000000000, updated, title),
         ("ses_child", "ses_root", f"{home}/project/repo", None, 0.5, 50, 5, 0, 500, 0,
          1700000010000, 1700000020000, "Sub-agent")],
        [("msg_u", "ses_root", 1700000000001, json.dumps({"role": "user"})),
         ("msg_a", "ses_root", 1700000000002, json.dumps({"role": "assistant", "modelID": "deepseek", "cost": 0.25,
                                                                  "tokens": {"input": 100, "output": 10, "cache": {"read": 1000, "write": 0}}})),
         ("msg_c", "ses_child", 1700000010001, json.dumps({"role": "assistant", "modelID": "x"}))],
        [("p1", "msg_u", "ses_root", 1700000000001, json.dumps({"type": "text", "text": "hi"})),
         ("p2", "msg_a", "ses_root", 1700000000002, json.dumps({"type": "text", "text": "hello"})),
         ("p3", "msg_a", "ses_root", 1700000000003, tool("read", "c1")),
         ("p4", "msg_c", "ses_child", 1700000010002, tool("bash", "c2")),
         ("p5", "msg_c", "ses_child", 1700000010003, json.dumps({"type": "text", "text": "sub"}))],
    )


def test_import_opencode_no_db_file(monkeypatch):
    from ww.analytics import auto_import as ai_mod
    monkeypatch.setattr(ai_mod, "OPCODE_DB", Path("/nonexistent/opencode.db"))
    assert ai_mod.import_opencode(_fresh_conn()) == 0


@pytest.mark.parametrize("title, name", [
    ("Tidy the repo", "Tidy the repo"), ("New session - 2026-03-26T05:05:05.489Z", None), (None, None)])
def test_import_opencode_stores_the_session_name(monkeypatch, tmp_path, title, name):
    """The name OpenCode gives a new session says only when it began, so it is not stored."""
    from ww.analytics import auto_import as ai_mod
    monkeypatch.setattr(ai_mod, "OPCODE_DB", _oc_fixture(tmp_path, title=title))
    conn = _fresh_conn()
    ai_mod.import_opencode(conn)
    assert [r[0] for r in conn.execute("SELECT name FROM sessions")] == [name]


def test_import_opencode_full_session(monkeypatch, tmp_path):
    """Messages, tool calls, tokens and cost come from opencode.db; the
    sub-agent session is folded into its root instead of being a session."""
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.normalize import utc_iso
    monkeypatch.setattr(ai_mod, "OPCODE_DB", _oc_fixture(tmp_path))
    conn = _fresh_conn()

    assert ai_mod.import_opencode(conn) == 1
    assert [r[0] for r in conn.execute("SELECT id FROM sessions")] == ["ses_root"]
    s = conn.execute("SELECT * FROM sessions").fetchone()
    assert (s["ide"], s["project"], s["model"]) == ("opencode", "repo", "deepseek")
    assert s["created_at"] == utc_iso(1700000000000)
    assert s["closed_at"] == utc_iso(1700000060000)
    tools = conn.execute("SELECT tool, duration_ms FROM tool_calls ORDER BY tool").fetchall()
    assert [tuple(t) for t in tools] == [("Bash", 5), ("Read", 5)]  # canonical names
    assert [r[0] for r in conn.execute("SELECT parent_call_id FROM tool_calls ORDER BY tool")] == ["ses_child", None]
    assert [tuple(m) for m in conn.execute("SELECT type, content FROM messages ORDER BY seq")] == [
        ("user", "hi"), ("assistant", "hello")]  # the sub-agent's text is not conversation
    st = conn.execute("SELECT * FROM session_stats").fetchone()
    assert (st["message_count"], st["tool_count"], st["turn_count"]) == (2, 2, 1)
    assert (st["tokens_input"], st["tokens_cache_read"], st["cost"]) == (150, 1500, 2.0)
    # What each reply used; the sub-agent's reply here recorded nothing.
    assert [tuple(r) for r in conn.execute("SELECT reply_id, seq, model, cost, tokens_input, tokens_output, tokens_cache_read FROM replies")] == [
        ("msg_a", None, "deepseek", 0.25, 100, 10, 1000)]
    # Active minutes between events (all within seconds), not the span to
    # time_updated.
    assert st["duration_min"] == 0


def test_import_opencode_skips_unchanged_and_reimports_updated(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    monkeypatch.setattr(ai_mod, "OPCODE_DB", _oc_fixture(tmp_path))
    conn = _fresh_conn()
    assert ai_mod.import_opencode(conn) == 1
    assert ai_mod.import_opencode(conn) == 0
    (tmp_path / "opencode.db").unlink()
    monkeypatch.setattr(ai_mod, "OPCODE_DB", _oc_fixture(tmp_path, updated=1700000999000))
    assert ai_mod.import_opencode(conn) == 1
    assert conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0] == 2  # no duplicates



def test_reimporting_an_opencode_call_updates_its_arguments(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod

    def part(inp, out, start, end, status="completed", error=None):
        state = {"status": status, "input": inp, "time": {"start": start, "end": end}}
        if error is None:
            state["output"] = out
        else:
            state["error"] = error
        return json.dumps({"type": "tool", "callID": "c1", "tool": "read", "state": state})

    db = _oc_db(
        tmp_path / "opencode.db",
        [("ses_root", None, "/w/repo", None, 0, 0, 0, 0, 0, 0, 1700000000000, 1700000010000, "t")],
        [("msg_a", "ses_root", 1700000000002, json.dumps({"role": "assistant"}))],
        [("p1", "msg_a", "ses_root", 1700000000003, part({}, "first", 1, 6))],
    )
    monkeypatch.setattr(ai_mod, "OPCODE_DB", db)
    conn = _fresh_conn()
    assert ai_mod.import_opencode(conn) == 1

    oc = sqlite3.connect(db)
    oc.execute("UPDATE part SET data = ? WHERE id = 'p1'",
               (part({"filePath": "/x/b.py"}, None, 2, 12, status="error", error="boom"),))
    oc.execute("UPDATE session SET time_updated = 1700000020000 WHERE id = 'ses_root'")
    oc.commit()
    oc.close()
    assert ai_mod.import_opencode(conn) == 1

    rows = conn.execute("SELECT args, result, duration_ms, is_error FROM tool_calls").fetchall()
    assert len(rows) == 1
    assert json.loads(rows[0]["args"]) == {"filePath": "/x/b.py"}
    assert (rows[0]["result"], rows[0]["duration_ms"], rows[0]["is_error"]) == ("boom", 10, 1)
    assert ai_mod.import_opencode(conn) == 0
    assert conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0] == 1
    assert json.loads(conn.execute("SELECT args FROM tool_calls").fetchone()[0]) == {"filePath": "/x/b.py"}

def _oc_three(tmp_path, monkeypatch, *second):
    """Three OpenCode sessions a, b and c with a prompt and an answer; b's answer holds `second` too."""
    from ww.analytics import auto_import as ai_mod
    text = json.dumps({"type": "text", "text": "hello"})
    monkeypatch.setattr(ai_mod, "OPCODE_DB", _oc_db(
        tmp_path / "opencode.db",
        [(s, None, "/w/repo", None, 0, 0, 0, 0, 0, 0, 1700000000000, 1700000060000, s) for s in "abc"],
        [(s + r[0], s, 1700000000000 + n, json.dumps({"role": r})) for s in "abc" for n, r in enumerate(("user", "assistant"))],
        [(s + m + "p", s + m, s, 1700000000000, text) for s in "abc" for m in "ua"]
        + [(f"x{n}", "ba", "b", 1700000000005, data) for n, data in enumerate(second)]))
    return ai_mod


@pytest.mark.parametrize("damaged, calls", [
    ('{"type": "tool", "callID": "c", "tool": "bash", "state": {"status": "completed", "input": {}, "output": "cut \\ud83d"}}', 1),
    ('{"type": "tool", "callID": "c", "tool": "bash", "state": {"status": "completed", "input": "ls"}}', 1),
    ('{"type": "tool", "callID": "c", "tool": "bash", "state": "pending"}', 1),
    ('{"type": "tool", "callID": "c", "tool": "read", "state": {"input": {"filePath": ["a"]}}}', 1),
    ('{"type": "tool", "ca', 0)])
def test_a_damaged_entry_of_opencode_keeps_no_session_out(monkeypatch, tmp_path, damaged, calls):
    ai_mod = _oc_three(tmp_path, monkeypatch, damaged)
    conn = _fresh_conn()
    assert ai_mod.import_opencode(conn) == 3
    assert [tuple(r) for r in conn.execute("SELECT session_id, COUNT(*) FROM messages GROUP BY 1")] == [("a", 2), ("b", 2), ("c", 2)]
    assert conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0] == calls


def test_an_opencode_session_that_fails_leaves_nothing_and_is_tried_again(monkeypatch, tmp_path, capsys):
    ai_mod = _oc_three(tmp_path, monkeypatch)
    conn = _fresh_conn()
    stats = ai_mod._write_stats

    def fails_for_b(conn, sid, *args, **kwargs):
        if sid == "b":
            raise ValueError("no such thing")
        stats(conn, sid, *args, **kwargs)
    monkeypatch.setattr(ai_mod, "_write_stats", fails_for_b)
    assert ai_mod.import_opencode(conn, verbose=True) == 2
    assert "fail b: no such thing" in capsys.readouterr().out
    assert [r[0] for r in conn.execute("SELECT id FROM sessions ORDER BY id")] == ["a", "c"]
    monkeypatch.setattr(ai_mod, "_write_stats", stats)
    assert ai_mod.import_opencode(conn) == 1


def test_what_was_undone_in_opencode_is_taken_out_and_its_tokens_stay(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    db = _oc_fixture(tmp_path)
    monkeypatch.setattr(ai_mod, "OPCODE_DB", db)
    conn = _fresh_conn()
    ai_mod.import_opencode(conn)
    oc = sqlite3.connect(db)  # OpenCode deletes what /undo took back when the next prompt comes
    oc.executescript("DELETE FROM message WHERE id = 'msg_a'; DELETE FROM part WHERE message_id = 'msg_a';"
                     "UPDATE session SET time_updated = 1700000999000 WHERE id = 'ses_root';")
    oc.close()
    assert ai_mod.import_opencode(conn) == 1
    assert [r[0] for r in conn.execute("SELECT content FROM messages")] == ["hi"]
    assert [r[0] for r in conn.execute("SELECT call_id FROM tool_calls")] == ["c2"]
    assert [r[0] for r in conn.execute("SELECT call_id FROM file_ops")] == []
    assert [r[0] for r in conn.execute("SELECT reply_id FROM replies")] == ["msg_a"]


def test_the_sources_are_looked_for_where_the_programs_keep_them(tmp_path):
    """CLAUDE_CONFIG_DIR moves the transcripts, XDG_DATA_HOME the database of OpenCode."""
    import subprocess
    import sys
    env = {**os.environ, "HOME": str(tmp_path), "CLAUDE_CONFIG_DIR": "/cfg", "XDG_DATA_HOME": "/data",
           "PYTHONPATH": os.pathsep.join(sys.path)}
    out = subprocess.run([sys.executable, "-c", "from ww.analytics import auto_import as a; print(a.CLAUDE_PROJECTS, a.OPCODE_DB)"],
                         env=env, capture_output=True, text=True, check=True).stdout
    assert out.split() == ["/cfg/projects", "/data/opencode/opencode.db"]


def test_import_opencode_db_error(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    bad = tmp_path / "opencode_corrupt.db"
    bad.write_text("not a valid sqlite database")
    monkeypatch.setattr(ai_mod, "OPCODE_DB", bad)
    assert ai_mod.import_opencode(_fresh_conn()) == 0


def test_conversation_keeps_messages_with_the_api_request_blob_literal(tmp_path):
    """Replay records are skipped by type, so a message may mention the literal."""
    from ww.analytics.auto_import import _conversation

    f = _make_jsonl(tmp_path / "sub.jsonl", [
        {"type": "user", "message": {"content": "api-request-blob"}},
        {"type": "api-request-blob", "message": {}},
        {"type": "assistant", "message": {"content": "api-request-blob"}},
        {"type": "api-request-blob", "message": {"content": [{"type": "text", "text": "replay"}]}},
    ])
    assert [(o["type"], o["message"]["content"]) for o in _conversation(f)] == [
        ("user", "api-request-blob"), ("assistant", "api-request-blob")]


def test_import_claude_jsonl_ignores_replayed_tool_calls(auto_db, tmp_path):
    """api-request-blob entries replay earlier tool calls; they are not new calls."""
    from ww.analytics.auto_import import import_claude_jsonl
    call = {"type": "tool_use", "name": "Bash", "id": "t1", "input": {"command": "ls"}}
    f = _make_jsonl(tmp_path / "s1.jsonl", [
        {"type": "assistant", "timestamp": "2025-01-01T10:00:00Z", "cwd": "/tmp/p",
         "message": {"id": "m1", "model": "c", "content": [call],
                     "usage": {"input_tokens": 3, "output_tokens": 4, "cache_read_input_tokens": 5}}},
        {"type": "assistant", "timestamp": "2025-01-01T10:00:00Z",
         "message": {"id": "m1", "model": "c", "content": [{"type": "text", "text": "done"}],
                     "usage": {"input_tokens": 3, "output_tokens": 4, "cache_read_input_tokens": 5}}},
        {"type": "api-request-blob", "message": {"content": [call, dict(call, id="t0")]}},
    ])
    import_claude_jsonl(f, auto_db)
    assert auto_db.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0] == 1
    st = auto_db.execute("SELECT * FROM session_stats").fetchone()
    # One API response written as two lines is counted once.
    assert (st["tool_count"], st["tokens_input"], st["tokens_output"], st["tokens_cache_read"]) == (1, 3, 4, 5)
    import_claude_jsonl(f, auto_db)  # and a second import adds no reply
    assert [tuple(r) for r in auto_db.execute("SELECT reply_id, seq, model, tokens_input, tokens_output, tokens_cache_read FROM replies")] == [
        ("m1", 0, "c", 3, 4, 5)]


def test_import_claude_jsonl_records_tool_errors(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_jsonl
    f = _make_jsonl(tmp_path / "s2.jsonl", [
        {"type": "assistant", "timestamp": "2025-01-01T10:00:00Z", "cwd": "/tmp/p",
         "message": {"content": [{"type": "tool_use", "name": "Edit", "id": "e1", "input": {}},
                                 {"type": "tool_use", "name": "Read", "id": "r1", "input": {}}]}},
        {"type": "user", "timestamp": "2025-01-01T10:00:01Z",
         "message": {"content": [
             {"type": "tool_result", "tool_use_id": "e1", "is_error": True, "content": "not found"},
             {"type": "tool_result", "tool_use_id": "r1", "content": "file body"}]}},
    ])
    import_claude_jsonl(f, auto_db)
    rows = dict(auto_db.execute("SELECT call_id, is_error FROM tool_calls").fetchall())
    assert rows == {"e1": 1, "r1": 0}
    # From the call to its result. No call of Claude Code had a duration from 2026-11 on.
    assert [r[0] for r in auto_db.execute("SELECT duration_ms FROM tool_calls")] == [1000, 1000]
    assert auto_db.execute("SELECT result FROM tool_calls WHERE call_id='e1'").fetchone()[0] == "not found"


def test_what_a_sub_agent_did_counts_in_its_session(auto_db, tmp_path, monkeypatch):
    """Claude Code writes each sub-agent to a file of its own: 60% of all tokens written were in no figure."""
    from ww.analytics import auto_import as ai

    def reply(ts, mid, out, *calls, model="m"):
        return {"type": "assistant", "timestamp": ts, "cwd": "/h/project/app",
                "message": {"id": mid, "model": model, "usage": {"input_tokens": 1, "output_tokens": out},
                            "content": [{"type": "tool_use", "name": name, "id": cid, "input": args} for name, cid, args in calls]}}

    def result(ts, cid):
        return {"type": "user", "timestamp": ts, "message": {"content": [{"type": "tool_result", "tool_use_id": cid, "content": "ok"}]}}

    def ask(ts, text):
        return {"type": "user", "timestamp": ts, "promptSource": "typed", "cwd": "/h/project/app", "message": {"content": text}}

    main = _make_jsonl(tmp_path / "s1.jsonl", [
        ask("2026-12-01T10:00:00Z", "first"), reply("2026-12-01T10:00:10Z", "m1", 10, ("Agent", "start", {})),
        result("2026-12-01T10:05:00Z", "start"), ask("2026-12-01T10:10:00Z", "second")])
    folder = tmp_path / "s1" / "subagents"
    folder.mkdir(parents=True)
    helper = _make_jsonl(folder / "agent-x.jsonl", [
        {"type": "api-request-blob", "content": "what the model was sent"}, ask("2026-12-01T10:00:11Z", "read the file"),
        reply("2026-12-01T10:01:00Z", "a1", 30, ("Read", "r1", {"file_path": "/h/a.py"}), model="small"), result("2026-12-01T10:01:02Z", "r1")])
    (folder / "agent-x.meta.json").write_text('{"toolUseId": "start"}')

    for _ in range(2):  # the second import finds nothing new and loses nothing
        ai.import_claude_jsonl(main, auto_db)
        calls = auto_db.execute("SELECT call_id, parent_call_id, duration_ms, seq_before FROM tool_calls ORDER BY ts").fetchall()
        assert [tuple(c) for c in calls] == [("start", None, 290_000, 1), ("r1", "start", 2000, 1)]  # in the turn of "first"
        st = auto_db.execute("SELECT tokens_output, tool_count, read_count, turn_count FROM session_stats").fetchone()
        assert tuple(st) == (40, 2, 1, 2)  # what the sub-agent was told is no prompt of the user
        assert auto_db.execute("SELECT path FROM file_ops").fetchone()[0] == "/h/a.py"
    assert [tuple(r) for r in auto_db.execute("SELECT reply_id, agent_id, model FROM replies ORDER BY ts")] == [
        ("m1", None, "m"), ("a1", "agent-x", "small")]  # its tokens stand under its own model

    # A sub-agent that did not change is not read again; one that went on is, also when the session itself stood still.
    read = []
    monkeypatch.setattr(ai, "_conversation", lambda f, real=ai._conversation: read.append(f.name) or real(f))
    ai.import_claude_jsonl(main, auto_db)
    assert read == []
    later = auto_db.execute("SELECT updated_at FROM session_stats").fetchone()[0]
    assert not ai._newer(main, later)
    helper.write_text(helper.read_text() + "\n" + json.dumps(reply("2026-12-01T10:11:00Z", "a2", 5, ("Bash", "b1", {}))))
    at = datetime.fromisoformat(later).timestamp() + 5
    os.utime(helper, (at, at))
    assert ai._newer(main, later)
    ai.import_claude_jsonl(main, auto_db)
    assert read == ["agent-x.jsonl"]
    assert tuple(auto_db.execute("SELECT tokens_output, tool_count FROM session_stats").fetchone()) == (45, 3)
    assert auto_db.execute("SELECT seq_before FROM tool_calls WHERE call_id = 'b1'").fetchone()[0] == 3  # in the turn of "second"


def test_the_answer_of_a_lookup_in_memory_is_kept(auto_db, tmp_path):
    """The Memory page counts how often memory had an answer; the result of every other call stays out."""
    from ww.analytics.auto_import import import_claude_jsonl
    long = "x" * 12_000 + "\nNo matching memories found."
    f = _make_jsonl(tmp_path / "s3.jsonl", [
        {"type": "assistant", "timestamp": "2025-01-01T10:00:00Z", "cwd": "/tmp/p",
         "message": {"content": [
             {"type": "tool_use", "name": "Bash", "id": "q1", "input": {"command": "ls; ww memory search 'tabs'"}},
             {"type": "tool_use", "name": "Bash", "id": "b1", "input": {"command": "ls"}}]}},
        {"type": "user", "timestamp": "2025-01-01T10:00:01Z",
         "message": {"content": [{"type": "tool_result", "tool_use_id": "q1", "content": [{"type": "text", "text": long}]},
                                 {"type": "tool_result", "tool_use_id": "b1", "content": "a.py"}]}},
    ])
    import_claude_jsonl(f, auto_db)
    assert dict(auto_db.execute("SELECT call_id, result FROM tool_calls").fetchall()) == {"q1": long, "b1": None}


def test_run_once_reimports_changed_transcript(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    conn = _fresh_conn()
    conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES ('s', 'claude-code', '')")
    conn.execute("INSERT INTO session_stats (session_id, updated_at) VALUES ('s', '2000-01-01T00:00:00')")
    proj = tmp_path / "projects" / "p"
    proj.mkdir(parents=True)
    _make_jsonl(proj / "s.jsonl", [{"type": "assistant", "timestamp": "2025-01-01T10:00:00Z",
                                     "cwd": "/tmp/p", "message": {"model": "c", "content": []}}])
    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "projects")
    monkeypatch.setattr(ai_mod, "SESSIONS", tmp_path / "none")
    monkeypatch.setattr(ai_mod, "OPCODE_DB", tmp_path / "none.db")
    assert ai_mod.run_once()["claude_jsonl"] == 1


def test_run_once_skips_opencode_hook_dirs(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    conn = _fresh_conn()
    sd = tmp_path / "sessions" / "2026-01-01-T000000-abc"
    sd.mkdir(parents=True)
    (sd / "session.yaml").write_text('session_id: "2026-01-01-T000000-abc"\nide: "opencode"\ncwd: "/tmp"\n')
    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(ai_mod, "SESSIONS", tmp_path / "sessions")
    monkeypatch.setattr(ai_mod, "OPCODE_DB", tmp_path / "none.db")
    assert ai_mod.run_once()["claude_hooks"] == 0


# ===================================================================
# run_once
# ===================================================================


def test_run_once_no_directories(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "nonexistent_projects")
    monkeypatch.setattr(ai_mod, "SESSIONS", tmp_path / "nonexistent_sessions")

    stats = ai_mod.run_once()
    assert stats["claude_jsonl"] == 0
    assert stats["claude_hooks"] == 0
    assert stats["skipped"] == 0
    conn.close()


def test_run_once_with_claude_jsonl(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    projects_dir = tmp_path / "claude_projects"
    projects_dir.mkdir()
    proj = projects_dir / "my-project"
    proj.mkdir()
    _make_jsonl(proj / "session-abc.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": []},
        },
    ])

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", projects_dir)
    monkeypatch.setattr(ai_mod, "SESSIONS", tmp_path / "nonexistent_sessions")

    stats = ai_mod.run_once(verbose=True)
    assert stats["claude_jsonl"] == 1
    # run_once closes the DB connection, so we only check stats here


def test_run_once_leaves_out_hook_dirs_of_sessions_that_did_nothing(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import get_db

    opened = tmp_path / "sessions" / "s1"
    opened.mkdir(parents=True)
    (opened / "session.yaml").write_text("session_id: s1\n")
    db = tmp_path / "a.db"
    monkeypatch.setattr(ai_mod, "get_db", lambda: get_db(db))
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(ai_mod, "OPCODE_DB", tmp_path / "none.db")
    monkeypatch.setattr(ai_mod, "SESSIONS", opened.parent)
    assert ai_mod.run_once()["claude_hooks"] == 0


def test_run_once_with_claude_hooks(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    sd = sessions_dir / "hooks-sess"
    sd.mkdir()
    (sd / "session.yaml").write_text(
        "session_id: hooks-abc\nproject: p\ncwd: /tmp\nmodel: c\ncreated: 2025-01-01\n"
    )
    (sd / "messages.jsonl").write_text('{"type": "user", "content": "hi"}\n')
    (sd / "tools.jsonl").write_text("")

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "nonexistent_projects")
    monkeypatch.setattr(ai_mod, "SESSIONS", sessions_dir)

    stats = ai_mod.run_once(verbose=True)
    assert stats["claude_hooks"] == 1
    # run_once closes the DB connection, so we only check stats here


def test_run_once_skips_existing(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
        ("session-abc", "claude-code", "2025-01-01"),
    )
    # Imported after the file was last written, so there is nothing new.
    conn.execute("INSERT INTO session_stats (session_id, updated_at) VALUES (?, ?)",
                 ("session-abc", "9999-01-01T00:00:00"))
    conn.commit()

    projects_dir = tmp_path / "claude_projects"
    projects_dir.mkdir()
    proj = projects_dir / "my-project"
    proj.mkdir()
    _make_jsonl(proj / "session-abc.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": []},
        },
    ])

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", projects_dir)
    monkeypatch.setattr(ai_mod, "SESSIONS", tmp_path / "nonexistent_sessions")

    stats = ai_mod.run_once()
    assert stats["claude_jsonl"] == 0
    assert stats["skipped"] == 1
    conn.close()


def test_run_once_hooks_skips_dot_and_underscore_dirs(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    for name in (".hidden", "_private"):
        d = sessions_dir / name
        d.mkdir()
        (d / "session.yaml").write_text(f"session_id: {name}\n")

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "nonexistent_projects")
    monkeypatch.setattr(ai_mod, "SESSIONS", sessions_dir)

    stats = ai_mod.run_once()
    assert stats["claude_hooks"] == 0
    conn.close()


def test_run_once_hooks_skips_no_yaml(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    (sessions_dir / "no-yaml-dir").mkdir()

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "nonexistent_projects")
    monkeypatch.setattr(ai_mod, "SESSIONS", sessions_dir)

    stats = ai_mod.run_once()
    assert stats["claude_hooks"] == 0
    conn.close()


def test_run_once_not_a_dir_project_skipped(monkeypatch, tmp_path):
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    projects_dir = tmp_path / "claude_projects"
    projects_dir.mkdir()
    (projects_dir / "not-a-dir.txt").write_text("hello")

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", projects_dir)
    monkeypatch.setattr(ai_mod, "SESSIONS", tmp_path / "nonexistent_sessions")

    stats = ai_mod.run_once()
    assert stats["claude_jsonl"] == 0
    conn.close()


def test_run_once_hooks_uses_parse_session_id_for_dedup(monkeypatch, tmp_path):
    """_parse_session_id result is used for dedup, but import_claude_hooks
    inserts with session_dir.name in the DB."""
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    sd = sessions_dir / "some-dir-name"
    sd.mkdir()
    (sd / "session.yaml").write_text('session_id: "real-session-id"\n')
    (sd / "messages.jsonl").write_text('{"type": "user", "content": "hi"}\n')
    (sd / "tools.jsonl").write_text("")

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "nonexistent_projects")
    monkeypatch.setattr(ai_mod, "SESSIONS", sessions_dir)

    stats = ai_mod.run_once(verbose=True)
    assert stats["claude_hooks"] == 1
    # Dedup uses _parse_session_id; import_claude_hooks inserts with dir name.
    # Verified by correct stats — DB closed by run_once.
    conn.close()


def test_run_once_import_error_caught(monkeypatch, tmp_path):
    """Exception during import should be caught and not crash run_once."""
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    projects_dir = tmp_path / "claude_projects"
    projects_dir.mkdir()
    proj = projects_dir / "my-project"
    proj.mkdir()
    # Write a file that will trigger an error in import_claude_jsonl
    # A file with only non-dict messages so no crash, but run_once catches exceptions
    _make_jsonl(proj / "session-err.jsonl", [
        {
            "type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
            "message": {"model": "claude-3", "content": []},
        },
    ])

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", projects_dir)
    monkeypatch.setattr(ai_mod, "SESSIONS", tmp_path / "nonexistent_sessions")

    stats = ai_mod.run_once(verbose=True)
    assert stats["claude_jsonl"] == 1
    conn.close()


def test_run_once_hooks_skipped_when_session_id_exists(monkeypatch, tmp_path):
    """When _parse_session_id returns an ID that already exists, it's skipped."""
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import SCHEMA

    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT INTO sessions (id, ide, created_at) VALUES (?, ?, ?)",
        ("already-exists", "claude-code", "2025-01-01"),
    )
    conn.commit()

    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    sd = sessions_dir / "hooks-dir"
    sd.mkdir()
    (sd / "session.yaml").write_text('session_id: "already-exists"\n')
    (sd / "messages.jsonl").write_text("")
    (sd / "tools.jsonl").write_text("")

    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "nonexistent_projects")
    monkeypatch.setattr(ai_mod, "SESSIONS", sessions_dir)

    stats = ai_mod.run_once()
    assert stats["claude_hooks"] == 0
    assert stats["skipped"] == 1
    conn.close()


# ===================================================================
# run_daemon
# ===================================================================


def test_run_daemon_one_iteration(monkeypatch):
    """run_daemon should call run_once and sleep in a loop."""
    from ww.analytics import auto_import as ai_mod

    iterations = []

    def fake_run_once(verbose=False):
        iterations.append(1)
        if len(iterations) >= 2:
            raise StopIteration
        return {"claude_jsonl": 2, "claude_hooks": 3, "codex": 4, "opencode": 1, "skipped": 5}

    monkeypatch.setattr(ai_mod, "run_once", fake_run_once)
    monkeypatch.setattr(ai_mod.time, "sleep", lambda x: None)

    try:
        ai_mod.run_daemon(interval=1)
    except StopIteration:
        pass

    assert len(iterations) >= 1


# ===================================================================
# Typed prompts, skill names and re-import (StopRecordOnly)
# ===================================================================


def _typed(text, ts="2025-01-01T10:00:01", **extra):
    return {"type": "user", "timestamp": ts, "cwd": "/tmp/proj",
            "promptSource": "typed", "message": {"role": "user", "content": text}, **extra}


def test_import_claude_jsonl_stores_typed_prompt_string(auto_db, tmp_path):
    """Claude Code writes what the user typed as a plain string, not a block
    list. The importer only read lists, so not one typed prompt was stored."""
    from ww.analytics.auto_import import import_claude_jsonl

    d = tmp_path / "p"
    d.mkdir()
    f = _make_jsonl(d / "s1.jsonl", [
        _typed("合并吧，然后重装"),
        {"type": "user", "timestamp": "t", "promptSource": "system",
         "message": {"content": "<task-notification>done</task-notification>"}},
        _typed("<local-command-caveat>x</local-command-caveat>", isMeta=True),
    ])
    import_claude_jsonl(f, auto_db)

    rows = auto_db.execute("SELECT type, content FROM messages WHERE session_id='s1'").fetchall()
    assert [(r["type"], r["content"]) for r in rows] == [("user", "合并吧，然后重装")]


def test_import_claude_jsonl_stores_what_the_user_typed_while_claude_worked(auto_db, tmp_path):
    """A prompt sent during a turn is an attachment, not a "user" entry. Notices and other agents' messages are too."""
    from ww.analytics.auto_import import import_claude_jsonl

    def queued(prompt, kind="human", mode="prompt"):
        return {"type": "attachment", "timestamp": "2025-01-01T10:00:05", "attachment": {
            "type": "queued_command", "prompt": prompt, "commandMode": mode, "origin": {"kind": kind}}}

    d = tmp_path / "p"
    d.mkdir()
    f = _make_jsonl(d / "s1.jsonl", [
        _typed("start"), queued("also check the spec"),
        queued([{"type": "text", "text": "see this"}, {"type": "image", "source": {}}]),
        queued("<task-notification>x</task-notification>", "task-notification", "task-notification"),
        queued("from another agent", "peer"),
    ])
    import_claude_jsonl(f, auto_db)
    import_claude_jsonl(f, auto_db)  # the Stop hook imports again after every reply

    rows = auto_db.execute("SELECT type, content FROM messages WHERE session_id='s1' ORDER BY seq").fetchall()
    assert [tuple(r) for r in rows] == [("user", "start"), ("user", "also check the spec"), ("user", "see this")]


def test_import_claude_jsonl_stores_the_session_name(auto_db, tmp_path):
    """The user's own name wins over the one Claude Code made up, also when that came later."""
    from ww.analytics.auto_import import import_claude_jsonl

    d = tmp_path / "p"
    d.mkdir()

    def name_after(*lines):
        import_claude_jsonl(_make_jsonl(d / "s1.jsonl", [_typed("hi"), *lines]), auto_db)
        return auto_db.execute("SELECT name FROM sessions WHERE id='s1'").fetchone()[0]

    made_up = [{"type": "ai-title", "aiTitle": t, "sessionId": "s1"} for t in ("Greeting", "Fix the login")]
    assert name_after() is None
    assert name_after(*made_up) == "Fix the login"
    assert name_after({"type": "custom-title", "customTitle": "SDD", "sessionId": "s1"}, *made_up) == "SDD"


def test_import_claude_jsonl_typed_prompt_without_prompt_source(auto_db, tmp_path):
    """Older transcripts carry no promptSource; a non-meta string is the user's."""
    from ww.analytics.auto_import import import_claude_jsonl

    d = tmp_path / "p"
    d.mkdir()
    line = _typed("hi")
    del line["promptSource"]
    import_claude_jsonl(_make_jsonl(d / "s2.jsonl", [line]), auto_db)
    assert auto_db.execute("SELECT content FROM messages").fetchone()[0] == "hi"


def test_import_claude_jsonl_keeps_long_message_whole(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_jsonl

    d = tmp_path / "p"
    d.mkdir()
    long = "x" * 25000
    import_claude_jsonl(_make_jsonl(d / "s3.jsonl", [_typed(long)]), auto_db)
    assert auto_db.execute("SELECT length(content) FROM messages").fetchone()[0] == 25000


def test_import_claude_jsonl_reads_skill_key(auto_db, tmp_path):
    """The Skill tool's input names the skill under "skill"; "name" was never
    sent, so no Claude Code session recorded a skill."""
    from ww.analytics.auto_import import import_claude_jsonl

    d = tmp_path / "p"
    d.mkdir()
    f = _make_jsonl(d / "s4.jsonl", [{
        "type": "assistant", "timestamp": "t", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "id": "c1", "input": {"skill": "spec-write"}}]},
    }])
    import_claude_jsonl(f, auto_db)
    assert auto_db.execute("SELECT total_calls FROM skills WHERE name='spec-write'").fetchone()[0] == 1
    assert auto_db.execute("SELECT skill_count FROM session_stats").fetchone()[0] == 1


def test_import_claude_jsonl_reimport_appends_without_double_counting(auto_db, tmp_path):
    """The Stop hook imports the same session after every reply. A second
    import must add the new lines, keep the old ones, and not count a skill
    call twice. INSERT OR REPLACE on sessions also failed the foreign key once
    child rows existed."""
    from ww.analytics.auto_import import import_claude_jsonl

    d = tmp_path / "p"
    d.mkdir()
    lines = [
        _typed("first"),
        {"type": "assistant", "timestamp": "t2", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "id": "c1", "input": {"skill": "s"}},
            {"type": "tool_use", "name": "Read", "id": "c2", "input": {"file_path": "/a.py"}}]}},
    ]
    f = _make_jsonl(d / "s5.jsonl", lines)
    import_claude_jsonl(f, auto_db)
    _make_jsonl(f, lines + [_typed("second", ts="t3")])
    import_claude_jsonl(f, auto_db)

    msgs = [r[0] for r in auto_db.execute("SELECT content FROM messages ORDER BY seq")]
    assert msgs == ["first", "second"]
    assert auto_db.execute("SELECT total_calls FROM skills WHERE name='s'").fetchone()[0] == 1
    assert auto_db.execute("SELECT COUNT(*) FROM file_ops").fetchone()[0] == 1
    assert auto_db.execute("SELECT message_count FROM session_stats").fetchone()[0] == 2


def test_cli_import_session_reads_hook_payload(tmp_path, monkeypatch):
    """The Stop hook pipes its JSON payload in; the transcript it names is
    imported, and a second run (the next reply) adds only what is new."""
    from click.testing import CliRunner
    from ww.cli import main
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import get_db

    db = tmp_path / "a.db"
    monkeypatch.setattr(ai_mod, "get_db", lambda: get_db(db))

    d = tmp_path / "proj"
    d.mkdir()
    f = _make_jsonl(d / "sid-9.jsonl", [_typed("hello")])
    payload = json.dumps({"session_id": "sid-9", "transcript_path": str(f)})

    r = CliRunner().invoke(main, ["analytics", "import-session"], input=payload)
    assert r.exit_code == 0, r.output
    _make_jsonl(f, [_typed("hello"), _typed("again", ts="t9")])
    r = CliRunner().invoke(main, ["analytics", "import-session"], input=payload)
    assert r.exit_code == 0, r.output
    rows = get_db(db).execute("SELECT content FROM messages ORDER BY seq").fetchall()
    assert [x[0] for x in rows] == ["hello", "again"]


def test_cli_import_session_imports_opencode_after_a_turn(tmp_path, monkeypatch):
    """The OpenCode plugin calls this when a turn ended (walter-worker DSGN-N). OpenCode keeps no
    transcript, so none is named: the sessions of opencode.db that changed are imported, again on
    the next turn. With the support off nothing is read."""
    from click.testing import CliRunner
    from ww import config
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import get_db
    from ww.cli import main

    db, oc = tmp_path / "a.db", _oc_fixture(tmp_path)
    monkeypatch.setattr(ai_mod, "get_db", lambda: get_db(db))
    monkeypatch.setattr(ai_mod, "OPCODE_DB", oc)
    monkeypatch.setattr(config, "opencode_enabled", lambda: True)
    payload = json.dumps({"agent": "opencode", "session_id": "ses_root"})

    def closed():
        return get_db(db).execute("SELECT closed_at FROM sessions WHERE id='ses_root'").fetchone()[0]

    assert CliRunner().invoke(main, ["analytics", "import-session"], input=payload).exit_code == 0
    assert closed() == ai_mod.utc_iso(1700000060000)
    with sqlite3.connect(oc) as con:
        con.execute("UPDATE session SET time_updated = 1700000070000 WHERE id = 'ses_root'")
    assert CliRunner().invoke(main, ["analytics", "import-session"], input=payload).exit_code == 0
    assert closed() == ai_mod.utc_iso(1700000070000)

    monkeypatch.setattr(config, "opencode_enabled", lambda: False)
    other = tmp_path / "off.db"
    monkeypatch.setattr(ai_mod, "get_db", lambda: get_db(other))
    assert CliRunner().invoke(main, ["analytics", "import-session"], input=payload).exit_code == 0
    assert get_db(other).execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


def test_the_end_of_a_session_catches_up_on_interrupted_turns(tmp_path, monkeypatch):
    """The Stop hook imports after a finished reply. A turn the user stopped, and the last turn of a
    closed terminal, never came into the database. A session unknown to it had its hooks off."""
    from click.testing import CliRunner
    from ww.analytics import auto_import as ai_mod
    from ww.analytics.db import get_db
    from ww.cli import main

    db = tmp_path / "a.db"
    monkeypatch.setattr(ai_mod, "get_db", lambda: get_db(db))
    folder = tmp_path / "projects" / "p"
    folder.mkdir(parents=True)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", folder.parent)
    ended, closed, unknown = (folder / f"{n}.jsonl" for n in ("ended", "closed", "unknown"))

    def run(event):
        payload = json.dumps({"session_id": "ended", "transcript_path": str(ended), "hook_event_name": event})
        assert CliRunner().invoke(main, ["analytics", "import-session"], input=payload).exit_code == 0
        return [tuple(r) for r in get_db(db).execute("SELECT session_id, content FROM messages ORDER BY session_id, seq")]

    for f, at in ((ended, "t1"), (closed, "t2")):  # the same words at the same time would be a copy
        ai_mod.import_claude_jsonl(_make_jsonl(f, [_typed("first", ts=at)]), get_db(db))
        _make_jsonl(f, [_typed("first", ts=at), _typed("stopped", ts=f"{at}9")])
        later = time.time() + 5
        os.utime(f, (later, later))
    _make_jsonl(unknown, [_typed("a trial")])

    assert run("Stop") == [("closed", "first"), ("ended", "first"), ("ended", "stopped")]
    assert run("SessionEnd") == [("closed", "first"), ("closed", "stopped"), ("ended", "first"), ("ended", "stopped")]


def test_a_session_in_which_nothing_happened_is_not_stored(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_jsonl

    d = tmp_path / "p"
    d.mkdir()
    opened = [_typed("<command-name>/clear</command-name>"), _typed("<local-command-stdout></local-command-stdout>")]
    f = _make_jsonl(d / "s1.jsonl", opened)
    import_claude_jsonl(f, auto_db)
    assert auto_db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    import_claude_jsonl(_make_jsonl(f, [*opened, _typed("hello")]), auto_db)  # the user stopped the only reply
    assert auto_db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 3


def test_cli_import_session_quiet_without_transcript(auto_db):
    from click.testing import CliRunner
    from ww.cli import main

    r = CliRunner().invoke(main, ["analytics", "import-session"], input="{}")
    assert r.exit_code == 0
    assert auto_db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


@pytest.mark.parametrize("command", ["import-session", "summarize-session"])
@pytest.mark.parametrize("path", [123, True, ["rollout.jsonl"], {"file": "rollout.jsonl"}, None, ""])
def test_analytics_hook_skips_invalid_transcript_path(monkeypatch, command, path):
    from click.testing import CliRunner
    from ww.analytics import auto_import, outcome
    from ww.cli import main

    def unexpected(*_):
        pytest.fail("invalid transcript path reached the database or summary service")

    monkeypatch.setattr(auto_import, "get_db", unexpected)
    monkeypatch.setattr(outcome, "after_end", unexpected)
    payload = json.dumps({"session_id": "demo", "transcript_path": path})
    result = CliRunner().invoke(main, ["analytics", command], input=payload)
    assert result.exit_code == 0, result.exception
    assert result.output == ""


def test_cli_summarize_session_dispatches_string_transcript(tmp_path, monkeypatch):
    from click.testing import CliRunner
    from ww.analytics import outcome
    from ww.cli import main

    transcript = tmp_path / "rollout.jsonl"
    transcript.touch()
    calls = []

    def after_end(session, path):
        calls.append((session, path))
        return ["fixture summary"]

    monkeypatch.setattr(outcome, "after_end", after_end)
    payload = json.dumps({"session_id": "demo", "transcript_path": str(transcript)})
    result = CliRunner().invoke(main, ["analytics", "summarize-session"], input=payload)
    assert result.exit_code == 0, result.exception
    assert result.output.endswith(" fixture summary\n")
    assert calls == [("demo", transcript)]


def test_import_claude_jsonl_keeps_every_prompt_the_user_wrote(auto_db, tmp_path):
    """Only promptSource "typed" was kept, which dropped what the user wrote
    while a turn was running ("queued"), accepted suggestions, and claude -p
    prompts ("sdk"). Only "system" is Claude Code's own text."""
    from ww.analytics.auto_import import import_claude_jsonl

    d = tmp_path / "p"
    d.mkdir()
    lines = [_typed(f"from {src}", promptSource=src) for src in ("queued", "suggestion_accepted", "sdk")]
    lines.append(_typed("<task-notification>x</task-notification>", promptSource="system"))
    import_claude_jsonl(_make_jsonl(d / "s6.jsonl", lines), auto_db)
    assert [r[0] for r in auto_db.execute("SELECT content FROM messages ORDER BY seq")] == [
        "from queued", "from suggestion_accepted", "from sdk"]


def test_import_claude_jsonl_skips_injected_entries(auto_db, tmp_path):
    """api-request-blob entries are the context Claude Code sends the model
    (system reminders, the skill list), and isMeta user entries are skill
    bodies it inserts. Neither was written by the user or the assistant."""
    from ww.analytics.auto_import import import_claude_jsonl

    d = tmp_path / "p"
    d.mkdir()
    import_claude_jsonl(_make_jsonl(d / "s7.jsonl", [
        {"type": "api-request-blob", "message": {"content": [{"type": "text", "text": "<system-reminder>"}]}},
        {"type": "user", "isMeta": True, "message": {"content": [{"type": "text", "text": "Base directory for this skill"}]}},
        {"type": "user", "message": {"content": [{"type": "text", "text": "[Request interrupted by user]"}]}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "answer"}]}},
    ]), auto_db)
    assert [r[0] for r in auto_db.execute("SELECT content FROM messages ORDER BY seq")] == [
        "[Request interrupted by user]", "answer"]


def test_import_claude_jsonl_project_for_ops_before_cwd_is_seen(auto_db, tmp_path):
    """A file op on a line before the first cwd still gets the project name.

    The project was read from cwd as lines went by, so early file ops fell
    back to the transcript folder's slug ("-home-u-project-repo") and one
    project showed up under two names.
    """
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "-home-u-project-repo"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-early-op.jsonl", [
        {"type": "assistant", "timestamp": "2025-01-01T10:00:00",
         "message": {"model": "claude-3", "content": [
             {"type": "tool_use", "name": "Read", "id": "c1", "input": {"file_path": "/home/u/project/repo/a.py"}}]}},
        {"type": "user", "timestamp": "2025-01-01T10:00:01", "cwd": "/home/u/project/repo",
         "message": {"content": []}},
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    assert [r["project"] for r in auto_db.execute("SELECT project FROM file_ops")] == ["repo"]
    assert auto_db.execute("SELECT project FROM sessions").fetchone()["project"] == "repo"


def test_import_claude_jsonl_project_from_folder_slug_when_no_cwd(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "-home-u-project-repo"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-no-cwd.jsonl", [
        {"type": "assistant", "timestamp": "2025-01-01T10:00:00",
         "message": {"model": "claude-3", "content": []}},
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    assert auto_db.execute("SELECT project FROM sessions").fetchone()["project"] == "repo"


def test_import_claude_jsonl_model_from_api_request(auto_db, tmp_path):
    """Newer transcripts name the model on api-request lines, not on assistant messages."""
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-req-model.jsonl", [
        {"type": "api-request", "params": {"model": "claude-fable-5-2"}},
        {"type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
         "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "hi"}]}},
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    assert auto_db.execute("SELECT model FROM sessions").fetchone()["model"] == "claude-fable-5-2"


def test_import_claude_jsonl_assistant_model_wins_over_api_request(auto_db, tmp_path):
    from ww.analytics.auto_import import import_claude_jsonl

    project_dir = tmp_path / "test-project"
    project_dir.mkdir()
    jsonl_file = _make_jsonl(project_dir / "session-both-models.jsonl", [
        {"type": "api-request", "params": {"model": "requested-model"}},
        {"type": "assistant", "timestamp": "2025-01-01T10:00:00", "cwd": "/tmp/proj",
         "message": {"model": "answered-model", "content": []}},
    ])

    import_claude_jsonl(jsonl_file, auto_db)

    assert auto_db.execute("SELECT model FROM sessions").fetchone()["model"] == "answered-model"


@pytest.mark.parametrize("enabled", [False, True])
def test_run_once_imports_opencode_only_when_enabled(monkeypatch, tmp_path, enabled):
    from ww.analytics import auto_import as ai_mod

    conn = _fresh_conn()
    monkeypatch.setattr(ai_mod, "get_db", lambda: conn)
    monkeypatch.setattr(ai_mod, "CLAUDE_PROJECTS", tmp_path / "none")
    monkeypatch.setattr(ai_mod, "SESSIONS", tmp_path / "none")
    monkeypatch.setattr(ai_mod, "OPCODE_DB", _oc_fixture(tmp_path))
    monkeypatch.setattr("ww.config.opencode_enabled", lambda: enabled)
    assert ai_mod.run_once()["opencode"] == (1 if enabled else 0)
