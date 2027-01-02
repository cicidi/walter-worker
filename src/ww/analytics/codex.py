"""Sessions of Codex, from the files it keeps itself (analytics-listener DSGN-G).

Codex writes one file for each session, sessions/<year>/<month>/<day>/rollout-<time>-<id>.jsonl in its
own folder, and only ever adds lines to it. A sub-agent has a file of its own, whose first line names the
session it works for. As with the other agents, it is no session here: its calls and tokens count there.
"""
from __future__ import annotations

import json
import os
import re
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

from .. import places
from . import relations
from .auto_import import _changed, _entry, _write_replies, stats_from_rows
from .normalize import canonical_tool, project_from_cwd, utc_iso

RESULT_LIMIT = 2000  # characters kept of what a call returned
_FAILED = re.compile(r"^(?:Exit code: |Process exited with code )0*[1-9]|\A(?:Command blocked by|unsupported )", re.M)


def folder() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def is_rollout(file: Path) -> bool:
    return file.name.startswith("rollout-") and file.suffix == ".jsonl"


def files() -> list[Path]:
    return sorted((folder() / "sessions").glob("*/*/*/rollout-*.jsonl"))


def file_of(sid: str) -> Path | None:
    """The file of a session, by its id."""
    return next((folder() / "sessions").glob(f"*/*/*/rollout-*-{sid}.jsonl"), None)


def open_calls(sid: str) -> list[dict]:
    """The calls in the turn that runs which have no result yet, each with its `text` when it is a command or an edit.

    An approval can only be about one of them. None are given when the session's file is not certain."""
    files, calls = list((folder() / "sessions").glob(f"*/*/*/rollout-*-{sid}.jsonl")), {}
    if len(files) != 1:
        return []
    try:
        with files[0].open(encoding="utf-8") as lines:
            for line in lines:
                if not ("_call" in line or "task_started" in line or not line.endswith("\n")):
                    continue
                payload = json.loads(line)["payload"]
                sort = payload.get("type") or ""
                if sort == "task_started":  # what a killed Codex left open belongs to an earlier turn
                    calls = {}
                elif sort.endswith("_call_output"):
                    calls.pop(payload.get("call_id"), None)
                elif sort.endswith("_call") and payload.get("call_id"):
                    calls[payload["call_id"]] = payload
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        return []
    return [{**given, "text": given.get({"Edit": "patch", "Bash": "command"}.get(name))} for name, given in map(_call, calls.values())]


def about(file: Path) -> dict:
    """What the first line says of a session, or {}. A copied conversation carries the first line of the other session too."""
    try:
        with file.open(encoding="utf-8", errors="replace") as lines:
            first = _entry(next(lines, ""))
    except OSError:
        return {}
    payload = first.get("payload")
    return payload if first.get("type") == "session_meta" and isinstance(payload, dict) and payload.get("id") else {}


def session_of(meta: dict) -> str:
    """The session a file belongs to: its own, or the one a sub-agent works for. "" for what Codex does for itself."""
    source = meta.get("source")
    if meta.get("session_id") not in (None, meta["id"]):
        return meta["session_id"]
    if not isinstance(source, dict) or not source.keys() & {"subagent", "internal"}:  # the program that started it: "cli", "exec"
        return meta["id"]
    spawned = source.get("subagent")
    spawned = spawned.get("thread_spawn") if isinstance(spawned, dict) else None
    parent = spawned.get("parent_thread_id") if isinstance(spawned, dict) else None
    return parent if isinstance(parent, str) else ""


def families(found: list[Path]) -> dict[str, list[Path]]:
    """The files of each session, by its id."""
    out: dict[str, list[Path]] = {}
    for file in found:
        if (meta := about(file)) and (sid := session_of(meta)):
            out.setdefault(sid, []).append(file)
    return out


def _text(content) -> str:
    return "\n".join(part["text"] for part in content if isinstance(part, dict) and isinstance(part.get("text"), str)).strip() \
        if isinstance(content, list) else ""


def _call(payload: dict) -> tuple[str, dict]:
    """A call's tool and arguments, under the names the other agents have for the same thing."""
    name, given = payload.get("name") or payload["type"].removesuffix("_call"), payload.get("arguments")
    if payload["type"] == "custom_tool_call":
        return ("Edit", {"patch": payload.get("input")}) if name == "apply_patch" else (name, {"input": payload.get("input")})
    try:
        args = json.loads(given) if isinstance(given, str) else given or payload.get("action") or {}
    except ValueError:
        args = {"arguments": given}
    args = args if isinstance(args, dict) else {"arguments": args}
    if name in ("exec_command", "shell_command", "shell", "local_shell"):
        args = args.copy()
        command = args.pop("cmd", None) or args.get("command")
        if isinstance(command, list) and command and all(isinstance(part, str) for part in command):
            command = " ".join(command)
        # Keep unknown calls in the approval count without inventing command text.
        args["command"] = command if isinstance(command, str) else None
        return "Bash", args
    return canonical_tool({"web_search": "websearch"}.get(name, name)), args


def _output(value) -> str:
    return value if isinstance(value, str) else _text(value) or json.dumps(value, ensure_ascii=False)


def talk(file: Path) -> list[tuple[str, str]]:
    """What was said and done in a session's file, in order: (user, assistant, call or result; its text)."""
    said, legacy = [], set()
    with file.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            entry = _entry(line)
            payload = entry.get("payload")
            if not isinstance(payload, dict):
                continue
            kind, sort = entry.get("type"), payload.get("type") or ""
            item = payload.get("item") if sort == "item_completed" and isinstance(payload.get("item"), dict) else {}
            if item.get("type") in ("UserMessage", "AgentMessage"):
                said.append(("user" if item["type"] == "UserMessage" else "assistant", _text(item.get("content"))))
            elif kind == "event_msg" and sort in ("user_message", "agent_message"):  # an older Codex
                legacy.add(len(said))
                said.append(("user" if sort == "user_message" else "assistant", str(payload.get("message") or "").strip()))
            elif kind == "response_item" and sort.endswith("_call"):
                said.append(("call", " ".join((_call(payload)[0], json.dumps(_call(payload)[1], ensure_ascii=False)))))
            elif kind == "response_item" and sort.endswith("_call_output"):
                said.append(("result", _output(payload.get("output"))[:RESULT_LIMIT]))
    modern = any(who == "user" and i not in legacy for i, (who, _) in enumerate(said))
    return [(who, text) for i, (who, text) in enumerate(said) if text and not (modern and i in legacy)]


def captured_feature(sid: str) -> str | None:
    """Snapshot from SessionStart. Empty means the checkout had no active feature."""
    if not re.fullmatch(r"[\w-]{1,100}", sid):
        return None
    try:
        text = (places.folder() / "analytics" / "sessions" / sid / "feature-at-start").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    return text if not text or re.fullmatch(r"[\w.-]+", text) and text not in {".", ".."} else None


# Codex 0.180's exec wrapper can emit a child CommandExecution with its own id.
# Match a literal command, or corroborate a helper result against the native child.
_COMMAND_KEY = re.compile(r"""(?<![\w$])(?:cmd|"cmd"|'cmd')\s*:\s*""")
_COMMAND_LITERAL = re.compile(r"""("(?:[^"\\]|\\.)*"|'[^'\\]*'|`(?:[^`\\]|\\.)*`)\s*(?=[,}])""")
_TEMPLATE_ESCAPES = {"\\": "\\", "`": "`", "$": "$", "'": "'", '"': '"',
                     "n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "v": "\v"}


def _literal_command(script: str) -> str | None:
    keys = _COMMAND_KEY.finditer(script)
    key = next(keys, None)
    if key is None or next(keys, None) is not None:
        return None
    match = _COMMAND_LITERAL.match(script, key.end())
    if not match:
        return None
    token = match[1]
    if token.startswith('"'):
        try:
            return json.loads(token)
        except ValueError:
            return None
    body = token[1:-1]
    # Consume escapes once, so a doubled backslash before n stays a literal \n.
    if "${" in body:
        return None
    if token.startswith("'"):
        return body
    try:
        return re.sub(r"\\(.)", lambda m: _TEMPLATE_ESCAPES[m[1]], body)
    except KeyError:
        return None


def _duration(item: dict) -> int | None:
    took = item.get("duration")
    if not isinstance(took, dict) or not took.keys() & {"secs", "nanos"}:
        return None
    seconds, nanos = took.get("secs", 0), took.get("nanos", 0)
    if type(seconds) is int and type(nanos) is int and seconds >= 0 and 0 <= nanos < 1_000_000_000:
        return round(seconds * 1000 + nanos / 1e6)
    return None


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field in Codex helper result")
    return fields


def _helper_matches(parts, child: dict) -> bool:
    """Codex 0.180 emits a script header and a separate execution result. Never scan stdout for JSON."""
    if not isinstance(parts, list) or len(parts) != 2 or not all(
        isinstance(p, dict) and p.get("type") == "input_text" and isinstance(p.get("text"), str) for p in parts
    ):
        return False
    if not re.fullmatch(r"Script completed(?: in [0-9.]+s)?(?:\nWall time:? [0-9.]+ seconds)?\nOutput:", parts[0]["text"].strip()):
        return False
    try:
        result = json.loads(parts[1]["text"], object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        return False
    if not isinstance(result, dict) or set(result) != {"chunk_id", "wall_time_seconds", "exit_code", "original_token_count", "output"}:
        return False
    code, wall = result["exit_code"], result["wall_time_seconds"]
    # Compare the two clocks before rounding to milliseconds. Codex 0.180 records
    # differences of tens of microseconds even when the output and exit code agree.
    took = child["duration"]
    seconds = took.get("secs", 0) + took.get("nanos", 0) / 1e9
    return (isinstance(result["chunk_id"], str) and bool(result["chunk_id"])
            and type(result["original_token_count"]) is int and result["original_token_count"] >= 0
            and type(code) is int and type(child.get("exit_code")) is int and code == child["exit_code"]
            and child["status"] == ("failed" if code else "completed")
            and isinstance(result["output"], str) and result["output"] == child.get("aggregated_output")
            and type(wall) in (float, int) and wall >= 0 and (wall > 0 or seconds == 0)
            and seconds - 0.00005 <= wall <= seconds + 0.00005)


def _command_results(calls, outputs, completed, results, helper_outputs):
    """Resolve native completion IDs within one rollout; skip ambiguous child executions."""
    aliases: dict[str, set[str]] = defaultdict(set)
    for key, (payload, _, _) in calls.items():
        aliases[key].add(key)
        if isinstance(alias := payload.get("id"), str):
            aliases[alias].add(key)

    inferred: dict[str, list] = defaultdict(list)
    for line, turn, item in completed:
        key = item.get("call_id") or item.get("id")
        matched = aliases.get(key, set()) if isinstance(key, str) else set()
        if len(matched) == 1:
            call, = matched
            results.setdefault(call, {}).update(error=int(bool(item.get("exit_code"))), ms=_duration(item))
        elif not matched and item.get("source") == "unified_exec_startup":
            inferred[turn].append((line, item))

    wrappers: dict[str, list] = defaultdict(list)
    for key, (payload, turn, start) in calls.items():
        if turn and payload.get("type") == "custom_tool_call" and payload.get("name") == "exec":
            wrappers[turn].append((key, payload, start))
    for call, (payload, turn, start) in calls.items():
        if call not in outputs or not turn or payload.get("type") != "custom_tool_call" or payload.get("name") != "exec":
            continue
        children = [(line, i) for line, i in inferred[turn] if start < line < outputs[call]]
        if len(children) != 1:
            continue
        (when, child), = children
        overlapping = sum(began < when < outputs.get(other, float("inf")) for other, _, began in wrappers[turn])
        command = child.get("command")
        if (overlapping != 1 or child.get("status") not in {"completed", "failed"}
                or not isinstance(command, list) or len(command) != 3 or command[1] not in {"-c", "-lc"}
                or not isinstance(command[2], str) or not isinstance(script := payload.get("input"), str)
                or (duration := _duration(child)) is None or "ms" in results.get(call, {})):
            continue
        if _COMMAND_KEY.search(script):
            if _literal_command(script) != command[2]:
                continue
        else:
            # Even a second wrapper that ended before the child makes the interval ambiguous.
            if any(other != call and began < outputs[call] and start < outputs.get(other, float("inf"))
                   for other, _, began in wrappers[turn]):
                continue
            if not _helper_matches(helper_outputs.get(call), child):
                continue
        results.setdefault(call, {}).update(error=int(bool(child.get("exit_code"))), ms=duration)


def import_session(sid: str, found: list[Path], conn) -> bool:
    """Store one session with its sub-agents. A second import adds what was written since. False when nothing was said in it."""
    metas = {file: about(file) for file in found}
    own = next((file for file, meta in metas.items() if meta.get("id") == sid), None)
    if own is None:
        return False
    cwd = metas[own].get("cwd") or ""
    project = project_from_cwd(cwd)
    messages, older, calls, changes, replies = [], [], [], [], []
    result_groups = []  # results stay local to the parent or subagent rollout
    clock: list[str] = []  # the latest time up to each line of the session's own file
    model = ""
    for file in (own, *(f for f in found if f != own)):
        agent = None if file == own else metas[file]["id"]
        models: dict[str, str] = {}  # of each turn
        native_calls, outputs, completed, results = {}, {}, [], {}
        helper_outputs = {}
        turn = None
        for line_no, line in enumerate(file.read_text(encoding="utf-8", errors="replace").splitlines()):
            entry = _entry(line)
            payload, at = entry.get("payload"), entry.get("timestamp") or ""
            if not agent:
                clock.append(max(at, clock[-1] if clock else ""))
            if not isinstance(payload, dict):
                continue
            seq = max(0, bisect_right(clock, at) - 1) if agent else line_no
            kind, sort = entry.get("type"), payload.get("type") or ""
            item = payload.get("item") if sort == "item_completed" and isinstance(payload.get("item"), dict) else {}
            if kind == "turn_context":
                turn = payload.get("turn_id")
                models[turn] = payload.get("model") or ""
                model = model if agent else payload.get("model") or model
            elif kind == "token_usage_record":
                used = payload.get("usage") or {}
                if payload.get("thread_id") == metas[file]["id"] and payload.get("response_id"):
                    cached, written = used.get("cached_input_tokens") or 0, used.get("cache_write_input_tokens") or 0
                    # OpenAI counts what came from the cache as input too. The other agents do not, nor do some makers behind a proxy.
                    new = used.get("input_tokens") or 0
                    new -= cached + written if new >= cached + written else 0
                    replies.append((payload["response_id"], agent, None, seq, utc_iso(at), models.get(payload.get("turn_id")) or model,
                                    new, used.get("output_tokens"), cached, written, used.get("reasoning_output_tokens")))
            elif item.get("type") in ("UserMessage", "AgentMessage"):
                if not agent and (text := _text(item.get("content"))):
                    messages.append((sid, seq, "user" if item["type"] == "UserMessage" else "assistant", text, utc_iso(at)))
            elif not agent and kind == "event_msg" and sort in ("user_message", "agent_message"):  # a session of an older Codex
                if text := str(payload.get("message") or "").strip():
                    older.append((sid, seq, "user" if sort == "user_message" else "assistant", text, utc_iso(at)))
            elif item.get("type") == "CommandExecution":
                completed.append((line_no, payload.get("turn_id"), item))
            elif item.get("type") == "FileChange":
                results.setdefault(item.get("id"), {}).update(error=int(item.get("status") != "completed"))
                for path, change in (item.get("changes") or {}).items():
                    op = "write" if isinstance(change, dict) and change.get("type") == "add" else "edit"
                    changes.append((sid, item.get("id"), op, path, Path(path).suffix.lstrip(".") or None, project, seq, utc_iso(at)))
            elif kind == "response_item" and sort.endswith("_call"):
                tool, args = _call(payload)
                server = payload.get("namespace") or ""
                key = payload.get("call_id") or payload.get("id") or f"{line_no}"
                native_calls[key] = (payload, turn, line_no)
                calls.append((sid, key, tool, "mcp" if server.startswith("mcp__") else "builtin",
                              server.removeprefix("mcp__") or None, agent, json.dumps(args, ensure_ascii=False), seq, seq, utc_iso(at)))
            elif kind == "response_item" and sort.endswith("_call_output"):
                text = _output(payload.get("output"))
                key = payload.get("call_id")
                if key in outputs:
                    helper_outputs.pop(key, None)
                elif (sort == "custom_tool_call_output" and key in native_calls and native_calls[key][1] == turn
                      and native_calls[key][0].get("name") == "exec"):
                    helper_outputs[key] = payload.get("output")
                outputs[key] = line_no
                known = results.setdefault(key, {})
                known.setdefault("error", int(bool(_FAILED.search(text))))
                known["text"] = text[:RESULT_LIMIT]
        _command_results(native_calls, outputs, completed, results, helper_outputs)
        result_groups.append(results)
    counts = Counter(call[1] for call in calls)
    results = {key: value for group in result_groups for key, value in group.items() if counts[key] == 1}
    messages = messages or older
    if not messages:
        return False
    conn.execute(
        """INSERT INTO sessions (id, ide, project, cwd, model, branch, created_at, closed_at, feature)
           VALUES (?, 'codex', ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(id) DO UPDATE SET ide='codex', project=excluded.project, cwd=excluded.cwd, model=excluded.model,
               branch=excluded.branch, created_at=excluded.created_at, closed_at=excluded.closed_at,
               feature=COALESCE(sessions.feature, excluded.feature)""",
        (sid, project, cwd, model, (metas[own].get("git") or {}).get("branch") or None,
         utc_iso(metas[own].get("timestamp") or clock[0]), utc_iso(clock[-1]), captured_feature(sid) or None))
    conn.executemany("INSERT OR IGNORE INTO messages (session_id, seq, type, content, ts) VALUES (?, ?, ?, ?, ?)", messages)
    conn.executemany("""INSERT OR IGNORE INTO tool_calls (session_id, call_id, tool, tool_type, server_name, parent_call_id, args,
                        seq_before, seq_after, ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", calls)
    conn.executemany("UPDATE tool_calls SET is_error = ?, result = COALESCE(?, result), duration_ms = COALESCE(?, duration_ms) "
                     "WHERE session_id = ? AND call_id = ?", [(r.get("error"), r.get("text"), r.get("ms"), sid, call) for call, r in results.items()])
    conn.executemany("""INSERT OR IGNORE INTO file_ops (session_id, call_id, op, path, file_type, project, seq, ts)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", changes)
    _write_replies(conn, sid, replies)
    stats_from_rows(conn, sid)
    relations.update(conn, sid)
    conn.commit()
    return True


def import_file(file: Path, conn) -> bool:
    """Import the session a file belongs to, with its sub-agents. They start on its day or later."""
    sid = session_of(meta) if (meta := about(file)) else ""
    day = file.parent.parts[-3:]
    return bool(sid) and import_session(sid, families([f for f in files() if f.parent.parts[-3:] >= day or f == file]).get(sid, []), conn)


def import_all(conn, force: bool = False, only=None, verbose: bool = False) -> tuple[int, set[str]]:
    """Import every session that changed since its last import, or those of `only`. Returns how many, and the ids found."""
    imported_at = dict(conn.execute("SELECT session_id, updated_at FROM session_stats").fetchall())
    count, found = 0, families(files())
    for sid, group in found.items():
        if only is not None and sid not in only or not force and sid in imported_at and not any(_changed(f, imported_at[sid]) for f in group):
            continue
        try:
            count += import_session(sid, group, conn)
        except Exception as e:  # one that cannot be read must not stop the others
            conn.rollback()
            if verbose:
                print(f"  [codex] fail {sid}: {e}")
    return count, set(found)
