"""Is the memory work paying off? The evidence for the Memory page.

Memory is a pipeline: sessions are captured into lessons, lessons are stored
and curated, and stored lessons are meant to come back into later sessions.
Each stage leaves a different trace, so each is read from where it is recorded:

- capture   memory/audit.log of our folder (one line per capture attempt)
- store     mem0 (read with list_entries, which records no retrieval)
- recall    tool_calls in analytics.db, by the rules of analytics/lookups.py
- inject    memory/feature-notes of our folder, which the SessionStart hook reads,
            and the older MEMORY block in the private file of the home folder
- summaries session_summaries in analytics.db

`use_count` is reported but flagged: until 2026-11-25 every dashboard view
bumped it, so it overstates real recalls.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

import yaml

from .. import places, project_files
from ..analytics.db import get_db
from ..memory import claude_memory
from ..analytics.lookups import LOOKUP_SQL, answer, opens_file, questions, register, searched_in
from ..analytics.prompts import PROMPT_SQL
from .queries_v2 import MODEL_SQL

_AUDIT_RE = re.compile(
    r"^(?P<ts>\S+) sync (?P<trigger>\S+) (?P<session>\S+) tool=(?P<tool>\S+) "
    r"lessons=(?P<lessons>\d+) ms=(?P<ms>\d+) (?P<status>ok|error)(?: reason=(?P<reason>.*))?$")
IDLE_SECONDS = 1800
MIN_TURNS = 5  # fewer turns with a lookup say nothing about a model


def _shown(path: Path) -> str:
    """The path as a page names it to a person."""
    return str(path).replace(str(Path.home()), "~", 1)


def _capture(memory_dir: Path, ran: tuple[str, ...] = ()) -> dict:
    """Capture attempts from the audit log: volume, failures, and why they failed."""
    path = memory_dir / "audit.log"
    if not path.is_file():
        return {"available": False, "log": _shown(path)}
    days: dict[str, dict] = {}
    reasons: Counter = Counter()
    sessions, failed, worked = set(), set(), set()
    ok, errors, lessons, ms_total, unparsed, last_error = 0, 0, 0, 0, 0, ""
    for line in path.read_text(errors="replace").splitlines():
        m = _AUDIT_RE.match(line.strip())
        if not m:
            unparsed += bool(line.strip())
            continue
        if m["session"] in ran:
            continue
        d = days.setdefault(m["ts"][:10], {"day": m["ts"][:10], "ok": 0, "error": 0, "lessons": 0})
        d[m["status"]] += 1
        d["lessons"] += int(m["lessons"])
        sessions.add(m["session"])
        lessons += int(m["lessons"])
        ms_total += int(m["ms"])
        if m["status"] == "ok":
            ok += 1
            worked.add(m["session"])
        else:
            errors += 1
            failed.add(m["session"])
            last_error = max(last_error, m["ts"])
            reason = m["reason"] or ""
            try:
                reason = json.loads(reason) if reason else ""
            except ValueError:
                pass
            reasons[(str(reason).split("\n", 1)[0][:110]) or "(no reason recorded)"] += 1
    attempts = ok + errors
    return {
        "available": True, "attempts": attempts, "ok": ok, "errors": errors,
        "error_rate": round(errors / attempts, 4) if attempts else None,
        "failed_sessions": len(failed), "lost_sessions": len(failed - worked), "last_error": last_error or None,
        "lessons": lessons, "sessions": len(sessions), "unparsed_lines": unparsed,
        "avg_seconds": round(ms_total / attempts / 1000, 1) if attempts else None,
        "daily": sorted(days.values(), key=lambda d: d["day"]),
        "error_reasons": [{"reason": r, "count": c} for r, c in reasons.most_common(8)],
    }


def _own(entries: list[dict], ran: tuple[str, ...]) -> list[dict]:
    """The lessons without those that came from a session in `ran`."""
    return [e for e in entries if (e.get("metadata") or {}).get("source_session") not in ran]


def _store(entries: list[dict], counted: set[str]) -> dict:
    """`counted`: the sessions the page counts. A lesson can come from one that is not recorded."""
    meta = [e.get("metadata") or {} for e in entries]
    uses = sorted(int(m.get("use_count") or 0) for m in meta)
    per_day = Counter((e.get("created_at") or "")[:10] for e in entries)
    per_day.pop("", None)

    def top(key: str, n: int = 12) -> list[dict]:
        return [{"value": v or "(none)", "count": c} for v, c in Counter(m.get(key) for m in meta).most_common(n)]

    return {
        "total": len(entries), "by_type": top("type"), "by_state": top("state"),
        "by_project": top("project"), "top_topics": top("topic", 20),
        "source_sessions": len({m.get("source_session") for m in meta} & counted),
        "scored": sum(1 for m in meta if m.get("scored_at")),
        "created_daily": [{"day": d, "count": c} for d, c in sorted(per_day.items())],
        "use_count": {
            "never_used": sum(1 for u in uses if u == 0),
            "median": uses[len(uses) // 2] if uses else None,
            "max": uses[-1] if uses else None,
            "caveat": "Dashboard views bumped use_count until 2026-11-25, so it overstates real recalls.",
        },
    }


def _recall(conn, ran: tuple[str, ...] = ()) -> dict:
    """Explicit lookups: the agent asked memory a question during a session. Sessions in `ran` stay out: those of a script, with "Only mine"."""
    out = "s.id NOT IN (SELECT value FROM json_each(?))"
    rows = [dict(r) for r in register(conn).execute(f"""
        SELECT tc.id, tc.session_id, s.project, {MODEL_SQL} AS model, tc.tool, tc.ts, tc.args, tc.result
        FROM tool_calls tc JOIN sessions s ON s.id = tc.session_id
        WHERE {LOOKUP_SQL} AND {out} ORDER BY tc.ts DESC""", (json.dumps(ran),))]
    months: dict[str, list] = {}
    for r in rows:
        args = r.pop("args")
        asked, r["searched_in"] = questions(r["tool"], args), searched_in(r["tool"], args)
        r["args"], r["answer"] = "; ".join(asked)[:240], answer(r.pop("result"))
        if r["ts"]:
            day = datetime.fromisoformat(r["ts"].replace("Z", "+00:00")).astimezone()
            months.setdefault(day.strftime("%Y-%m"), []).append(r["session_id"])
    turns = _turns(conn, rows, ran)
    for r in rows:
        r.pop("id")
    known = [r for r in rows if r["answer"] != "unknown"]
    found = [r for r in known if r["answer"] == "found"]
    return {
        "calls": len(rows), "sessions": len({r["session_id"] for r in rows}), "last": rows[0]["ts"] if rows else None,
        "of": conn.execute(f"SELECT COUNT(*) FROM sessions s WHERE {out}", (json.dumps(ran),)).fetchone()[0],
        "monthly": [{"month": m, "calls": len(ids), "sessions": len(set(ids))} for m, ids in sorted(months.items())],
        "found": len(found), "nothing": len(known) - len(found), "unknown": len(rows) - len(known),
        "enough": sum(r["opened"] == 0 for r in found),
        "missed": [r for r in known if r["answer"] == "nothing"][:40], "recent": rows[:15], "turns": turns,
    }


def _turns(conn, lookups: list[dict], ran: tuple[str, ...]) -> list[dict]:
    """Turns with and without a lookup, by model. Sets `opened` on each lookup: the files read or searched after it in its turn.

    A turn is a prompt the user wrote and all that follows until the next one.
    Gaps over 30 minutes are idle time, as in the active minutes of a session.
    A transcript is read in its own order. OpenCode numbers calls apart from messages, so there the time orders them.
    """
    events = conn.execute(f"""
        SELECT s.id, {MODEL_SQL} AS model, e.prompt, e.call, unixepoch(e.ts) AS at, e.read, e.written, e.by FROM sessions s JOIN (
            SELECT session_id, ts, seq, {PROMPT_SQL} AS prompt, NULL AS call, NULL AS read, NULL AS written, NULL AS by FROM messages m
            UNION ALL SELECT session_id, ts, seq_before, 0, id, NULL, NULL, NULL FROM tool_calls
            UNION ALL SELECT session_id, ts, seq, 0, NULL, tokens_input + tokens_cache_read + tokens_cache_write, tokens_output, NULLIF(model, '')
            FROM replies) e ON e.session_id = s.id
        WHERE s.id NOT IN (SELECT value FROM json_each(?))
        ORDER BY s.id, CASE WHEN s.ide != 'opencode' THEN e.seq END, e.ts, e.prompt DESC, e.seq, e.call""", (json.dumps(ran),))
    asked = {r["id"]: r for r in lookups}
    groups: dict[str, dict[bool, list]] = {}
    turn: dict = {}
    in_turn_of: dict[int, list[dict]] = {}  # a call after a lookup -> the lookups before it in the turn

    def close() -> None:
        if turn.get("calls"):  # a reply without a call is talk; memory could not have saved anything
            groups.setdefault(turn["model"], {True: [], False: []})[bool(turn["asked"])].append(turn)

    session = None
    for e in events:
        if e["id"] != session or e["prompt"]:
            close()
            session = e["id"]
            turn = {"model": e["model"], "seconds": 0, "calls": 0, "asked": [], "at": e["at"], "read": 0, "written": 0}
        if e["at"] and turn["at"] and 0 < e["at"] - turn["at"] <= IDLE_SECONDS:
            turn["seconds"] += e["at"] - turn["at"]
        turn["at"] = e["at"] or turn["at"]
        if e["by"] and "by" not in turn:  # the model that answered; a session can change it on the way
            turn["by"] = turn["model"] = e["by"]
        turn["read"] += e["read"] or 0
        turn["written"] += e["written"] or 0
        if e["call"]:
            turn["calls"] += 1
            if turn["asked"]:
                in_turn_of[e["call"]] = list(turn["asked"])
            if e["call"] in asked:
                turn["asked"].append(asked[e["call"]])
    close()

    for r in lookups:
        r["opened"] = 0
    for c in conn.execute("SELECT id, tool, args FROM tool_calls WHERE id IN (SELECT value FROM json_each(?))",
                          (json.dumps(list(in_turn_of)),)):
        if opens_file(c["tool"], c["args"]):
            for r in in_turn_of[c["id"]]:
                r["opened"] += 1

    def middle(turns: list[dict], key: str):
        """The median; for tokens only of the turns whose replies are stored, and None without one."""
        values = [t[key] for t in turns if key not in ("read", "written") or t["written"]]
        return median(values) if values else None

    return [{"model": model, "asked": asked_, "turns": len(t), "minutes": round(middle(t, "seconds") / 60, 1),
             "calls": middle(t, "calls"), "read": middle(t, "read"), "written": middle(t, "written"),
             "with_tokens": sum(bool(x["written"]) for x in t)}
            for model, g in sorted(groups.items(), key=lambda x: -len(x[1][True])) if model != "unknown" and len(g[True]) >= MIN_TURNS and g[False]
            for asked_, t in g.items()]


def _feature_notes(memory_dir: Path) -> dict:
    """The notes the SessionStart hook gives a session of each active feature (ww memory feature-notes)."""
    folder, rows = memory_dir / "feature-notes", []
    for path in sorted((memory_dir.parent / "features").glob("*.yaml")):
        try:
            feature = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError, yaml.YAMLError):
            continue
        if not isinstance(feature, dict) or (feature.get("status") or "active") != "active":
            continue
        saved = folder / f"{path.stem}.md"
        lines = saved.read_text(encoding="utf-8", errors="replace").splitlines() if saved.is_file() else []
        rows.append({
            "feature": path.stem, "created": str(feature.get("created") or ""), "projects": len(feature.get("projects") or []),
            "notes": min(5, sum(line.startswith("- [") for line in lines)),  # the hook gives five at most
            "saved": datetime.fromtimestamp(saved.stat().st_mtime, UTC).isoformat() if saved.is_file() else None})
    rows.sort(key=lambda r: (r["saved"] or "", r["created"]), reverse=True)
    return {"off": (folder / "off").exists(), "switch": _shown(folder / "off"), "features": rows, "with_notes": sum(r["notes"] > 0 for r in rows)}


def _inject(memory_dir: Path, home: Path) -> dict:
    """What is handed to a new session without it asking."""
    out: dict = {"notes": _feature_notes(memory_dir), "snapshot_lines": None, "export": None}
    for _, text in reversed(project_files.private_texts(home)):  # the block of the new file counts
        inside, n = False, 0
        for line in text.splitlines():
            if line.startswith("<!-- MEMORY:") and line.rstrip().endswith("START -->"):
                inside, n = True, 0
            elif line.startswith("<!-- MEMORY:") and line.rstrip().endswith("END -->"):
                inside = False
                out["snapshot_lines"] = n
            elif inside and line.strip() and not line.lstrip().startswith("<!--"):
                n += 1  # a placeholder comment is not a lesson
    export = memory_dir / "MEMORY.md"
    if export.is_file():
        head = export.read_text(errors="replace")[:400]
        gen = re.search(r"Generated: ([^\n]+)", head)
        total = re.search(r"Total entries: (\d+)", head)
        out["export"] = {"generated": gen[1].strip() if gen else None,
                         "entries": int(total[1]) if total else None, "bytes": export.stat().st_size}
    return out


def _summaries(conn, ran: tuple[str, ...] = ()) -> dict:
    """The summaries a session's row shows (outcome.py). `ww knowledge summarize` fills the same table with notes
    for later sessions, which the row shows apart from the summary, so they are counted apart too."""
    n, first, last = conn.execute("""SELECT COUNT(*), MIN(outcome_at), MAX(outcome_at) FROM session_summaries
        WHERE COALESCE(outcome, '') != '' AND session_id NOT IN (SELECT value FROM json_each(?))""", (json.dumps(ran),)).fetchone()
    notes, noted = conn.execute("""SELECT COUNT(*), MAX(generated_at) FROM session_summaries
        WHERE COALESCE(context_to_remember, '') != '' AND session_id NOT IN (SELECT value FROM json_each(?))""", (json.dumps(ran),)).fetchone()
    return {"count": n, "first": first, "last": last, "notes": notes, "notes_last": noted}


def _verdicts(cap: dict, store: dict | None, recall: dict, inject: dict, summ: dict) -> list[dict]:
    """Plain statements of what the evidence shows. tone: good | warn | bad."""
    v = []
    if store:
        v.append({"tone": "good", "text": f"{store['total']:,} lessons are stored. "
                                          f"{store['source_sessions']} of {recall['of']} sessions produced some."})
    if cap.get("available") and cap["attempts"]:
        # A failed attempt is tried again, so what counts is a session that never got through.
        lost, failed = cap["lost_sessions"], cap["failed_sessions"]
        if lost:
            text = f"The lessons of {lost} of {cap['sessions']} sessions were never captured: every attempt failed."
        else:
            text = f"All {cap['sessions']} sessions whose lessons were to be captured got through"
            text += f", {failed} of them after a failed attempt." if failed else "."
        v.append({"tone": "bad" if lost else "good", "text": text})
    tone = "bad" if recall["sessions"] <= max(2, recall["of"] // 20) else "good"
    last = (recall["last"] or "")[:10] or "never"
    v.append({"tone": tone, "text": f"Agents looked memory up in {recall['sessions']} of {recall['of']} sessions "
                                    f"({recall['calls']} lookups; most recent {last})."})
    known = recall["found"] + recall["nothing"]
    if known:
        v.append({"tone": "good" if recall["found"] >= known / 2 else "bad",
                  "text": f"Memory returned something for {recall['found']} of {known} lookups. "
                          f"After {recall['enough']} of these the agent opened no file in that turn."})
    notes = inject["notes"]
    if notes["off"]:
        v.append({"tone": "warn", "text": "Handing notes to new sessions is switched off."})
    elif notes["features"]:
        n = notes["with_notes"]
        v.append({"tone": "good" if n else "bad", "text": f"New sessions of {n} of {len(notes['features'])} active features "
                                                          "are handed notes from earlier sessions."})
    if summ["count"]:  # sessions from before 2026-12-14 have one only when it was asked for
        v.append({"tone": "good", "text": f"{summ['count']} of {recall['of']} sessions have a summary; "
                                          f"the newest is from {summ['last'][:10]}."})
    return v


def memory_roi(mem0_client=None, memory_dir: str | Path | None = None, home: str | Path | None = None,
               ran: tuple[str, ...] = ()) -> dict:
    memory_dir = Path(memory_dir) if memory_dir else places.folder() / "memory"
    home = Path(home) if home else Path.home()
    cap = _capture(memory_dir, ran)
    inject = _inject(memory_dir, home)
    conn = get_db()
    try:
        recall = _recall(conn, ran)
        summ = _summaries(conn, ran)
        counted = {r[0] for r in conn.execute("SELECT id FROM sessions")} - set(ran)
    finally:
        conn.close()

    store, store_error = None, None
    try:
        if mem0_client is None:
            from ww.memory.mem0_client import Mem0Client
            mem0_client = Mem0Client.from_config()
        entries = mem0_client.list_entries(top_k=100_000)
        store = _store(_own(entries, ran), counted)
        named = {(e.get("metadata") or {}).get("project") for e in entries}
        unnamed = {name for r in recall["missed"] for name in r["searched_in"]} - named
        nothing = claude_memory.without_notes(unnamed) if unnamed else set()
        for r in recall["missed"]:  # the question was never really asked: there is nothing under that name
            r["no_notes"] = [name for name in r["searched_in"] if name in nothing]
    except Exception as exc:  # mem0 missing, no API key, or the store is locked
        store_error = str(exc)[:200]

    funnel = [
        {"stage": "Sessions recorded", "value": len(counted)},
        {"stage": "Sessions that produced lessons", "value": store["source_sessions"] if store else None},
        {"stage": "Sessions that looked memory up", "value": recall["sessions"]},
    ]
    from ww.llm_queue import count as waiting

    return {"funnel": funnel, "verdicts": _verdicts(cap, store, recall, inject, summ),
            "capture": cap, "store": store, "store_error": store_error, "recall": recall,
            "inject": inject, "summaries": summ, "llm_queue": waiting()}


def graph_answer(q: str, limit: int = 8) -> list[dict]:
    """What the knowledge graph holds on a question today; for a question the lessons had no answer to."""
    from ww.memory.query import query
    from ww.memory.storage import load_graph

    return [{k: r.get(k) for k in ("label", "type", "source_file")}
            for r in query(load_graph(), q[:500], mode="graph", top_k=limit)["results"]]


def own_notes(q: str = "", project: str = "", type_: str = "", limit: int = 200, ran: tuple[str, ...] = ()) -> dict:
    """The notes of Claude Code's own memory (DSGN-EM), as `ww memory search` finds them; without a question all of them."""
    notes, unread = claude_memory.browse(q[:500], project or None)
    rows = [n for n in notes if n["session"] not in ran and (not type_ or n["type"] == type_)]

    def counted(key: str) -> list[dict]:
        return [{"value": value, "count": count} for value, count in Counter(n[key] for n in rows if n[key]).most_common()]

    return {"total": len(rows), "rows": rows[:min(limit, 1000)], "unread": unread,
            "by_type": counted("type"), "by_project": counted("project")}


def memories(q: str = "", project: str = "", type_: str = "", state: str = "", limit: int = 200,
             mem0_client=None, ran: tuple[str, ...] = ()) -> dict:
    """Browse stored lessons, newest first. Reads with list_entries: no use_count bump."""
    try:
        if mem0_client is None:
            from ww.memory.mem0_client import Mem0Client
            mem0_client = Mem0Client.from_config()
        entries = mem0_client.list_entries(top_k=100_000)
    except Exception as exc:
        return {"total": 0, "rows": [], "error": str(exc)[:200]}
    needle = q.strip().lower()
    rows = []
    for e in _own(entries, ran):
        m = e.get("metadata") or {}
        if project and m.get("project") != project:
            continue
        if type_ and m.get("type") != type_:
            continue
        if state and m.get("state", "active") != state:
            continue
        text = e.get("memory") or ""
        if needle and needle not in (text + " " + str(m.get("topic", "")) + " " + str(m.get("problem", ""))).lower():
            continue
        rows.append({"id": e.get("id", ""), "memory": text, "created_at": e.get("created_at") or "",
                     "type": m.get("type", ""), "project": m.get("project", ""), "topic": m.get("topic", ""),
                     "problem": m.get("problem", ""), "state": m.get("state", "active"),
                     "use_count": m.get("use_count", 0), "last_used": m.get("last_used", ""),
                     "source_session": m.get("source_session", ""), "score": m.get("score")})
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    return {"total": len(rows), "rows": rows[:max(1, min(limit, 1000))]}
