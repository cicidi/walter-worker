from __future__ import annotations
from datetime import datetime
from pathlib import Path

from ..analytics.db import get_db
from ..analytics.prompts import PROMPT_SQL, PROMPT_TEXT, without_paste_marks

# Re-exported for app.py, which routes these through queries.<name>:
#   /api/evolution/*        -> query_evolution_*
#   /api/cost-analytics     -> query_cost_analytics
#   /api/models             -> query_models
#   /api/model-usage        -> query_model_usage
#   /api/efficiency         -> query_efficiency_insights
#   /api/data-quality       -> query_data_quality
#
# They are unused *within this file*, so an unused-import sweep deletes them and
# every one of those endpoints starts returning 500. That is exactly what
# happened in cdd0636 - nine routes broke and nothing noticed for two commits,
# because the only endpoint test lists seven routes by hand. The noqa marks
# these as deliberate re-exports.
from .queries_evolution import (  # noqa: F401
    _get_db_conn,
    query_evolution_experiences,
    query_evolution_overview,
    query_evolution_pending,
    query_evolution_skills,
)
from .queries_analytics import (  # noqa: F401
    query_cost_analytics,
    query_data_quality,
    query_efficiency_insights,
    query_model_usage,
    query_models,
)


def query_sessions(limit: int = 50):
    conn = get_db()
    rows = conn.execute(
        """SELECT s.*, ss.message_count, ss.tool_count, ss.skill_count, ss.duration_min
           FROM sessions s LEFT JOIN session_stats ss ON s.id = ss.session_id
           ORDER BY s.created_at DESC LIMIT ?""",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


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


def query_skills():
    conn = get_db()
    rows = conn.execute("SELECT * FROM skills ORDER BY total_calls DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_tools():
    conn = get_db()
    rows = conn.execute(
        """SELECT tool, tool_type, server_name, COUNT(*) as calls,
                  ROUND(AVG(duration_ms), 1) as avg_ms, MAX(duration_ms) as max_ms,
                  COUNT(duration_ms) as timed
           FROM tool_calls GROUP BY tool, tool_type ORDER BY calls DESC"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_files(project: str | None = None, file_type: str | None = None, limit: int = 500):
    conn = get_db()
    params = []
    sql = "SELECT f.* FROM file_ops f WHERE 1=1"
    if project:
        sql += " AND f.project = ?"
        params.append(project)
    if file_type:
        sql += " AND f.file_type = ?"
        params.append(file_type)
    sql += " ORDER BY f.ts DESC LIMIT ?"
    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_knowledge():
    conn = get_db()
    rows = conn.execute(
        """SELECT k.*, (SELECT COUNT(*) FROM knowledge_sessions ks WHERE ks.knowledge_id = k.id)
                  AS session_count
           FROM knowledge k ORDER BY generated_at DESC"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_features():
    conn = get_db()
    rows = conn.execute(
        """SELECT s.feature, s.project, COUNT(DISTINCT s.id) as session_count,
                  COUNT(DISTINCT t.call_id) as tool_count
           FROM sessions s LEFT JOIN tool_calls t ON s.id = t.session_id
           WHERE s.feature IS NOT NULL AND s.feature != ''
           GROUP BY s.feature ORDER BY session_count DESC"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


_UTC_NOW_MINUS_30M = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-30 minutes')"


def _daily_counts(conn, days: int) -> list[dict]:
    """Sessions per local calendar day for the last `days` days, newest first,
    zero-filled. The old query took the last N days *that had sessions*, so a
    "14 day" chart spanned seven weeks, and it bucketed by the UTC date."""
    rows = conn.execute(
        """WITH RECURSIVE d(day, n) AS (
               SELECT date('now', 'localtime'), 1
               UNION ALL SELECT date(day, '-1 day'), n + 1 FROM d WHERE n < ?)
           SELECT d.day, COUNT(s.id) AS c
           FROM d LEFT JOIN sessions s
             ON s.created_at != '' AND date(s.created_at, 'localtime') = d.day
           GROUP BY d.day ORDER BY d.day DESC""",
        (max(1, min(int(days), 3650)),),
    ).fetchall()
    return [dict(r) for r in rows]


def query_overview():
    conn = get_db()
    total_sessions = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    total_messages = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    total_tools = conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0]
    total_skills = conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0]
    total_knowledge = conn.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0]
    # Active = activity in the last 30 minutes. closed_at holds the last event
    # time; "closed_at is empty" counted every session the importer never
    # closed — 644 of 785.
    active = conn.execute(
        "SELECT COUNT(*) FROM sessions WHERE closed_at >= " + _UTC_NOW_MINUS_30M
    ).fetchone()[0]

    # The stats join is what the table's Msgs/Tools/Dur columns read; without
    # it every recent session showed 0.
    recent = conn.execute(
        """SELECT s.*, ss.message_count, ss.tool_count, ss.duration_min
           FROM sessions s LEFT JOIN session_stats ss ON s.id = ss.session_id
           ORDER BY s.created_at DESC LIMIT 10"""
    ).fetchall()

    tool_dist = conn.execute(
        "SELECT tool, COUNT(*) as c FROM tool_calls GROUP BY tool ORDER BY c DESC LIMIT 10"
    ).fetchall()

    daily = _daily_counts(conn, 14)

    conn.close()
    return {
        "total_sessions": total_sessions,
        "total_messages": total_messages,
        "total_tools": total_tools,
        "total_skills": total_skills,
        "total_knowledge": total_knowledge,
        "active_sessions": active,
        "recent_sessions": [dict(r) for r in recent],
        "tool_distribution": [dict(r) for r in tool_dist],
        "daily_sessions": daily,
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


def query_skill_sessions():
    """Which skills were used in which sessions."""
    conn = get_db()
    rows = conn.execute(
        """SELECT tc.session_id, tc.tool as skill_name, COUNT(*) as invocations,
                  s.project, s.created_at
           FROM tool_calls tc
           JOIN sessions s ON tc.session_id = s.id
           WHERE tc.tool = 'Skill'
           GROUP BY tc.session_id, tc.tool
           ORDER BY s.created_at DESC
           LIMIT 200"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_file_stats():
    """Top files touched across all sessions, with read/write breakdown."""
    conn = get_db()
    rows = conn.execute(
        """SELECT path as file_path, op as op_type, COUNT(*) as ops, s.project
           FROM file_ops f
           LEFT JOIN sessions s ON f.session_id = s.id
           GROUP BY path, op
           ORDER BY ops DESC
           LIMIT 200"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_top_files(limit: int = 50):
    """Files ranked by total touches."""
    conn = get_db()
    rows = conn.execute(
        """SELECT path as file_path, COUNT(*) as total_ops,
                  SUM(CASE WHEN op = 'read' THEN 1 ELSE 0 END) as reads,
                  SUM(CASE WHEN op IN ('write','edit') THEN 1 ELSE 0 END) as writes,
                  GROUP_CONCAT(DISTINCT s.project) as projects
           FROM file_ops f
           LEFT JOIN sessions s ON f.session_id = s.id
           GROUP BY path
           ORDER BY total_ops DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Enhanced monitoring queries
# ---------------------------------------------------------------------------


def query_file_hotspots(limit: int = 30):
    """Most frequently modified files with churn metrics."""
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            """SELECT path, file_type, COUNT(*) as total_ops,
                      SUM(CASE WHEN op='write' THEN 1 ELSE 0 END) as writes,
                      SUM(CASE WHEN op='edit' THEN 1 ELSE 0 END) as edits,
                      SUM(CASE WHEN op IN ('read','glob') THEN 1 ELSE 0 END) as reads,
                      SUM(CASE WHEN op NOT IN ('read','write','edit','glob') THEN 1 ELSE 0 END) as deletes,
                      GROUP_CONCAT(DISTINCT project) as project_list,
                      COUNT(DISTINCT session_id) as sessions_touched,
                      COUNT(DISTINCT project) as projects,
                      MAX(ts) as last_touched
               FROM file_ops
               GROUP BY path
               ORDER BY total_ops DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_activity_timeline(hours: int = 24):
    """Hourly activity breakdown."""
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            """SELECT strftime('%Y-%m-%dT%H', ts, 'localtime') as hour,
                      COUNT(*) as tool_calls,
                      COUNT(DISTINCT session_id) as active_sessions
               FROM tool_calls
               WHERE ts >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ? || ' hours')
               GROUP BY hour
               ORDER BY hour DESC""",
            (f"-{hours}",),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_error_patterns():
    """Error patterns across tools and sessions."""
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            """SELECT tc.tool, tc.server_name,
                      COUNT(*) as error_count,
                      COUNT(DISTINCT tc.session_id) as sessions_affected,
                      GROUP_CONCAT(DISTINCT substr(tc.result, 1, 120)) as sample_errors
               FROM tool_calls tc
               WHERE tc.is_error = 1
               GROUP BY tc.tool, tc.server_name
               ORDER BY error_count DESC
               LIMIT 50"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_unknown_error_status() -> int:
    """Tool calls imported before the error flag was read."""
    conn = _get_db_conn()
    try:
        return conn.execute("SELECT COUNT(*) FROM tool_calls WHERE is_error IS NULL").fetchone()[0]
    finally:
        conn.close()


def query_memory_stats():
    """Memory platform health."""
    conn = _get_db_conn()
    try:
        skills_count = conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0]
        knowledge_count = conn.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0]
        summaries_count = conn.execute(
            "SELECT COUNT(*) FROM session_summaries"
        ).fetchone()[0]
        summary_coverage = conn.execute(
            """SELECT ROUND(100.0 * (SELECT COUNT(*) FROM session_summaries) /
                      MAX((SELECT COUNT(*) FROM sessions), 1), 1)"""
        ).fetchone()[0]
        return {
            "skills_count": skills_count,
            "knowledge_count": knowledge_count,
            "summaries_count": summaries_count,
            "summary_coverage_pct": summary_coverage,
        }
    finally:
        conn.close()


def query_session_errors(limit: int = 20):
    """Recent sessions with tool errors."""
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            """SELECT s.id, s.ide, s.project, s.feature, s.created_at,
                      COUNT(tc.id) as error_count,
                      GROUP_CONCAT(DISTINCT tc.tool) as failing_tools
               FROM sessions s
               JOIN tool_calls tc ON s.id = tc.session_id
               WHERE tc.is_error = 1
               GROUP BY s.id
               ORDER BY s.created_at DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Evolution page queries (Spec §11)
# ---------------------------------------------------------------------------




# ═══════════════════════════════════════════════════════
# Restored original queries (required by dashboard.js)
# ═══════════════════════════════════════════════════════

def query_daily_sessions(days: int = 14):
    conn = _get_db_conn()
    try:
        return _daily_counts(conn, days)
    finally:
        conn.close()


def query_session_messages(session_id: str):
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY seq", (session_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


_SKILL_NAME_SQL = "COALESCE(json_extract(tc.args, '$.skill'), json_extract(tc.args, '$.name'))"


def query_file_summary():
    """Totals for the files page, over every file op rather than a page of them."""
    conn = _get_db_conn()
    try:
        r = conn.execute(
            """SELECT COUNT(DISTINCT path) AS files,
                      SUM(op IN ('read', 'glob')) AS reads,
                      SUM(op IN ('write', 'edit')) AS writes
               FROM file_ops"""
        ).fetchone()
        return {k: r[k] or 0 for k in ("files", "reads", "writes")}
    finally:
        conn.close()


def query_skill_detail(name: str = None, days: int = 1):
    conn = _get_db_conn()
    try:
        params = []
        # The skill's name is in the call's args. This compared `tool` to
        # 'Skill' and to the name at once, which no row satisfies.
        sql = """SELECT """ + _SKILL_NAME_SQL + """ as skill_name, tc.session_id, s.project,
                        s.created_at, tc.ts, tc.duration_ms, tc.args, tc.result
                 FROM tool_calls tc JOIN sessions s ON tc.session_id = s.id
                 WHERE tc.tool = 'Skill' AND json_valid(tc.args)"""
        if name:
            sql += " AND " + _SKILL_NAME_SQL + " = ?"
            params.append(name)
        sql += " ORDER BY tc.ts DESC LIMIT 500"
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_skill_timeline(name: str, days: int = 1):
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            """SELECT tc.session_id, s.created_at, tc.duration_ms
               FROM tool_calls tc JOIN sessions s ON tc.session_id = s.id
               WHERE tc.tool = 'Skill' AND json_valid(tc.args)
                 AND """ + _SKILL_NAME_SQL + """ = ?
               ORDER BY tc.ts DESC LIMIT 200""",
            (name,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_tool_detail(tool: str = None):
    conn = _get_db_conn()
    try:
        params = []
        sql = """SELECT tool, tool_type, server_name, COUNT(*) as calls,
                        ROUND(AVG(duration_ms), 1) as avg_ms, MAX(duration_ms) as max_ms,
                        COUNT(DISTINCT session_id) as sessions
                 FROM tool_calls"""
        if tool:
            sql += " WHERE tool = ?"
            params.append(tool)
        sql += " GROUP BY tool, tool_type ORDER BY calls DESC LIMIT 50"
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_tool_sessions(tool: str, limit: int = 50):
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            """SELECT tc.session_id, s.project, s.created_at, COUNT(*) as invocations
               FROM tool_calls tc JOIN sessions s ON tc.session_id = s.id
               WHERE tc.tool = ? GROUP BY tc.session_id
               ORDER BY s.created_at DESC LIMIT ?""",
            (tool, limit),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_file_detail(file_path: str = None, project: str = None, limit: int = 200):
    conn = _get_db_conn()
    try:
        params = []
        sql = "SELECT * FROM file_ops WHERE 1=1"
        if file_path:
            sql += " AND path = ?"
            params.append(file_path)
        if project:
            sql += " AND project = ?"
            params.append(project)
        sql += " ORDER BY ts DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def query_knowledge_sessions(knowledge_id: int):
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            "SELECT * FROM knowledge_sessions WHERE knowledge_id = ?", (knowledge_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# Normalize cwd to a project name (GitHub repo level):
#   ~/project/<repo>/... → <repo>
#   ~/                   → home (the real home folder, bound as :home, so
#                          /Users/<name> on macOS counts too)
#   otherwise the last path component
# Shared by the project aggregate and its per-IDE breakdown so the two cannot
# drift apart; the join below aliases this subquery as ss2.
_CWD_PROJECT_SQL = """
        SELECT id,
          CASE
            WHEN cwd GLOB '*/project/*' THEN
              REPLACE(SUBSTR(cwd, INSTR(cwd, '/project/') + 9), '/', '')
            WHEN cwd = :home THEN
              'home'
            ELSE REPLACE(TRIM(cwd,'/'), '/', '-')
          END as cwd_proj
        FROM sessions
"""


def query_projects():
    """Original project query format — used by original dashboard.js loadProjects()."""
    conn = _get_db_conn()
    try:
        rows = conn.execute(
            f"""SELECT COALESCE(NULLIF(s.project,''), COALESCE(ss2.cwd_proj,'root')) as project_name,
                      COUNT(*) as session_count,
                      SUM(ss.message_count) as total_messages,
                      SUM(ss.tool_count) as total_tools,
                      SUM(COALESCE(ss.tokens_input,0)) as total_tokens_in,
                      SUM(COALESCE(ss.tokens_output,0)) as total_tokens_out,
                      MAX(s.created_at) as last_session,
                      GROUP_CONCAT(DISTINCT s.ide) as ide_list
               FROM sessions s
               LEFT JOIN session_stats ss ON s.id = ss.session_id
               LEFT JOIN ({_CWD_PROJECT_SQL}) ss2 ON s.id = ss2.id
               GROUP BY project_name
               ORDER BY session_count DESC""",
            {"home": str(Path.home())},
        ).fetchall()

        # Per-IDE counts, keyed by (project, ide). ide_list above records only
        # *which* IDEs appear for a project, never how many sessions each has, so
        # the breakdown cannot be derived from it.
        ide_counts: dict[tuple[str, str], int] = {}
        for r in conn.execute(
            f"""SELECT COALESCE(NULLIF(s.project,''), COALESCE(ss2.cwd_proj,'root')) as project_name,
                       s.ide as ide,
                       COUNT(*) as n
                FROM sessions s
                LEFT JOIN ({_CWD_PROJECT_SQL}) ss2 ON s.id = ss2.id
                GROUP BY project_name, ide""",
            {"home": str(Path.home())},
        ).fetchall():
            ide_counts[(r["project_name"], r["ide"])] = r["n"]

        result = []
        for r in rows:
            d = dict(r)
            d["ides"] = {
                ide: n
                for (proj, ide), n in ide_counts.items()
                if proj == d["project_name"] and ide
            }
            result.append(d)
        return result
    finally:
        conn.close()
