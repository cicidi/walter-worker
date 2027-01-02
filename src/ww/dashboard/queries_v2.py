"""Queries behind the redesigned dashboard (/api/v2/*).

Every query here takes a Filters value (tool, model, project, time range), so
one filter bar drives every page. Rules these queries keep:

- A "prompt" is a user message a person typed: not empty and not a
  harness-injected block (those start with "<").
- Error rates divide by calls whose outcome is known (is_error IS NOT NULL).
  About half of the older imported calls carry no flag; counting them as
  successes would halve every rate.
- Missing data is returned as None or reported as coverage, never as 0.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from ..analytics.db import get_db
from ..analytics.lookups import LOOKUP_SQL, register
from ..analytics.prompts import PROMPT_SQL, PROMPT_TEXT, without_paste_marks
from ..analytics.scripted import by_script
from ..analytics.search import MOST, search, terms_of
from .resume import commands
from .spec_progress import spec_folder

# "<synthetic>" is what Claude Code writes on a message of its own, such as an API error; no model answered.
MODEL_SQL = """COALESCE(NULLIF(NULLIF(CASE WHEN s.model LIKE '{%}' THEN json_extract(s.model, '$.id')
                                           ELSE s.model END, ''), '<synthetic>'), 'unknown')"""


@dataclass(frozen=True)
class Filters:
    ide: str = ""
    model: str = ""
    project: str = ""
    days: int = 0  # 0 = all time
    ran: tuple[str, ...] = ()  # with "Only mine": the sessions a script ran (ran_by_script), which are left out

    def where(self) -> tuple[str, list]:
        """SQL predicate over `sessions s`, and its parameters."""
        sql, params = ["1=1"], []
        if self.ide:
            sql.append("s.ide = ?")
            params.append(self.ide)
        if self.model:
            sql.append(f"{MODEL_SQL} = ?")
            params.append(self.model)
        if self.project:
            sql.append("s.project = ?")
            params.append(self.project)
        if self.days and self.days > 0:
            sql.append("s.created_at >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', ?)")
            params.append(f"-{int(self.days)} days")
        if self.ran:
            sql.append("s.id NOT IN (SELECT value FROM json_each(?))")
            params.append(json.dumps(self.ran))
        return " AND ".join(sql), params


def _rows(conn, sql: str, params=()) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _sum(column: str, name: str = "") -> str:
    """SQL for a total of session_stats. The column holds 0 where the agent reported nothing, so a total of 0 is a gap."""
    return f"NULLIF(SUM(ss.{column}), 0) AS {name or column}"


def _rate(errors, known):
    return round(errors / known, 4) if known else None


# ── Filter options ───────────────────────────────────────────────────────────

def ran_by_script() -> tuple[str, ...]:
    """The ids of every session a script ran, or a trial in a temporary folder (scripted.py)."""
    conn = get_db()
    try:
        return tuple(sorted(by_script(_rows(conn, f"""
            SELECT s.id, s.cwd, (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id AND {PROMPT_SQL}) AS prompts
            FROM sessions s"""))))
    finally:
        conn.close()


def filter_options(f: Filters = Filters()) -> dict:
    """The values each filter can take, which only "Only mine" narrows, and how many sessions it leaves out under the others."""
    w, p = Filters(ran=f.ran).where()
    every, args = replace(f, ran=()).where()
    conn = get_db()
    try:
        return {
            "ides": _rows(conn, "SELECT s.ide AS value, COUNT(*) AS count FROM sessions s "
                                f"WHERE s.ide != '' AND {w} GROUP BY 1 ORDER BY 2 DESC", p),
            "models": _rows(conn, f"SELECT {MODEL_SQL} AS value, COUNT(*) AS count FROM sessions s "
                                  f"WHERE {w} GROUP BY 1 ORDER BY 2 DESC", p),
            "projects": _rows(conn, "SELECT s.project AS value, COUNT(*) AS count FROM sessions s "
                                    f"WHERE COALESCE(s.project, '') != '' AND {w} GROUP BY 1 ORDER BY 2 DESC", p),
            "left_out": conn.execute(f"SELECT COUNT(*) FROM sessions s WHERE {every} AND s.id IN (SELECT value FROM json_each(?))",
                                     [*args, json.dumps(f.ran)]).fetchone()[0],
        }
    finally:
        conn.close()


# ── Pulse (home) ─────────────────────────────────────────────────────────────

def pulse(f: Filters) -> dict:
    w, p = f.where()
    conn = get_db()
    try:
        k = dict(conn.execute(
            f"""SELECT COUNT(*) AS sessions,
                       COUNT(DISTINCT NULLIF(s.project, '')) AS projects,
                       SUM(s.closed_at >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-30 minutes')) AS active,
                       {_sum("tokens_input")}, {_sum("tokens_output")}, {_sum("tokens_cache_read")}, {_sum("cost")},
                       SUM(ss.tokens_output > 0) AS sessions_with_tokens, SUM(ss.cost > 0) AS sessions_with_cost,
                       SUM(ss.duration_min) AS active_minutes
                FROM sessions s LEFT JOIN session_stats ss ON ss.session_id = s.id WHERE {w}""", p).fetchone())
        k["prompts"] = conn.execute(
            f"SELECT COUNT(*) FROM messages m JOIN sessions s ON s.id = m.session_id "
            f"WHERE {PROMPT_SQL} AND {w}", p).fetchone()[0]
        t = conn.execute(
            f"""SELECT COUNT(*), SUM(tc.is_error IS NOT NULL), COALESCE(SUM(tc.is_error), 0)
                FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id WHERE {w}""", p).fetchone()
        k.update(tool_calls=t[0], calls_known=t[1] or 0, errors=t[2], error_rate=_rate(t[2], t[1] or 0))

        span = min(f.days, 365) if f.days else 90
        since = f"-{span - 1} days"

        def per_day(sql: str) -> dict:
            return {r["day"]: r["c"] for r in _rows(conn, sql, [*p, since])}

        d_sessions = per_day(f"""SELECT date(s.created_at, 'localtime') AS day, COUNT(*) AS c FROM sessions s
            WHERE {w} AND s.created_at != '' AND date(s.created_at, 'localtime') >= date('now', 'localtime', ?)
            GROUP BY 1""")
        d_prompts = per_day(f"""SELECT date(m.ts, 'localtime') AS day, COUNT(*) AS c
            FROM messages m JOIN sessions s ON s.id = m.session_id
            WHERE {PROMPT_SQL} AND {w} AND date(m.ts, 'localtime') >= date('now', 'localtime', ?) GROUP BY 1""")
        d_tools = per_day(f"""SELECT date(tc.ts, 'localtime') AS day, COUNT(*) AS c
            FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id
            WHERE {w} AND date(tc.ts, 'localtime') >= date('now', 'localtime', ?) GROUP BY 1""")
        days = [r[0] for r in conn.execute(
            """WITH RECURSIVE d(day, n) AS (SELECT date('now', 'localtime'), 1
                   UNION ALL SELECT date(day, '-1 day'), n + 1 FROM d WHERE n < ?)
               SELECT day FROM d ORDER BY day""", (span,))]
        daily = [{"day": d, "sessions": d_sessions.get(d, 0), "prompts": d_prompts.get(d, 0),
                  "tools": d_tools.get(d, 0)} for d in days]
        by_ide = _rows(conn, f"""
            SELECT date(s.created_at, 'localtime') AS day, s.ide, COUNT(*) AS c FROM sessions s
            WHERE {w} AND s.created_at != '' AND date(s.created_at, 'localtime') >= date('now', 'localtime', ?)
            GROUP BY 1, 2""", [*p, since])
        heat = _rows(conn, f"""
            SELECT CAST(strftime('%w', m.ts, 'localtime') AS INTEGER) AS dow,
                   CAST(strftime('%H', m.ts, 'localtime') AS INTEGER) AS hour, COUNT(*) AS c
            FROM messages m JOIN sessions s ON s.id = m.session_id
            WHERE {PROMPT_SQL} AND {w} AND m.ts != '' GROUP BY 1, 2""", p)
        return {"kpis": k, "daily": daily, "by_ide": by_ide, "heatmap": heat, "recent": sessions(f, limit=8)["rows"]}
    finally:
        conn.close()


# ── Friction: where tools fail ───────────────────────────────────────────────

def friction(f: Filters) -> dict:
    w, p = f.where()
    conn = get_db()
    try:
        tools = _rows(conn, f"""
            SELECT tc.tool, COUNT(*) AS calls, SUM(tc.is_error IS NOT NULL) AS known,
                   COALESCE(SUM(tc.is_error), 0) AS errors, COUNT(DISTINCT tc.session_id) AS sessions
            FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id WHERE {w}
            GROUP BY tc.tool HAVING errors > 0 ORDER BY errors DESC LIMIT 40""", p)
        for t in tools:
            t["rate"] = _rate(t["errors"], t["known"])
        # A retry: a failed call whose next call in the same session is the same tool.
        retries = _rows(conn, f"""
            WITH seq AS (
                SELECT tc.tool, tc.is_error,
                       LEAD(tc.tool) OVER (PARTITION BY tc.session_id, tc.parent_call_id
                                           ORDER BY COALESCE(tc.seq_before, tc.seq_after), tc.id) AS next_tool
                FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id WHERE {w})
            SELECT tool, COUNT(*) AS retries FROM seq WHERE is_error = 1 AND next_tool = tool
            GROUP BY tool""", p)
        rmap = {r["tool"]: r["retries"] for r in retries}
        for t in tools:
            t["retries"] = rmap.get(t["tool"], 0)
        monthly = _rows(conn, f"""
            SELECT strftime('%Y-%m', tc.ts, 'localtime') AS month, SUM(tc.is_error IS NOT NULL) AS known,
                   COALESCE(SUM(tc.is_error), 0) AS errors
            FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id
            WHERE {w} AND tc.ts != '' GROUP BY 1 ORDER BY 1""", p)
        for m in monthly:
            m["rate"] = _rate(m["errors"], m["known"])
        worst = _rows(conn, f"""
            SELECT s.id, s.project, s.ide, s.created_at, COALESCE(SUM(tc.is_error), 0) AS errors,
                   COUNT(*) AS calls
            FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id WHERE {w}
            GROUP BY s.id HAVING errors > 0 ORDER BY errors DESC LIMIT 10""", p)
        unknown = conn.execute(
            f"SELECT COUNT(*) FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id "
            f"WHERE tc.is_error IS NULL AND {w}", p).fetchone()[0]
        return {"tools": tools, "monthly": monthly, "worst_sessions": worst, "unknown_outcome": unknown}
    finally:
        conn.close()


_PATH_RE = re.compile(r"(/[\w.\-]+){2,}")
_NUM_RE = re.compile(r"\d+")


def _reason(text: str | None) -> str:
    """First line of an error, with paths and numbers blanked so repeats group."""
    line = (text or "").strip().split("\n", 1)[0][:160]
    line = _PATH_RE.sub("<path>", line)
    return _NUM_RE.sub("N", line)[:90] or "(no error text recorded)"


def friction_tool(tool: str, f: Filters, limit: int = 30) -> dict:
    """Why one tool fails: grouped reasons and the most recent failed calls."""
    w, p = f.where()
    conn = get_db()
    try:
        rows = _rows(conn, f"""
            SELECT tc.session_id, s.project, tc.ts, SUBSTR(tc.args, 1, 400) AS args,
                   SUBSTR(tc.result, 1, 400) AS result
            FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id
            WHERE tc.tool = ? AND tc.is_error = 1 AND {w} ORDER BY tc.ts DESC LIMIT 2000""", [tool, *p])
    finally:
        conn.close()
    reasons: dict[str, int] = {}
    for r in rows:
        key = _reason(r["result"])
        reasons[key] = reasons.get(key, 0) + 1
    top = sorted(reasons.items(), key=lambda kv: -kv[1])[:12]
    return {"tool": tool, "failed": len(rows),
            "reasons": [{"reason": k, "count": v} for k, v in top], "examples": rows[:limit]}


# ── Feature adoption ─────────────────────────────────────────────────────────

# (key, label, what it is for, SQL predicate over tool_calls tc)
FEATURES = [
    ("plan", "Plan mode", "Agree on an approach before any edit",
     "tc.tool IN ('EnterPlanMode', 'ExitPlanMode')"),
    ("subagents", "Subagents", "Hand side work to a separate agent, keep the main context small",
     "tc.tool IN ('Agent', 'Task')"),
    ("skills", "Skills", "Reusable instructions loaded on demand", "tc.tool = 'Skill'"),
    ("workflows", "Workflows", "Scripted multi-agent runs", "tc.tool = 'Workflow'"),
    ("questions", "Clarifying questions", "The agent asks before guessing",
     "tc.tool IN ('AskUserQuestion', 'Question')"),
    ("tasks", "Task lists", "A visible plan with progress",
     "tc.tool IN ('TodoWrite', 'TaskCreate', 'TaskUpdate', 'TaskList')"),
    ("web", "Web research", "Search and read the web", "tc.tool IN ('WebSearch', 'WebFetch')"),
    ("browser", "Browser automation", "Drive a real browser to verify UI work",
     "tc.tool LIKE 'mcp__plugin_playwright%'"),
    ("mcp", "MCP tools", "Any tool from a connected MCP server",
     "(tc.tool LIKE 'mcp__%' OR tc.tool LIKE 'github_%' OR tc.tool LIKE 'memory-graph_%')"),
    ("scheduling", "Background and scheduled work", "Loops, wake-ups, cron jobs, monitors",
     "tc.tool IN ('ScheduleWakeup', 'CronCreate', 'Monitor', 'Yield')"),
    ("memory", "Memory recall", "Look up lessons from past sessions",
     LOOKUP_SQL),
    ("worktrees", "Git worktrees", "Isolated checkouts for parallel work",
     "(tc.tool IN ('EnterWorktree', 'ExitWorktree') OR (tc.tool = 'Bash' AND tc.args LIKE '%git worktree add%'))"),
]
_FEATURE_SQL = {key: pred for key, _, _, pred in FEATURES}


def adoption(f: Filters) -> dict:
    w, p = f.where()
    conn = register(get_db())
    try:
        total = conn.execute(f"SELECT COUNT(*) FROM sessions s WHERE {w}", p).fetchone()[0]
        out = []
        for key, label, purpose, pred in FEATURES:
            r = dict(conn.execute(f"""
                SELECT COUNT(*) AS calls, COUNT(DISTINCT tc.session_id) AS sessions,
                       MIN(NULLIF(tc.ts, '')) AS first_used, MAX(tc.ts) AS last_used
                FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id WHERE {pred} AND {w}""", p).fetchone())
            r["monthly"] = _rows(conn, f"""
                SELECT strftime('%Y-%m', tc.ts, 'localtime') AS month, COUNT(DISTINCT tc.session_id) AS sessions
                FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id
                WHERE {pred} AND {w} AND tc.ts != '' GROUP BY 1 ORDER BY 1""", p)
            r.update(key=key, label=label, purpose=purpose,
                     share=round(r["sessions"] / total, 4) if total else None)
            out.append(r)
        out.sort(key=lambda r: -r["sessions"])
        return {"total_sessions": total, "features": out}
    finally:
        conn.close()


def adoption_sessions(key: str, f: Filters, limit: int = 40) -> list[dict]:
    pred = _FEATURE_SQL.get(key)
    if pred is None:
        return []
    w, p = f.where()
    conn = register(get_db())
    try:
        return _rows(conn, f"""
            SELECT s.id, s.project, s.ide, {MODEL_SQL} AS model, s.created_at, COUNT(*) AS calls
            FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id WHERE {pred} AND {w}
            GROUP BY s.id ORDER BY s.created_at DESC LIMIT ?""", [*p, limit])
    finally:
        conn.close()


# ── Prompt habits ────────────────────────────────────────────────────────────

LENGTH_BUCKETS = [(0, "under 20"), (20, "20–79"), (80, "80–199"), (200, "200–499"),
                  (500, "500–1,499"), (1500, "1,500+")]
_BUCKET_SQL = "CASE " + " ".join(
    f"WHEN L >= {lo} THEN {i}" for i, (lo, _) in reversed(list(enumerate(LENGTH_BUCKETS)))) + " END"
# Heuristic: the prompt opens by saying the last answer was wrong.
_CORRECTION_SQL = " OR ".join(
    "LOWER(LTRIM(m.content)) LIKE '{}%'".format(s.replace("'", "''")) for s in
    ("不对", "不是", "错了", "不行", "还是不", "为什么没", "no,", "no.", "nope", "wrong", "that's not",
     "thats not", "not what", "you didn", "still not", "still broken", "doesn't work", "does not work"))


def earlier_prompts(limit: int = 3000) -> list[dict]:
    """The user's own prompts of one line, newest first, each once: what the terminal dashboard completes a typed text with."""
    conn = get_db()
    try:
        return _rows(conn, f"""
            SELECT TRIM({PROMPT_TEXT}) AS text, s.project, MAX(m.ts) AS ts
            FROM messages m JOIN sessions s ON s.id = m.session_id
            WHERE {PROMPT_SQL} AND LENGTH({PROMPT_TEXT}) BETWEEN 4 AND 200 AND INSTR(TRIM({PROMPT_TEXT}), CHAR(10)) = 0
            GROUP BY 1, 2 ORDER BY 3 DESC LIMIT ?""", [limit])
    finally:
        conn.close()


def prompts(f: Filters) -> dict:
    w, p = f.where()
    conn = get_db()
    try:
        base = f"FROM messages m JOIN sessions s ON s.id = m.session_id WHERE {PROMPT_SQL} AND {w}"
        hist = {r["b"]: r["c"] for r in _rows(conn, f"""
            SELECT {_BUCKET_SQL} AS b, COUNT(*) AS c FROM (SELECT LENGTH({PROMPT_TEXT}) AS L {base}) GROUP BY 1""", p)}
        total = sum(hist.values())
        # Sessions grouped by the length of their opening prompt.
        opening = _rows(conn, f"""
            WITH firsts AS (
                SELECT m.session_id AS sid, LENGTH({PROMPT_TEXT}) AS L,
                       ROW_NUMBER() OVER (PARTITION BY m.session_id ORDER BY m.seq, m.id) AS rn {base}),
            per AS (
                SELECT fi.sid, {_BUCKET_SQL} AS b,
                       (SELECT COUNT(*) FROM messages m WHERE m.session_id = fi.sid AND {PROMPT_SQL}) AS turns,
                       (SELECT COUNT(*) FROM tool_calls tc WHERE tc.session_id = fi.sid) AS tools,
                       (SELECT COALESCE(SUM(tc.is_error), 0) FROM tool_calls tc WHERE tc.session_id = fi.sid) AS errors
                FROM firsts fi WHERE fi.rn = 1)
            SELECT b, COUNT(*) AS sessions, ROUND(AVG(turns), 1) AS avg_turns, ROUND(AVG(tools), 1) AS avg_tools,
                   ROUND(1.0 * SUM(tools) / MAX(SUM(turns), 1), 1) AS tools_per_prompt, SUM(errors) AS errors
            FROM per GROUP BY b ORDER BY b""", p)
        for r in opening:
            r["bucket"] = LENGTH_BUCKETS[r["b"]][1]
        short = _rows(conn, f"""
            SELECT LOWER(TRIM({PROMPT_TEXT})) AS text, COUNT(*) AS count, COUNT(DISTINCT m.session_id) AS sessions
            {base} AND LENGTH({PROMPT_TEXT}) <= 24 GROUP BY 1 HAVING count >= 3 ORDER BY 2 DESC LIMIT 20""", p)
        corr = _rows(conn, f"""
            SELECT strftime('%Y-%m', m.ts, 'localtime') AS month, COUNT(*) AS prompts,
                   SUM(CASE WHEN {_CORRECTION_SQL} THEN 1 ELSE 0 END) AS corrections
            {base} AND m.ts != '' GROUP BY 1 ORDER BY 1""", p)
        for r in corr:
            r["rate"] = _rate(r["corrections"], r["prompts"])
        corr_examples = _rows(conn, f"""
            SELECT m.session_id, s.project, m.ts, SUBSTR(m.content, 1, 200) AS text
            {base} AND ({_CORRECTION_SQL}) ORDER BY m.ts DESC LIMIT 25""", p)
        commands = _rows(conn, f"""
            SELECT SUBSTR(m.content, INSTR(m.content, '<command-name>') + 14,
                          INSTR(m.content, '</command-name>') - INSTR(m.content, '<command-name>') - 14) AS command,
                   COUNT(*) AS count, COUNT(DISTINCT m.session_id) AS sessions
            FROM messages m JOIN sessions s ON s.id = m.session_id
            WHERE m.type = 'user' AND m.content LIKE '%<command-name>%' AND {w}
            GROUP BY 1 ORDER BY 2 DESC LIMIT 20""", p)
        avg_len = conn.execute(f"SELECT ROUND(AVG(LENGTH({PROMPT_TEXT}))) {base}", p).fetchone()[0]
        return {
            "total": total, "avg_length": avg_len,
            "histogram": [{"bucket": lbl, "count": hist.get(i, 0)} for i, (_, lbl) in enumerate(LENGTH_BUCKETS)],
            "by_opening": opening, "short_repeats": short, "corrections_monthly": corr,
            "corrections_total": sum(r["corrections"] for r in corr), "correction_examples": corr_examples,
            "commands": commands,
        }
    finally:
        conn.close()


# ── Session shape ────────────────────────────────────────────────────────────

DURATION_BUCKETS = [(0, "under 5 min"), (5, "5–14"), (15, "15–29"), (30, "30–59"), (60, "1–2 h"), (120, "over 2 h")]


def shape(f: Filters) -> dict:
    w, p = f.where()
    conn = get_db()
    try:
        case = "CASE " + " ".join(
            f"WHEN ss.duration_min >= {lo} THEN {i}"
            for i, (lo, _) in reversed(list(enumerate(DURATION_BUCKETS)))) + " END"
        dur = {r["b"]: r for r in _rows(conn, f"""
            SELECT {case} AS b, COUNT(*) AS sessions, ROUND(AVG(ss.tool_count), 1) AS avg_tools
            FROM sessions s JOIN session_stats ss ON ss.session_id = s.id
            WHERE ss.duration_min IS NOT NULL AND {w} GROUP BY 1""", p)}
        per_model = _rows(conn, f"""
            SELECT {MODEL_SQL} AS model, s.ide, COUNT(*) AS sessions,
                   ROUND(AVG(ss.duration_min), 1) AS avg_minutes,
                   ROUND(AVG(NULLIF(ss.tool_count, 0)), 1) AS avg_tools,
                   ROUND(AVG((SELECT NULLIF(COUNT(*), 0) FROM messages m WHERE m.session_id = s.id AND {PROMPT_SQL})), 1) AS avg_turns
            FROM sessions s LEFT JOIN session_stats ss ON ss.session_id = s.id WHERE {w}
            GROUP BY 1, 2 HAVING sessions >= 2 ORDER BY sessions DESC LIMIT 20""", p)
        longest = _rows(conn, f"""
            SELECT s.id, s.project, s.ide, {MODEL_SQL} AS model, s.created_at, ss.duration_min,
                   ss.tool_count, ss.message_count
            FROM sessions s JOIN session_stats ss ON ss.session_id = s.id WHERE {w}
            ORDER BY ss.duration_min DESC LIMIT 12""", p)
        return {
            "durations": [{"bucket": lbl, "sessions": dur.get(i, {}).get("sessions", 0),
                           "avg_tools": dur.get(i, {}).get("avg_tools")}
                          for i, (_, lbl) in enumerate(DURATION_BUCKETS)],
            "by_model": per_model, "longest": longest,
        }
    finally:
        conn.close()


# ── Cost and cache ───────────────────────────────────────────────────────────

def cost(f: Filters) -> dict:
    w, p = f.where()
    conn = get_db()
    try:
        # By the model that gave each reply: a session can change its model. One whose replies are not stored has only totals.
        models = _rows(conn, f"""
            WITH used AS (
                SELECT session_id, model, tokens_input, tokens_output, tokens_cache_read, cost FROM replies
                UNION ALL SELECT session_id, NULL, tokens_input, tokens_output, tokens_cache_read, cost FROM session_stats
                WHERE session_id NOT IN (SELECT session_id FROM replies))
            SELECT COALESCE(NULLIF(NULLIF(ss.model, ''), '<synthetic>'), {MODEL_SQL}) AS model, COUNT(DISTINCT s.id) AS sessions,
                   NULLIF(COUNT(DISTINCT CASE WHEN ss.tokens_input > 0 OR ss.tokens_output > 0 THEN s.id END), 0) AS sessions_with_tokens,
                   NULLIF(COUNT(DISTINCT CASE WHEN ss.cost > 0 THEN s.id END), 0) AS sessions_with_cost,
                   {_sum("tokens_input", "input")}, {_sum("tokens_output", "output")},
                   {_sum("tokens_cache_read", "cache_read")}, {_sum("cost")}
            FROM sessions s LEFT JOIN used ss ON ss.session_id = s.id WHERE {w}
            GROUP BY 1 ORDER BY COALESCE(SUM(ss.tokens_input), 0) + COALESCE(SUM(ss.tokens_output), 0) DESC""", p)
        total, having = conn.execute(f"""SELECT COUNT(*), COALESCE(SUM(ss.tokens_input > 0 OR ss.tokens_output > 0), 0)
            FROM sessions s LEFT JOIN session_stats ss ON ss.session_id = s.id WHERE {w}""", p).fetchone()
        for m in models:
            read, inp = m["cache_read"] or 0, m["input"] or 0
            m["cache_share"] = round(read / (read + inp), 4) if read + inp else None
        daily = _rows(conn, f"""
            SELECT date(s.created_at, 'localtime') AS day, {_sum("tokens_input", "input")},
                   {_sum("tokens_output", "output")}, {_sum("cost")}
            FROM sessions s JOIN session_stats ss ON ss.session_id = s.id
            WHERE {w} AND s.created_at != '' GROUP BY 1 ORDER BY 1 DESC LIMIT 60""", p)
        return {"models": models, "sessions": total, "sessions_with_tokens": having, "daily": daily[::-1]}
    finally:
        conn.close()


# ── Sessions explorer ────────────────────────────────────────────────────────

_SORTS = {"recent": "s.created_at DESC", "longest": "ss.duration_min DESC", "tools": "ss.tool_count DESC",
          "errors": "errors DESC", "cost": "ss.cost DESC"}


MOST_SESSIONS = 10_000  # one answer holds no more; the Session history asks for all


def sessions(f: Filters, limit: int = 50, offset: int = 0, sort: str = "recent") -> dict:
    """One page of the sessions."""
    w, p = f.where()
    conn = get_db()
    try:
        total = conn.execute(f"SELECT COUNT(*) FROM sessions s WHERE {w}", p).fetchone()[0]
        rows = _rows(conn, f"""
            SELECT s.id, s.name, s.ide, s.project, s.cwd, {MODEL_SQL} AS model, s.feature, s.branch, s.created_at, s.closed_at,
                   ss.duration_min, ss.tool_count, ss.cost, ss.tokens_input, ss.tokens_output,
                   (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id AND {PROMPT_SQL}) AS prompts,
                   (SELECT SUM(tc.is_error) FROM tool_calls tc WHERE tc.session_id = s.id) AS errors,
                   (SELECT SUBSTR({PROMPT_TEXT}, 1, 240) FROM messages m WHERE m.session_id = s.id AND {PROMPT_SQL}
                     ORDER BY m.seq, m.id LIMIT 1) AS first_prompt,
                   (SELECT outcome FROM session_summaries WHERE session_id = s.id) AS outcome
            FROM sessions s LEFT JOIN session_stats ss ON ss.session_id = s.id WHERE {w}
            ORDER BY {_SORTS.get(sort, _SORTS['recent'])} LIMIT ? OFFSET ?""",
                     [*p, max(1, min(limit, MOST_SESSIONS)), max(0, offset)])
    finally:
        conn.close()
    resume = commands(rows)
    for r in rows:
        r["resume"] = resume.get(r["id"])
        r["first_prompt"] = without_paste_marks(r["first_prompt"])
    return {"total": total, "rows": rows}


def search_sessions(q: str, f: Filters) -> dict:
    """The sessions in which one message holds every word of `q`, the newest find first (DSGN-DX).

    The search is that of `ww search`; the filters narrow it as they narrow the
    Session history. Each row also has what the session did (`outcome`) and its
    first prompt. `most` is the number of sessions one search lists at most.
    """
    terms = terms_of(q)
    conn = get_db()  # makes the database of a new install, which `search` does not
    try:
        rows = search(terms, limit=MOST, within=f.where())
        about = {r["id"]: r for r in _rows(conn, f"""
            SELECT s.id, s.branch,
                   (SELECT SUBSTR({PROMPT_TEXT}, 1, 240) FROM messages m WHERE m.session_id = s.id AND {PROMPT_SQL}
                     ORDER BY m.seq, m.id LIMIT 1) AS first_prompt,
                   (SELECT outcome FROM session_summaries WHERE session_id = s.id) AS outcome
            FROM sessions s WHERE s.id IN (SELECT value FROM json_each(?))""", (json.dumps([r["id"] for r in rows]),))}
    finally:
        conn.close()
    resume = commands(rows)
    for r in rows:
        r.update(about.get(r["id"], {}))
        r["first_prompt"] = without_paste_marks(r.get("first_prompt"))
        r["resume"] = resume.get(r["id"])
    return {"terms": terms, "most": MOST, "rows": rows}


def session_resume(session_id: str) -> dict | None:
    """The command that continues this session, or why there is none; None for an agent that has no such command."""
    conn = get_db()
    try:
        rows = _rows(conn, "SELECT id, ide, cwd FROM sessions WHERE id = ?", [session_id])
    finally:
        conn.close()
    return commands(rows).get(session_id)


def session_totals(ids: list[str]) -> dict[str, dict]:
    """Project, prompts, tool calls, active minutes, last prompt and last reply of the given sessions, by id."""
    if not ids:
        return {}
    conn = get_db()
    try:
        rows = _rows(conn, f"""
            SELECT s.id, s.project, s.feature, ss.tool_count, ss.duration_min,
                   (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id AND {PROMPT_SQL}) AS prompts,
                   (SELECT SUBSTR({PROMPT_TEXT}, 1, 1000) FROM messages m WHERE m.session_id = s.id AND {PROMPT_SQL}
                    ORDER BY m.seq DESC LIMIT 1) AS last_prompt,
                   (SELECT m.content FROM messages m WHERE m.session_id = s.id
                      AND m.type = 'assistant' AND TRIM(m.content) != ''
                    ORDER BY m.seq DESC LIMIT 1) AS last_reply
            FROM sessions s LEFT JOIN session_stats ss ON ss.session_id = s.id
            WHERE s.id IN ({",".join("?" * len(ids))})""", ids)
        for r in rows:
            r["last_prompt"] = without_paste_marks(r["last_prompt"])
        return {r["id"]: r for r in rows}
    finally:
        conn.close()


def edited_specs(ids: list[str]) -> dict[str, str]:
    """The spec document each of the given sessions wrote to last, by session id."""
    if not ids:
        return {}
    conn = get_db()
    try:
        rows = _rows(conn, f"""
            SELECT session_id, path FROM file_ops
            WHERE session_id IN ({",".join("?" * len(ids))}) AND op IN ('write', 'edit')
              AND path LIKE '%/docs/features/%.md' ORDER BY ts, id""", ids)
    finally:
        conn.close()
    return {r["session_id"]: r["path"] for r in rows if spec_folder(r["path"])}


# ── Tools ────────────────────────────────────────────────────────────────────

def _family(tool: str) -> str:
    if tool.startswith("mcp__"):
        server = tool[5:].split("__", 1)[0].removeprefix("plugin_")
        half = len(server) // 2
        if server[:half] + "_" + server[:half] == server:  # plugin_playwright_playwright
            server = server[:half]
        return "MCP: " + server
    if tool.startswith("MCP:"):  # Cursor writes "MCP:search_code"
        return "MCP: server not recorded"
    if tool.startswith(("github_", "memory-graph_")):
        return "MCP: " + tool.split("_", 1)[0]
    return "Built-in"


_COMMAND = re.compile(r"\s*(?:<command-message>.*?</command-message>\s*)?<command-name>/?([^<\s]+)", re.S)


def _installed_skills() -> set[str]:
    try:
        return {p.name for p in (Path.home() / ".claude" / "skills").iterdir()
                if (p / "SKILL.md").is_file()}
    except OSError:
        return set()


TREND_WEEKS = 13  # about three months, a week to a point: the trend of a skill's use


def _week(ts: str | None, now: datetime | None = None) -> int | None:
    """Which of the last TREND_WEEKS weeks a time falls in, the oldest 0 and this week the last; None outside them."""
    try:
        when = datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    ago = ((now or datetime.now(timezone.utc)) - when).days // 7
    return TREND_WEEKS - 1 - ago if 0 <= ago < TREND_WEEKS else None


def _skill_uses(conn, where: str, params: list) -> list[dict]:
    """Each use of a skill: loaded by the agent through the Skill tool, or typed by the user as /name.

    A typed skill makes no tool call, so the two are added. A command counts
    as a skill when it is installed as one, was loaded through the tool at
    some time, or belongs to a plugin; /clear and /model are none of these. A
    resumed session holds a copy of what came before, so a call or a command
    seen in two sessions counts once.
    """
    loads = _rows(conn, f"""
        SELECT COALESCE(json_extract(tc.args, '$.skill'), json_extract(tc.args, '$.name')) AS skill,
               COALESCE(NULLIF(tc.call_id, ''), 'row ' || tc.id) AS use, tc.session_id, tc.ts
        FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id
        WHERE tc.tool = 'Skill' AND json_valid(tc.args) AND {where} ORDER BY tc.id""", params)
    ever = {r["skill"] for r in _rows(conn, """
        SELECT DISTINCT COALESCE(json_extract(args, '$.skill'), json_extract(args, '$.name')) AS skill
        FROM tool_calls WHERE tool = 'Skill' AND json_valid(args)""")}
    known = ever | _installed_skills()
    typed = []
    for r in _rows(conn, f"""
            SELECT m.content, m.session_id, m.ts FROM messages m JOIN sessions s ON s.id = m.session_id
            WHERE m.type = 'user' AND m.content LIKE '%<command-name>%' AND {where} ORDER BY m.seq""", params):
        found = _COMMAND.match(r["content"])
        if found and (found[1] in known or ":" in found[1]):
            typed.append({"skill": found[1], "use": (found[1], r["ts"]), "session_id": r["session_id"], "ts": r["ts"]})
    found, seen = [], set()
    for kind, uses in (("loaded", loads), ("typed", typed)):
        for use in uses:
            if not use["skill"] or use["use"] in seen:
                continue
            seen.add(use["use"])
            found.append({"skill": use["skill"], "kind": kind, "session_id": use["session_id"], "ts": use["ts"]})
    return found


def _skills(conn, where: str, params: list) -> list[dict]:
    """How often each skill was used, by the rules of _skill_uses."""
    skills: dict[str, dict] = {}
    for use in _skill_uses(conn, where, params):
        s = skills.setdefault(use["skill"], {"skill": use["skill"], "loaded": 0, "typed": 0, "in": set(), "last_used": ""})
        s[use["kind"]] += 1
        s["in"].add(use["session_id"])
        s["last_used"] = max(s["last_used"], use["ts"] or "")
        week = _week(use["ts"])
        if week is not None:
            s.setdefault("trend", [0] * TREND_WEEKS)[week] += 1
    rows = [{"skill": s["skill"], "calls": s["loaded"] + s["typed"], "loaded": s["loaded"], "typed": s["typed"],
             "sessions": len(s["in"]), "last_used": s["last_used"] or None,
             "trend": s.get("trend") or [0] * TREND_WEEKS} for s in skills.values()]
    return sorted(rows, key=lambda r: (-r["calls"], r["skill"]))


def tools(f: Filters) -> dict:
    w, p = f.where()
    conn = get_db()
    try:
        rows = _rows(conn, f"""
            SELECT tc.tool, COUNT(*) AS calls, COUNT(DISTINCT tc.session_id) AS sessions,
                   SUM(tc.is_error IS NOT NULL) AS known, COALESCE(SUM(tc.is_error), 0) AS errors,
                   MAX(tc.ts) AS last_used
            FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id WHERE {w}
            GROUP BY tc.tool ORDER BY calls DESC""", p)
        # The median: a call that waited a night for the user's answer would carry the average.
        took: dict[str, list] = {}
        for tool, ms in conn.execute(f"SELECT tc.tool, tc.duration_ms FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id "
                                     f"WHERE tc.duration_ms > 0 AND {w}", p):
            took.setdefault(tool, []).append(ms)
        for r in rows:
            r["median_ms"] = median(took[r["tool"]]) if r["tool"] in took else None
            r["family"] = _family(r["tool"])
            r["rate"] = _rate(r["errors"], r["known"])
        skills = _skills(conn, w, p)
        # Over all time, whatever the filter: a skill is spare when nothing ever used it.
        idle = _installed_skills() - {s["skill"] for s in _skills(conn, "1=1", [])}
        return {"tools": rows, "skills": skills, "never_used": sorted(idle)}
    finally:
        conn.close()



# ── Usage by period ──────────────────────────────────────────────────────────

PERIODS = (("today", "Today", 0), ("7d", "7 days", 7), ("30d", "30 days", 30), ("all", "All time", None))


def _period_sql(column: str, days: int | None) -> str:
    """Whether a time falls in the period: today by the local date, N days by the clock, None for all time."""
    if days is None:
        return "1=1"
    if days == 0:
        return f"date({column}, 'localtime') = date('now', 'localtime')"
    return f"{column} >= strftime('%Y-%m-%dT%H:%M:%fZ', 'now', '-{int(days)} days')"


def _in_period(ts: str | None, days: int | None, now: datetime) -> bool:
    """The same rule as _period_sql, for a time read in Python."""
    if days is None:
        return True
    try:
        when = datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
    except ValueError:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone().date() == now.astimezone().date() if days == 0 else when >= now - timedelta(days=days)


def usage(f: Filters) -> dict:
    """What happened today, in the last 7 and 30 days, and in all time, side by side.

    A prompt or a call counts in the period it happened in, whenever its session
    began, so a session that runs for days counts today too; a session counts in
    a period when it had a prompt or a call in it. The time range of the filter
    bar is left out: the periods are the range.
    """
    w, p = replace(f, days=0).where()
    conn = get_db()
    try:
        uses, now, periods = _skill_uses(conn, w, p), datetime.now(timezone.utc), []
        for key, label, days in PERIODS:
            said, called = _period_sql("m.ts", days), _period_sql("tc.ts", days)
            prompts = conn.execute(
                f"SELECT COUNT(*) FROM messages m JOIN sessions s ON s.id = m.session_id "
                f"WHERE {PROMPT_SQL} AND {w} AND {said}", p).fetchone()[0]
            tools = _rows(conn, f"SELECT tc.tool, COUNT(*) AS c FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id "
                                f"WHERE {w} AND {called} GROUP BY tc.tool", p)
            active = conn.execute(
                f"""SELECT COUNT(*) FROM (
                        SELECT m.session_id FROM messages m JOIN sessions s ON s.id = m.session_id
                        WHERE {PROMPT_SQL} AND {w} AND {said}
                        UNION SELECT tc.session_id FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id
                        WHERE {w} AND {called})""", [*p, *p]).fetchone()[0]
            periods.append({
                "key": key, "label": label, "sessions": active, "prompts": prompts,
                "tool_calls": sum(r["c"] for r in tools),
                "skill_uses": sum(_in_period(u["ts"], days, now) for u in uses),
                "mcp_calls": sum(r["c"] for r in tools if _family(r["tool"]) != "Built-in")})
        return {"periods": periods}
    finally:
        conn.close()


# ── Files ────────────────────────────────────────────────────────────────────

def tool_sessions(tool: str, f: Filters, limit: int = 50) -> list[dict]:
    """The latest sessions that used a tool."""
    w, p = f.where()
    conn = get_db()
    try:
        return _rows(conn, f"""
            SELECT s.id, s.project, s.created_at, COUNT(*) AS invocations
            FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id WHERE tc.tool = ? AND {w}
            GROUP BY s.id ORDER BY s.created_at DESC LIMIT ?""", [tool, *p, limit])
    finally:
        conn.close()


def files(f: Filters, limit: int = 1500) -> dict:
    """Most-touched files; the page folds them into a project → folder → file tree."""
    w, p = f.where()
    conn = get_db()
    try:
        rows = _rows(conn, f"""
            SELECT fo.path, COALESCE(NULLIF(fo.project, ''), s.project) AS project,
                   SUM(fo.op = 'read') AS reads, SUM(fo.op IN ('write', 'edit')) AS writes,
                   COUNT(DISTINCT fo.session_id) AS sessions, MAX(fo.ts) AS last_touched
            FROM file_ops fo JOIN sessions s ON s.id = fo.session_id WHERE {w}
            GROUP BY fo.path ORDER BY COUNT(*) DESC LIMIT ?""", [*p, limit])
        tot = dict(conn.execute(f"""
            SELECT COUNT(DISTINCT fo.path) AS files, SUM(fo.op = 'read') AS reads,
                   SUM(fo.op IN ('write', 'edit')) AS writes
            FROM file_ops fo JOIN sessions s ON s.id = fo.session_id WHERE {w}""", p).fetchone())
        return {"totals": tot, "rows": rows}
    finally:
        conn.close()


# ── Projects ─────────────────────────────────────────────────────────────────

def projects(f: Filters) -> list[dict]:
    w, p = f.where()
    conn = get_db()
    try:
        return _rows(conn, f"""
            SELECT COALESCE(NULLIF(s.project, ''), '(none)') AS project, COUNT(*) AS sessions,
                   GROUP_CONCAT(DISTINCT s.ide) AS ides, MAX(s.created_at) AS last_active,
                   SUM(ss.tool_count) AS tools, SUM(ss.duration_min) AS minutes, {_sum("cost")},
                   {_sum("tokens_input")}, {_sum("tokens_output")},
                   SUM(ss.tokens_output > 0) AS sessions_with_tokens, SUM(ss.cost > 0) AS sessions_with_cost
            FROM sessions s LEFT JOIN session_stats ss ON ss.session_id = s.id WHERE {w}
            GROUP BY 1 ORDER BY sessions DESC""", p)
    finally:
        conn.close()


# ── Data health ──────────────────────────────────────────────────────────────

_FIELDS = (  # name, table, when it is recorded, what it affects
    ("Model recorded", "sessions", f"{MODEL_SQL} != 'unknown'", "Per-model comparisons skip sessions without it"),
    ("Start time recorded", "sessions", "COALESCE(s.created_at, '') != ''", "Sessions without it fall out of any time-range filter"),
    ("Token counts", "sessions", "ss.tokens_input > 0 OR ss.tokens_output > 0", "Token totals cover only these sessions"),
    ("Cost", "sessions", "ss.cost > 0", "OpenCode records it; for Claude Code it comes from the status line, since 2026-12-14"),
    ("Project name normalized", "sessions", "COALESCE(s.project, '') != '' AND s.project NOT LIKE '-%'",
     "Names starting with '-' are raw folder slugs, so one project can appear twice"),
    ("Session summary", "sessions", "COALESCE(x.outcome, '') != ''", "Written when a session ends, since 2026-12-14, or by the button on its row"),
    ("Session notes", "sessions", "COALESCE(x.context_to_remember, '') || COALESCE(x.efficiency_tip, '') || COALESCE(x.memory_keywords, '') != ''",
     "Written by `ww knowledge summarize` for later sessions, and shown on the session's row; it is not the summary"),
    ("Tool call outcome known", "calls", "tc.is_error IS NOT NULL", "Error rates are computed over these calls only"),
    ("Tool call duration", "calls", "tc.duration_ms > 0", "The median time of a tool uses these calls only"),
)


def health(ran: tuple[str, ...] = ()) -> dict:
    """How much of each field is recorded, over all time and of late. Pages cite this instead of guessing.

    An old gap stays for good, and a new one hides behind the old records: for two
    months no call of Claude Code had a duration, and the field stood at 67%."""
    since = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%S")
    own = "s.id NOT IN (SELECT value FROM json_each(?))"
    source = {
        "sessions": ("sessions s LEFT JOIN session_stats ss ON ss.session_id = s.id "
                     "LEFT JOIN session_summaries x ON x.session_id = s.id", "s.created_at"),
        "calls": ("tool_calls tc JOIN sessions s ON s.id = tc.session_id", "tc.ts"),
    }
    conn = get_db()
    try:
        checks = []
        for name, table, recorded, note in _FIELDS:
            rows, at = source[table]
            total, covered, late, late_covered = conn.execute(
                f"SELECT COUNT(*), SUM(({recorded}) IS TRUE), SUM({at} >= ?), SUM({at} >= ? AND ({recorded}) IS TRUE) "
                f"FROM {rows} WHERE {own}", (since, since, json.dumps(ran))).fetchone()
            covered, late, late_covered = covered or 0, late or 0, late_covered or 0
            if name == "Start time recorded":  # a session without it is in no period
                late = late_covered = 0
            checks.append({"name": name, "covered": covered, "total": total, "share": round(covered / total, 4) if total else None,
                           "recent": late_covered, "recent_total": late,
                           "recent_share": round(late_covered / late, 4) if late else None, "note": note})
        return {"checks": checks}
    finally:
        conn.close()
