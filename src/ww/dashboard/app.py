import asyncio
import base64
import binascii
import html
import ipaddress
import json
import logging
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Annotated, Any
from importlib.resources import files as resource_files


import click
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .. import look, settings
from ..analytics import knowledge, outcome
from . import completion, link_specs, live, local_files, look_sample, queries, queries_memory_roi, queries_v2
from .spec_progress import PAGES
from .. import places

logger = logging.getLogger(__name__)

app = FastAPI(title="walter-worker dashboard")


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


def _on_loopback(scope) -> bool:
    """Whether the request came in on the loopback address. Unlike Host, the one who asks does not write this."""
    address = (scope.get("server") or ("",))[0]
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return address in LOCAL_HOSTS


_reading: asyncio.Task | None = None


async def _read_password() -> tuple[str, str]:
    """The password, or why it cannot be read. Requests that come during a read wait for that one.

    It can come from a slow command. In the event loop that would stop every other request, and one read for each
    request would let somebody without a login take all the threads of the server.
    """
    global _reading
    if _reading is None or _reading.done() or _reading.get_loop() is not asyncio.get_running_loop():
        _reading = asyncio.create_task(run_in_threadpool(settings.secret_or_why, "dashboard.password"))
    return await asyncio.shield(_reading)  # one who goes away does not take the read from the others


class BasicAuthMiddleware:
    """HTTP Basic Auth on every request.

    On only when the setting dashboard.password is set (user name from
    dashboard.user, default "coworker"), so a loopback-only dashboard
    asks for none; it answers only to LOCAL_HOSTS on the loopback address instead. With a password a
    rebound name needs no check: the browser has no login for it. Both are read
    per request, so tests and restarts see the current value. The CLI refuses to listen beyond loopback without a password.

    A password that is set and cannot be read closes the dashboard: 503 for every request, until it can be read.

    An address that sends AUTH_FAIL_LIMIT wrong passwords within
    AUTH_FAIL_WINDOW seconds gets 429 until the window passes, whatever it
    sends, so a guesser cannot tell when it hit the right one. Requests with
    no credentials do not count: a browser's first request never has any.
    """

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":  # none is offered: a browser lets any site open one to this machine
            return await send({"type": "websocket.close", "code": 1008})
        if scope["type"] != "http":
            return await self.inner(scope, receive, send)
        password, why = await _read_password()
        if why:
            said = f"its password cannot be read: {why}" if _on_loopback(scope) else "run `ww check` on its machine to see why"
            await send({"type": "http.response.start", "status": 503,
                        "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
            return await send({"type": "http.response.body", "body": f"The dashboard is closed: {said}\n".encode()})
        if not password:
            if _local_host(scope) and _on_loopback(scope):
                return await self.inner(scope, receive, send)
            await send({"type": "http.response.start", "status": 403,
                        "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
            return await send({"type": "http.response.body", "body": b"Open the dashboard as localhost or 127.0.0.1, "
                               b"or set WW_DASHBOARD_PASSWORD to use another name.\n"})
        address = (scope.get("client") or ("unknown",))[0]
        wait = _lockout_seconds(address)
        if not wait:
            user = settings.get("dashboard.user")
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
                (b"www-authenticate", b'Basic realm="ww dashboard", charset="UTF-8"'),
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

    The write endpoints approve and reject skills, change a skill's status and
    write a session's summary. A cross-origin form POST needs no preflight, so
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


@app.get("/api/sessions/{session_id}")
def api_session_detail(session_id: str):
    return queries.query_session_detail(session_id)


@app.get("/api/sessions/{session_id}/timeline")
def api_session_timeline(session_id: str):
    return queries.query_session_timeline(session_id)


@app.get("/api/sessions/{session_id}/summary")
def api_session_summary(session_id: str):
    """What the session did, as last written; null when nothing is."""
    return outcome.read(session_id)


@app.get("/api/sessions/{session_id}/notes")
def api_session_notes(session_id: str):
    """The notes for later sessions, as `ww knowledge summarize` stored them; null when there are none."""
    return knowledge.read_notes(session_id)


@app.post("/api/sessions/{session_id}/summary", dependencies=[RequireDashboard])
def api_session_summary_write(session_id: str):
    """Ask Claude Haiku (the cloud model cloud_llm allows as backup) for a new summary and overwrite the stored one; a failure leaves it (DSGN-H)."""
    from ww.memory.llm import ModelUnavailable

    try:
        return outcome.generate(session_id, at_most=300)  # llm.timeout can be an hour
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


# ---------------------------------------------------------------------------
# Graph page endpoints (Spec §7.2)
# ---------------------------------------------------------------------------


def _readable(ask, *args):
    """What `ask` gives. A damaged graph file is said, with its name, and is not an error of the server."""
    from ww.memory.storage import DamagedGraph

    try:
        return ask(*args)
    except DamagedGraph as error:
        raise HTTPException(status_code=409, detail=f"{error}. To put it right: ww memory init --force, which copies it to the backups first.")


@app.get("/api/graph")
def api_graph():
    """Return memory graph data for visualization.

    Spec §7.2: Node color by type, edge thickness by weight.
    Returns nodes + edges with computed effective weights.
    """
    from ww.memory.storage import load_graph
    from ww.memory.decay import compute_effective_weight, query_filter

    graph = _readable(load_graph)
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
def api_evolution_overview(mine: bool = False):
    return queries.query_evolution_overview(ran=_ran(mine))


@app.get("/api/evolution/skills")
def api_evolution_skills(auto_train: bool = True, project: str = "", status: str = "active", mine: bool = False):
    return queries.query_evolution_skills(auto_train=auto_train, project=project, status=status, ran=_ran(mine))


@app.get("/api/evolution/skills/{name}")
def api_evolution_skill_detail(name: str):
    skills = queries.query_evolution_skills(auto_train=False, status="all")
    for s in skills:
        if s["name"] == name:
            # Enrich with SKILL.md content for review
            s["content"] = ""
            s["description"] = s.get("description", "")
            skill_paths = [
                places.folder() / "skills" / name / "SKILL.md",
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


@app.get("/api/evolution/pending")
def api_evolution_pending():
    return queries.query_evolution_pending()


@app.post("/api/evolution/approve/{item_id}", dependencies=[RequireDashboard])
def api_evolution_approve(item_id: str):
    from ww.memory.pending import approve, refusal
    ok = approve(item_id)
    if not ok:
        if why := refusal(item_id):
            raise HTTPException(status_code=409, detail=why)
        raise HTTPException(status_code=404, detail=f"Pending item '{item_id}' not found")
    return {"status": "approved", "id": item_id}


@app.post("/api/evolution/reject/{item_id}", dependencies=[RequireDashboard])
def api_evolution_reject(item_id: str):
    from ww.memory.pending import reject
    ok = reject(item_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"Pending item '{item_id}' not found")
    return {"status": "rejected", "id": item_id}


@app.post("/api/evolution/skills/{name}/status", dependencies=[RequireDashboard])
def api_evolution_skill_status(name: str, status: str = "active"):
    """Change a skill's status: active, pending, or inactive."""
    valid = {"active", "pending", "inactive"}
    if status not in valid:
        raise HTTPException(status_code=400, detail=f"Invalid status '{status}'. Use: {', '.join(valid)}")

    usage_path = places.folder() / "skills" / name / "usage.json"
    if not usage_path.exists():
        raise HTTPException(status_code=404, detail=f"Skill '{name}' not found in {usage_path.parents[1]}")

    try:
        data = json.loads(usage_path.read_text())
        data["state"] = status
        usage_path.write_text(json.dumps(data, indent=2))
        return {"status": "ok", "name": name, "state": status}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/sessions/{session_id}/messages")
def api_session_messages(session_id: str):
    return queries.query_session_messages(session_id)


# ── v2: the redesigned dashboard. Every route takes the global filters. ──────

def _ran(mine: bool = False) -> tuple[str, ...]:
    """The sessions "Only mine" leaves out. Finding them reads transcripts, so it is done only when it is on."""
    return queries_v2.ran_by_script() if mine else ()


def _filters(ide: str = "", model: str = "", project: str = "", days: int = 0, mine: bool = False) -> queries_v2.Filters:
    return queries_v2.Filters(ide=ide, model=model, project=project, days=max(0, days), ran=_ran(mine))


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


@app.get("/api/v2/sessions/search")
def api_v2_sessions_search(q: str = "", f: queries_v2.Filters = V2Filters):
    """The sessions whose words hold every term of `q` (DSGN-DX)."""
    try:
        return queries_v2.search_sessions(q, f)
    except sqlite3.Error as e:
        raise HTTPException(status_code=503, detail=f"The database did not answer the search: {e}.")


@app.get("/api/v2/sessions/live")
def api_v2_sessions_live(request: Request, response: Response):
    body = live.live_sessions()
    # The page draws the buttons only where an answer would be taken (DSGN-DI).
    body["can_send"] = from_this_machine(request)
    # The command of a permission prompt goes only to this machine, and the browser keeps no copy (ARD-DM).
    response.headers["Cache-Control"] = "no-store"
    if not body["can_send"]:
        for session in body["sessions"]:
            session["ask"] = session["ask"] and live.answers.for_another_machine(session["ask"])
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


@app.post("/api/v2/sessions/{session_id}/completion", dependencies=[RequireDashboard])
async def api_v2_session_completion(session_id: str, request: Request, response: Response):
    """The whole text for what is typed in the line of a session's card, or null (DSGN-DK).

    It can hold an earlier prompt, so it is given only where an answer would be taken. The typed text is not logged.
    """
    if not from_this_machine(request):
        raise HTTPException(status_code=403, detail="A text is completed only for a browser on this machine.")
    try:
        body = await request.json()
    except ValueError:
        body = None
    typed = body.get("text") if isinstance(body, dict) else None
    if not isinstance(typed, str) or len(typed) > live.answers.TEXT_LIMIT:
        raise HTTPException(status_code=422, detail=f"Send the typed text, at most {live.answers.TEXT_LIMIT} characters.")
    response.headers["Cache-Control"] = "no-store"
    return {"text": await run_in_threadpool(_completed, session_id, typed)}


def _completed(session_id: str, typed: str) -> str | None:
    line = live.line(session_id)
    if not typed.strip() or not line:
        return None
    project, suggested, agent = line
    known = completion.Known()
    known.load()  # at each request: the server runs for weeks, and what was written since it started counts too
    return completion.complete(known, project, suggested, typed, agent)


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


@app.get("/api/v2/projects/graph")
def api_v2_project_graph():
    from . import graphs

    return graphs.project_graph()


@app.get("/api/v2/skills/order")
def api_v2_skill_order():
    from . import graphs

    return graphs.skill_order()


@app.get("/api/v2/usage")
def api_v2_usage(f: queries_v2.Filters = V2Filters):
    return queries_v2.usage(f)


@app.get("/api/v2/health")
def api_v2_health(mine: bool = False):
    return queries_v2.health(ran=_ran(mine))


@app.get("/api/v2/memory-roi")
def api_v2_memory_roi(mine: bool = False):
    return queries_memory_roi.memory_roi(ran=_ran(mine))


@app.get("/api/v2/memory/graph-answer")
def api_v2_graph_answer(q: str):
    return _readable(queries_memory_roi.graph_answer, q)


@app.get("/api/v2/memory/own")
def api_v2_own_notes(q: str = "", project: str = "", type: str = "", limit: Limit = 200, mine: bool = False):
    return queries_memory_roi.own_notes(q=q, project=project, type_=type, limit=limit, ran=_ran(mine))


@app.get("/api/v2/memories")
def api_v2_memories(q: str = "", project: str = "", type: str = "", state: str = "", limit: Limit = 200, mine: bool = False):
    return queries_memory_roi.memories(q=q, project=project, type_=type, state=state, limit=limit, ran=_ran(mine))


@app.get("/api/v2/rules")
def api_v2_rules():
    """The standing rules, with where the file lives."""
    from ww.rules import RulesError, load_rules, rules_path

    try:
        rules = load_rules()
    except RulesError as error:
        raise HTTPException(status_code=409, detail=error.message)
    return {
        "path": str(rules_path()),
        "total": len(rules),
        "enabled": sum(1 for r in rules if r.enabled),
        "rules": [r.model_dump() for r in rules],
    }


@app.post("/api/v2/rules/{rule_id}", dependencies=[RequireDashboard])
def api_v2_rule_set(rule_id: str, enabled: bool):
    """Switch one rule on or off and write the change into the folders that take the rules."""
    from ww.rules import NotSwitched, set_enabled

    try:
        rule, synced, skipped = set_enabled(rule_id, enabled)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Rule '{rule_id}' not found")
    except NotSwitched as error:
        raise HTTPException(status_code=409, detail=str(error))
    except click.ClickException as error:  # the rules file or the project catalog cannot be read
        raise HTTPException(status_code=409, detail=error.message)
    return {**rule.model_dump(), "synced": synced, "skipped": skipped}


@app.get("/api/v2/settings")
def api_v2_settings(request: Request = None):
    """Every setting with its default, its source and what is off (core-cli DSGN-W). The terminal sends no request."""
    from ww.settings_page import listing

    return listing(can_change=request is None or from_this_machine(request))


def _from_the_own_page(request: Request) -> bool:
    """Whether a page of this server sent it, or a program on this machine (core-cli DSGN-X).

    A browser names in Origin the page that sends a request. Any page can call this machine, and the browser adds the
    login that it holds; so the name must be the one that the request itself was sent to.
    """
    origin = request.headers.get("origin")
    return from_this_machine(request) and origin in (None, f"{request.url.scheme}://{request.headers.get('host')}")


@app.post("/api/v2/settings/{name}", dependencies=[RequireDashboard])
def api_v2_setting_set(name: str, given: Annotated[Any, Body()], request: Request = None):
    """Change one setting, and give all of them as they stand after it, with a sentence on what came of it (core-cli DSGN-X).

    `given` is looked at in settings_page: a check here would repeat in its error what was sent, and that can be a key.
    """
    from ww import settings_page

    def refuse(status: int, error: str, message: str, **more):
        raise HTTPException(status_code=status, detail={"error": error, "message": message, **more})

    if request is not None and not _from_the_own_page(request):
        refuse(403, "level", "Settings are changed on the machine itself.")
    try:
        said = settings_page.change(name, given, in_browser=request is not None)
    except KeyError:
        refuse(404, "unknown", f"There is no setting {name}.")
    except settings.Refused as no:
        refuse({"level": 403, "refused": 422}.get(no.code, 409), no.code, str(no), **({"yes": no.yes} if isinstance(no, settings.Unconfirmed) else {}))
    return {"said": said, **settings_page.listing(can_change=True)}


@app.get("/api/v2/look")
def api_v2_look():
    """The made-up data of the sample page, which shows every part of the pages in every state (ui DSGN-D)."""
    return {**look_sample.sessions(), "features": look_sample.FEATURES, **look_sample.charts()}


@app.get("/dashboard/look", include_in_schema=False)
def look_page():
    return RedirectResponse(DASHBOARD_URL + "#/look")


class RevalidatedStatic(StaticFiles):
    """Static files the browser must revalidate before reuse.

    The page is ES modules that import each other by plain path, so a version
    query on the entry file does not reach the rest. Without this, a browser
    can keep running last week's ui.js against this week's main.js.
    """

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        # In a frame of a foreign page a click could be led to a switch, and the request would come from this page.
        response.headers["Content-Security-Policy"] = "frame-ancestors 'self'"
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
    "gap:.55rem;align-items:center;margin:0;padding:.35rem 1rem;border-bottom:1px solid {c[line-strong]};"
    "background:{c[ocean-900]};color:{c[ink-3]};font:14px/1.4 Inter,'Segoe UI',system-ui,sans-serif\">"
    '<a href="/" style="color:{c[clay]}">&larr; Home</a><span>/</span>'
    '<a href="{specs}/" style="color:{c[clay]}">All specs</a><span>/</span>'
    '<span style="color:{c[ink]}">{project}</span><span>&middot;</span>'
    '<a href="{dashboard}" style="color:{c[clay]}">Dashboard</a></nav>'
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
    bar = SITE_BAR.format(c=look.PALETTE, specs=SPECS_URL, dashboard=DASHBOARD_URL, project=html.escape(project))
    body = BODY_TAG.search(page)
    return page[:body.end()] + bar + page[body.end():] if body else bar + page


@app.get("/api/v2/site")
def api_v2_site():
    """What this server offers beside the dashboard, so the page can link to it."""
    return {"specs": SPECS_URL + "/"}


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
    (link_specs), so the links are followed. The folder need not exist yet: it
    is made, with the links, when /specs/ is first opened.
    """
    pages = SpecPages(directory=str(folder / "specs"), html=True, follow_symlink=True, check_dir=False)

    def listing():
        """The list of every project's specs, made anew from the disk each time (ARD-CY)."""
        specs = Path(pages.directory)  # read when asked: tests point the pages elsewhere
        root = settings.path("dashboard.projects_root")
        built, unbuilt = link_specs.discover(root.resolve())
        link_specs.link(specs, built)
        page = link_specs.render(built, unbuilt)
        (specs / "index.html").write_text(page, encoding="utf-8")
        return HTMLResponse(page, headers=SPEC_HEADERS)

    async def specs_home():
        return await run_in_threadpool(listing)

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
                       f" header {{ background: color-mix(in srgb, {look.PALETTE['ocean-700']} 75%, transparent); }}</style>")
        return HTMLResponse(page.replace("</head>", see_through + "</head>", 1), headers=local_files.HEADERS)
    return HTMLResponse(with_site_bar(page, name), headers=local_files.HEADERS)


mount_specs(app, link_specs.web_dir())

static_dir = resource_files("ww.dashboard") / "static"
if static_dir.is_dir():
    app.mount("/", RevalidatedStatic(directory=str(static_dir), html=True), name="static")


