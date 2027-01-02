"""Auto-import daemon: scan sessions, store metadata + stats only. Raw data lives at source."""
import json
import os
import time
from bisect import bisect_right
from pathlib import Path
from datetime import datetime, timedelta
from .. import asks, places
from . import copies, relations, roster, status_line
from ..migrate import claude_dir
from .db import active_minutes, get_db
from .lookups import questions
from .normalize import canonical_tool, minutes_between, model_name, project_from_cwd, project_from_slug, utc_iso


def opencode_db() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "opencode" / "opencode.db"


HOME = Path.home()
BASE = places.folder() / "analytics"
SESSIONS = BASE / "sessions"
OPCODE_DB = opencode_db()
CLAUDE_PROJECTS = claude_dir(HOME) / "projects"
POLL_INTERVAL = 1800
LOOKUP_LIMIT = 30_000  # characters; a lookup can stand at the end of a long command, and Claude Code cuts output here


def session_scalar(raw: str) -> str:
    """Decode quoted hook metadata while keeping plain IDs and timestamps as text."""
    value = raw.strip()
    if value.startswith(("'", '"')):
        import yaml

        try:
            decoded = yaml.safe_load(value)
        except yaml.YAMLError:
            return value
        if isinstance(decoded, str):
            return decoded
    return value


def session_fields(session_dir: Path) -> dict[str, str]:
    """Read flat hook metadata, leaving quoted values for the caller to decode."""
    yaml_file = session_dir / "session.yaml"
    fields = {}
    if yaml_file.exists():
        for line in yaml_file.read_text(encoding="utf-8", errors="replace").split("\n"):
            key, sep, value = line.partition(":")
            if sep:
                fields[key.strip()] = value
    return fields


def _parse_session_id(session_dir: Path) -> str:
    """Read session_id from session.yaml, falling back to directory name."""
    value = session_scalar(session_fields(session_dir).get("session_id", ""))
    return value if value.strip() else session_dir.name


def _skill_name(block: dict) -> str:
    """The skill a Skill tool_use names. Claude Code sends it as "skill"; this
    read only "name", so no Claude Code session ever recorded a skill. "name"
    is still accepted for data written that way."""
    args = block.get("input") or {}
    return args.get("skill") or args.get("name") or ""


def _typed_prompt(obj: dict, msg: dict) -> str:
    """What the user typed, or "". Claude Code stores a typed prompt as a plain
    string, not a block list, and the importer read only lists — so not one
    typed prompt reached the database. Strings that Claude Code itself
    injected (promptSource "system", or isMeta) are not the user's words.
    Every other source is: "queued" (written while a turn ran),
    "suggestion_accepted", "sdk" (claude -p). Keeping only "typed" dropped
    those. Transcripts older than promptSource only have isMeta to go on."""
    if obj.get("type") != "user" or obj.get("isMeta"):
        return ""
    if obj.get("promptSource") == "system":
        return ""
    content = msg.get("content")
    return content.strip() if isinstance(content, str) else ""


def _queued_prompt(obj: dict) -> str:
    """What the user typed while Claude was working, or "". Such a prompt joins
    the running turn as an attachment and never becomes a "user" entry, so it
    was missing from the database. Task notices and messages of other agents
    take the same way; only the origin "human" is the user."""
    a = obj.get("attachment")
    if not isinstance(a, dict) or a.get("type") != "queued_command" or a.get("commandMode") != "prompt":
        return ""
    if (a.get("origin") or {}).get("kind") != "human":
        return ""
    said = a.get("prompt")
    if isinstance(said, list):  # a prompt with a picture
        said = "\n".join(b.get("text", "") for b in said if isinstance(b, dict) and b.get("type") == "text")
    return said.strip() if isinstance(said, str) else ""


def _get_skills(jsonl_file: Path) -> set:
    """Extract unique skill names from a Claude Code JSONL session."""
    skills = set()
    if not jsonl_file.exists():
        return skills
    for line in jsonl_file.read_text().strip().split("\n"):
        try:
            obj = json.loads(line)
            msg = obj.get("message", {})
            if isinstance(msg, dict):
                content = msg.get("content", []) if isinstance(msg.get("content"), list) else []
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Skill":
                        sname = _skill_name(block)
                        if sname:
                            skills.add(sname)
        except json.JSONDecodeError:
            continue
    return skills


def _count_jsonl_lines(path: Path) -> int:
    if not path.exists():
        return 0
    return len([line for line in path.read_text(encoding="utf-8", errors="replace").strip().split("\n") if line.strip()])


def _count_jsonl_skill_calls(path: Path) -> set:
    """Count Skill invocations in a Claude Code JSONL session."""
    skills = set()
    if not path.exists():
        return skills
    for line in path.read_text().strip().split("\n"):
        try:
            obj = json.loads(line)
            msg = obj.get("message", {})
            if isinstance(msg, dict):
                for block in msg.get("content", []) if isinstance(msg.get("content"), list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Skill":
                        sname = _skill_name(block)
                        if sname:
                            skills.add(sname)
        except json.JSONDecodeError:
            continue
    return skills


def _entry(line: str) -> dict:
    """The entry a transcript's line holds, or {} for a line that holds none: one cut short, say.

    A tool's output can be cut inside an emoji. What is left of it is no
    character, SQLite refuses the text, and with it the whole session was lost.
    """
    try:
        obj = json.loads(line)
        if "\\ud" in line or "\\uD" in line:
            obj = json.loads(json.dumps(obj, ensure_ascii=False).encode("utf-8", "replace"))
    except ValueError:
        return {}
    return obj if isinstance(obj, dict) else {}


def _first_cwd(lines: list[str]) -> str:
    """The first cwd recorded in a transcript, or ""."""
    for line in lines:
        if '"cwd"' not in line:
            continue
        try:
            cwd = json.loads(line).get("cwd")
        except (json.JSONDecodeError, AttributeError):
            continue
        if cwd:
            return cwd
    return ""


def _ms_between(start: str | None, end: str) -> int | None:
    """From a call to its result. The wait for the user's approval is in it: the transcript does not tell it apart."""
    try:
        ms = (datetime.fromisoformat(end.replace("Z", "+00:00"))
              - datetime.fromisoformat((start or "").replace("Z", "+00:00"))) / timedelta(milliseconds=1)
    except (TypeError, ValueError):
        return None
    return round(ms) if ms >= 0 else None


def _sub_agents(jsonl_file: Path) -> list[Path]:
    """The transcripts of the agents a session started; Claude Code keeps them in a folder beside its own."""
    return sorted((jsonl_file.with_suffix("") / "subagents").rglob("*.jsonl"))


def _started_by(file: Path) -> str:
    """The call that started a sub-agent, or the sub-agent's own name when that is not recorded."""
    try:
        return json.loads(file.with_suffix(".meta.json").read_text()).get("toolUseId") or file.stem
    except (OSError, ValueError, AttributeError):
        return file.stem


def _conversation(file: Path):
    """The prompts, replies and results of a sub-agent's transcript. Most of the file are copies of what the model was sent."""
    with file.open(errors="replace") as lines:
        for line in lines:
            obj = _entry(line)
            if obj.get("type") == "api-request-blob":
                continue
            if obj.get("type") in ("user", "assistant") and isinstance(obj.get("message"), dict):
                yield obj


def import_claude_jsonl(jsonl_file: Path, conn):
    """Store a Claude Code session from its JSONL transcript.

    Only ``assistant`` entries are read for tool calls. ``api-request-blob``
    entries replay the whole context the model was sent, earlier tool calls
    included, so reading them counted one session's 437 tool calls as 838.
    """
    sid = jsonl_file.stem
    # A program that is killed can leave half a character behind; the other lines still count.
    lines = jsonl_file.read_text(encoding="utf-8", errors="replace").strip().split("\n")

    created = ""
    last_ts = ""
    model = ""
    request_model = ""
    # The project comes from the cwd, and the cwd can first appear on a later
    # line than the first file op. Find it before the main pass, so every row
    # of this session gets the same project name.
    cwd = _first_cwd(lines)
    project = project_from_cwd(cwd) or project_from_slug(jsonl_file.parent.name)
    active_skill = None
    # file_ops, messages and tool_calls reference sessions(id), so they are
    # collected here and inserted after the session row exists.
    file_ops_rows: list[tuple] = []
    tool_call_rows: list[tuple] = []
    message_rows: list[tuple] = []
    seen_ids: set[str] = set()
    usage_by_msg: dict[str, dict] = {}
    reply_at: dict[str, tuple[int, str, str]] = {}  # line, time, model
    agent_of: dict[str, str] = {}  # of the replies, those a sub-agent gave
    clock: list[str] = []  # the latest time up to each line
    names: dict[str, str] = {}  # the last name given by the user, and by Claude Code
    team = agent_name = None  # a teammate's lines carry its team and its name there
    mates_started: list[tuple[str, str, str, str]] = []  # call, team, the member's name there, time
    answered = False
    # tool_use_id -> (is_error, error text, milliseconds) from the tool_result blocks.
    results: dict[str, tuple[int, str | None, int | None]] = {}
    called_at: dict[str, str] = {}
    lookups: set[str] = set()
    forked_from: set[str] = set()

    def take_results(content: list, ts: str) -> None:
        for b in content:
            if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id"):
                err = 1 if b.get("is_error") else 0
                out = b.get("content")
                if isinstance(out, list):
                    out = "\n".join(x.get("text", "") for x in out if isinstance(x, dict))
                # Of a lookup in memory the answer is kept too: the Memory page counts what was found.
                kept = 500 if err else LOOKUP_LIMIT if b["tool_use_id"] in lookups else 0
                results[b["tool_use_id"]] = (err, str(out or "")[:kept] if kept else None,
                                             _ms_between(called_at.get(b["tool_use_id"]), ts))

    def take_calls(content: list, seq: int, ts: str, agent: str | None = None) -> None:
        """`agent`: the call that started the sub-agent these calls are from."""
        nonlocal active_skill
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            call_id = block.get("id", f"{sid}-{seq}")
            if call_id in seen_ids:
                continue
            seen_ids.add(call_id)
            called_at[call_id] = ts
            tname = block.get("name", "")
            args = block.get("input") or {}
            if questions(tname, args):
                lookups.add(call_id)

            if tname == "Skill":
                active_skill = _skill_name(block) or None
                # Counted already by an earlier import, or in the session this one goes on from.
                if active_skill and not conn.execute("SELECT 1 FROM tool_calls WHERE call_id = ? AND (session_id = ? OR ts = ?)",
                                                     (call_id, sid, ts)).fetchone():
                    conn.execute("INSERT OR IGNORE INTO skills (name) VALUES (?)", (active_skill,))
                    conn.execute(
                        "UPDATE skills SET total_calls = total_calls + 1, "
                        "first_invoked = COALESCE(first_invoked, ?), "
                        "last_invoked = MAX(COALESCE(last_invoked, ''), ?) WHERE name = ?",
                        (utc_iso(ts), utc_iso(ts), active_skill))
            elif tname not in ("Read", "Write", "Edit", "Glob", "Bash"):
                # Non-skill, non-file tool ends the skill context.
                active_skill = None

            tool_call_rows.append((
                sid, call_id, tname, "builtin", None, agent,
                None if tname == "Skill" else active_skill,
                json.dumps(args), None, None, seq, seq, ts,
            ))
            fpath = args.get("file_path") or args.get("path") or args.get("filePath") or ""
            if fpath and tname in ("Read", "Write", "Edit", "Glob"):
                file_ops_rows.append(
                    (sid, call_id, tname.lower(), fpath, Path(fpath).suffix.lstrip(".") or None,
                     project, active_skill, seq, ts)
                )

    for seq, line in enumerate(lines):
        obj = _entry(line)
        etype = obj.get("type")
        ts = obj.get("timestamp", "")
        clock.append(max(ts or "", clock[-1] if clock else ""))
        if etype == "api-request" and isinstance(obj.get("params"), dict):
            # Newer transcripts name the model here; assistant messages may
            # carry only "<synthetic>".
            request_model = model_name(obj["params"].get("model")) or request_model
        if etype == "attachment" and (text := _queued_prompt(obj)):
            message_rows.append((sid, seq, "user", text, ts))
        if etype in ("custom-title", "ai-title"):
            names[etype] = str(obj.get("customTitle") or obj.get("aiTitle") or "").strip()
        if etype == "derived-from":
            forked_from |= copies.named(obj) - {sid}
        if etype not in ("user", "assistant"):
            continue
        if obj.get("teamName"):
            team, agent_name = obj["teamName"], obj.get("agentName") or agent_name
        answered = answered or etype == "assistant"
        if ts:
            created = created or ts
            last_ts = ts

        msg = obj.get("message", {})
        if not isinstance(msg, dict):
            continue
        if etype == "assistant":
            m = model_name(msg.get("model"))
            if m and m != "<synthetic>":
                model = m
            if isinstance(msg.get("usage"), dict):
                reply = msg.get("id") or f"{sid}-{seq}"
                usage_by_msg[reply] = msg["usage"]
                reply_at.setdefault(reply, (seq, ts, m))

        content = msg.get("content", []) if isinstance(msg.get("content"), list) else []

        # isMeta entries are skill bodies Claude Code inserts, not conversation.
        text = "" if obj.get("isMeta") else (_typed_prompt(obj, msg) or "\n".join(
            b.get("text", "") for b in content
            if isinstance(b, dict) and b.get("type") == "text"
        ).strip())
        if text:
            message_rows.append((sid, seq, etype, text, ts))

        if etype == "assistant":
            take_calls(content, seq, ts)
        else:
            take_results(content, ts)
            answer = obj.get("toolUseResult")
            if isinstance(answer, dict) and answer.get("status") == "teammate_spawned" and answer.get("team_name"):
                call = next((b.get("tool_use_id") for b in content if isinstance(b, dict)), None)
                mates_started.append((call, answer["team_name"], answer.get("name"), utc_iso(ts)))

    # Opened and left, or only a setting changed: nothing to find again later.
    if not answered and all(text.startswith("<") for _, _, _, text, _ in message_rows) \
            and not conn.execute("SELECT 1 FROM sessions WHERE id = ?", (sid,)).fetchone():
        return

    # Numbered by the line the conversation had reached, so that a turn holds what its sub-agents did.
    imported_at = conn.execute("SELECT updated_at FROM session_stats WHERE session_id = ?", (sid,)).fetchone()
    agents = _sub_agents(jsonl_file)
    known = {r[0] for r in conn.execute("SELECT DISTINCT agent_id FROM replies WHERE session_id = ?", (sid,))}
    if {file.stem for file in agents} - known:  # a fork has the agents of the session it goes on from, and none of their replies
        known = {r[0] for r in conn.execute("SELECT DISTINCT agent_id FROM replies")}
    for file in agents:
        agent = file.stem
        if agent in known and imported_at and not _changed(file, imported_at[0]):
            continue  # one session had 900 MB of them, and the Stop hook imports after every reply
        active_skill = None
        started_by = _started_by(file)
        for obj in _conversation(file):
            msg, ts = obj["message"], obj.get("timestamp") or ""
            seq = max(0, bisect_right(clock, ts) - 1)
            content = msg.get("content") if isinstance(msg.get("content"), list) else []
            if obj["type"] == "user":
                take_results(content, ts)
                continue
            if isinstance(msg.get("usage"), dict) and (reply := msg.get("id")):
                usage_by_msg[reply] = msg["usage"]
                reply_at.setdefault(reply, (seq, ts, model_name(msg.get("model"))))
                agent_of[reply] = agent
            take_calls(content, seq, ts, started_by)

    model = model or request_model
    created_u, closed_u = utc_iso(created), utc_iso(last_ts)
    stored = conn.execute("SELECT 1 FROM sessions WHERE id = ?", (sid,)).fetchone()
    copied, origins, later = copies.settle(conn, sid, created_u, forked_from, {
        "tool_calls": {(row[1], row[-1]) for row in tool_call_rows}, "replies": {(reply, at[1]) for reply, at in reply_at.items()},
        "messages": {(ts, kind, text) for _, _, kind, text, ts in message_rows if ts}})
    copied_calls = {call_id for call_id, _ in copied["tool_calls"]}
    message_rows = [row for row in message_rows if (row[4], row[2], row[3]) not in copied["messages"]]
    tool_call_rows = [row for row in tool_call_rows if row[1] not in copied_calls]
    if forked_from and origins and not stored and not message_rows and not tool_call_rows:
        return  # a fork that was opened and left
    # An upsert, not INSERT OR REPLACE: REPLACE deletes the old row first, and
    # the foreign keys from messages and tool_calls refuse that.
    conn.execute(
        """INSERT INTO sessions (id, ide, project, cwd, model, created_at, closed_at, name, team, agent_name, forked_from)
           VALUES (?, 'claude-code', ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET ide='claude-code', project=excluded.project,
               cwd=excluded.cwd, model=excluded.model, created_at=excluded.created_at,
               closed_at=excluded.closed_at, name=excluded.name,
               team=excluded.team, agent_name=excluded.agent_name, forked_from=excluded.forked_from""",
        (sid, project, cwd, model, created_u, closed_u,
         names.get("custom-title") or names.get("ai-title") or None, team, agent_name if team else None,
         json.dumps(sorted(forked_from)) if forked_from else None),
    )
    roster.link(conn, sid, team)
    for call, its_team, name, at in mates_started:
        if call not in copied_calls:  # a fork has the calls of the session it goes on from
            roster.started(conn, sid, its_team, name, at)
    conn.executemany(
        "INSERT OR IGNORE INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, ?, ?)",
        message_rows)
    conn.executemany(
        """INSERT OR IGNORE INTO tool_calls
           (session_id, call_id, tool, tool_type, server_name, parent_call_id,
            parent_skill, args, result, duration_ms, seq_before, seq_after, ts)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        tool_call_rows)
    # A result arrives after its call, often in a later import.
    conn.executemany(
        "UPDATE tool_calls SET is_error = ?, result = COALESCE(?, result), duration_ms = COALESCE(NULLIF(duration_ms, 0), ?) "
        "WHERE session_id = ? AND call_id = ?",
        [(e, txt, ms, sid, cid) for cid, (e, txt, ms) in results.items()])
    conn.executemany(
        """INSERT OR IGNORE INTO file_ops (session_id, call_id, op, path, file_type, project, skill_name, seq, ts)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [row for row in file_ops_rows if row[1] not in copied_calls])

    _write_replies(conn, sid, [
        (reply, agent_of.get(reply), None, *reply_at[reply], *(u.get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
         (u.get("output_tokens_details") or {}).get("thinking_tokens"))
        for reply, u in usage_by_msg.items() if (reply, reply_at[reply][1]) not in copied["replies"]])
    if origins:
        copies.begin_with_own(conn, sid)
    stats_from_rows(conn, sid, origins)
    for other in later:
        copies.begin_with_own(conn, other)
        stats_from_rows(conn, other, {sid}, imported=False)
    relations.update(conn, sid)
    conn.commit()


def stats_from_rows(conn, sid, origins=(), imported=True) -> None:
    """The figures of a Claude Code session, from its rows and not from one pass over its transcript: a pass leaves out
    the sub-agents that did not change. `origins`: the sessions it holds copies of. When it was not `imported`
    just now, the time of its last import stays, or what it wrote since would never be read."""
    mark = conn.execute("SELECT updated_at FROM session_stats WHERE session_id = ?", (sid,)).fetchone()
    created, closed = conn.execute("SELECT created_at, closed_at FROM sessions WHERE id = ?", (sid,)).fetchone()
    counts = conn.execute("""SELECT COALESCE(SUM(tool IN ('Read', 'Glob')), 0), COALESCE(SUM(tool IN ('Write', 'Edit')), 0),
        COALESCE(SUM(tool = 'Bash'), 0) FROM tool_calls WHERE session_id = ?""", (sid,)).fetchone()
    tokens = conn.execute("""SELECT COALESCE(SUM(tokens_input), 0), COALESCE(SUM(tokens_output), 0), COALESCE(SUM(tokens_reasoning), 0),
        COALESCE(SUM(tokens_cache_read), 0), COALESCE(SUM(tokens_cache_write), 0) FROM replies WHERE session_id = ?""", (sid,)).fetchone()
    _write_stats(conn, sid, *counts, minutes_between(created, closed), tokens=tuple(tokens),
                 cost=status_line.own_cost(sid, origins))  # a transcript carries no price
    if mark and not imported:
        conn.execute("UPDATE session_stats SET updated_at = ? WHERE session_id = ?", (mark[0], sid))


def _write_replies(conn, sid, rows) -> None:
    """Each row: reply id, sub-agent or None, cost, seq, time, model, tokens of input, output, cache read, cache write, thinking.
    An answer that failed used none."""
    conn.executemany(
        "INSERT OR REPLACE INTO replies (session_id, reply_id, agent_id, cost, seq, ts, model, tokens_input, tokens_output, "
        "tokens_cache_read, tokens_cache_write, tokens_reasoning) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(sid, reply, agent, cost, seq, ts, model, *(n if isinstance(n, int) else 0 for n in tokens))
         for reply, agent, cost, seq, ts, model, *tokens in rows
         if ts and any(isinstance(n, int) and n for n in tokens)])


def _write_stats(conn, sid, read_count, write_count, bash_count, duration_min,
                 tokens=(0, 0, 0, 0, 0), cost=0.0):
    """session_stats counts come from the rows stored for the session, so the
    sessions list, the overview and the detail view all agree."""
    msg_count = conn.execute("SELECT COUNT(*) FROM messages WHERE session_id = ?", (sid,)).fetchone()[0]
    tool_count = conn.execute("SELECT COUNT(*) FROM tool_calls WHERE session_id = ?", (sid,)).fetchone()[0]
    skill_count = conn.execute(
        "SELECT COUNT(*) FROM tool_calls WHERE session_id = ? AND tool = 'Skill'", (sid,)).fetchone()[0]
    turns = conn.execute(
        "SELECT COUNT(*) FROM messages WHERE session_id = ? AND type = 'user'", (sid,)).fetchone()[0]
    if (active := active_minutes(conn, sid)) is not None:
        duration_min = active
    conn.execute(
        """INSERT OR REPLACE INTO session_stats
           (session_id, message_count, tool_count, skill_count, read_count, write_count, bash_count,
            duration_min, updated_at, tokens_input, tokens_output, tokens_reasoning,
            tokens_cache_read, tokens_cache_write, cost, turn_count)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (sid, msg_count, tool_count, skill_count, read_count, write_count, bash_count,
         duration_min, datetime.now().isoformat(), *tokens, cost, turns),
    )


def import_claude_hooks(session_dir: Path, conn):
    """Store metadata from Claude Code hooks session directory."""
    # Must match _parse_session_id, which is what run_once dedups against. Using
    # the directory name here instead would insert under an id the dedup never
    # looks for, so every run would re-import the same session.
    sid = _parse_session_id(session_dir)
    msgs_file = session_dir / "messages.jsonl"
    tools_file = session_dir / "tools.jsonl"

    msg_count = _count_jsonl_lines(msgs_file)
    tool_count = _count_jsonl_lines(tools_file)

    # Delegate to full import_session for complete data (feature, branch, tokens, messages, tool_calls)
    from .import_data import import_session as full_import, parse_session_yaml
    try:
        full_import(session_dir, conn)
    except Exception:
        # Fallback: minimal metadata import if full import fails. Not beside half of what it stored.
        conn.rollback()
        info = parse_session_yaml(session_dir)
        ide = info.get("ide") or "claude-code"
        inserted = conn.execute(
            """INSERT INTO sessions (id, ide, project, cwd, model, created_at)
               VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING""",
            (sid, "claude-code" if ide == "claude" else ide, info.get("project", ""),
             info.get("cwd", ""), info.get("model", ""), utc_iso(info.get("created", ""))),
        )
        if not inserted.rowcount:
            # Another importer has already stored this session.
            conn.commit()
            return
        conn.execute(
            """INSERT OR REPLACE INTO session_stats
               (session_id, message_count, tool_count, updated_at)
               VALUES (?, ?, ?, ?)""",
            (sid, msg_count, tool_count, datetime.now().isoformat()),
        )
        conn.commit()


def _oc_model(raw) -> str:
    """OpenCode stores session.model as JSON ({"id": ..., "providerID": ...})."""
    if not raw:
        return ""
    try:
        m = json.loads(raw)
    except (TypeError, ValueError):
        return str(raw)
    return (m.get("id") or m.get("modelID") or "") if isinstance(m, dict) else str(m)


def _import_opencode_session(oc, conn, root, members, last_update: str) -> None:
    """Store one session of OpenCode with its sub-agents (`members`, the root among them). The caller commits."""
    root_id = root["id"]
    ids = [m["id"] for m in members]
    marks = ",".join("?" * len(ids))
    # CASE, because json_extract refuses the whole query for one entry that is cut short.
    msgs = oc.execute(
        f"SELECT id, session_id, time_created, json_extract(d,'$.role') AS role, "
        f"json_extract(d,'$.modelID') AS model, json_extract(d,'$.tokens') AS tokens, "
        f"json_extract(d,'$.cost') AS cost "
        f"FROM (SELECT *, CASE WHEN json_valid(data) THEN data END AS d FROM message WHERE session_id IN ({marks})) "
        f"ORDER BY time_created", ids).fetchall()
    parts = oc.execute(
        f"SELECT id, message_id, session_id, time_created, data FROM part WHERE session_id IN ({marks}) "
        f"AND CASE WHEN json_valid(data) THEN json_extract(data,'$.type') END IN ('text','tool') "
        f"ORDER BY time_created, id", ids).fetchall()

    cwd = root["directory"] or ""
    created = utc_iso(root["time_created"])
    model = next((m["model"] for m in reversed(msgs)
                  if m["session_id"] == root_id and m["role"] == "assistant" and m["model"]),
                 "") or _oc_model(root["model"])
    conn.execute(
        """INSERT INTO sessions (id, ide, project, cwd, model, created_at, closed_at, name)
           VALUES (?, 'opencode', ?, ?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET ide='opencode', project=excluded.project,
               cwd=excluded.cwd, model=excluded.model, created_at=excluded.created_at,
               closed_at=excluded.closed_at, name=excluded.name""",
        (root_id, project_from_cwd(cwd), cwd, model, created, last_update,
         # "New session - <time>" stands until OpenCode finds a name.
         None if (root["title"] or "").startswith("New session - ") else root["title"] or None),
    )

    # Text of the root conversation only: a sub-agent's prompts are tool
    # traffic, not the user's conversation.
    role_of = {m["id"]: m["role"] for m in msgs}
    texts: dict[str, list[str]] = {}
    msg_ts: dict[str, int] = {m["id"]: m["time_created"] for m in msgs}
    read_c = write_c = bash_c = 0
    calls: set[str] = set()
    for seq, p in enumerate(parts):
        d = _entry(p["data"])
        if d.get("type") == "text":
            if p["session_id"] == root_id and not d.get("synthetic") and (d.get("text") or "").strip():
                texts.setdefault(p["message_id"], []).append(d["text"].strip())
            continue
        st = d.get("state")
        st = st if isinstance(st, dict) else {}
        tool = canonical_tool(d.get("tool", ""))
        args = st.get("input") or {}
        t = st.get("time") or {}
        dur = (t.get("end") - t.get("start")) if t.get("end") and t.get("start") else None
        out = st.get("output") if st.get("status") != "error" else st.get("error")
        ts = utc_iso(p["time_created"])
        call_id = d.get("callID") or p["id"]
        calls.add(call_id)
        conn.execute(
            """INSERT INTO tool_calls
               (session_id, call_id, tool, tool_type, server_name, parent_call_id, args, result,
                duration_ms, seq_before, seq_after, ts, is_error)
               VALUES (?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(session_id, call_id) DO UPDATE SET args=excluded.args,
                   result=excluded.result, duration_ms=excluded.duration_ms,
                   is_error=excluded.is_error, parent_call_id=excluded.parent_call_id""",
            # OpenCode does not name the call that started a sub-agent here; its session stands for it.
            (root_id, call_id, tool, "builtin", None if p["session_id"] == root_id else p["session_id"], json.dumps(args),
             (str(out) if out is not None else "")[:2000], dur, seq, seq, ts,
             {"error": 1, "completed": 0}.get(st.get("status"))),
        )
        if tool in ("Read", "Glob"):
            read_c += 1
        elif tool in ("Write", "Edit"):
            write_c += 1
        elif tool == "Bash":
            bash_c += 1
        fpath = (args.get("filePath") or args.get("file_path") or args.get("path")) if isinstance(args, dict) else None
        if fpath and isinstance(fpath, str) and tool in ("Read", "Write", "Edit", "Glob"):
            conn.execute(
                """INSERT OR IGNORE INTO file_ops (session_id, call_id, op, path, file_type, project, seq, ts)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (root_id, call_id, tool.lower(), fpath, Path(fpath).suffix.lstrip(".") or None,
                 project_from_cwd(cwd), seq, ts),
            )
    for seq, (mid, chunks) in enumerate(sorted(texts.items(), key=lambda kv: msg_ts.get(kv[0], 0))):
        conn.execute(
            "INSERT OR REPLACE INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, ?, ?)",
            (root_id, seq, role_of.get(mid) or "assistant", "\n".join(chunks), utc_iso(msg_ts.get(mid))),
        )

    # What the user took back in OpenCode is gone there. Its replies stay: their tokens were used.
    gone = [(root_id, c) for (c,) in conn.execute("SELECT call_id FROM tool_calls WHERE session_id = ?", (root_id,)) if c not in calls]
    conn.executemany("DELETE FROM file_ops WHERE session_id = ? AND call_id = ?", gone)
    conn.executemany("DELETE FROM tool_calls WHERE session_id = ? AND call_id = ?", gone)
    conn.execute("DELETE FROM messages WHERE session_id = ? AND seq >= ?", (root_id, len(texts)))

    used = {m["id"]: json.loads(m["tokens"]) for m in msgs if m["tokens"]}
    _write_replies(conn, root_id, [
        (m["id"], None if m["session_id"] == root_id else m["session_id"], m["cost"], None, utc_iso(m["time_created"]), model_name(m["model"]),
         u.get("input"), u.get("output"), *((u.get("cache") or {}).get(k) for k in ("read", "write")), u.get("reasoning"))
        for m in msgs if (u := used.get(m["id"]))])

    def tot(col):
        return sum(m[col] or 0 for m in members)
    _write_stats(conn, root_id, read_c, write_c, bash_c, minutes_between(created, last_update),
                 tokens=(tot("tokens_input"), tot("tokens_output"), tot("tokens_reasoning"),
                         tot("tokens_cache_read"), tot("tokens_cache_write")),
                 cost=round(tot("cost"), 6))
    # updated_at doubles as the "imported up to" mark compared above.
    conn.execute("UPDATE session_stats SET updated_at = ? WHERE session_id = ?",
                 (last_update, root_id))


def import_opencode(conn, force: bool = False, verbose: bool = False) -> int:
    """Import OpenCode sessions, with their messages and tool calls, from opencode.db.

    opencode.db is the only source for OpenCode: the old importer stored the
    session row and nothing else (0 messages, 0 tools for every session), and
    the hooks wrote a second copy of each session under a generated id.

    A sub-agent session (parent_id set) is folded into its root session, the
    way a Claude Code sub-agent belongs to the session that started it: its
    tool calls and token spend count there, and it is not a session of its own.
    A session is re-imported when OpenCode has updated it since the last import.
    What the user took back there (/undo) goes here too. One that cannot be read
    does not stop the others, and is tried again next time.
    """
    if not OPCODE_DB.exists():
        return 0
    import sqlite3
    try:
        oc = sqlite3.connect(f"file:{OPCODE_DB}?mode=ro", uri=True)
        oc.row_factory = sqlite3.Row
        sessions = oc.execute(
            "SELECT id, parent_id, title, directory, model, cost, tokens_input, tokens_output, "
            "tokens_reasoning, tokens_cache_read, tokens_cache_write, time_created, time_updated "
            "FROM session").fetchall()
    except sqlite3.Error as e:
        if verbose:
            print(f"  [opencode] cannot read {OPCODE_DB}: {e}")
        return 0

    by_id = {r["id"]: r for r in sessions}

    def root_of(sid):
        seen = set()
        while by_id.get(sid) and by_id[sid]["parent_id"] and sid not in seen:
            seen.add(sid)
            sid = by_id[sid]["parent_id"]
        return sid

    family: dict[str, list] = {}
    for r in sessions:
        family.setdefault(root_of(r["id"]), []).append(r)

    imported = {r[0]: r[1] for r in conn.execute(
        "SELECT session_id, updated_at FROM session_stats ss JOIN sessions s ON s.id = ss.session_id "
        "WHERE s.ide = 'opencode'")}

    count = 0
    for root_id, members in family.items():
        root = by_id.get(root_id)
        if root is None:
            continue
        last_update = utc_iso(max(m["time_updated"] or 0 for m in members))
        prev = imported.get(root_id)
        if prev and not force and prev >= last_update:
            continue
        try:
            _import_opencode_session(oc, conn, root, members, last_update)
            conn.commit()
            count += 1
        except Exception as e:
            conn.rollback()
            if verbose:
                print(f"  [opencode] fail {root_id}: {e}")
    oc.close()
    return count


def _hook_ide(session_dir: Path) -> str:
    return session_scalar(session_fields(session_dir).get("ide", ""))


def _newer(jsonl_file: Path, imported_at: str | None) -> bool:
    """Whether a transcript, or one of its sub-agents, changed after its last import."""
    return any(_changed(file, imported_at) for file in (jsonl_file, *_sub_agents(jsonl_file)))


def _changed(file: Path, imported_at: str | None) -> bool:
    return datetime.fromtimestamp(file.stat().st_mtime).isoformat() > (imported_at or "")


def catch_up(conn) -> int:
    """Import what the sessions in the database wrote after their last import.

    The Stop hook imports after a finished reply only. A turn the user
    interrupted is missing until the session ends, and a closed terminal may
    end a session without any hook, so the end of one session catches up on
    all. Sessions the database does not know stay out: hooks were off for them.
    """
    count = 0
    imported_at = dict(conn.execute("SELECT s.id, ss.updated_at FROM sessions s "
                                    "LEFT JOIN session_stats ss ON ss.session_id = s.id").fetchall())
    for jsonl_file in sorted(CLAUDE_PROJECTS.glob("*/*.jsonl")):
        try:
            if jsonl_file.stem in imported_at and _newer(jsonl_file, imported_at[jsonl_file.stem]):
                import_claude_jsonl(jsonl_file, conn)
                count += 1
        except Exception:  # one unreadable transcript must not stop the others
            continue
    from . import codex
    return count + codex.import_all(conn, only=imported_at)[0]


def run_once(verbose: bool = False, force: bool = False) -> dict:
    """Import every session source. A Claude transcript is re-imported when the
    file changed after its last import, so a live session's counts keep up
    (skipping every known id froze them at the first Stop)."""
    conn = get_db()
    stats = {"claude_jsonl": 0, "claude_hooks": 0, "codex": 0, "opencode": 0, "skipped": 0}

    existing = set(r[0] for r in conn.execute("SELECT id FROM sessions").fetchall())
    imported_at = dict(conn.execute("SELECT session_id, updated_at FROM session_stats").fetchall())
    jsonl_ids: set[str] = set()

    # --- Claude Code JSONL ---
    if CLAUDE_PROJECTS.exists():
        for project_dir in sorted(CLAUDE_PROJECTS.iterdir()):
            if not project_dir.is_dir():
                continue
            for jsonl_file in sorted(project_dir.glob("*.jsonl")):
                sid = jsonl_file.stem
                jsonl_ids.add(sid)
                try:
                    if not force and sid in existing and not _newer(jsonl_file, imported_at.get(sid)):
                        stats["skipped"] += 1
                        continue
                    import_claude_jsonl(jsonl_file, conn)
                    existing.add(sid)
                    stats["claude_jsonl"] += 1
                    if verbose:
                        print(f"  [claude-jsonl] {sid}")
                except Exception as e:
                    if verbose:
                        print(f"  [claude-jsonl] fail {sid}: {e}")

    # --- Codex ---
    from . import codex
    stats["codex"], of_codex = codex.import_all(conn, force=force, verbose=verbose)
    jsonl_ids |= of_codex

    # --- Hooks of Claude Code and Codex (only when no transcript exists) ---
    if SESSIONS.exists():
        for session_dir in sorted(SESSIONS.iterdir()):
            if not session_dir.is_dir() or session_dir.name.startswith('.') or session_dir.name.startswith('_'):
                continue
            if not (session_dir / "session.yaml").exists():
                continue
            # opencode.db is the source for OpenCode; the hook copy carried a
            # generated id and duplicated every session.
            if _hook_ide(session_dir) == "opencode":
                continue
            sid = _parse_session_id(session_dir)
            # A folder without a prompt or a tool call belongs to a session that did nothing.
            if sid in existing or sid in jsonl_ids or not any(
                    _count_jsonl_lines(session_dir / name) for name in ("messages.jsonl", "tools.jsonl")):
                stats["skipped"] += 1
                continue
            try:
                import_claude_hooks(session_dir, conn)
                existing.add(sid)
                stats["claude_hooks"] += 1
                if verbose:
                    print(f"  [claude-hooks] {sid}")
            except Exception as e:
                if verbose:
                    print(f"  [claude-hooks] fail {sid}: {e}")

    # --- OpenCode (only where this machine turned it on) ---
    from ..config import opencode_enabled
    if opencode_enabled():
        stats["opencode"] = import_opencode(conn, force=force, verbose=verbose)

    asks.take_in(conn)
    conn.close()
    return stats


def run_daemon(interval: int = POLL_INTERVAL):
    from . import codex

    print(f"[daemon] Auto-import started (interval: {interval}s, {interval//60}min)")
    print(f"[daemon] Claude JSONL: {CLAUDE_PROJECTS}")
    print(f"[daemon] Claude hooks: {SESSIONS}")
    print(f"[daemon] Codex:        {codex.folder() / 'sessions'}")
    print(f"[daemon] OpenCode DB:  {OPCODE_DB}")

    while True:
        stats = run_once(verbose=True)
        print(f"[daemon] {datetime.now().strftime('%H:%M:%S')} "
              f"claude_jsonl={stats['claude_jsonl']} claude_hooks={stats['claude_hooks']} "
              f"codex={stats['codex']} opencode={stats['opencode']} skipped={stats['skipped']}")
        time.sleep(interval)
