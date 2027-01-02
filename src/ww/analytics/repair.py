"""One-off repair of an analytics.db written by the old importers.

What it fixes, each found by comparing the database with its sources:

* Rows written by ``scripts/seed_dashboard.py`` (ids ``opencode-20…`` /
  ``claude-20…`` stamped ``+08:00``) and the knowledge cards derived from them,
  plus one test fixture card (``sess-auth-1``), sat among real sessions.
* Every OpenCode session existed twice: once from opencode.db (with no
  messages or tools) and once from the hooks under a generated id.
* Times were stored in three formats; projects and IDEs under two names each.
* session_stats disagreed with the rows it summarises.
* A session that goes on from another under a new id held the other's rows too.

Sessions whose transcript Claude Code has since deleted are kept: the database
is the only record left of them. The original file is copied aside first.
"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .. import places
from . import auto_import, copies, relations
from .db import _default_db_path, get_db
from .normalize import canonical_tool, project_from_cwd, project_from_slug, utc_iso

_CHILD_TABLES = ("messages", "tool_calls", "file_ops", "session_stats",
                 "session_summaries", "knowledge_sessions", "graph_queries", "replies")


def _delete_sessions(conn, ids: list[str]) -> None:
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        marks = ",".join("?" * len(chunk))
        for t in _CHILD_TABLES:
            conn.execute(f"DELETE FROM {t} WHERE session_id IN ({marks})", chunk)
        conn.execute(f"DELETE FROM session_relations WHERE session_id IN ({marks}) OR other_id IN ({marks})", chunk * 2)
        conn.execute(f"UPDATE knowledge SET session_id = NULL WHERE session_id IN ({marks})", chunk)
        conn.execute(f"DELETE FROM sessions WHERE id IN ({marks})", chunk)


def _opencode_hook_duplicates(conn) -> list[str]:
    """OpenCode sessions not from opencode.db that duplicate a session there.

    A start within two minutes only makes a candidate. It is removed only when
    other identity clues confirm the same session: the same project and
    working folder, and either a shared tool call, or at least two messages
    whose known roles and order match messages of the native session, while
    the candidate has no call absent from it. A missing message or role is an
    unknown role, never a guessed one, and is not evidence; the candidate is
    kept. Also removes those of an unnamed agent whose calls all stand in a
    session of opencode.db, for the hooks once wrote neither the agent nor a
    start."""
    if not auto_import.OPCODE_DB.exists():
        return []
    oc = sqlite3.connect(f"file:{auto_import.OPCODE_DB}?mode=ro", uri=True)
    native = []
    for nid, directory, created in oc.execute("SELECT id, directory, time_created FROM session"):
        calls = set()
        roles: dict[str, str] = {}
        times: dict[str, int] = {}
        for mid, msg_created, data in oc.execute(
                "SELECT id, time_created, data FROM message WHERE session_id = ?", (nid,)):
            try:
                d = json.loads(data) if data else {}
            except (TypeError, ValueError):
                d = {}
            role = d.get("role") if isinstance(d, dict) else None
            roles[mid] = role.strip() if isinstance(role, str) and role.strip() else None
            times[mid] = msg_created or 0
        texts: dict[str, list[str]] = {}
        for pid, mid, data in oc.execute(
                "SELECT id, message_id, data FROM part WHERE session_id = ? "
                "ORDER BY time_created, id", (nid,)):
            try:
                d = json.loads(data) if data else {}
            except (TypeError, ValueError):
                continue
            if not isinstance(d, dict):
                continue
            if d.get("type") == "tool":
                calls.add(d.get("callID") or pid)
            elif d.get("type") == "text":
                text = (d.get("text") or "").strip()
                if text and not d.get("synthetic"):
                    texts.setdefault(mid, []).append(text)
        messages = [(roles.get(mid), "\n".join(chunks))
                    for mid, chunks in sorted(texts.items(),
                                              key=lambda kv: (times.get(kv[0], 0), kv[0]))]
        native.append({
            "id": nid,
            "project": project_from_cwd(directory or ""),
            "cwd": (directory or "").rstrip("/"),
            "start": (created or 0) / 1000,
            "calls": calls,
            "messages": messages,
        })
    oc_ids = {n["id"] for n in native}
    oc.close()
    dups = []
    for sid, created, project, cwd in conn.execute(
            "SELECT id, created_at, project, cwd FROM sessions WHERE ide = 'opencode'"):
        if sid in oc_ids:
            continue
        iso = utc_iso(created)
        if not iso:
            continue
        t = datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()
        calls = {r[0] for r in conn.execute(
            "SELECT call_id FROM tool_calls WHERE session_id = ?", (sid,))}
        messages = [((typ or "").strip() or None, (content or "").strip())
                    for typ, content in conn.execute(
                        "SELECT type, content FROM messages WHERE session_id = ? ORDER BY seq", (sid,))
                    if (content or "").strip()]
        candidate_project = project_from_cwd(cwd) if cwd else (project or "")
        candidate_cwd = (cwd or "").rstrip("/")
        for n in native:
            if abs(n["start"] - t) >= 120:
                continue
            if candidate_project != n["project"] or candidate_cwd != n["cwd"]:
                continue
            if calls & n["calls"]:
                dups.append(sid)
                break
            if calls - n["calls"]:
                continue
            if len(messages) < 2 or any(role is None for role, _ in messages):
                continue
            remaining = iter(message for message in n["messages"] if message[0] is not None)
            if all(candidate in remaining for candidate in messages):
                dups.append(sid)
                break
    for (sid,) in conn.execute("""SELECT s.id FROM sessions s WHERE s.ide = '' AND EXISTS (SELECT 1 FROM tool_calls WHERE session_id = s.id)
            AND NOT EXISTS (SELECT 1 FROM tool_calls t WHERE t.session_id = s.id AND NOT EXISTS (
                SELECT 1 FROM tool_calls o JOIN sessions so ON so.id = o.session_id
                WHERE o.call_id = t.call_id AND so.ide = 'opencode' AND so.id IN (SELECT value FROM json_each(?))))""",
                             (json.dumps(sorted(oc_ids)),)):
        dups.append(sid)
    return dups


def repair(db_path: str | Path | None = None, verbose: bool = True) -> dict:
    path = Path(db_path) if db_path else _default_db_path()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.bak-{stamp}")
    conn = get_db(path)
    # The backup API, not a file copy: the database runs in WAL mode and a copy
    # of the main file alone misses whatever is still in the -wal file.
    with sqlite3.connect(backup) as dst:
        conn.backup(dst)
    report: dict = {"backup": str(backup)}

    seed = [r[0] for r in conn.execute(
        "SELECT id FROM sessions WHERE (id GLOB 'opencode-20*' OR id GLOB 'claude-20*') "
        "AND created_at LIKE '%+08:00'")]
    fake_cards = [r[0] for r in conn.execute(
        "SELECT id FROM knowledge WHERE session_id IN ({}) OR session_id = 'sess-auth-1'".format(
            ",".join("?" * len(seed)) or "''"), seed)]
    for kid in fake_cards:
        conn.execute("DELETE FROM knowledge_sessions WHERE knowledge_id = ?", (kid,))
        conn.execute("DELETE FROM knowledge WHERE id = ?", (kid,))
    dups = _opencode_hook_duplicates(conn)
    # Sub-agent sessions are folded into their root by import_opencode now;
    # left as rows of their own they count twice.
    subagents = []
    if auto_import.OPCODE_DB.exists():
        oc = sqlite3.connect(f"file:{auto_import.OPCODE_DB}?mode=ro", uri=True)
        child_ids = {r[0] for r in oc.execute("SELECT id FROM session WHERE parent_id IS NOT NULL")}
        oc.close()
        subagents = [r[0] for r in conn.execute("SELECT id FROM sessions WHERE ide = 'opencode'")
                     if r[0] in child_ids]
    _delete_sessions(conn, seed + dups + subagents)
    report.update(seed_sessions=len(seed), fake_knowledge=len(fake_cards),
                  opencode_duplicates=len(dups), opencode_subagents=len(subagents))

    # Normalize what no source can re-import any more.
    for sid, ide, project, cwd, created, closed in conn.execute(
            "SELECT id, ide, project, cwd, created_at, closed_at FROM sessions").fetchall():
        proj = project_from_cwd(cwd) if cwd else project_from_slug(project or "")
        conn.execute(
            "UPDATE sessions SET ide = ?, project = ?, created_at = ?, closed_at = ? WHERE id = ?",
            ("claude-code" if ide == "claude" else ide, proj or None,
             utc_iso(created), utc_iso(closed), sid))
    # File ops written before their session's cwd was known carry the
    # transcript-folder slug. Give them their session's project, or the name
    # the slug stands for when the session has none.
    conn.execute("""UPDATE file_ops SET project = (SELECT s.project FROM sessions s WHERE s.id = file_ops.session_id)
                    WHERE project LIKE '-%' AND EXISTS (SELECT 1 FROM sessions s
                        WHERE s.id = file_ops.session_id AND COALESCE(s.project, '') != '')""")
    for (slug,) in conn.execute("SELECT DISTINCT project FROM file_ops WHERE project LIKE '-%'").fetchall():
        conn.execute("UPDATE file_ops SET project = ? WHERE project = ?", (project_from_slug(slug), slug))
    for table in ("messages", "tool_calls", "file_ops"):
        rows = conn.execute(f"SELECT id, ts FROM {table} WHERE ts IS NOT NULL AND ts != '' "
                            f"AND ts NOT GLOB '????-??-??T??:??:??.???Z'").fetchall()
        conn.executemany(f"UPDATE {table} SET ts = ? WHERE id = ?", [(utc_iso(t), i) for i, t in rows])
    for tool in [r[0] for r in conn.execute("SELECT DISTINCT tool FROM tool_calls")]:
        if canonical_tool(tool) != tool:
            conn.execute("UPDATE tool_calls SET tool = ? WHERE tool = ?", (canonical_tool(tool), tool))
    conn.commit()
    conn.close()

    # run_once opens the default database; point it at the one being repaired.
    both = places.both_names({"WW_ANALYTICS_DB": str(path)})
    previous = {name: os.environ.get(name) for name in both}
    os.environ.update(both)
    try:
        report["reimport"] = auto_import.run_once(force=True)
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    conn = get_db(path)
    for sid, origins in copies.remove_stored(conn).items():
        auto_import.stats_from_rows(conn, sid, origins, imported=False)
    # Stats from the rows themselves, for sessions no importer touched.
    for (sid,) in conn.execute("SELECT id FROM sessions").fetchall():
        row = conn.execute("SELECT read_count, write_count, bash_count, duration_min, tokens_input, "
                           "tokens_output, tokens_reasoning, tokens_cache_read, tokens_cache_write, cost "
                           "FROM session_stats WHERE session_id = ?", (sid,)).fetchone()
        r = tuple(row) if row else (0,) * 10
        created, closed = conn.execute(
            "SELECT created_at, closed_at FROM sessions WHERE id = ?", (sid,)).fetchone()
        dur = r[3] if r[3] is not None else auto_import.minutes_between(created or "", closed or "")
        updated = conn.execute("SELECT updated_at FROM session_stats WHERE session_id = ?", (sid,)).fetchone()
        auto_import._write_stats(conn, sid, r[0] or 0, r[1] or 0, r[2] or 0, dur,
                                 tokens=tuple(x or 0 for x in r[4:9]), cost=r[9] or 0)
        if updated:
            conn.execute("UPDATE session_stats SET updated_at = ? WHERE session_id = ?", (updated[0], sid))

    # Skills from the calls actually stored: the old totals mixed in seed data.
    conn.execute("DELETE FROM skills")
    conn.execute(
        """INSERT INTO skills (name, total_calls, first_invoked, last_invoked)
           SELECT COALESCE(json_extract(args,'$.skill'), json_extract(args,'$.name')) AS n,
                  COUNT(*), MIN(ts), MAX(ts)
           FROM tool_calls WHERE tool = 'Skill' AND json_valid(args) AND n IS NOT NULL AND n != ''
           GROUP BY n""")
    for (sid,) in conn.execute("SELECT id FROM sessions").fetchall():
        relations.update(conn, sid)
    conn.commit()
    report["sessions"] = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    conn.close()
    if verbose:
        for k, v in report.items():
            print(f"  {k}: {v}")
    return report
