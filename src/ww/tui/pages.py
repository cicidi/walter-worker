"""The pages of the terminal dashboard, one function each, in the words and the order of the web pages.

A page gets the source and what stands behind the page's name (`extra`), and
returns blocks. The functions run in a thread and touch no widget. The web's
own pages are static/app/pages-*.js; a change there belongs here too.
"""
from __future__ import annotations

import re
from collections import Counter
from functools import partial
from pathlib import Path

import termaid
from rich.cells import cell_len
from rich.text import Text

from .. import look, settings
from ..dashboard import link_specs, live, local_files
from . import fmt, motion
from .blocks import (Act, Acts, INK2, Bars, Chart, Col, Columns, DocRoot, Docs, Drawing, Files, Fold, Funnel, Head, Heat, Ledger, Lessons, Live, Markdown, Note, Own, Raw,
                     Say, SearchBar, Section, Settings, Sub, SwitchedOn, Switches, Table, chip, circles, dim, flow, meter, pill, rich, spark, strong, tone)
from .source import Refused, Source, clean

AGENT = {"claude-code": "accent", "opencode": "blue", "codex": "green"}
NOT_LOADED = "This part could not load. The rest of the page is complete."


def _n(key: str, label: str, **kw) -> Col:
    return Col(key, label, lambda r: fmt.n(r[key]), num=True, **kw)


def _link(label: str, path: str, **extra) -> Act:
    return Act(label, then=lambda app: app.go(path, **extra))


def _or_nothing(ask, *args, **kw):
    """A part that has data of its own: when it fails, the rest of the page still stands."""
    try:
        return ask(*args, **kw)
    except Exception:
        return None


def _one_line(text) -> str:
    return " ".join((text or "").split())


# ── A session, opened from any table ─────────────────────────────────────────

def _summary(src: Source, sid: str) -> list:
    s = src.ask("session_summary", sid)
    blocks = [Say(s["outcome"], "good") if s else Note("No summary yet.")]
    for o in (s or {}).get("offers") or []:
        if o.get("state"):
            waits = "It waits for your approval on the Evolution page." if o["state"] == "pending" else f"This draft was {o['state']}."
            blocks.append(Note(rich(strong(o["name"]), " ", o["question"], " ", waits)))
        else:
            blocks += [Note(rich(strong(o["name"]), " ", o["question"])),
                       Acts([Act("Keep as a skill", lambda name=o["name"]: src.ask("session_offer_accept", sid, name) and
                                 "It waits for your approval on the Evolution page.", again="here",
                                 hint="Puts it with the skills that wait for your approval")])]
    write = Act("Regenerate" if s else "Write a summary", lambda: src.ask("session_summary_write", sid) and "Written.",
                again="here", slow=True, hint="Sends your prompts and the first sentence of each reply to Claude Haiku (and to the cloud model cloud_llm allows, if any)")
    if s:
        blocks.append(Note(f"{fmt.date(s['at'])}, {s['model']}"))
    return [*blocks, Acts([write]), *_notes(src, sid)]


def _notes(src: Source, sid: str) -> list:
    """What `ww knowledge summarize` kept of the session for later ones."""
    n = src.ask("session_notes", sid)
    if not n:
        return []
    return [Note(f"Notes for later sessions, from {fmt.day(n['generated_at'])}:"),
            *[Note(n[key]) for key in ("context_to_remember", "efficiency_tip", "memory_keywords") if n[key]]]


def _event(e: dict) -> list:
    return [Raw(fmt.pretty(e["detail"]) if e["kind"] == "tool_call" else e.get("prompt") or e.get("detail") or "(empty)")]


def _what(e: dict):
    if e["kind"] == "tool_call":
        return rich(e["subtype"], dim(" in a subagent") if e.get("sub_agent") else None)
    return pill("you", "accent") if e.get("prompt") else "system" if e["subtype"] == "user" else "agent"


def session(src: Source, row: dict) -> list:
    sid = row.get("id") or row.get("session_id") or row.get("source_session")
    events = src.ask("session_timeline", sid)
    resume = src.ask("v2_session_resume", sid)
    prompts = [e for e in events if e.get("prompt")]
    rows = [e for e in events if e["kind"] != "file_op"]
    blocks = [Head(row.get("name") or _one_line(row.get("first_prompt"))[:80] or f"Session {sid[:8]}",
                   rich("Session ", sid, f" on branch {row['branch']}" if row.get("branch") else None)),
              Section("What it did", None, _summary(src, sid))]
    if resume:
        if resume["command"]:
            command = resume["command"]
            blocks.append(Section("Resume", resume["reason"], [Raw(command), Acts([Act("Copy", then=lambda app: app.copy_resume(sid, resume))])]))
        else:
            blocks.append(Note(resume["reason"]))
    if prompts:
        blocks.append(Fold(fmt.many(len(prompts), "prompt") + " you wrote", lambda: [b for p in prompts for b in (
            Note(fmt.date(p["ts"]) + (f", worked {fmt.mins(p['seconds'] / 60)}" if p.get("seconds") else "")), Raw(p["prompt"]))],
            open=len(prompts) <= 4))
    blocks.append(Section(f"Full timeline, {fmt.many(len(rows), 'event')}", None, [Table([
        Col("ts", "When", lambda e: fmt.date(e["ts"])),
        Col("subtype", "What", _what),
        Col("detail", "said", lambda e: _one_line(e.get("prompt") or e.get("detail"))[:400], grow=1)], rows,
        expand=_event, title=lambda e: str(e["subtype"]))]))
    return blocks


def _name_and_prompt(r: dict) -> Text:
    return rich((r["name"] + "  ", "bold") if r.get("name") else None, (_one_line(r.get("first_prompt")) or "–", INK2))


WHAT = Col("first_prompt", "Name and opening prompt", _name_and_prompt, grow=1)


WHAT_IT_DID = Col("first_prompt", "Name, what it did, opening prompt", lambda r: rich(
    (r["name"] + "  ", "bold") if r.get("name") else None, _one_line(r["outcome"]) + "  " if r.get("outcome") else None,
    (_one_line(r.get("first_prompt")) or "–", INK2)), grow=1)


def _session_cols(*extra: Col, model: bool = True) -> list[Col]:
    cols = [Col("created_at", "Started", lambda r: fmt.date(r["created_at"])),
            Col("project", "Project", most=22),
            Col("ide", "Agent", lambda r: pill(r["ide"] or "unknown", AGENT.get(r["ide"])), spare=4)]
    if model:
        cols.append(Col("model", "Model", lambda r: None if r["model"] == "unknown" else r["model"], most=20, spare=5))
    return [*cols, *extra]


def _sessions(src: Source, rows: list[dict], *extra: Col, model: bool = True, **kw) -> Table:
    return Table(_session_cols(*extra, model=model), rows, expand=partial(session, src),
                 title=lambda r: r.get("name") or "session " + r["id"][:8], **kw)


# ── Overview ─────────────────────────────────────────────────────────────────

def _busiest(cells: list[dict]) -> str | None:
    hours = [0] * 24
    for c in cells:
        hours[c["hour"]] += c["c"]
    if not sum(hours):
        return None
    best = max(range(24), key=lambda s: sum(hours[(s + i) % 24] for i in range(3)))
    share = sum(hours[(best + i) % 24] for i in range(3)) / sum(hours)
    return f"{fmt.pct(share, 0)} of your prompts are written between {best:02}:00 and {(best + 3) % 24:02}:00."


def _failing(tools: list[dict]) -> tuple[dict | None, dict | None]:
    """The tool that fails most, and the one with the highest rate when it is another."""
    known = [t for t in tools if t["known"] >= 20]
    worst = max((t for t in known if t["known"] >= 100), key=lambda t: t["rate"], default=None)
    first = known[0] if known else None
    return first, worst if worst is not first else None


def _usage(us) -> Section:
    return Section("Use by period", "A prompt or a call counts in the period it happened in, whenever its session began. The time range "
                   "above does not change this table; the other filters do.",
                   [Note(NOT_LOADED)] if not us else [Table([Col("label", "Period"), _n("sessions", "Active sessions"), _n("prompts", "Prompts"),
                    _n("tool_calls", "Tool calls"), _n("skill_uses", "Skill uses"), _n("mcp_calls", "MCP calls")], us["periods"])])


def overview(src: Source, extra: dict) -> list:
    f = src.scope()
    p, fr, ad = (src.ask(part, f) for part in ("v2_pulse", "v2_friction", "v2_adoption"))
    us, memory = _or_nothing(src.ask, "v2_usage", f), _or_nothing(src.ask, "v2_memory_roi", mine=src.filters["mine"])
    k = p["kpis"]
    if not k["sessions"]:
        used = us and any(r["sessions"] or r["skill_uses"] for r in us["periods"])
        return [Head("Nothing matches these filters", "No sessions were recorded for this combination. Clear a filter above to widen the view."),
                *([_usage(us)] if used else [])]

    def of(having):
        return f"from {fmt.n(having)} of {fmt.n(k['sessions'])} sessions" if having and having < k["sessions"] else None

    cached = k["tokens_cache_read"] / (k["tokens_cache_read"] + (k["tokens_input"] or 0)) if k["tokens_cache_read"] else None

    def trend(key):
        return spark([d[key] or 0 for d in p["daily"]][-14:])

    first, worst = _failing(fr["tools"])
    stand = []
    if first:
        stand.append(Say(rich(strong(first["tool"]), f" fails more than any other tool: {fmt.n(first['errors'])} of "
                              f"{fmt.n(first['known'])} calls ({fmt.pct(first['rate'])})."), "warn"))
    if worst and worst["rate"] >= 0.05:
        stand.append(Say(rich(strong(worst["tool"]), f" has the highest failure rate: {fmt.pct(worst['rate'])} of {fmt.n(worst['known'])} calls."), "warn"))
    rare = [x for x in ad["features"] if x["key"] in ("plan", "subagents", "workflows", "memory", "worktrees")
            and x["share"] is not None and x["share"] < 0.05]
    stand += [Say(rich(strong(x["label"]), f" shows up in {fmt.n(x['sessions'])} of {fmt.n(ad['total_sessions'])} sessions ({fmt.pct(x['share'])}).")) for x in rare[:3]]
    stand += [Say(v["text"], "bad") for v in [v for v in (memory or {}).get("verdicts", []) if v["tone"] == "bad"][:2]]

    ides = sorted({r["ide"] for r in p["by_ide"]})
    by_day: dict = {}
    for r in p["by_ide"]:
        by_day.setdefault(r["day"], {})[r["ide"]] = r["c"]
    daily = [(d["day"], [(by_day.get(d["day"], {}).get(i, 0), AGENT.get(i, "muted"), i) for i in ides]) for d in p["daily"]]
    legend = rich(*[part for i in ides for part in (Text("■ ", style=pill("", AGENT.get(i, "muted")).style), i + "   ")])
    win = _busiest(p["heatmap"])
    return [
        Head(f"{fmt.n(k['sessions'])} sessions, {fmt.n(k['prompts'])} prompts, {fmt.n(k['tool_calls'])} tool calls",
             f"Across {fmt.n(k['projects'])} projects. Showing {src.words()}."
             + (f" {k['active']} active in the last 30 minutes." if k["active"] else "")),
        Section("When you work", win, [Chart(Heat(p["heatmap"])),
                Note("Each square is one hour of one weekday, in your local time. Brighter means more prompts.")]),
        Chart(Ledger([
            ("Sessions", fmt.n(k["sessions"]), None, trend("sessions")),
            ("Prompts", fmt.n(k["prompts"]), None, trend("prompts")),
            ("Tool calls", fmt.n(k["tool_calls"]), None, trend("tools")),
            ("Active time", fmt.mins(k["active_minutes"]), "idle gaps over 30 min left out"),
            ("Output tokens", fmt.compact(k["tokens_output"]), of(k["sessions_with_tokens"])),
            ("Served from cache", fmt.pct(cached), "of input tokens"),
            ("Cost", fmt.money(k["cost"]), of(k["sessions_with_cost"])),
            ("Tool failures", fmt.pct(k["error_rate"]), f"{fmt.n(k['errors'])} of {fmt.n(k['calls_known'])} known")])),
        Section("What stands out", None, [*stand, Acts([_link("See why", "insights"), _link("Open Memory", "memory")])]),
        _usage(us),
        Section("Sessions per day", f"The last {len(p['daily'])} days.", [Chart(Columns(daily)), Chart(legend)]),
        Section("Latest sessions", None, [_sessions(src, p["recent"], WHAT, _n("prompts", "Prompts", spare=2), _n("tool_count", "Tool calls", spare=3),
                Col("duration_min", "Active", lambda r: fmt.mins(r["duration_min"]), num=True)), Acts([_link("All sessions", "sessions")])]),
    ]


def running(src: Source, extra: dict) -> list:
    return [Head("Live", "The sessions running now, with the feature each one works on."), Live()]


# ── Session history and its search ───────────────────────────────────────────

SORTS = [("recent", "Newest"), ("longest", "Longest"), ("tools", "Most tool calls"), ("errors", "Most failures"), ("cost", "Highest cost")]


def _state_col() -> tuple[Col, dict]:
    """The state of the sessions that run now, and the record it is read from, which the table keeps up to date."""
    open_ = _or_nothing(live_states) or {}
    return Col("state", "State", lambda r: state_label(open_.get(r["id"])), sort=lambda r: open_.get(r["id"])), open_


STATE = {"working": "● working", "waiting": "▲ waiting", "idle": "○ idle", "ready": "✔ ready", "unknown": "? unknown", "ended": "closed"}


def state_label(state: str | None, dark: str | None = None) -> Text:
    """`dark`: the color of the sign while it blinks."""
    label = chip(STATE[state], look.STATE[state]) if state in STATE else pill("–")
    if dark:
        label.stylize(dark, 1, 2)
    return label


def live_states() -> dict[str, str]:
    return {s["id"]: s["state"] for s in live.live_sessions()["sessions"]}


def runs_now(sid: str) -> bool:
    return live_states().get(sid, "ended") != "ended"


def sessions(src: Source, extra: dict) -> list:
    sort, q = extra.get("sort") or "recent", (extra.get("q") or "").strip()
    if q:
        return _search(src, q)
    d = src.ask("v2_sessions", limit=10000, offset=0, sort=sort, f=src.scope())
    state, states = _state_col()
    return [Head("Session history", f"{fmt.n(d['total'])} sessions match."), SearchBar(),
            Acts([_link(("● " if key == sort else "") + label, "sessions", sort=key) for key, label in SORTS]),
            Table([state, *_session_cols(WHAT_IT_DID, _n("prompts", "Prompts", spare=3), _n("tool_count", "Tool calls", spare=2), _n("errors", "Failures", spare=6),
                   Col("duration_min", "Active", lambda r: fmt.mins(r["duration_min"]), num=True, spare=1),
                   Col("cost", "Cost", lambda r: fmt.money(r["cost"]), num=True))],
                  d["rows"], expand=partial(session, src),
                  title=lambda r: r.get("name") or "session " + r["id"][:8], fill=True, id="sessions", states=states),
            Own(partial(motion.Signs, states, state_label))]


def _folder(path: str | None) -> str:
    """The end of a long path: that is where the checkout stands."""
    path = (path or "").replace(str(Path.home()), "~", 1)
    return path if len(path) <= 34 else "…" + path[-33:]


def _search(src: Source, q: str) -> list:
    try:
        d = src.ask("v2_sessions_search", q=q, f=src.scope())
    except Refused as e:
        return [Head("Session history"), SearchBar(q), Say(str(e), "bad")]
    words, count = " and ".join(f"“{t}”" for t in d["terms"]), len(d["rows"])
    lead = (f"No recorded message holds {words}." if not count
            else f"{fmt.many(count, 'session holds', 'sessions hold')} {words} in one message, the newest first." if count < d["most"]
            else f"The {fmt.n(count)} newest sessions that hold {words} in one message. Add a word to find fewer.")
    state, states = _state_col()
    return [Head("Session history", lead), SearchBar(q),
            Acts([_link("Clear search", "sessions")]),
            Table([Col("matched_at", "Time", lambda r: fmt.second(r["matched_at"])),
                   Col("name", "Name", lambda r: rich(strong(r["name"])) if r["name"] else None, grow=2),
                   Col("outcome", "Description", lambda r: rich(_one_line(r["outcome"]) + "\n" if r["outcome"] else None, dim(_one_line(r["snippet"]))),
                       sort=lambda r: r["outcome"] or r["snippet"], grow=5),
                   Col("first_prompt", "First prompt", lambda r: _one_line(r["first_prompt"]), grow=3),
                   Col("cwd", "Directory", lambda r: _folder(r["cwd"]), most=34, spare=1), state],
                  d["rows"], expand=partial(session, src), lines=2, fill=True, id="sessions", states=states,
                  title=lambda r: r.get("name") or "session " + r["id"][:8],
                  empty="Nothing was found. All words must stand in one message, and the filters above apply."),
            Own(partial(motion.Signs, states, state_label))]


# ── Tools and skills ─────────────────────────────────────────────────────────

def _reasons(rows) -> Chart:
    return Chart(Bars([(r["reason"], r["count"], "red") for r in rows], wide=True))


def _tool(src: Source, t: dict) -> list:
    rows = src.ask("v2_tool_sessions", t["tool"], src.scope())
    why = src.ask("v2_friction_tool", t["tool"], src.scope()) if t["errors"] else None
    return [Head(t["tool"]), *([Section("Why it fails", None, [_reasons(why["reasons"])])] if why and why["reasons"] else []),
            Section("Sessions that used it most recently", None, [Table([Col("created_at", "Started", lambda r: fmt.date(r["created_at"])),
                    Col("project", "Project"), _n("invocations", "Calls")], rows, expand=partial(session, src))])]


def tools(src: Source, extra: dict) -> list:
    d, order = src.ask("v2_tools", src.scope()), _or_nothing(src.ask, "v2_skill_order")
    groups: dict[str, list] = {}
    for t in d["tools"]:
        groups.setdefault(t["family"], []).append(t)

    def calls(name):
        return sum(t["calls"] for t in groups[name])

    top = max([t["calls"] for t in d["tools"]] + [1])

    def tool_table(rows):
        return Table([Col("tool", "Tool", lambda t: t["tool"].split("__")[-1].removeprefix("MCP:"), grow=1),
                      Col("calls", "Calls", lambda t: meter(t["calls"], top, fmt.n(t["calls"])), num=True), _n("sessions", "Sessions"),
                      Col("rate", "Failure rate", lambda t: fmt.pct(t["rate"]) if t["known"] else None, num=True),
                      Col("median_ms", "Median time", lambda t: fmt.ms(t["median_ms"]), num=True),
                      Col("last_used", "Last used", lambda t: fmt.ago(t["last_used"]))], rows, expand=partial(_tool, src), title=lambda t: t["tool"])

    uses: dict[str, int] = {}
    for s in d["skills"]:
        bare = s["skill"].split(":")[-1]
        uses[bare] = uses.get(bare, 0) + s["calls"]
    order_blocks = [Note(NOT_LOADED)]
    if order:
        circle = circles(order["edges"])
        order_blocks = [Say(f"The skill-order file is not used: {order['problem']}.", "warn")] if order["problem"] else [
            *([Say(f"These wait for each other, directly or through others, so none of them can run until you type one yourself: {circle}.", "bad")] if circle else []),
            *([Say(f"These wait for themselves, so they run only when you type them: {', '.join(order['waits_for_itself'])}.", "bad")] if order["waits_for_itself"] else []),
            *([Say(f"The rule of these is not a list of skills, so it is not used: {', '.join(order['ignored'])}.", "warn")] if order["ignored"] else [])]
        drawn = flow(order["edges"], {name: fmt.many(count, "use") for name, count in uses.items()})
        if drawn:
            order_blocks.append(Chart(drawn))
        elif not order["problem"]:
            order_blocks.append(Note("The file names no skill that has to run before another." if order["file"] else
                                     "No skill-order file is set. Name one with ww config set skills.rules_file <path>."))
    servers = sorted((g for g in groups if g != "Built-in"), key=calls, reverse=True)
    blocks = [
        Head("Tools and skills", f"{fmt.n(len(d['skills']))} skills were used, and {fmt.n(len(d['tools']))} different tools were called."),
        Section("Skills", "Loaded by the agent through the Skill tool, or typed by you as /name. A skill that is never used is not earning its place.", [
            Table([Col("skill", "Skill", grow=1), _n("calls", "Uses"), _n("typed", "Typed by you"), _n("loaded", "Loaded by the agent"), _n("sessions", "Sessions"),
                   Col("last_used", "Last used", lambda s: fmt.ago(s["last_used"])),
                   Col("trend", "Last 3 months", lambda s: spark(s["trend"] or []), sort=lambda s: sum((s["trend"] or [])[-4:]))], d["skills"]),
            *([Say(f"{fmt.n(len(d['never_used']))} installed skills were never used, in any session on record: {', '.join(d['never_used'])}.")] if d["never_used"] else []),
            Note("What a subagent loads or calls counts in the session that started it.")]),
        Section("Which skill comes first", f"From your skill-order file {order['file']}. An arrow goes from the skill that has to run first to the skill that needs it."
                if order and order["file"] else "The order skills have to run in, when you have set one.", order_blocks)]
    if servers:
        blocks.append(Section("MCP", f"{fmt.n(len(servers))} servers, the most used first.", [
            Fold(f"{g.removeprefix('MCP: ')}  {len(groups[g])} tools, {fmt.n(calls(g))} calls", lambda g=g: [tool_table(groups[g])]) for g in servers]))
    if "Built-in" in groups:
        blocks.append(Section("Tools", f"{len(groups['Built-in'])} built-in tools, {fmt.n(calls('Built-in'))} calls.", [tool_table(groups["Built-in"])]))
    return blocks


# ── Files ────────────────────────────────────────────────────────────────────

def _split(path: str, project: str) -> tuple[str, list[str]] | None:
    """The project's name and the path inside it (static/app/pages-core.js, `splitPath`)."""
    parts = [p for p in path.split("/") if p]
    if project.startswith("-"):  # some imports recorded the folder's slug as the project
        slug = ""
        for i, part in enumerate(parts):
            slug += "-" + part
            if slug == project:
                return part, parts[i + 1:]
        return None
    held = next((i for i, p in enumerate(parts) if p in (project + "-worktrees", project + "-worktree")), -1)
    at = held if held >= 0 else parts.index(project) if project in parts else -1
    return project, parts[at + 1:] if at >= 0 else parts


def tree(rows: list[dict]) -> dict:
    """Project → folder → file. A node has name, kids, reads, writes, files, and `leaf` when it was touched itself."""
    def node(name):
        return {"name": name, "kids": {}, "reads": 0, "writes": 0, "files": 0, "leaf": None}

    root, names, placed = node(""), {}, []
    for r in rows:
        project = r["project"] or "(no project)"
        hit = _split(r["path"], project)
        if hit and project.startswith("-"):
            names[project] = hit[0]
        placed.append((r, project, hit))
    for r, project, hit in placed:
        name, inside = hit or (names.get(project, project), [p for p in r["path"].split("/") if p])
        at = root
        for part in [name, *inside]:
            at = at["kids"].setdefault(part, node(part))
            at["reads"] += r["reads"]
            at["writes"] += r["writes"]
            at["files"] += 1
        at["leaf"] = r
    return root


def files(src: Source, extra: dict) -> list:
    d = src.ask("v2_files", src.scope())
    if not d["rows"]:
        return [Head("Files", "No file activity was recorded for this filter.")]
    t = d["totals"]
    return [Head("Files", f"{fmt.n(t['files'])} files touched: {fmt.n(t['reads'])} reads and {fmt.n(t['writes'])} edits."),
            *([Note(f"The tree holds the {fmt.n(len(d['rows']))} most-touched files; totals above count all of them.")] if t["files"] > len(d["rows"]) else []),
            Files(tree(d["rows"]))]


# ── Projects ─────────────────────────────────────────────────────────────────

def _partly(r: dict, having: int | None, text: str):
    """A total of tokens or cost, and from how many sessions it comes when that is not all of them."""
    return rich(text, dim(f" {fmt.n(having)} of {fmt.n(r['sessions'])}") if having and having < r["sessions"] else None)


def _project(src: Source, r: dict) -> list:
    if r["project"] == "(none)":
        return [Head("(none)", "These sessions carry no project name.")]
    s = src.ask("v2_sessions", limit=15, offset=0, sort="recent", f=src.scope(project=r["project"]))
    return [Head(r["project"]), Acts([Act(f"Filter every page to {r['project']}", then=lambda app: app.filter_to(project=r["project"]))]),
            _sessions(src, s["rows"], WHAT, _n("tool_count", "Tool calls"))]


def projects(src: Source, extra: dict) -> list:
    rows, graph = src.ask("v2_projects", src.scope()), _or_nothing(src.ask, "v2_project_graph")
    top = max([r["sessions"] for r in rows] + [1])

    count = {r["project"]: r["sessions"] for r in rows}
    if not graph:
        depends = [Note(NOT_LOADED)]
    else:
        linked = {x for e in graph["edges"] for x in (e["from"], e["to"])}
        alone = [x["name"] for x in graph["nodes"] if x["name"] not in linked]
        sub = {x["name"]: "not in the catalog" if not x["listed"] else fmt.many(count[x["name"]], "session") if count.get(x["name"]) else x["team"] or ""
               for x in graph["nodes"]}
        drawn, circle = flow(graph["edges"], sub), circles(graph["edges"])
        depends = [Chart(drawn) if drawn else Say(f"Nothing is drawn: {graph['problem']}. `ww project list` says what is wrong with it.", "warn")
                   if graph["problem"] else Note("No project in the catalog names an upstream or a downstream project. Record one with "
                                                "ww project edit <name> --add-upstream <other>."),
                   *([Say(f"These are upstream of each other: {circle}.", "warn")] if circle else []),
                   *([Note(f"With no upstream or downstream recorded: {', '.join(alone)}.")] if drawn and alone else [])]
    return [Head("Projects", f"{fmt.n(len(rows))} projects have recorded sessions."),
            Section("How the projects depend on each other", "From your project catalog. An arrow goes from an upstream project to the project that needs it.", depends),
            Table([Col("project", "Project", grow=1), Col("sessions", "Sessions", lambda r: meter(r["sessions"], top, fmt.n(r["sessions"])), num=True),
                   Col("ides", "Agents", lambda r: rich(*[pill(i + " ", AGENT.get(i)) for i in (r["ides"] or "").split(",") if i])),
                   _n("tools", "Tool calls"), Col("minutes", "Active time", lambda r: fmt.mins(r["minutes"]), num=True),
                   Col("tokens_output", "Output tokens", lambda r: _partly(r, r["sessions_with_tokens"], fmt.compact(r["tokens_output"])), num=True),
                   Col("cost", "Cost", lambda r: _partly(r, r["sessions_with_cost"], fmt.money(r["cost"])), num=True),
                   Col("last_active", "Last session", lambda r: fmt.ago(r["last_active"]))],
                  rows, expand=partial(_project, src), title=lambda r: r["project"], fill=True)]


# ── Data health ──────────────────────────────────────────────────────────────

def health(src: Source, extra: dict) -> list:
    checks = src.ask("v2_health", mine=src.filters["mine"])["checks"]
    weak = [c["name"] for c in checks if c["recent_share"] is not None and c["recent_share"] < 0.6]

    def share(part, whole, of):
        return None if of is None else meter(of, 1, f"{fmt.pct(of, 0)} ({fmt.n(part)} of {fmt.n(whole)})", "red" if of < 0.6 else "green")

    return [Head("Data health", "How much of each field is actually recorded. A low share in the last 30 days is a gap that is "
                 "still open; one over all time only is old."),
            Say(f"In the last 30 days {len(weak)} of {len(checks)} fields were recorded for less than 60%: {', '.join(weak)}.", "warn") if weak
            else Say("In the last 30 days every field was recorded for at least 60%.", "good"),
            Table([Col("name", "Field"), Col("recent_share", "Last 30 days", lambda c: share(c["recent"], c["recent_total"], c["recent_share"]), num=True, most=34),
                   Col("share", "All time", lambda c: share(c["covered"], c["total"], c["share"]), num=True, most=34), Col("note", "What it affects", grow=1)], checks)]


# ── Insights ─────────────────────────────────────────────────────────────────

def _failure(src: Source, t: dict) -> list:
    d = src.ask("v2_friction_tool", t["tool"], src.scope())
    return [Head(t["tool"]), Section("Reasons, grouped", None, [_reasons(d["reasons"])]),
            Section("Most recent failures", None, [Table([Col("ts", "When", lambda e: fmt.date(e["ts"])), Col("project", "Project"),
                    Col("result", "Error", lambda e: (e["result"] or "").split("\n")[0], grow=1)], d["examples"], title=lambda e: fmt.date(e["ts"]),
                    expand=lambda e: [Section("What was sent", None, [Raw(fmt.pretty(e["args"]))]), Section("What came back", None, [Raw(e["result"] or "(empty)")])])])]


def _friction(src: Source, fr: dict) -> Section:
    first, worst = _failing(fr["tools"])
    top = max([t["errors"] for t in fr["tools"]] + [1])
    retried = f" {fmt.n(first['retries'])} of those failures were followed straight away by another {first['tool']} call." if first and first["retries"] else ""
    return Section("Where tools fail", "A failed call costs a round trip, and often a retry. These are the tools worth changing a habit for.", [
        Say(rich(strong(first["tool"]), f" fails most: {fmt.n(first['errors'])} of {fmt.n(first['known'])} calls ({fmt.pct(first['rate'])}).{retried}"), "warn")
        if first else Say("No tool failures are recorded for this filter.", "good"),
        *([Say(rich(strong(worst["tool"]), f" has the highest rate: {fmt.pct(worst['rate'])} of {fmt.n(worst['known'])} calls fail."), "warn")] if worst else []),
        Table([Col("tool", "Tool", grow=1), Col("errors", "Failures", lambda t: meter(t["errors"], top, fmt.n(t["errors"]), "red"), num=True),
               _n("known", "Calls with a known outcome"), Col("rate", "Failure rate", lambda t: fmt.pct(t["rate"]), num=True),
               _n("retries", "Retried at once"), _n("sessions", "Sessions")], fr["tools"], expand=partial(_failure, src), title=lambda t: t["tool"]),
        Sub("Failure rate by month"),
        Chart(Columns([(m["month"], [((m["rate"] or 0) * 100, "red", "")]) for m in fr["monthly"]], height=5, format=lambda v: fmt.fixed(v, 1) + "%")),
        *([Note(f"{fmt.n(fr['unknown_outcome'])} older calls were imported without an outcome and are left out of every rate here.")] if fr["unknown_outcome"] else []),
        Sub("Sessions with the most failures"),
        _sessions(src, fr["worst_sessions"], _n("errors", "Failures"), _n("calls", "Tool calls"), model=False)])


def _feature(src: Source, f: dict) -> list:
    if not f["sessions"]:
        return [Head(f["label"], "Never used in the sessions that match this filter.")]
    return [Head(f["label"], f["purpose"]), _sessions(src, src.ask("v2_adoption_sessions", f["key"], src.scope()), _n("calls", "Calls"))]


def _adoption(src: Source, ad: dict) -> Section:
    rare = [f["label"] for f in ad["features"] if f["share"] is not None and f["share"] < 0.05]
    return Section("Features you use", "How many sessions each capability shows up in. A low share is not a fault; it marks something you could try more often.", [
        *([Say(f"{len(rare)} capabilities appear in under 5% of sessions: {', '.join(rare)}.")] if rare else []),
        Table([Col("label", "Capability", lambda f: rich(strong(f["label"]), dim("  " + f["purpose"])), grow=1),
               Col("share", "Share of sessions", lambda f: meter(f["share"], 1, fmt.pct(f["share"]), "yellow" if (f["share"] or 0) < 0.05 else "accent"), num=True),
               _n("sessions", "Sessions"), _n("calls", "Calls"),
               Col("trend", "By month", lambda f: spark([m["sessions"] for m in f["monthly"]]), sort=lambda f: len(f["monthly"])),
               Col("last_used", "Last used", lambda f: fmt.ago(f["last_used"]))], ad["features"], expand=partial(_feature, src), title=lambda f: f["label"])])


def _prompting(src: Source, pr: dict) -> Section:
    if not pr["total"]:
        return Section("How you prompt", None, [Note("No prompts are recorded for this filter.")])
    short = pr["histogram"][0]["count"] + pr["histogram"][1]["count"]
    corrected = any(m["corrections"] for m in pr["corrections_monthly"])
    return Section("How you prompt", f"{fmt.n(pr['total'])} prompts, {fmt.n(pr['avg_length'])} characters on average.", [
        Say(f"{fmt.pct(short / pr['total'], 0)} of your prompts are under 80 characters."),
        Sub("Prompt length"), Chart(Bars([(b["bucket"] + " characters", b["count"]) for b in pr["histogram"]])),
        Sub("Short prompts you repeat"),
        Table([Col("text", "Prompt", lambda r: _one_line(r["text"]), grow=1), _n("count", "Times"), _n("sessions", "Sessions")], pr["short_repeats"],
              empty="No short prompt is repeated three times or more."),
        Sub("Does a longer opening prompt change the session?"),
        Table([Col("b", "Opening prompt length", lambda r: r["bucket"] + " characters"), _n("sessions", "Sessions"),
               Col("avg_turns", "Prompts per session", num=True), Col("tools_per_prompt", "Tool calls per prompt", num=True), _n("avg_tools", "Tool calls per session")],
              pr["by_opening"]),
        Note("Sessions are grouped by the length of their first prompt. This shows a pattern, not a cause: longer openings also go with bigger tasks."),
        Sub("Slash commands"),
        Table([Col("command", "Command", grow=1), _n("count", "Times"), _n("sessions", "Sessions")], pr["commands"], empty="No slash commands are recorded."),
        Sub("Prompts that open by rejecting the last answer"),
        *([Chart(Columns([(m["month"], [(m["corrections"], "yellow", "")]) for m in pr["corrections_monthly"]], height=4))] if corrected else []),
        Note(f"{fmt.n(pr['corrections_total'])} found by matching openings such as \"不对\", \"还是不行\", \"no,\" and \"wrong\". The match is rough and misses rephrased corrections."),
        *([Table([Col("ts", "When", lambda r: fmt.day(r["ts"])), Col("project", "Project"), Col("text", "Prompt", lambda r: _one_line(r["text"]), grow=1)],
                 pr["correction_examples"], expand=partial(session, src))] if pr["correction_examples"] else [])])


def _shape(src: Source, sh: dict) -> Section:
    total = sum(d["sessions"] for d in sh["durations"])
    long = sum(d["sessions"] for d in sh["durations"][4:])

    def model(r):
        return "not recorded" if r["model"] == "unknown" else r["model"]

    return Section("Shape of a session", "Active time leaves out idle gaps longer than 30 minutes.", [
        *([Say(f"{fmt.pct(long / total, 0)} of timed sessions run longer than an hour of active work.")] if total else []),
        Sub("Active time"), Chart(Bars([(d["bucket"], d["sessions"], None, f"about {fmt.n(d['avg_tools'])} tool calls each" if d["avg_tools"] else None) for d in sh["durations"]])),
        Sub("By agent and model"),
        Table([Col("model", "Model", model, grow=1), Col("ide", "Agent"), _n("sessions", "Sessions"),
               Col("avg_minutes", "Average active", lambda r: fmt.mins(r["avg_minutes"]), num=True), _n("avg_tools", "Tool calls")], sh["by_model"]),
        Sub("Longest sessions"),
        _sessions(src, sh["longest"], Col("duration_min", "Active", lambda r: fmt.mins(r["duration_min"]), num=True), _n("tool_count", "Tool calls"))])


def _cost(co: dict) -> Section:
    rows = [m for m in co["models"] if m["sessions_with_tokens"]]
    top = max([m["output"] or 0 for m in rows] + [1])
    some = f" Token counts are from {fmt.n(co['sessions_with_tokens'])} of {fmt.n(co['sessions'])} sessions." if 0 < co["sessions_with_tokens"] < co["sessions"] else ""
    return Section("Tokens, cache and cost", "Cache share is the part of input tokens served from the prompt cache. Higher is cheaper and faster." + some, [
        Table([Col("model", "Model", lambda m: "not recorded" if m["model"] == "unknown" else m["model"], grow=1),
               Col("sessions_with_tokens", "Sessions with tokens", lambda m: fmt.n(m["sessions_with_tokens"])
                   + (f" of {fmt.n(m['sessions'])}" if m["sessions_with_tokens"] < m["sessions"] else ""), num=True),
               Col("output", "Output tokens", lambda m: meter(m["output"], top, fmt.compact(m["output"])), num=True),
               Col("input", "Input tokens", lambda m: fmt.compact(m["input"]), num=True), Col("cache_read", "Read from cache", lambda m: fmt.compact(m["cache_read"]), num=True),
               Col("cache_share", "Cache share", lambda m: fmt.pct(m["cache_share"]), num=True), Col("cost", "Cost", lambda m: _partly(m, m["sessions_with_cost"], fmt.money(m["cost"])), num=True)],
              rows, empty="No token counts are recorded for this filter."),
        Note("A session that used two models counts for both. The cost of a Claude Code "
             "session is known only as a whole, from its status line, so it stands on the Overview and in the Session history and not here."),
        *([Sub("Output tokens, by the day the session started"),
           Chart(Columns([(d["day"], [(d["output"], "accent", "")]) for d in co["daily"]], height=5, format=fmt.compact))] if co["daily"] else [])])


def insights(src: Source, extra: dict) -> list:
    f = src.scope()
    fr, ad, pr, sh, co = (src.ask("v2_" + part, f) for part in ("friction", "adoption", "prompts", "shape", "cost"))
    return [Head("Insights", "What the record says about how you work with agents, ordered by how directly you can act on it."),
            _friction(src, fr), _adoption(src, ad), _prompting(src, pr), _shape(src, sh), _cost(co)]


# ── Rules and flags ──────────────────────────────────────────────────────────

RULE_GROUPS = [("safety", "Safety", "Rules that keep an agent from damaging work or data."),
               ("requirement", "Requirements", "Things you have said must always hold."),
               ("habit", "Habits", "How you like the work done.")]


def rules(src: Source, extra: dict) -> list:
    d = src.ask("v2_rules")

    def put(rule):
        def switch(on: bool) -> str:
            said = src.ask("v2_rule_set", rule["id"], on)
            folders, left = len(said.get("synced") or []), said.get("skipped")
            return (f"Written to {fmt.many(folders, 'folder')}" if folders else "Saved") + (
                f". Left as it is, because the end marker of its rules block is missing: {', '.join(left)}" if left else "")
        return switch

    def row(r):
        return r["enabled"], r["text"], [x for x in (r.get("evidence"), r["id"] + (f" · added {r['added']}" if r.get("added") else "")) if x], put(r)

    known = [key for key, *_ in RULE_GROUPS]
    groups = []
    for key, title, lead in [*RULE_GROUPS, ("other", "Other", None)]:
        items = [r for r in d["rules"] if (r["category"] not in known if key == "other" else r["category"] == key)]
        if items:
            groups.append(Section(title, lead, [Switches([row(r) for r in items])]))
    return [Head("Rules", "A short list of standing rules for agents. Each one is on or off."),
            SwitchedOn(sum(1 for r in d["rules"] if r["enabled"]), len(d["rules"])), Note(f"Rules file: {d['path']}"),
            Say(rich("Starting or activating a feature writes the rules that are ", strong("on"), " into that folder's CLAUDE.local.md.")),
            Say("A switch changed here is written at once into every project folder and worktree that has an active feature or already holds the rules; "
                "they stay there when the feature ends, because they hold in every session. An edit made in the file by hand reaches a folder with "
                "the next switch here or the next activation there. A session that is already open keeps its old rules until it is restarted."),
            *(groups or [Note("No rules yet. Add them to the rules file; each needs an id and a text.")]),
            Note("Keep the list short. A rule belongs here only when it is a real habit, a firm requirement, or a safety measure.")]


def flags(src: Source, extra: dict) -> list:
    d = src.ask("v2_flags")

    def put(flag):
        def switch(on: bool) -> str:
            saved = src.ask("v2_flag_set", flag["name"], on)["on"]
            return "Saved" if saved == flag["default"] else f"Default is {'on' if flag['default'] else 'off'}"
        return switch

    def rows(kind):
        return [(f["on"], f["name"], [x for x in (f["what"], f["where"], None if f["on"] == f["default"] else f"Default is {'on' if f['default'] else 'off'}") if x], put(f))
                for f in d["flags"] if f["kind"] == kind]

    def change(name, value) -> str:
        return src.ask("v2_switch_set", name, value)["said"] or "Saved"

    def origin(row) -> list[str]:
        return [f"Not set. Kept in {row['where']}" if row["source"] == "default" else f"Set by {row['source']}",
                *([row["locked"]] if row["locked"] else []), *(f"{o['says']} in {o['where']}" for o in row["overrides"])]

    features, skills = rows("feature"), rows("skill")
    own = [(r["on"], r["name"], [r["what"], *origin(r)], lambda on, name=r["name"]: change(name, "true" if on else "false")) for r in d["switches"]]
    cloud, kept, mode = d["cloud"], d["kept"], d["pr_mode"]
    every = [*d["flags"], *d["switches"]]
    return [Head("Flags", "Every switch of walter-worker: its settings, its new behaviours and the installed skills."),
            SwitchedOn(sum(1 for f in every if f["on"]), len(every)), Note(f"Flags file: {d['path']}"),
            *(Say(problem, "warn") for problem in d["problems"]),
            Say("A switch takes effect at the next call that reads it; nothing needs a restart."),
            Say(rich("A skill switched ", strong("off"), " is refused when Claude tries to run it, in every session.")),
            Section("Settings", "What costs money, sends content out or interrupts you, and what steers a session. The projects of the catalog where "
                    "something else holds are named.", [Switches(own)]),
            Section("Cloud model", cloud["what"], [
                Say(rich("Now: ", strong(cloud["on"]))), *([Say(cloud["note"], "warn")] if cloud.get("note") else []),
                Acts([Act(f"Choose {c}", partial(change, cloud["name"], c), again="here") for c in cloud["choices"] if c != cloud["on"]]),
                *map(Note, origin(cloud))]),
            Section("Skills kept on", kept["what"], [
                Acts([Act(f"Do not keep on: {s}", partial(change, "keep:" + s, "false"), again="here") for s in kept["on"]]) if kept["on"]
                else Note("No skill is kept on."),
                *([Fold("Keep another skill on", lambda: [Acts([Act(f"Keep on: {s}", partial(change, "keep:" + s, "true"), again="here")
                                                               for s in kept["installed"]])])] if kept["installed"] else []),
                *map(Note, origin(kept))]),
            _pr_mode(mode),
            *([Section("Features", "Behaviours added to the tools; switch one off to go back to the old way.", [Switches(features)])] if features else []),
            Section("Skills", "Every skill installed in ~/.claude/skills.", [Switches(skills)]) if skills else Note("No skills found. Install them with setup/update.sh."),
            Note("Every setting, with its default and where it comes from, is on the page Settings."),
            Note("The same switches from a shell: ww flag list | on | off | is <name>, and ww config show | set <name> <value>.")]


def _pr_mode(mode: dict) -> Section:
    return Section("PR mode", "Whether Claude stops for your yes before it opens or merges a pull request. Only you change it, by typing /pr-mode in a session.", [
        Say(rich(strong(mode["default"]), " in every project of the catalog that has no mode of its own")),
        *(Say(rich(strong(r["mode"]), f" in {r['repo']}")) for r in mode["repos"]),
        *(Say(rich(strong(s["mode"]), f" in the session {s['id'][:8]}, in {s['cwd']}")) for s in mode["sessions"])])


SETTINGS_SHOWN = [("What is off", "off"), ("What differs from the default", "differs")]


def settings_page(src: Source, extra: dict) -> list:
    """Every setting; nothing is changed here yet (core-cli DSGN-W, static/app/pages-settings.js)."""
    d = src.ask("v2_settings")
    return [Head("Settings", "Every setting of walter-worker: what it does, what it is, and where that comes from."),
            Say("Nothing can be changed on this page yet: each setting names its command. The switches are on the page Flags."),
            Say(f"They are kept in {d['file']}. The rules and the projects have pages of their own."),
            *(Say(problem, "warn") for problem in d["problems"]),
            Settings(d), _pr_mode(d["pr_mode"])]


def _setting(row: dict) -> Note:
    lines = [rich(strong(row["title"]), "  ", (row["says"], f"bold {tone('warn')}" if row["differs"] else "bold"), dim(f"  default: {row['default_says']}")),
             rich((row["what"], INK2)), *(rich((f"  {n['name']}  {n['says']}{' (yours)' if n['own'] else ''}", INK2)) for n in row.get("names", [])),
             *([rich((row["locked"], tone("warn")))] if row["locked"] else []), *(rich((f"{o['says']} in {o['where']}", INK2)) for o in row["overrides"]),
             rich(dim(" · ".join(filter(None, (
                 row["name"], "" if row["source"] == "default" else f"set by {row['source']}",
                 row["counts_from"] and f"a change counts from {row['counts_from']}",
                 row["command"] and ("only in the terminal: " if row["who"] == "terminal" else "change it: ") + row["command"])))))]
    return Note(Text("\n").join(lines))


def settings_rows(d: dict, words: str, show: str) -> list:
    """The settings that hold every word and stand as asked, under the names of their groups."""
    wanted = words.lower().split()
    found = [r for r in d["settings"] if (not show or r[show]) and all(w in f"{r['title']} {r['name']} {r['what']}".lower() for w in wanted)]
    made = [Note(f"{len(found)} of {len(d['settings'])} settings")]
    for group in d["groups"]:
        here = [r for r in found if r["group"] == group]
        skills = [] if wanted or show else [r for r in here if r["name"].startswith("skill:")]
        if here:
            fold = [Fold(f"{len(skills)} skills, {sum(1 for r in skills if r['off'])} of them off", lambda skills=skills: [_setting(r) for r in skills])]
            made.append(Section(group, None, [*(_setting(r) for r in here if r not in skills), *(fold if skills else [])]))
    return made if found else [*made, Note("No setting fits. Try another word, or show all.")]


# ── Memory ───────────────────────────────────────────────────────────────────

def _top(rows, color="accent") -> Chart:
    return Chart(Bars([(x["value"], x["count"], color) for x in rows or []]))


def _capture(c: dict, queued: int) -> Section:
    waiting = ("Waiting for the model", fmt.n(queued), "jobs retried at the next session")
    if not c["available"]:
        return Section("Capture", None, [Note(f"No capture log was found at {c['log']}."), Chart(Ledger([waiting]))])
    reasons = c["error_reasons"]
    blank = len(reasons) == 1 and reasons[0]["reason"].startswith("(no reason")
    return Section("Capture", "Each time a session stops, a hook reads the conversation and writes down lessons.", [
        Chart(Ledger([("Attempts", fmt.n(c["attempts"])), ("Failed", fmt.n(c["errors"]), f"last on {fmt.day(c['last_error'])}" if c["errors"] else None),
                      ("Never captured", fmt.n(c["lost_sessions"]), "every attempt failed"), ("Lessons written", fmt.n(c["lessons"])),
                      ("Sessions captured", fmt.n(c["sessions"])), ("Average time", "–" if c["avg_seconds"] is None else f"{fmt.raw(c['avg_seconds'])} s"), waiting])),
        Sub("Attempts on each day that had any"),
        Chart(Columns([(d["day"], [(d["ok"], "green", "worked"), (d["error"], "red", "failed")]) for d in c["daily"]])),
        Chart(rich(pill("■ ", "green"), "worked   ", pill("■ ", "red"), "failed")),
        *([Sub("Why attempts failed"), Note(f"None of the {fmt.n(c['errors'])} failed attempts recorded a reason. Captures made after the audit fix write one.")
           if blank else _reasons(reasons)] if c["errors"] else [])])


def _store(s: dict | None, error: str | None) -> Section:
    if not s:
        return Section("What is stored", None, [Say(f"The lesson store could not be read. {error or ''}", "warn")])
    u = s["use_count"]
    return Section("What is stored", f"{fmt.n(s['total'])} lessons.", [
        Sub("By kind"), _top(s["by_type"]), Sub("By state"), _top(s["by_state"], "green"), Sub("By project"), _top(s["by_project"][:8], "blue"),
        Sub("Lessons written on each day that had any"), Chart(Columns([(d["day"], [(d["count"], "accent", "")]) for d in s["created_daily"]], height=5)),
        Fold("Most common topics", lambda: [_top(s["top_topics"])]), Sub("Recorded reuse"),
        Chart(Ledger([("Never marked as used", fmt.n(u["never_used"]), fmt.pct(u["never_used"] / max(s["total"], 1), 0) + " of lessons"),
                      ("Median use count", fmt.n(u["median"])), ("Highest use count", fmt.n(u["max"])), ("Scored by the curator", fmt.n(s["scored"]))])),
        Note(u["caveat"])])


ANSWER = {"found": ("found", "green"), "nothing": ("nothing", "accent"), "unknown": ("not recorded", None)}


def _about(n: dict) -> str:
    return ", ".join(part for part in (n["project"] or "all projects", n["type"], n["changed"]) if part)


def _missed(src: Source, x: dict) -> list:
    own, found = src.ask("v2_own_notes", x["args"], limit=5)["rows"], src.ask("v2_graph_answer", x["args"])
    return [Section("Claude Code's own memory holds on it today" if own else "Claude Code's own memory holds nothing on it", None,
                    [Say(rich(f"{n['name']} ({_about(n)})", dim("  " + n["file"]))) for n in own]),
            Section("The closest the knowledge graph holds today, whether it fits or not" if found else "The knowledge graph holds nothing on it" + ("" if own else " either"), None,
                    [Say(rich(g["label"], dim("  " + g["source_file"]) if g.get("source_file") else None)) for g in found]), *session(src, x)]


def _recall(src: Source, r: dict) -> Section:
    lookups = [Col("ts", "When", lambda x: fmt.date(x["ts"])), Col("project", "Project"), Col("args", "Asked", lambda x: _one_line(x["args"]), grow=1)]
    opened = _n("opened", "Files opened after")
    astray = sum(1 for x in r["missed"] if x.get("no_notes"))

    def where(x):
        return pill(", ".join(x["no_notes"]) + ": no notes", "accent") if x.get("no_notes") else ", ".join(x["searched_in"]) or "all projects"

    blocks = [Say(f"{fmt.n(r['calls'])} lookups in {fmt.n(r['sessions'])} of {fmt.n(r['of'])} sessions. The most recent was {fmt.ago(r['last'])}.",
                  "good" if r["sessions"] > r["of"] / 20 else "bad")]
    if r["calls"]:
        blocks.append(Chart(Ledger([("Found something", fmt.n(r["found"])), ("And that was enough", fmt.n(r["enough"]), "no file opened after it"),
                                    ("Found nothing", fmt.n(r["nothing"])), ("Answer not recorded", fmt.n(r["unknown"]))])))
    if r["monthly"]:
        blocks += [Sub("Lookups per month"), Chart(Columns([(m["month"], [(m["calls"], "blue", "")]) for m in r["monthly"]], height=5))]
    if r["missed"]:
        blocks += [Sub("What memory had no answer for"),
                   *([Say(f"{fmt.n(astray)} of these {fmt.n(len(r['missed']))} searched under a project name that has no notes, so the question was never really asked.", "bad")] if astray else []),
                   Table([*lookups, opened, Col("searched_in", "Searched in", where)], r["missed"], expand=partial(_missed, src), title=lambda x: _one_line(x["args"])[:60])]
    if r["turns"]:
        blocks += [Sub("Turns with and without a lookup"),
                   Note("A turn is one prompt and the work that follows it. Turns without a tool call are left out, and so are models with fewer than five turns that asked "
                        "memory. Tokens read are added up over every reply of the turn, and most of them come from the cache. The two kinds of turn are different tasks, "
                        "so a difference is no proof that memory saves time or tokens, or costs them."),
                   Table([Col("model", "Model", grow=1), Col("asked", "Asked memory", lambda t: "yes" if t["asked"] else "no"), _n("turns", "Turns"),
                          Col("minutes", "Median time", lambda t: fmt.ms(t["minutes"] * 60000), num=True), _n("calls", "Median tool calls"),
                          Col("written", "Median tokens written", lambda t: fmt.compact(t["written"]), num=True),
                          Col("read", "Median tokens read", lambda t: fmt.compact(t["read"]), num=True)], r["turns"])]
    if r["recent"]:
        blocks += [Sub("Most recent lookups"), Table([*lookups, Col("answer", "Answer", lambda x: pill(*ANSWER[x["answer"]])), opened], r["recent"], expand=partial(session, src))]
    return Section("Recall", "A lookup is the agent asking memory a question during a session, through the memory tools or on the command line. Found means that "
                   "something came back, not that it fitted the question.", blocks)


def _inject(i: dict) -> Section:
    e, notes = i["export"], i["notes"]

    def why(f):
        return (fmt.many(f["notes"], "note") if f["notes"] else "none: the feature names no project to search" if not f["projects"]
                else "none matched the feature" if f["saved"] else "none saved yet: activating the feature looks them up")

    return Section("Handed to new sessions", "When a session starts in a feature, it is given up to five notes of earlier sessions without asking.", [
        *([Say(f"Switched off by the file {notes['switch']}.", "warn")] if notes["off"] else []),
        Table([Col("feature", "Feature", grow=1), Col("notes", "Handed over", why, most=60), Col("saved", "Looked up", lambda f: fmt.ago(f["saved"]) if f["saved"] else "–")],
              notes["features"]) if notes["features"] else Say("There is no active feature."),
        *([Say(f"The memory block in ~/CLAUDE.local.md holds {i['snapshot_lines']} lines more.")] if i["snapshot_lines"] else []),
        Say(f"The MEMORY.md export lists {fmt.n(e['entries'])} lessons ({fmt.compact(e['bytes'])} bytes), written {e['generated']}. Nothing loads it into a session automatically.")
        if e else Say("No MEMORY.md export exists.")])


def lesson(src: Source, m: dict) -> list:
    return [Head(m.get("topic") or "Lesson"), Raw(m["memory"]), *([Note(rich(strong("Problem it answers: "), m["problem"]))] if m.get("problem") else []),
            Note(f"State {m['state']}. Last marked as used {fmt.ago(m['last_used'])}." + (f" Curator score {m['score']}." if m.get("score") is not None else "")),
            *([Fold("The session it came from", lambda: session(src, {"id": m["source_session"]}))] if m.get("source_session") else [])]


def lessons(src: Source, asked: dict) -> list:
    d = src.ask("v2_memories", **asked, limit=300, mine=src.filters["mine"])
    more = f"; the newest {len(d['rows'])} are listed" if d["total"] > len(d["rows"]) else ""
    return [Note(f"The lesson store could not be read: {d['error']}" if d.get("error") else f"{fmt.n(d['total'])} lessons match{more}."),
            Table([Col("created_at", "Written", lambda m: fmt.day(m["created_at"])), Col("type", "Kind", lambda m: m["type"] or "unknown"), Col("project", "Project"),
                   Col("topic", "Topic"), Col("memory", "Lesson", lambda m: _one_line(m["memory"]), grow=1), _n("use_count", "Uses")], d["rows"],
                  expand=partial(lesson, src), title=lambda m: m.get("topic") or "lesson", empty="No lesson matches."),
            *_own_notes(src.ask("v2_own_notes", asked["q"], asked["project"], asked["type"], 300, src.filters["mine"]))]


def own_note(n: dict) -> list:
    return [Head(n["name"], _about(n)), Note(n["file"]), Raw(n["text"]),
            *([Note("Only the first 50,000 characters are shown; the file holds the rest.")] if n["cut"] else [])]


def _own_notes(d: dict) -> list:
    more = f"; {len(d['rows'])} are listed" if d["total"] > len(d["rows"]) else ""
    return [Sub("Claude Code's own memory"), Note("Notes Claude Code keeps by itself, read from its files. They are found by whole words and have no state."),
            Note(f"{fmt.n(d['total'])} notes match{more}."),
            *([Say(f"{fmt.n(len(d['unread']))} files were not read: {', '.join(d['unread'][:3])}", "warn")] if d["unread"] else []),
            Table([Col("changed", "Changed"), Col("type", "Kind", lambda n: n["type"] or "unknown"), Col("project", "Project", lambda n: n["project"] or "all projects"),
                   Col("name", "Note"), Col("memory", "What it says", lambda n: _one_line(n["memory"]), grow=1)], d["rows"],
                  expand=own_note, title=lambda n: n["name"], empty="No note matches.")]


def both(lessons: list | None, own: list) -> list[tuple[str, int]]:
    """The choices of a list, those of the lessons and of Claude's own notes together."""
    count = Counter()
    for i in [*(lessons or []), *own]:
        count[i["value"]] += i["count"]
    return [(value, n) for value, n in count.most_common() if value != "(none)"]


def memory(src: Source, extra: dict) -> list:
    m, own = src.ask("v2_memory_roi", mine=src.filters["mine"]), src.ask("v2_own_notes", limit=1, mine=src.filters["mine"])
    s, r = m["summaries"], m["recall"]
    ratio = round(m["store"]["total"] / r["calls"]) if m["store"] and r["calls"] else None
    return [Head("Is the memory work paying off?", "Memory is a pipeline: sessions are captured into lessons, lessons are stored, and stored lessons should come back in "
                 "later sessions. Each stage is measured where it leaves a trace."),
            *[Say(v["text"], v["tone"]) for v in m["verdicts"]], *([Say(f"About {fmt.n(ratio)} lessons have been stored for every lookup.")] if ratio else []),
            Section("From session to reuse", None, [Chart(Funnel(m["funnel"]))]), _capture(m["capture"], m["llm_queue"]), _store(m["store"], m["store_error"]),
            _recall(src, r), _inject(m["inject"]),
            Section("Session summaries", "What a session did and what is left, in one paragraph. It is written when a session ends; the button on an opened session writes it at once.", [
                Say(f"{fmt.n(s['count'])} of {fmt.n(r['of'])} sessions have a summary, the newest from {fmt.day(s['last'])}." if s["count"] else "No session has a summary yet.",
                    "good" if s["count"] else "plain"),
                *([Say(f"{fmt.many(s['notes'], 'session holds', 'sessions hold')} older notes from `ww knowledge summarize`, the newest from {fmt.day(s['notes_last'])}. "
                       "They are not shown on an opened session.")] if s["notes"] else [])]),
            Section("Browse the lessons", "Reading here does not count as a use.", [Lessons(m["store"], own)])]


# ── Evolution ────────────────────────────────────────────────────────────────

def _skill(src: Source, s: dict) -> list:
    d = src.ask("evolution_skill_detail", s["name"])

    def put(status):
        return Act(f"Set {status}", lambda: src.ask("evolution_skill_status", s["name"], status) and f"Set to {status}.")

    return [Head(s["name"], d.get("description")), Acts([put("active"), put("pending"), put("inactive")]),
            Fold("Skill text", lambda: [Raw(d["content"])]) if d.get("content") else Note("No SKILL.md was found for this skill.")]


def _draft(src: Source, p: dict) -> list:
    return [Head(p["name"], p["description"]), Acts([
        Act("Approve", lambda: f"Approved: {src.ask('evolution_approve', p['id'])['status']}.", again="below"),
        Act("Reject", lambda: f"Rejected: {src.ask('evolution_reject', p['id'])['status']}.", again="below", danger=True)]),
        *([Fold("The session it came from", lambda: session(src, {"id": p["source_session"]}))] if p.get("source_session") else [])]


def _point(src: Source, edges: list[dict], names: dict, node: dict) -> list:
    near = [{"relation": e["relation"], "way": "→" if e["source"] == node["id"] else "←", "other": names.get(other := e["target"] if e["source"] == node["id"] else e["source"], other),
             "weight": e["effective_weight"]} for e in edges if node["id"] in (e["source"], e["target"])]
    return [Head(node["label"], f"{node['type']}  {node['source_file'] or ''}"),
            Table([Col("way", ""), Col("relation", "Relation"), Col("other", "Linked to", grow=1), Col("weight", "Weight", lambda e: fmt.fixed(e['weight'], 2), num=True)],
                  sorted(near, key=lambda e: -e["weight"])),
            *[Fold(f"From the session {sid}", lambda sid=sid: session(src, {"id": sid})) for sid in node["sessions"][:20]]]


def _graph(src: Source) -> list:
    g = src.ask("graph")
    links: dict[str, int] = {}
    for e in g["edges"]:
        for end in (e["source"], e["target"]):
            links[end] = links.get(end, 0) + 1
    for node in g["nodes"]:
        node["links"] = links.get(node["id"], 0)
    names = {x["id"]: x["label"] for x in g["nodes"]}
    kinds = sorted(g["stats"]["by_type"].items(), key=lambda kv: -kv[1])
    return [Note(f"{fmt.n(g['stats']['total_nodes'])} points and {fmt.n(g['stats']['total_edges'])} links. The web page draws them; here are the 200 with the most links."),
            Chart(Bars([(k, v, "blue") for k, v in kinds])),
            Table([Col("label", "Point", grow=1), Col("type", "Kind"), _n("links", "Links"), Col("source_file", "File", grow=1)],
                  sorted(g["nodes"], key=lambda x: -x["links"])[:200], expand=partial(_point, src, g["edges"], names), title=lambda x: x["label"])]


def evolution(src: Source, extra: dict) -> list:
    ov, pending = src.ask("evolution_overview", mine=src.filters["mine"]), src.ask("evolution_pending")
    skills = src.ask("evolution_skills", auto_train=True, project="", status="all", mine=src.filters["mine"])
    waiting, expired = ([p for p in pending if p["status"] == s] for s in ("pending", "expired"))
    away = sum(1 for s in skills if s["state"] == "active" and not s["installed"])
    cols = [Col("name", "Draft", most=36), Col("description", "What it does", lambda p: _one_line(p["description"]), grow=1), _n("tool_call_count", "Steps"),
            Col("staged_at", "Drafted", lambda p: fmt.ago(p["staged_at"]))]
    return [Head("Evolution", "Skills the system wrote for itself, and drafts waiting for your review."),
            Chart(Ledger([("Evolution score", f"{ov['evolution_score']} / 100", "5 for each skill in use"), ("Skills written by agents", fmt.n(ov["auto_trained_skills"])),
                          ("Sessions that reused one", fmt.pct(ov["skill_reuse_rate"])), ("Lessons stored", fmt.n(ov["auto_trained_experiences"])),
                          ("Drafts awaiting review", fmt.n(ov["pending_review"]))])),
            Section("Skills", None, [
                *([Say(f"{fmt.n(away)} active skills are not installed in Claude Code, so no session can use them.", "warn")] if away else []),
                Table([Col("name", "Skill", grow=1), Col("provenance", "Written by", lambda s: s["provenance"] or "unknown"),
                       Col("state", "State", lambda s: pill(s["state"] or "unknown", "green" if s["state"] == "active" else None)),
                       Col("installed", "Installed", lambda s: "yes" if s["installed"] else "no"), _n("total_calls", "Uses"), _n("sessions_invoked", "Sessions"),
                       Col("last_used", "Last used", lambda s: fmt.ago(s["last_used"]))], skills, expand=partial(_skill, src), title=lambda s: s["name"],
                      empty="No agent-written skills yet.")]),
            Section("Drafts awaiting review", f"{fmt.n(len(waiting))} drafts. Approving one installs it as a command that says what stands here under What it does.", [
                Table(cols, waiting, expand=partial(_draft, src), title=lambda p: p["name"], empty="Nothing is waiting for review."),
                *([Fold(f"{fmt.n(len(expired))} more expired after 30 days without a decision", lambda: [Table(cols, expired)])] if expired else [])]),
            Section("Knowledge graph", "Code, documents, sessions and decisions, linked.", [Fold("Open the graph", lambda: _graph(src))])]


# ── Specs ────────────────────────────────────────────────────────────────────

MERMAID = re.compile(r"^```+[ \t]*mermaid[^\n]*\n(.*?)^```+[ \t]*$", re.S | re.M)
KINDS = ["prd", "design", "impl-plan", "test-plan", "decision-history"]


def drawn(source: str) -> list:
    """A Mermaid diagram drawn with characters, or its source when that cannot be done."""
    try:
        text = termaid.render(source)
        if max(map(cell_len, text.splitlines()), default=0) > 110:
            text = termaid.render(source, padding_x=1, gap=2)
    except Exception:
        text = ""
    if text.strip():
        return [Drawing(text.strip("\n"))]
    return [Note("This diagram cannot be drawn here. Its source:"), Raw(source.strip("\n"))]


def document(path: Path) -> list:
    text = path.read_text(encoding="utf-8", errors="replace")
    if text.startswith("---\n") and (end := text.find("\n---\n", 3)) > 0:
        text = text[end + 5:]
    parts = MERMAID.split(clean(text))  # text and diagram in turn
    return [Note(clean(str(path))), *(block for i, part in enumerate(parts) if part.strip() for block in (drawn(part) if i % 2 else [Markdown(part)]))]


def doc_tree(root: DocRoot) -> dict:
    """The Markdown files below a folder: {"folders": {name: the same again}, "files": [paths]}."""
    top: dict = {"folders": {}, "files": []}
    for path in sorted(root.folder.rglob("*.md")):
        at = path.relative_to(root.folder)
        if "raw" in at.parts or not local_files.find(root.checkout, str(path.relative_to(root.checkout))):
            continue
        node = top
        for name in at.parts[:-1]:
            if name != "features":  # the sub-features stand beside the feature's own documents
                node = node["folders"].setdefault(name, {"folders": {}, "files": []})
        node["files"].append(path)
    return top


def in_reading_order(name: str) -> tuple:
    """The five kinds of documents in the order they are written, then everything else."""
    return (KINDS.index(name), "") if name in KINDS else (len(KINDS), name.casefold())


def specs(src: Source, extra: dict) -> list:
    root = settings.path("dashboard.projects_root").resolve()
    built, _ = link_specs.discover(root)
    pages = {b["site"].parents[2]: b for b in built}
    roots = []
    for repo in link_specs.projects(root):
        page, folder = pages.get(repo, {}), repo / link_specs.FEATURES
        roots.append(DocRoot(clean(repo.name), repo, folder, rich(
            dim(f"{fmt.many(sum(1 for p in folder.iterdir() if p.is_dir()), 'feature')}   " + (f"pages built {page['updated']}" if page.get("updated") else "pages not built")),
            pill("   documents are newer", "yellow") if page.get("stale") else None)))
    return [Head("Spec", f"{fmt.many(len(roots), 'project has', 'projects have')} specs below {root}."),
            Docs(roots) if roots else Note("No project here has a docs/features folder.")]
