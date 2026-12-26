"""What a session holds of the one it goes on from (web-dashboard DSGN-CO, PRD-FG).

When Claude Code goes on with a session under a new id, it writes the old lines
into the new transcript, with their ids and times. Newer versions name the other
session in a line of the type "derived-from" with the word "fork"; otherwise the
session with the earlier start is the original. The copy often starts with the
very first line and so has the same start; then the session that was stored
first keeps the rows, because the hook had stored it before the copy was made.
"""
from __future__ import annotations

import json
import sqlite3

#: What makes two rows the same one; a row is looked up by the first column. The id of a call alone does not
#: tell: some models number their calls anew in each session ("Bash_64").
SAME = {"tool_calls": ("call_id", "ts"), "replies": ("reply_id", "ts"), "messages": ("ts", "type", "content")}

Keys = dict[str, set[tuple]]  # table → rows, each as the values of its SAME columns


def named(line: dict) -> set[str]:
    """The sessions that a line "derived-from" says this one was forked from."""
    return {s["id"] for s in line.get("sessions") or [] if isinstance(s, dict) and s.get("via") == "fork" and s.get("id")}


def _drop(conn: sqlite3.Connection, table: str, sid: str, keys) -> None:
    conn.executemany(f"DELETE FROM {table} WHERE session_id = ? AND " + " AND ".join(f"{c} = ?" for c in SAME[table]),
                     [(sid, *key) for key in keys])
    if table == "tool_calls":
        conn.executemany("DELETE FROM file_ops WHERE session_id = ? AND call_id = ?", [(sid, key[0]) for key in keys])


def settle(conn: sqlite3.Connection, sid: str, start: str, forked_from: set[str], rows: Keys) -> tuple[Keys, set[str], set[str]]:
    """Decide for the rows of a session about to be stored which are its own.

    Gives the rows it only holds as copies, the sessions that have the originals,
    and the sessions whose copies of its rows were deleted here. Rows stored for
    it earlier stay: `coworker analytics repair` corrects those.
    """
    held: dict[tuple, set[str]] = {}
    for table, columns in SAME.items():
        for other, *key in conn.execute(
                f"SELECT session_id, {', '.join(columns)} FROM {table} WHERE {columns[0]} IN (SELECT value FROM json_each(?))",
                (json.dumps(list({key[0] for key in rows[table]})),)):
            if tuple(key) in rows[table]:
                held.setdefault((table, tuple(key)), set()).add(other)
    others = {other for holders in held.values() for other in holders} - {sid}
    later = set()  # those that go on from this one
    for other in others:
        began, names = conn.execute("SELECT created_at, forked_from FROM sessions WHERE id = ?", (other,)).fetchone()
        if sid in json.loads(names or "[]") or (other not in forked_from and start and start < began):
            later.add(other)

    copied: Keys = {table: set() for table in SAME}
    taken: dict[tuple[str, str], list[tuple]] = {}
    origins: set[str] = set()
    for (table, key), holders in held.items():
        for other in holders & later:
            taken.setdefault((table, other), []).append(key)
        if sid not in holders and (first := holders - later):
            copied[table].add(key)
            origins |= first
    for (table, other), keys in taken.items():
        _drop(conn, table, other, keys)
    return copied, origins, {other for _, other in taken}


def begin_with_own(conn: sqlite3.Connection, sid: str) -> None:
    """A session that holds copies starts with its own first line, not with the time it copied."""
    conn.execute("""UPDATE sessions SET created_at = COALESCE((SELECT MIN(ts) FROM (
                        SELECT ts FROM messages WHERE session_id = ?1 UNION ALL SELECT ts FROM tool_calls WHERE session_id = ?1
                        UNION ALL SELECT ts FROM replies WHERE session_id = ?1) WHERE ts != ''),
                    NULLIF(closed_at, ''), created_at) WHERE id = ?1""", (sid,))


def remove_stored(conn: sqlite3.Connection) -> dict[str, set[str]]:
    """Delete every stored copy. Gives each session that lost rows, with the sessions that have the originals.

    Of two with the same start and no fork named, the one that ended first is the original: the work went on in the other.
    """
    about = {sid: (created or "~", closed or "~", set(json.loads(names or "[]"))) for sid, created, closed, names in
             conn.execute("SELECT id, created_at, closed_at, forked_from FROM sessions WHERE ide = 'claude-code'")}
    lost: dict[str, set[str]] = {}
    for table, columns in SAME.items():
        same = ", ".join(columns)
        for *key, ids in conn.execute(f"SELECT {same}, json_group_array(DISTINCT session_id) FROM {table} WHERE ts != '' "
                                      f"GROUP BY {same} HAVING COUNT(DISTINCT session_id) > 1").fetchall():
            holders = {sid for sid in json.loads(ids) if sid in about}
            if len(holders) < 2:
                continue
            unforked = [sid for sid in holders if not about[sid][2] & holders]
            original = min(unforked or holders, key=lambda sid: (*about[sid][:2], sid))
            for sid in holders - {original}:
                _drop(conn, table, sid, [key])
                lost.setdefault(sid, set()).add(original)
    for sid in lost:
        begin_with_own(conn, sid)
    return lost
