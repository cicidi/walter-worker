import base64
import binascii
import html
import importlib.util
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Annotated
from importlib.resources import files as resource_files


from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from ..analytics import outcome
from . import live, local_files, queries, queries_memory_roi, queries_v2
from .spec_progress import PAGES

logger = logging.getLogger(__name__)

app = FastAPI(title="Coworker Analytics Dashboard")


def _credentials_ok(scope, user: str, password: str) -> bool:
    """True when the request's Basic Authorization header matches."""
    header = dict(scope.get("headers") or []).get(b"authorization", b"")
    scheme, _, token = header.partition(b" ")
    if scheme.lower() != b"basic":
        return False
    try:
        given_user, _, given_pw = base64.b64decode(token, validate=True).partition(b":")
    except (binascii.Error, ValueError):
        return False
    # Compare both halves every time so timing does not reveal which was wrong.
    user_ok = secrets.compare_digest(given_user, user.encode())
    pw_ok = secrets.compare_digest(given_pw, password.encode())
    return user_ok and pw_ok


#: Wrong passwords allowed from one address inside AUTH_FAIL_WINDOW seconds
#: before that address is locked out for the rest of the window. A typo or
#: three is fine; a dictionary run is not.
AUTH_FAIL_LIMIT = 10
AUTH_FAIL_WINDOW = 300
_auth_failures: dict[str, list[float]] = {}


def _now() -> float:
    return time.monotonic()


def _lockout_seconds(address: str) -> int:
    """Seconds this address stays locked out; 0 when it may try."""
    recent = [t for t in _auth_failures.get(address, ()) if _now() - t < AUTH_FAIL_WINDOW]
    if recent:
        _auth_failures[address] = recent
    else:
        _auth_failures.pop(address, None)
    if len(recent) < AUTH_FAIL_LIMIT:
        return 0
    return max(1, int(AUTH_FAIL_WINDOW - (_now() - recent[0])) + 1)


def _record_failure(address: str) -> None:
    if len(_auth_failures) > 10_000:  # a spray from many addresses must not grow this without bound
        for key in [k for k, v in _auth_failures.items() if _now() - v[-1] >= AUTH_FAIL_WINDOW]:
            del _auth_failures[key]
    _auth_failures.setdefault(address, []).append(_now())


#: The names a browser on this machine calls the server by.
LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]"}


def _local_host(scope) -> bool:
    """Whether the request was addressed to this machine by a local name.

    A foreign site can point its own name at 127.0.0.1 (DNS rebinding). The
    browser then takes the dashboard for a part of that site and lets it read
    every answer and send the write header. The name in Host gives it away.
    """
    host = dict(scope.get("headers") or []).get(b"host", b"").decode("latin-1").lower()
    return re.sub(r":\d+$", "", host) in LOCAL_HOSTS


class BasicAuthMiddleware:
    """HTTP Basic Auth on every request.

    On only when COWORKER_DASHBOARD_PASSWORD is set (user name from
    COWORKER_DASHBOARD_USER, default "coworker"), so a loopback-only dashboard
    asks for none; it answers only to LOCAL_HOSTS instead. With a password a
    rebound name needs no check: the browser has no login for it. Both are read
    per request, so tests and restarts see the current value. The CLI refuses to listen beyond loopback without a password.

    An address that sends AUTH_FAIL_LIMIT wrong passwords within
    AUTH_FAIL_WINDOW seconds gets 429 until the window passes, whatever it
    sends, so a guesser cannot tell when it hit the right one. Requests with
    no credentials do not count: a browser's first request never has any.
    """

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        password = os.environ.get("COWORKER_DASHBOARD_PASSWORD", "")
        if scope["type"] == "websocket":  # none is offered: a browser lets any site open one to this machine
            return await send({"type": "websocket.close", "code": 1008})
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        if not password:
            if _local_host(scope):
                return await self.inner(scope, receive, send)
            await send({"type": "http.response.start", "status": 403,
                        "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
            return await send({"type": "http.response.body", "body": b"Open the dashboard as localhost or 127.0.0.1, "
                               b"or set COWORKER_DASHBOARD_PASSWORD to use another name.\n"})
        address = (scope.get("client") or ("unknown",))[0]
        wait = _lockout_seconds(address)
        if not wait:
            user = os.environ.get("COWORKER_DASHBOARD_USER", "coworker")
            if _credentials_ok(scope, user, password):
                return await self.inner(scope, receive, send)
            if dict(scope.get("headers") or []).get(b"authorization"):
                _record_failure(address)
        if wait:
            await send({
                "type": "http.response.start",
                "status": 429,
                "headers": [(b"retry-after", str(wait).encode()), (b"content-type", b"text/plain; charset=utf-8")],
            })
            await send({"type": "http.response.body", "body": b"Too many wrong passwords. Try again later.\n"})
            return
        await send({
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"www-authenticate", b'Basic realm="coworker dashboard", charset="UTF-8"'),
                (b"content-type", b"text/plain; charset=utf-8"),
            ],
        })
        await send({"type": "http.response.body", "body": b"Authentication required\n"})


app.add_middleware(BasicAuthMiddleware)

#: Header every state-changing request must carry. Its only job is to not be
#: settable by a foreign page.
CSRF_HEADER = "X-Coworker-Dashboard"


async def require_dashboard_header(
    x_coworker_dashboard: str = Header(default=""),
) -> None:
    """Reject a state-changing request a foreign page could have made.

    The write endpoints approve and reject skills, rewrite ~/CLAUDE.local.md and
    reset the circuit breaker. A cross-origin form POST needs no preflight, so
    without this any page the user happens to visit could reach them on
    localhost — the response would be unreadable to that page, but the side
    effect is the point. Requiring a custom header forces a preflight, which
    this server does not answer.

    Binding to loopback is not a substitute: the attacker is the user's own
    browser, which is on loopback.
    """
    if x_coworker_dashboard != "1":
        raise HTTPException(
            status_code=403,
            detail=(
                f"Missing {CSRF_HEADER} header. State-changing endpoints refuse "
                f"requests a foreign page could have sent."
            ),
        )


#: How many rows to return. SQLite takes a negative LIMIT for no limit at all.
Limit = Annotated[int, Query(ge=1)]

#: Attach to every route that mutates anything.
RequireDashboard = Depends(require_dashboard_header)

LOOPBACK = ("127.0.0.1", "::1", "::ffff:127.0.0.1")
PROXY_HEADERS = (b"forwarded", b"x-forwarded-for", b"x-forwarded-host", b"x-real-ip")


def from_this_machine(request: Request) -> bool:
    """Whether a request was sent on this machine, to this machine's own name (DSGN-DI).

    The server listens on every network interface, and one request reaches a
    session's terminal: an answer. That one is taken only from a browser on
    this machine. The address it came from must be the loopback one; a
    request a proxy passed on has that address too, so one that carries a
    proxy's headers is refused; and the name it was sent to must be a local
    one, so a foreign name pointed at this machine is refused.
    """
    headers = dict(request.scope.get("headers") or [])
    return (bool(request.client) and request.client.host in LOOPBACK and _local_host(request.scope)
            and not any(name in headers for name in PROXY_HEADERS))


@app.get("/api/overview")
def api_overview():
    return queries.query_overview()


@app.get("/api/sessions")
def api_sessions(limit: Limit = 50):
    return queries.query_sessions(limit)


@app.get("/api/sessions/{session_id}")
def api_session_detail(session_id: str):
    return queries.query_session_detail(session_id)


@app.get("/api/skills")
def api_skills():
    return queries.query_skills()


@app.get("/api/tools")
def api_tools():
    return queries.query_tools()


@app.get("/api/files")
def api_files(project: str = None, file_type: str = None):
    return queries.query_files(project, file_type)


@app.get("/api/knowledge")
def api_knowledge():
    return queries.query_knowledge()


@app.get("/api/features")
def api_features():
    return queries.query_features()


@app.get("/api/sessions/{session_id}/timeline")
def api_session_timeline(session_id: str):
    return queries.query_session_timeline(session_id)


@app.get("/api/sessions/{session_id}/summary")
def api_session_summary(session_id: str):
    """What the session did, as last written; null when nothing is."""
    return outcome.read(session_id)


@app.post("/api/sessions/{session_id}/summary", dependencies=[RequireDashboard])
def api_session_summary_write(session_id: str):
    """Ask Claude Haiku (the cloud model cloud_llm allows as backup) for a new summary and overwrite the stored one; a failure leaves it (DSGN-H)."""
    from coworker.memory.llm import ModelUnavailable

    try:
        return outcome.generate(session_id)
    except outcome.Unknown:
        raise HTTPException(status_code=404, detail="No such session, or it holds no prompt to summarise.")
    except outcome.Busy:
        raise HTTPException(status_code=409, detail="A summary of this session is already being written.")
    except outcome.NoKey:
        raise HTTPException(status_code=503, detail="The model is not available: the server has no claude command, "
                            "and cloud_llm allows no cloud model with its key set.")
    except ModelUnavailable:
        raise HTTPException(status_code=503, detail="The model is not available: Claude Haiku did not answer, and "
                            "cloud_llm allows no other model. The stored summary is unchanged.")
    except outcome.Failed as e:
        raise HTTPException(status_code=502, detail=f"The model gave no usable summary ({e}). The stored one is unchanged.")


@app.post("/api/sessions/{session_id}/offers", dependencies=[RequireDashboard])
def api_session_offer_accept(session_id: str, name: str):
    """Put an offered method with the skills that wait for approval (DSGN-L)."""
    try:
        return outcome.accept(session_id, name)
    except outcome.Unknown:
        raise HTTPException(status_code=404, detail="The summary of this session holds no such offer.")
    except outcome.Taken:
        raise HTTPException(status_code=409, detail="There is a draft of this name from another session. See the Evolution page.")


@app.get("/api/skill-sessions")
def api_skill_sessions():
    return queries.query_skill_sessions()


@app.get("/api/top-files")
def api_top_files(limit: Limit = 50):
    return queries.query_top_files(limit)


@app.get("/api/file-summary")
def api_file_summary():
    return queries.query_file_summary()


@app.get("/api/file-stats")
def api_file_stats():
    return queries.query_file_stats()


# ---------------------------------------------------------------------------
# Graph page endpoints (Spec §7.2)
# ---------------------------------------------------------------------------


@app.get("/api/graph")
def api_graph():
    """Return memory graph data for visualization.

    Spec §7.2: Node color by type, edge thickness by weight.
    Returns nodes + edges with computed effective weights.
    """
    from coworker.memory.storage import load_graph
    from coworker.memory.decay import compute_effective_weight, query_filter

    graph = load_graph()
    nodes_out = []
    edges_out = []

    for node in graph.nodes:
        nodes_out.append({
            "id": node.id,
            "label": node.label or node.id,
            "type": node.type,
            "provenance": node.provenance,
            "source_file": node.source_file,
            "community": node.community,
            "session_count": node.session_count,
            "sessions": node.metadata.get("sessions", []),
        })

    for edge in graph.links:
        ew = compute_effective_weight(edge.base_weight, edge.last_traversed_at)
        qf = query_filter(ew)
        edges_out.append({
            "source": edge.source,
            "target": edge.target,
            "relation": edge.relation,
            "confidence": edge.confidence,
            "base_weight": edge.base_weight,
            "effective_weight": ew,
            "filter": qf,
            "provenance": edge.provenance,
        })

    return {
        "schema_version": graph.schema_version,
        "scan": graph.scan,
        "nodes": nodes_out,
        "edges": edges_out,
        "stats": {
            "total_nodes": len(nodes_out),
            "total_edges": len(edges_out),
            "by_type": _count_by(nodes_out, "type"),
            "by_filter": _count_by(edges_out, "filter"),
        },
    }


def _count_by(items: list[dict], key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        v = item.get(key, "unknown")
        counts[v] = counts.get(v, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# Evolution page endpoints (Spec §11.1)
# ---------------------------------------------------------------------------


@app.get("/api/evolution/overview")
def api_evolution_overview():
    return queries.query_evolution_overview()


@app.get("/api/evolution/skills")
def api_evolution_skills(auto_train: bool = True, project: str = "", status: str = "active"):
    return queries.query_evolution_skills(auto_train=auto_train, project=project, status=status)


@app.get("/api/evolution/skills/{name}")
def api_evolution_skill_detail(name: str):
    skills = queries.query_evolution_skills(auto_train=False, status="all")
    for s in skills:
        if s["name"] == name:
            # Enrich with SKILL.md content for review
            s["content"] = ""
            s["description"] = s.get("description", "")
            skill_paths = [
                Path.home() / ".coworker" / "skills" / name / "SKILL.md",
                Path("skills") / name / "SKILL.md",
            ]
            for sp in skill_paths:
                if sp.exists():
                    s["content"] = sp.read_text()
                    # Parse description from frontmatter if not already set
                    if not s["description"]:
                        text = s["content"]
                        if text.startswith("---"):
                            end = text.find("---", 3)
                            if end != -1:
                                try:
                                    import yaml
                                    fm = yaml.safe_load(text[3:end])
                                    if isinstance(fm, dict):
                                        s["description"] = fm.get("description", "")
                                        s["when_to_use"] = fm.get("when-to-use", "")
                                except Exception:
                                    pass
                    break
            return s
    raise HTTPException(status_code=404, detail=f"Skill '{name}' not found")


@app.get("/api/evolution/experiences")
def api_evolution_experiences(auto_train: bool = True, project: str = "", status: str = "active"):
    return queries.query_evolution_experiences(auto_train=auto_train, project=project, status=status)


@app.get("/api/evolution/experiences/{exp_id}")
def api_evolution_experience_detail(exp_id: str):
    try:
        from coworker.memory.mem0_client import Mem0Client
        mem0 = Mem0Client.from_config()
        entry = mem0.get(exp_id)
        return {"id": exp_id, "memory": entry.get("memory", ""), "metadata": entry.get("metadata", {})}
    except Exception:
        raise HTTPException(status_code=404, detail=f"Experience '{exp_id}' not found")


@app.get("/api/evolution/pending")
def api_evolution_pending():
    return queries.query_evolution_pending()


@app.post("/api/evolution/approve/{item_id}", dependencies=[RequireDashboard])
def api_evolution_approve(item_id: str):
    from coworker.memory.pending import approve, failures
    ok = approve(item_id)
    if not ok:
        if why := failures(item_id):
            raise HTTPException(status_code=409, detail=f"It failed the safety check and is rejected: {'; '.join(why)}")
        raise HTTPException(status_code=404, detail=f"Pending item '{item_id}' not found")
    return {"status": "approved", "id": item_id}


@app.post("/api/evolution/reject/{item_id}", dependencies=[RequireDashboard])
def api_evolution_reject(item_id: str):
    from coworker.memory.pending import reject
    ok = reject(item_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Pending item '{item_id}' not found")
    return {"status": "rejected", "id": item_id}


@app.post("/api/evolution/skills/{name}/status", dependencies=[RequireDashboard])
def api_evolution_skill_status(name: str, status: str = "active"):
    """Change a skill's status: active, pending, or inactive."""
    from pathlib import Path

    valid = {"active", "pending", "inactive"}
    if status not in valid:
        raise HTTPException(status_code=400, detail=f"Invalid status '{status}'. Use: {', '.join(valid)}")

    usage_path = Path.home() / ".coworker" / "skills" / name / "usage.json"
    if not usage_path.exists():
        raise HTTPException(status_code=404, detail=f"Skill '{name}' not found in ~/.coworker/skills/")

    try:
        data = json.loads(usage_path.read_text())
        data["state"] = status
        usage_path.write_text(json.dumps(data, indent=2))
        return {"status": "ok", "name": name, "state": status}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------------------------------------------------------------------------
# Enhanced monitoring endpoints
# ---------------------------------------------------------------------------


@app.get("/api/projects")
def api_projects():
    """Project comparison — side-by-side metrics."""
    return queries.query_projects()


@app.get("/api/hotspots")
def api_hotspots(limit: Limit = 30):
    """Most frequently modified files with churn metrics."""
    return queries.query_file_hotspots(limit)


@app.get("/api/activity")
def api_activity(hours: int = 24):
    """Hourly activity breakdown."""
    return queries.query_activity_timeline(hours)


@app.get("/api/errors")
def api_errors():
    """Error patterns across tools and sessions."""
    tool_errors = queries.query_error_patterns()
    session_errors = queries.query_session_errors(10)
    return {"tool_errors": tool_errors, "session_errors": session_errors,
            "unknown_status": queries.query_unknown_error_status()}


@app.get("/api/memory-stats")
def api_memory_stats():
    """Memory platform health."""
    return queries.query_memory_stats()


@app.post("/api/memory/refresh-snapshot", dependencies=[RequireDashboard])
def api_memory_refresh():
    """Trigger CLAUDE.local.md snapshot refresh."""
    from coworker.memory.inject import build_snapshot, inject_into_local_md
    from coworker.memory.mem0_client import Mem0Client
    try:
        mem0 = Mem0Client.from_config()
        import os
        local_md = os.path.expanduser("~/CLAUDE.local.md")
        snapshot = build_snapshot(mem0)
        inject_into_local_md(str(local_md), snapshot)
        return {"status": "refreshed"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/memory/reset-circuit", dependencies=[RequireDashboard])
def api_memory_reset_circuit():
    """Reset the circuit breaker."""
    from coworker.memory.safety import reset_circuit_breaker
    reset_circuit_breaker()
    return {"status": "reset"}


@app.get("/api/session-errors")
def api_session_errors(limit: Limit = 20):
    """Sessions with the most errors."""
    return queries.query_session_errors(limit)


@app.get("/api/cost-analytics")
def api_cost_analytics():
    return queries.query_cost_analytics()


@app.get("/api/models")
def api_models():
    return queries.query_models()


@app.get("/api/model-usage")
def api_model_usage():
    return queries.query_model_usage()


@app.get("/api/efficiency")
def api_efficiency():
    return queries.query_efficiency_insights()


@app.get("/api/data-quality")
def api_data_quality():
    return queries.query_data_quality()


# ═══════════════════════════════════════════════════════
# Restored original endpoints (required by dashboard.js)
# ═══════════════════════════════════════════════════════

@app.get("/api/sessions/{session_id}/messages")
def api_session_messages(session_id: str):
    return queries.query_session_messages(session_id)


@app.get("/api/skill-detail")
def api_skill_detail(name: str = None, days: int = 1):
    return queries.query_skill_detail(name, days)


@app.get("/api/skill-timeline")
def api_skill_timeline(name: str, days: int = 1):
    return queries.query_skill_timeline(name, days)


@app.get("/api/tool-detail")
def api_tool_detail(tool: str = None):
    return queries.query_tool_detail(tool)


@app.get("/api/tool-sessions")
def api_tool_sessions(tool: str, limit: Limit = 50):
    return queries.query_tool_sessions(tool, limit)


@app.get("/api/file-detail")
def api_file_detail(file_path: str = None, project: str = None, limit: Limit = 200):
    return queries.query_file_detail(file_path, project, limit)


@app.get("/api/daily-sessions")
def api_daily_sessions(days: int = 14):
    return queries.query_daily_sessions(days)


def _sessions_using_skill(name: str) -> list[str]:
    """Session ids in which this skill appears.

    A Skill tool call names its target in the args JSON — `{"skill": "name"}` —
    and calls made *inside* a skill carry it in parent_skill, so both are
    matched.

    Both endpoints that need this share the predicate. One of them compared
    `tool` to two different values, which no row can satisfy: it returned
    nothing always, so the dashboard's per-skill session count read "—" for
    every skill and the green sessions badge never rendered.

    Do not "simplify" this to `tool = ?`. It reads like the obvious spelling and
    is unsatisfiable, since `tool` is already known to be 'Skill'.
    """
    conn = queries._get_db_conn()
    try:
        rows = conn.execute(
            "SELECT DISTINCT session_id FROM tool_calls "
            "WHERE (tool = 'Skill' AND args LIKE ?) OR parent_skill = ?",
            (f"%{name}%", name),
        ).fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()


@app.get("/api/skill-session-ids")
def api_skill_session_ids(name: str):
    return _sessions_using_skill(name)


@app.get("/api/skill-mentions")
def api_skill_mentions(name: str):
    return _sessions_using_skill(name)


@app.get("/api/knowledge/{knowledge_id}/sessions")
def api_knowledge_sessions(knowledge_id: int):
    return queries.query_knowledge_sessions(knowledge_id)


# ── v2: the redesigned dashboard. Every route takes the global filters. ──────

def _filters(ide: str = "", model: str = "", project: str = "", days: int = 0,
             scripted: bool = False) -> queries_v2.Filters:
    return queries_v2.Filters(ide=ide, model=model, project=project, days=max(0, days),
                              ran=queries_v2.ran_by_script(), scripted=scripted)


V2Filters = Depends(_filters)


@app.get("/api/v2/filters")
def api_v2_filters(f: queries_v2.Filters = V2Filters):
    return queries_v2.filter_options(f)


@app.get("/api/v2/pulse")
def api_v2_pulse(f: queries_v2.Filters = V2Filters):
    return queries_v2.pulse(f)


@app.get("/api/v2/friction")
def api_v2_friction(f: queries_v2.Filters = V2Filters):
    return queries_v2.friction(f)


@app.get("/api/v2/friction/tool")
def api_v2_friction_tool(tool: str, f: queries_v2.Filters = V2Filters):
    return queries_v2.friction_tool(tool, f)


@app.get("/api/v2/adoption")
def api_v2_adoption(f: queries_v2.Filters = V2Filters):
    return queries_v2.adoption(f)


@app.get("/api/v2/adoption/sessions")
def api_v2_adoption_sessions(key: str, f: queries_v2.Filters = V2Filters):
    return queries_v2.adoption_sessions(key, f)


@app.get("/api/v2/prompts")
def api_v2_prompts(f: queries_v2.Filters = V2Filters):
    return queries_v2.prompts(f)


@app.get("/api/v2/shape")
def api_v2_shape(f: queries_v2.Filters = V2Filters):
    return queries_v2.shape(f)


@app.get("/api/v2/cost")
def api_v2_cost(f: queries_v2.Filters = V2Filters):
    return queries_v2.cost(f)


@app.get("/api/v2/sessions")
def api_v2_sessions(limit: int = 50, offset: int = 0, sort: str = "recent",
                    f: queries_v2.Filters = V2Filters):
    return queries_v2.sessions(f, limit=limit, offset=offset, sort=sort)


@app.get("/api/v2/sessions/live")
def api_v2_sessions_live(request: Request):
    body = live.live_sessions()
    # The page draws the buttons only where an answer would be taken (DSGN-DI).
    body["can_send"] = from_this_machine(request)
    return body


@app.post("/api/v2/sessions/{session_id}/answer", dependencies=[RequireDashboard])
async def api_v2_session_answer(session_id: str, request: Request):
    """Gives one answer to what a session waits on: the key of an answer, or a line of text (DSGN-DH).

    The text is never logged; the log says only which kind of answer went to which session.
    """
    if not from_this_machine(request):
        raise HTTPException(status_code=403, detail="An answer is taken only from a browser on this machine.")
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict) or not isinstance(body.get("mark"), str):
        raise HTTPException(status_code=422, detail="The answer names no question.")
    key, text = body.get("key"), body.get("text")
    if (key is None) == (text is None) or not isinstance(key or text, str):
        raise HTTPException(status_code=422, detail="Send the key of one answer, or a line of text.")
    if text is not None and not (0 < len(text.strip()) and len(text) <= live.answers.TEXT_LIMIT):
        raise HTTPException(status_code=422, detail=f"A typed answer is 1 to {live.answers.TEXT_LIMIT} characters.")
    status, stopped = await run_in_threadpool(live.answer, session_id, body["mark"], key, text)
    logger.info("answer to session %s: %s, %s", session_id, "text" if text is not None else "key",
                "sent" if status == 200 else "refused")
    if status != 200:
        raise HTTPException(status_code=status, detail=stopped)
    return {"sent": True}


@app.get("/api/v2/sessions/{session_id}/resume")
def api_v2_session_resume(session_id: str):
    return queries_v2.session_resume(session_id)


@app.get("/api/v2/tools")
def api_v2_tools(f: queries_v2.Filters = V2Filters):
    return queries_v2.tools(f)


@app.get("/api/v2/tools/sessions")
def api_v2_tool_sessions(tool: str, f: queries_v2.Filters = V2Filters):
    return queries_v2.tool_sessions(tool, f)


@app.get("/api/v2/files")
def api_v2_files(f: queries_v2.Filters = V2Filters):
    return queries_v2.files(f)


@app.get("/api/v2/projects")
def api_v2_projects(f: queries_v2.Filters = V2Filters):
    return queries_v2.projects(f)


@app.get("/api/v2/health")
def api_v2_health():
    return queries_v2.health(ran=queries_v2.ran_by_script())


@app.get("/api/v2/memory-roi")
def api_v2_memory_roi():
    return queries_memory_roi.memory_roi(ran=queries_v2.ran_by_script())


@app.get("/api/v2/memory/graph-answer")
def api_v2_graph_answer(q: str):
    return queries_memory_roi.graph_answer(q)


@app.get("/api/v2/memories")
def api_v2_memories(q: str = "", project: str = "", type: str = "", state: str = "", limit: Limit = 200):
    return queries_memory_roi.memories(q=q, project=project, type_=type, state=state, limit=limit)


@app.get("/api/v2/rules")
def api_v2_rules():
    """The standing rules, with where the file lives."""
    from coworker.rules import load_rules, rules_path

    rules = load_rules()
    return {
        "path": str(rules_path()),
        "total": len(rules),
        "enabled": sum(1 for r in rules if r.enabled),
        "rules": [r.model_dump() for r in rules],
    }


@app.post("/api/v2/rules/{rule_id}", dependencies=[RequireDashboard])
def api_v2_rule_set(rule_id: str, enabled: bool):
    """Switch one rule on or off and write the change into the folders that take the rules."""
    from coworker.adapters.claude import sync_rules
    from coworker.rules import set_enabled

    try:
        rule = set_enabled(rule_id, enabled)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Rule '{rule_id}' not found")
    return {**rule.model_dump(), "synced": sync_rules()}


@app.get("/api/v2/flags")
def api_v2_flags():
    """The feature flags: new behaviours and installed skills, each on or off."""
    from coworker.flags import flags_path, listing

    rows = listing()
    return {"path": str(flags_path()), "total": len(rows),
            "on": sum(1 for r in rows if r["on"]), "flags": rows}


@app.post("/api/v2/flags/{name}", dependencies=[RequireDashboard])
def api_v2_flag_set(name: str, on: bool):
    """Switch one flag on or off. Takes effect at the next call that reads it."""
    from coworker.flags import set_flag

    try:
        return {"name": name, "on": set_flag(name, on)}
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Flag '{name}' not found")


class RevalidatedStatic(StaticFiles):
    """Static files the browser must revalidate before reuse.

    The page is ES modules that import each other by plain path, so a version
    query on the entry file does not reach the rest. Without this, a browser
    can keep running last week's ui.js against this week's main.js.
    """

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


SPECS_URL = "/specs"
DASHBOARD_URL = "/dashboard/"

# The links put on each page of a project's specs and on each file page. Those
# pages are built by a builder that knows nothing of this site, so the way up to
# the list of every project's specs and to the home page is added as they are
# served: a thin bar above the page, the first thing seen (DSGN-CA, ARD-CY).
# The styles are the bar's own, because the page's stylesheet is the project's.
SITE_BAR = (
    '<nav aria-label="Site" style="position:relative;z-index:2147483000;display:flex;flex-wrap:wrap;'
    "gap:.55rem;align-items:center;margin:0;padding:.35rem 1rem;border-bottom:1px solid #2d5b86;"
    "background:#081a2b;color:#7c97b1;font:14px/1.4 Inter,'Segoe UI',system-ui,sans-serif\">"
    '<a href="/" style="color:#d98a3a">&larr; Home</a><span>/</span>'
    '<a href="{specs}/" style="color:#d98a3a">All specs</a><span>/</span>'
    '<span style="color:#eef3f8">{project}</span><span>&middot;</span>'
    '<a href="{dashboard}" style="color:#d98a3a">Dashboard</a></nav>'
)
BODY_TAG = re.compile(r"<body\b[^>]*>", re.IGNORECASE)


# A spec page can come from any branch of any project, and it may run scripts.
# The sandbox gives it an origin of its own, so a script in it can neither read
# the dashboard's data nor send a request the dashboard would take for its own.
# Every file gets it, not only the pages: an SVG opened by itself runs scripts too.
SPEC_HEADERS = {
    "Cache-Control": "no-cache",
    "Content-Security-Policy": "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox allow-downloads",
}


def with_site_bar(page: str, project: str) -> str:
    """A project's spec page with the way up put in it."""
    bar = SITE_BAR.format(specs=SPECS_URL, dashboard=DASHBOARD_URL, project=html.escape(project))
    body = BODY_TAG.search(page)
    return page[:body.end()] + bar + page[body.end():] if body else bar + page


def web_dir() -> Path:
    """The website folder of the checkout this server is installed from (web/README.md)."""
    return Path(os.environ.get("COWORKER_WEB_DIR") or Path(__file__).resolve().parents[3] / "web")


@app.get("/api/v2/site")
def api_v2_site():
    """What this server offers beside the dashboard, so the page can link to it."""
    listed = (web_dir() / "specs" / "index.html").is_file()
    return {"specs": SPECS_URL + "/" if listed else None}


class SpecPages(StaticFiles):
    """Static files from a folder that may not exist yet: until it does, nothing is found."""

    async def __call__(self, scope, receive, send):
        # Checked on every request: the parent checks once and then fails for good.
        if not os.path.isdir(self.directory):
            raise HTTPException(status_code=404)
        await super().__call__(scope, receive, send)

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers.update(SPEC_HEADERS)
        if not (isinstance(response, FileResponse) and response.status_code == 200
                and response.media_type == "text/html"):
            return response
        # The folder a page is in is its project. The list of projects, at the
        # top, is in none and carries its own way up.
        project, *inside = Path(os.path.relpath(response.path, self.directory)).parts
        if not inside:
            return response
        page = Path(response.path).read_text(encoding="utf-8", errors="replace")
        return HTMLResponse(with_site_bar(page, project), headers=SPEC_HEADERS)


def mount_specs(target: FastAPI, folder: Path) -> None:
    """Serve every project's spec pages at /specs.

    Each entry of folder/specs is a link to a project's own docs/book/html
    (web/link_specs.py), so the links are followed. The folder need not exist
    yet: the pages appear when the links are made, with no restart.
    """
    pages = SpecPages(directory=str(folder / "specs"), html=True, follow_symlink=True, check_dir=False)

    def listing():
        """The list of every project's specs, made anew from the disk each time (ARD-CY)."""
        specs = Path(pages.directory)  # read when asked: tests point the pages elsewhere
        tool = specs.parent / "link_specs.py"
        if not tool.is_file():  # an installed package has no web folder: the written list, if any
            return None
        spec = importlib.util.spec_from_file_location("link_specs", tool)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        root = Path(os.environ.get("COWORKER_PROJECTS_ROOT") or Path.home() / "project")
        built, unbuilt = module.discover(root.resolve())
        module.link(specs, built)
        page = module.render(built, unbuilt)
        (specs / "index.html").write_text(page, encoding="utf-8")
        return HTMLResponse(page, headers=SPEC_HEADERS)

    async def specs_home():
        made = await run_in_threadpool(listing)
        written = Path(pages.directory) / "index.html"
        if made is None and not written.is_file():
            raise HTTPException(status_code=404)
        return made or HTMLResponse(written.read_text(encoding="utf-8"), headers=SPEC_HEADERS)

    # Before the mount, which would answer these addresses with the written file.
    for path in (SPECS_URL + "/", SPECS_URL + "/index.html"):
        target.add_api_route(path, specs_home, include_in_schema=False)
    target.mount(SPECS_URL, pages, name="specs")
    # A mount answers only below its path; the bare address goes to its home page.
    target.add_api_route(SPECS_URL, lambda: RedirectResponse(SPECS_URL + "/"), include_in_schema=False)


CHECKOUTS_URL = "/checkouts"


@app.get(CHECKOUTS_URL + "/{name}/{path:path}", include_in_schema=False)
async def checkout_page(name: str, path: str, request: Request):
    """A spec page of the checkout a session works in (DSGN-CK).

    Only a checkout the board has named is served, and of it only the folder
    of built pages. After a restart the board has named none yet, so it is
    asked once.
    """
    if name not in live.checkouts:
        await run_in_threadpool(live.live_sessions)
    checkout = live.checkouts.get(name)
    folder = checkout / PAGES if checkout else None
    if not folder or not folder.is_dir():
        raise HTTPException(status_code=404)
    response = await StaticFiles(directory=str(folder), html=True).get_response(path or ".", request.scope)
    response.headers.update(SPEC_HEADERS)
    if isinstance(response, FileResponse) and response.status_code == 200 and response.media_type == "text/html":
        page = Path(response.path).read_text(encoding="utf-8", errors="replace")
        return HTMLResponse(with_site_bar(page, name), headers=SPEC_HEADERS)
    return response


@app.get("/local/{name}/{path:path}", include_in_schema=False)
def local_file(name: str, path: str, panel: bool = False):
    """A rule file or a document of the checkout a session works in, as it is on the disk now (DSGN-CR).

    In the dashboard's side panel the page needs no way home: the dashboard is behind it.
    """
    if name not in live.checkouts:
        live.live_sessions()
    checkout = live.checkouts.get(name)
    file = local_files.find(checkout, path) if checkout else None
    if not file:
        raise HTTPException(status_code=404)
    page = local_files.page(file)
    if panel:  # the panel's own glass shows through
        # A frame whose page has another color scheme than the frame gets an opaque light canvas: say dark.
        see_through = ("<style>:root { color-scheme: dark; } body { background: transparent; }"
                       " header { background: rgba(16, 45, 70, 0.75); }</style>")
        return HTMLResponse(page.replace("</head>", see_through + "</head>", 1), headers=local_files.HEADERS)
    return HTMLResponse(with_site_bar(page, name), headers=local_files.HEADERS)


mount_specs(app, web_dir())

static_dir = resource_files("coworker.dashboard") / "static"
if static_dir.is_dir():
    app.mount("/", RevalidatedStatic(directory=str(static_dir), html=True), name="static")


