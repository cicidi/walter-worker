"""Active time leaves gaps over 30 minutes out on every way into the database, and old rows are put right once
(web-dashboard TST-HM; found on 2026-12-27: 105 hours for a session of 196 minutes)."""
from __future__ import annotations

import json

import pytest

from ww.analytics.db import get_db
from ww.analytics.import_data import import_session

ACROSS_DAYS = [("2026-12-01T10:00:00.000Z", "user"), ("2026-12-01T10:20:00.000Z", "assistant"),
               ("2026-12-05T10:00:00.000Z", "user"), ("2026-12-05T10:10:30.000Z", "assistant")]


@pytest.fixture
def path(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path / "a.db"


def _minutes(conn, sid="s1"):
    return conn.execute("SELECT duration_min FROM session_stats WHERE session_id = ?", (sid,)).fetchone()[0]


def test_a_session_from_the_hooks_files(path, tmp_path):
    folder = tmp_path / "s1"
    folder.mkdir()
    (folder / "session.yaml").write_text('session_id: "s1"\ncreated: "2026-12-01T10:00:00Z"\nclosed: "2026-12-05T10:10:30Z"\n')
    (folder / "messages.jsonl").write_text("\n".join(
        json.dumps({"seq": n, "type": kind, "content": "x", "ts": ts}) for n, (ts, kind) in enumerate(ACROSS_DAYS)))
    conn = get_db(path)
    import_session(folder, conn)
    assert _minutes(conn) == 30


def test_old_rows_are_put_right_once(path):
    conn = get_db(path)
    conn.executemany("INSERT INTO sessions (id, ide, created_at) VALUES (?, 'claude-code', '2026-12-01')", [("s1",), ("silent",), ("less",)])
    conn.executemany("INSERT INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, 'x', ?)",
                     [(sid, n, kind, ts) for sid in ("s1", "less") for n, (ts, kind) in enumerate(ACROSS_DAYS)])
    conn.executemany("INSERT INTO session_stats (session_id, duration_min, updated_at) VALUES (?, ?, 'then')",
                     [("s1", 5770), ("silent", 99), ("less", 12)])
    conn.execute("PRAGMA user_version = 0")
    conn.commit()
    conn.close()

    conn = get_db(path)
    assert (_minutes(conn), _minutes(conn, "silent"), _minutes(conn, "less")) == (30, 99, 12)
    assert conn.execute("SELECT DISTINCT updated_at FROM session_stats").fetchall()[0][0] == "then", "its transcript is still read again"
    conn.execute("UPDATE session_stats SET duration_min = 5770 WHERE session_id = 's1'")
    conn.commit()
    conn.close()
    assert _minutes(get_db(path)) == 5770, "only once"
