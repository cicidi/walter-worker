from __future__ import annotations
from ..analytics.db import get_db


def _get_db_conn():
    """Return a fresh database connection (caller must close)."""
    return get_db()


def _list_skills(provenance=None):
    """List skills from ~/.coworker/skills/ directory."""
    import json
    from pathlib import Path
    skills_dir = Path.home() / ".coworker" / "skills"
    if not skills_dir.exists():
        return []
    result = []
    for d in skills_dir.iterdir():
        if not d.is_dir():
            continue
        usage_path = d / "usage.json"
        meta = {}
        if usage_path.exists():
            try:
                meta = json.loads(usage_path.read_text())
            except Exception:
                pass
        if provenance and meta.get("provenance") != provenance:
            continue
        meta["name"] = d.name
        result.append(meta)
    return result


# Upper bound for listing a whole mem0 store (get_all defaults to 20). Listing
# ~2.5k entries takes ~0.1 s.
_ALL_ENTRIES = 100_000


def _count_agent_experiences(mem0_client=None):
    """Count mem0 entries with agent provenance.

    Uses list_entries, not search: search bumps use_count and last_used on
    every hit, so counting with search(top_k=1000) rewrote 1000 entries per
    page load (~16 s) and capped the count at 1000.
    """
    try:
        from coworker.memory.mem0_client import Mem0Client
        if mem0_client is None:
            mem0_client = Mem0Client.from_config()
        return len(mem0_client.list_entries(filters={"provenance": "agent"}, top_k=_ALL_ENTRIES))
    except Exception:
        return 0


def _count_pending():
    """How many drafts wait for a decision. A decided or expired draft keeps its file."""
    from coworker.memory.pending import list_pending
    return sum(item.get("status") == "pending" for item in list_pending())


def _uses(conn) -> dict[str, list[tuple[str, str]]]:
    """Skill or command name → (session, time) of each use: loaded through the Skill tool, or typed as /name."""
    uses: dict[str, list[tuple[str, str]]] = {}
    for name, session, ts in conn.execute("""
            SELECT COALESCE(json_extract(args, '$.skill'), json_extract(args, '$.name')), session_id, ts
            FROM tool_calls WHERE tool = 'Skill' AND json_valid(args)
            UNION ALL
            SELECT LTRIM(SUBSTR(content, INSTR(content, '<command-name>') + 14,
                                INSTR(content, '</command-name>') - INSTR(content, '<command-name>') - 14), '/'), session_id, ts
            FROM messages WHERE type = 'user' AND LTRIM(content, ' \n') LIKE '<command-%</command-name>%'"""):
        if name:
            uses.setdefault(name, []).append((session, ts or ""))
    return uses


def _installed(name: str) -> bool:
    """Whether Claude Code finds it: ~/.coworker/skills is walter-worker's own store, which no session reads."""
    from pathlib import Path
    claude = Path.home() / ".claude"
    return (claude / "skills" / name / "SKILL.md").is_file() or (claude / "commands" / f"{name}.md").is_file()


def evolution_inputs() -> tuple[list[dict], int, int]:
    """The three inputs the score is defined over, read from analytics.db.

    Spec §7: "Collection: logged to analytics.db per session ... Exact formulas
    + dashboard -> impl detail, not spec." So analytics.db is the source, and
    this is the one place that reads it — `coworker memory metrics` used to
    compute its own score from a separate JSON store that nothing wrote, and
    therefore always reported 0.

    Returns (agent-created skills, sessions that used one of them, total sessions).
    The second was the sessions that used any skill at all, which made the reuse
    rate 29% when 1% of the sessions had used a skill an agent wrote.
    """
    conn = _get_db_conn()
    try:
        skills = _list_skills(provenance="agent")
        total = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        uses = _uses(conn)
    finally:
        conn.close()
    for skill in skills:
        skill["sessions"] = len({session for session, _ in uses.get(skill["name"], [])})
    used = {session for skill in skills for session, _ in uses.get(skill["name"], [])}
    return skills, len(used), total


def evolution_score(skills, sessions_with_auto, total_sessions):
    """Compute an evolution score 0-100.

    There is no base offset. This added 30 unconditionally, so a brand-new
    install with an empty database reported 30/100 — a score that says the
    agent has evolved 30% before it has done anything, and which can never read
    lower than that. The floor was arithmetic, not signal.

    Only skills that a session used count, so creating skills cannot raise the
    score on its own: ten unused skills used to be worth 50 points, which
    measures hoarding rather than improvement.
    """
    reuse = sessions_with_auto / max(total_sessions, 1)
    active_skills = sum(1 for s in skills if s.get("state") == "active" and s.get("sessions"))
    return min(100, int(reuse * 40 + active_skills * 5))


def query_evolution_overview():
    """Stat cards for the Evolution page."""
    skills, sessions_with_auto, total_sessions = evolution_inputs()
    return {
        "auto_trained_skills": len(skills),
        "auto_trained_experiences": _count_agent_experiences(),
        "pending_review": _count_pending(),
        "skill_reuse_rate": round(sessions_with_auto / max(total_sessions, 1), 4),
        "evolution_score": evolution_score(skills, sessions_with_auto, total_sessions),
    }


def query_evolution_skills(auto_train: bool = True, project: str = "", status: str = "active"):
    """Skill list for the Evolution page."""
    conn = _get_db_conn()
    try:
        all_skills = _list_skills()
        total_sessions = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        uses = _uses(conn)
        results = []
        for skill in all_skills:
            if auto_train and skill.get("provenance") != "agent":
                continue
            if status != "all" and skill.get("state", "active") != status:
                continue
            # What was recorded, not usage.json: its total_calls and last_used
            # are written once, when the skill is made.
            used = sorted(uses.get(skill["name"], []), key=lambda use: use[1])
            sessions = list(dict.fromkeys(session for session, _ in used))
            results.append({
                "name": skill["name"],
                "provenance": skill.get("provenance", "manual"),
                "state": skill.get("state", "active"),
                "created_at": skill.get("created_at", ""),
                "total_calls": len(used),
                "sessions_invoked": len(sessions),
                "last_used": used[-1][1] if used else "",
                "reuse_rate": round(len(sessions) / max(total_sessions, 1), 2),
                "session_ids": sessions,
                "installed": _installed(skill["name"]),
            })
        return results
    finally:
        conn.close()


def query_evolution_experiences(auto_train: bool = True, project: str = "", status: str = "active"):
    """Experience list for the Evolution page (reads from mem0)."""
    try:
        from coworker.memory.mem0_client import Mem0Client
        mem0 = Mem0Client.from_config()
    except Exception:
        return []
    filters: dict = {}
    if project:
        filters["project"] = project
    if auto_train:
        filters["provenance"] = "agent"
    if status != "all":
        filters["state"] = status
    # list_entries, not search: search bumps use_count/last_used on every hit,
    # so each page view rewrote 200 entries. Newest first, then the first 200.
    raw = mem0.list_entries(filters=filters, top_k=_ALL_ENTRIES)
    raw = sorted(raw, key=lambda r: r.get("created_at") or "", reverse=True)[:200]
    return [
        {
            "id": r.get("id", ""),
            "memory": r.get("memory", ""),
            "provenance": r.get("metadata", {}).get("provenance", "manual"),
            "topic": r.get("metadata", {}).get("topic", ""),
            "project": r.get("metadata", {}).get("project", ""),
            "source_session": r.get("metadata", {}).get("source_session", ""),
            "use_count": r.get("metadata", {}).get("use_count", 0),
            "last_used": r.get("metadata", {}).get("last_used", ""),
            "state": r.get("metadata", {}).get("state", "active"),
        }
        for r in raw
    ]


def query_evolution_pending():
    """Pending review queue items."""
    try:
        from coworker.memory.pending import list_pending
        return list_pending()
    except Exception:
        return []


#: Kept so existing callers and tests keep working.
_compute_evolution_score = evolution_score
