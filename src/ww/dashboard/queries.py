from __future__ import annotations
from datetime import datetime

from ..analytics.db import get_db
from ..analytics.prompts import PROMPT_SQL, PROMPT_TEXT, without_paste_marks

# Re-exported for app.py, which routes these through queries.<name>:
#   /api/evolution/*        -> query_evolution_*
#
# They are unused *within this file*, so an unused-import sweep deletes them and
# every one of those endpoints starts returning 500. That is exactly what
# happened in cdd0636 - nine routes broke and nothing noticed for two commits,
# because the only endpoint test lists seven routes by hand. The noqa marks
# these as deliberate re-exports.
from .queries_evolution import (  # noqa: F401
    _get_db_conn,
    query_evolution_overview,
    query_evolution_pending,
    query_evolution_skills,
)


def query_session_detail(session_id: str):
    conn = get_db()
    session = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    msgs = conn.execute("SELECT * FROM messages WHERE session_id = ? ORDER BY seq", (session_id,)).fetchall()
    tools = conn.execute(
        "SELECT * FROM tool_calls WHERE session_id = ? ORDER BY COALESCE(seq_before, seq_after)",
        (session_id,),
    ).fetchall()
    files = conn.execute("SELECT * FROM file_ops WHERE session_id = ? ORDER BY seq", (session_id,)).fetchall()
    summary = conn.execute("SELECT * FROM session_summaries WHERE session_id = ?", (session_id,)).fetchone()
    stats = conn.execute("SELECT * FROM session_stats WHERE session_id = ?", (session_id,)).fetchone()
    conn.close()
    return {
        "session": dict(session) if session else None,
        "messages": [dict(m) for m in msgs],
        "tool_calls": [dict(t) for t in tools],
        "file_ops": [dict(f) for f in files],
        "summary": dict(summary) if summary else None,
        "stats": dict(stats) if stats else None,
    }


def query_session_timeline(session_id: str):
    """Unified chronological timeline: messages + tool_calls + file_ops interleaved.

    `prompt` holds the user's own words, and is None for every other event. A
    prompt has `seconds`: the time until the last event before the next one."""
    conn = get_db()
    rows = conn.execute(
        f"""SELECT ts, 'message' as kind, seq, type as subtype, content as detail, NULL as tool, 0 as sub_agent,
                  CASE WHEN {PROMPT_SQL} THEN {PROMPT_TEXT} END as prompt
           FROM messages m WHERE session_id = ?
           UNION ALL
           SELECT ts, 'tool_call' as kind,
                  COALESCE(seq_before, seq_after) as seq, tool as subtype,
                  COALESCE(args, '') as detail, tool, parent_call_id IS NOT NULL as sub_agent, NULL as prompt
           FROM tool_calls WHERE session_id = ?
           UNION ALL
           SELECT ts, 'file_op' as kind,
                  seq, op as subtype,
                  path as detail, NULL as tool, 0 as sub_agent, NULL as prompt
           FROM file_ops WHERE session_id = ?
           ORDER BY ts, seq""",
        (session_id, session_id, session_id),
    ).fetchall()
    conn.close()
    out = [{**dict(r), "prompt": without_paste_marks(r["prompt"])} for r in rows]
    turn, last = None, None  # how long each prompt was worked on; gaps over 30 minutes are idle time
    for r in out:
        at = datetime.fromisoformat(r["ts"].replace("Z", "+00:00")) if r["ts"] else None
        gap = (at - last).total_seconds() if at and last and (at.tzinfo is None) == (last.tzinfo is None) else 0
        if r["prompt"]:
            r["seconds"], turn = 0, r
        elif turn and 0 < gap <= 1800:
            turn["seconds"] += gap
        last = at or last
    return out


def query_session_messages(session_id: str):
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY seq", (session_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
