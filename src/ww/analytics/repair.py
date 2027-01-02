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
import tempfile
from contextlib import closing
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


_CALL_TOLERANCE_S = 5.0


def _epoch(ts) -> float | None:
    iso = utc_iso(ts)
    if not iso:
        return None
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def _args(raw):
    """Call arguments; an empty object stays empty, missing or blank is None."""
    if isinstance(raw, str):
        if not raw.strip():
            return None
        try:
            raw = json.loads(raw)
        except (TypeError, ValueError):
            return raw or None
    if raw is None:
        return None
    if isinstance(raw, (dict, list)):
        return raw
    return raw or None


def _is_empty_args(args) -> bool:
    return isinstance(args, (dict, list)) and not args


def _json_equal(a, b) -> bool:
    """Equality of two JSON values, keeping booleans apart from numbers."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_json_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_json_equal(x, y) for x, y in zip(a, b))
    return a == b


def _call_match(candidate: dict, native_call: dict) -> str | None:
    """How a candidate call matches a native call: 'full', 'empty', or None.

    Both sides must hold the time of the call, its tool name and its arguments,
    and all three must agree. A missing tool, time or argument is not evidence.
    An empty input ``{}`` is what the hook importer stores as NULL, so such a
    call neither proves nor contradicts when id, time and tool agree; another
    call of the same session must match in full for the session to go.
    """
    if candidate["ts"] is None or native_call["ts"] is None:
        return None
    if abs(candidate["ts"] - native_call["ts"]) > _CALL_TOLERANCE_S:
        return None
    if not candidate["tool"] or not native_call["tool"]:
        return None
    if canonical_tool(candidate["tool"]) != canonical_tool(native_call["tool"]):
        return None
    candidate_args, native_args = candidate["args"], native_call["args"]
    if native_args is None:
        return None
    if _is_empty_args(native_args):
        return "empty" if candidate_args is None or _is_empty_args(candidate_args) else None
    if candidate_args is None or _is_empty_args(candidate_args):
        return None
    return "full" if _json_equal(candidate_args, native_args) else None


def _opencode_hook_duplicates(conn) -> list[str]:
    """OpenCode sessions not from opencode.db that duplicate a session there.

    A start within two minutes only makes a candidate (an unnamed session with
    no start can still match when its folder or project agrees). It is removed
    only when one native session, with its sub-agents folded in as the importer
    does, is stored in the analytics database with the matched tool calls and
    identity evidence confirms the same session: the same project and working
    folder when both are known (an empty one is unknown, not a contradiction),
    and every tool call of the candidate is a call of that one native session
    with the same id, a time within a few seconds, and the tool and arguments
    where both sides hold them. One equal id, a call with a missing tool or
    arguments, a call with an empty id, calls split across two native families,
    and messages (even identical ones in the same roles and order) identify
    nothing. An empty argument object on the native side and no arguments on
    the hook side neither prove nor contradict while another call matches in
    full. Only real callIDs from opencode.db count: the importer's fallback to
    a part row id identifies no call."""
    if not auto_import.OPCODE_DB.exists():
        return []
    oc = sqlite3.connect(f"file:{auto_import.OPCODE_DB}?mode=ro", uri=True)
    rows = oc.execute("SELECT id, parent_id, directory, time_created FROM session").fetchall()
    parent_of = {nid: parent for nid, parent, _, _ in rows}
    info = {nid: (directory or "", created or 0) for nid, _parent, directory, created in rows}

    def root_of(nid):
        seen = set()
        while parent_of.get(nid) in parent_of and nid not in seen:
            seen.add(nid)
            nid = parent_of[nid]
        return nid

    def session_calls(nid):
        calls = {}
        for ts_ms, data in oc.execute(
                "SELECT time_created, data FROM part WHERE session_id = ?", (nid,)):
            try:
                d = json.loads(data) if data else {}
            except (TypeError, ValueError):
                continue
            if not isinstance(d, dict) or d.get("type") != "tool":
                continue
            call_id = d.get("callID")
            if not (isinstance(call_id, str) and call_id):
                continue
            st = d.get("state") if isinstance(d.get("state"), dict) else {}
            calls.setdefault(call_id, []).append({
                "ts": (ts_ms or 0) / 1000 if ts_ms else None,
                "tool": d.get("tool") if isinstance(d.get("tool"), str) else "",
                "args": _args(st.get("input")) if isinstance(st.get("input"), (dict, list)) else None,
            })
        return calls

    families = {}
    for nid, _parent, _directory, _created in rows:
        root = root_of(nid)
        if root not in families:
            directory, created = info[root]
            families[root] = {
                "id": root,
                "project": project_from_cwd(directory),
                "cwd": directory.rstrip("/"),
                "start": created / 1000,
                "calls": {},
            }
        for call_id, call_list in session_calls(nid).items():
            families[root]["calls"].setdefault(call_id, []).extend(call_list)
    oc_ids = {nid for nid, *_ in rows}
    oc.close()

    stored = {r[0] for r in conn.execute("SELECT id FROM sessions WHERE ide = 'opencode'")}
    stored_calls = {}
    for sid, call_id, tool, args, ts in conn.execute(
            "SELECT t.session_id, t.call_id, t.tool, t.args, t.ts FROM tool_calls t "
            "JOIN sessions s ON s.id = t.session_id WHERE s.ide = 'opencode'"):
        if isinstance(call_id, str) and call_id:
            stored_calls.setdefault(sid, {}).setdefault(call_id, []).append({
                "ts": _epoch(ts),
                "tool": tool if isinstance(tool, str) else "",
                "args": _args(args),
            })

    def candidate_calls(sid):
        calls = {}
        invalid = False
        for call_id, tool, args, ts in conn.execute(
                "SELECT call_id, tool, args, ts FROM tool_calls WHERE session_id = ?", (sid,)):
            if not (isinstance(call_id, str) and call_id):
                invalid = True
                continue
            calls.setdefault(call_id, []).append({
                "ts": _epoch(ts),
                "tool": tool if isinstance(tool, str) else "",
                "args": _args(args),
            })
        return calls, invalid

    def calls_fit(calls, native_calls) -> bool:
        if not calls:
            return False
        full = False
        for call_id, call_list in calls.items():
            options = native_calls.get(call_id)
            if not options:
                return False
            for call in call_list:
                results = [_call_match(call, native) for native in options]
                if "full" in results:
                    full = True
                elif not any(results):
                    return False
        return full

    def stored_holds(target: dict, calls) -> bool:
        if not calls:
            return False
        for call_id, call_list in calls.items():
            options = target.get(call_id)
            if not options:
                return False
            for call in call_list:
                if not any(_call_match(call, stored_call) for stored_call in options):
                    return False
        return True

    def folder_agrees(candidate_project, candidate_cwd, native) -> bool:
        if candidate_cwd and native["cwd"] and candidate_cwd != native["cwd"]:
            return False
        if candidate_project and native["project"] and candidate_project != native["project"]:
            return False
        return True

    dups = []
    for sid, ide, created, project, cwd in conn.execute(
            "SELECT id, ide, created_at, project, cwd FROM sessions WHERE ide IN ('opencode', '')"):
        if sid in oc_ids:
            continue
        t = _epoch(created) if created else None
        if ide == "opencode" and t is None:
            continue
        calls, invalid = candidate_calls(sid)
        if invalid or not calls:
            continue
        candidate_project = project_from_cwd(cwd) if cwd else (project or "")
        candidate_cwd = (cwd or "").rstrip("/")
        for native in families.values():
            if native["id"] not in stored:
                continue
            if t is not None and abs(native["start"] - t) >= 120:
                continue
            if not folder_agrees(candidate_project, candidate_cwd, native):
                continue
            if not calls_fit(calls, native["calls"]):
                continue
            if not stored_holds(stored_calls.get(native["id"], {}), calls):
                continue
            dups.append(sid)
            break
    return dups


def _backup_database(conn: sqlite3.Connection, path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.bak-{stamp}-")
    os.close(fd)
    backup = Path(name)
    # The backup API, not a file copy: the database runs in WAL mode and a copy
    # of the main file alone misses whatever is still in the -wal file.
    try:
        with closing(sqlite3.connect(backup)) as dst:
            conn.backup(dst)
    except BaseException:
        backup.unlink(missing_ok=True)
        raise
    return backup


def repair(db_path: str | Path | None = None, verbose: bool = True) -> dict:
    path = Path(db_path) if db_path else _default_db_path()
    conn = get_db(path)
    try:
        backup = _backup_database(conn, path)
    except BaseException:
        conn.close()
        raise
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
    later = _opencode_hook_duplicates(conn)
    if later:
        _delete_sessions(conn, later)
        conn.commit()
        report["opencode_duplicates"] += len(later)
    for sid, origins in copies.remove_stored(conn).items():
        auto_import.stats_from_rows(conn, sid, origins, imported=False)
    # Stats from the rows themselves, for sessions no importer touched.
    for (sid,) in conn.execute("SELECT id FROM sessions").fetchall():
        row = conn.execute("SELECT read_count, write_count, bash_count, duration_min, tokens_input, "
                           "tokens_output, tokens_reasoning, tokens_cache_read, tokens_cache_write, cost "
                           "FROM session_stats WHERE session_id = ?", (sid,)).fetchone()
        r = tuple(row) if row else (None,) * 10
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
