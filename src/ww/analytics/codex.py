"""Sessions of Codex, from the files it keeps itself (analytics-listener DSGN-G).

Codex writes one file for each session, sessions/<year>/<month>/<day>/rollout-<time>-<id>.jsonl in its
own folder, and only ever adds lines to it. A sub-agent has a file of its own, whose first line names the
session it works for. As with the other agents, it is no session here: its calls and tokens count there.
"""
from __future__ import annotations

import json
import math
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


_EXEC_CALL = re.compile(r"\s*text\(\s*await\s+tools\.exec_command\(\{.+\}\)\s*\)\s*;?\s*", re.S)
_STDIN_POLL = re.compile(
    r"""\s*text\(\s*await\s+tools\.write_stdin\(\{([^{}]*)\}\)\s*\)\s*;?\s*""", re.S,
)
# Match a single tool call with literal arguments and the same binding at print time.
_JS_IDENTIFIER = r"[A-Za-z_$][A-Za-z0-9_$]*"
_BOUND_ARG = rf"""(?:{_JS_IDENTIFIER}|"{_JS_IDENTIFIER}"|'{_JS_IDENTIFIER}')\s*:\s*
    (?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:(?!\$\{{)[^`\\]|\\.)*`|[0-9]+|true|false|null)"""
_BOUND_POLL_CALL = re.compile(
    rf"""\s*const\s+(?P<binding>{_JS_IDENTIFIER})\s*=\s*await\s+tools\.(?P<tool>exec_command|write_stdin)
        \(\s*\{{\s*(?P<args>(?:{_BOUND_ARG}\s*,\s*)*{_BOUND_ARG}\s*,?\s*)\}}\s*\)
        (?:\s*;|[ \t]*[\r\n])\s*text\(\s*(?P=binding)\s*\)\s*;?\s*""",
    re.S | re.X,
)
_POLL_ARG = re.compile(r"""\s*(["']?)(session_id|chars|yield_time_ms|max_output_tokens)\1\s*:\s*([0-9]{1,10}|""|'')\s*""")
_POLL_HEADER = re.compile(r"Script completed\nWall time:? [0-9.]+ seconds\nOutput:")
_GROUP_ARGS = rf"\{{\s*(?:{_BOUND_ARG}\s*,\s*)*{_BOUND_ARG}\s*,?\s*\}}"
_GROUP_CALL = rf"tools\.(write_stdin|exec_command)\(\s*({_GROUP_ARGS})\s*\)"
_POLL_GROUP = re.compile(
    rf"\s*const\s+(?P<binding>{_JS_IDENTIFIER})\s*=\s*await\s+Promise\.allSettled"
    rf"\(\s*\[\s*{_GROUP_CALL}\s*,\s*{_GROUP_CALL}\s*,?\s*\]\s*\)"
    r"(?:\s*;|[ \t]*[\r\n])(?P<prints>.*)", re.S | re.X,
)

_CELL_HEADER = re.compile(r"Script running with cell ID ([a-zA-Z0-9_:-]+)\nWall time:? [0-9.]+ seconds\nOutput:")
_EXEC_PRAGMA = re.compile(r"\A[ \t]*//[ \t]*@exec:[^\r\n]*\r?\n")


def _is_exec(payload):
    return payload.get("type") == "custom_tool_call" and payload.get("name") == "exec"


def _is_wait(payload):
    return (payload.get("type") == "function_call" and payload.get("name") == "wait"
            and payload.get("namespace") in (None, "functions"))


def _running_cell(output):
    if isinstance(output, str) and (match := _CELL_HEADER.fullmatch(output.strip())):
        return match[1]
    return None


def _wait_cell(payload):
    try:
        args = json.loads(payload.get("arguments", ""), object_pairs_hook=_unique_fields)
    except (TypeError, ValueError, RecursionError):
        return None
    if isinstance(args, dict) and isinstance(cell := args.get("cell_id"), str):
        return cell
    return None


def _script_failed(parts) -> bool:
    if not isinstance(parts, list) or not parts:
        return False
    header = parts[0]
    return (isinstance(header, dict) and header.get("type") == "input_text"
            and isinstance(text := header.get("text"), str) and text.partition("\n")[0] == "Script failed")


def _poll_output(parts):
    blocks = _poll_blocks(parts, 2)
    return _poll_result(blocks[0]) if blocks else None


def _poll_blocks(parts, size):
    if not isinstance(parts, list) or len(parts) != size or not all(
        isinstance(part, dict) and part.get("type") == "input_text" and isinstance(part.get("text"), str) for part in parts
    ):
        return None
    if not _POLL_HEADER.fullmatch(parts[0]["text"].strip()):
        return None
    try:
        return [json.loads(part["text"], object_pairs_hook=_unique_fields) for part in parts[1:]]
    except (ValueError, RecursionError):
        return None


def _poll_result(result):
    if not isinstance(result, dict) or result.keys() - {"chunk_id", "wall_time_seconds", "exit_code", "session_id", "original_token_count", "output"}:
        return None
    wall = result.get("wall_time_seconds")
    if type(wall) not in (int, float) or not 0 <= wall < math.inf or not isinstance(result.get("output"), str):
        return None
    return result


def _poll_handle(arguments):
    fields = {}
    for arg in arguments.rstrip().removesuffix(",").split(","):
        match = _POLL_ARG.fullmatch(arg)
        if not match or match[2] in fields:
            return None
        fields[match[2]] = match[3]
    handle = fields.get("session_id", "")
    if fields.get("chars", '""') in ('""', "''") and re.fullmatch(r"[1-9][0-9]{0,9}", handle):
        return handle
    return None


def _grouped_poll(script, parts):
    """Recognize one poll and one shell helper with ordered, unmodified result prints."""
    group = _POLL_GROUP.fullmatch(script)
    if not group:
        return None
    _, first, first_args, second, second_args, _ = group.groups()
    if first == second:
        return None
    poll_index = int(first != "write_stdin")
    arguments = (first_args, second_args)[poll_index]
    handle = _poll_handle(arguments[1:-1])
    binding = re.escape(group["binding"])
    indexed = rf"text\(\s*{binding}\[0\]\s*\)\s*(?:;\s*|\n\s*)text\(\s*{binding}\[1\]\s*\)"
    print_entry = r"text\(\s*(?P=entry)\s*\)"
    loop = (rf"for\s*\(\s*const\s+(?P<entry>{_JS_IDENTIFIER})\s+of\s+{binding}\s*\)\s*"
            rf"(?:{print_entry}|\{{\s*{print_entry}\s*;?\s*\}})")
    if not re.fullmatch(rf"\s*(?:{indexed}|{loop})\s*;?\s*", group["prints"]):
        return handle, None, None
    envelopes = _poll_blocks(parts, 3)
    if envelopes is None:
        return handle, None, None

    values = []
    for settled in envelopes:
        if not isinstance(settled, dict):
            return handle, None, None
        if settled.get("status") == "fulfilled" and settled.keys() == {"status", "value"}:
            values.append(_poll_result(settled["value"]))
        elif settled.get("status") == "rejected" and settled.keys() == {"status", "reason"}:
            values.append(None)
        else:
            return handle, None, None
    return handle, values[poll_index], values[1 - poll_index]


def _cell_responses(calls, outputs, wrapper_outputs, duplicate_outputs):
    """Follow one exec and its ordered waits, scoped to a turn in this rollout."""
    yielded, waits = defaultdict(list), defaultdict(list)
    for call, (payload, turn, start) in calls.items():
        if not turn:
            continue
        raw = wrapper_outputs.get(call)
        if _is_exec(payload) and (cell := _running_cell(raw)):
            yielded[turn, cell].append(call)
        elif _is_wait(payload) and (cell := _wait_cell(payload)):
            end = None if call in duplicate_outputs else outputs.get(call)
            waits[turn, cell].append((start, end, raw))

    resolved, ambiguous_handles = {}, set()
    for key, origins in yielded.items():
        chain = waits.get(key)
        if not chain:
            continue
        turn, cell = key
        if len(origins) == 1 and origins[0] not in duplicate_outputs:
            origin, = origins
            previous = outputs[origin]
            for start, end, raw in chain[:-1]:
                if end is None or not previous < start < end or _running_cell(raw) != cell:
                    break
                previous = end
            else:
                start, end, raw = chain[-1]
                if end is not None and previous < start < end and (response := _poll_output(raw)):
                    resolved[origin] = end, response
                    continue
        # An observed handle on an ambiguous cell cannot corroborate another launch.
        for _, _, raw in chain:
            if (response := _poll_output(raw)) and (handle := _running_handle(response)):
                ambiguous_handles.add((turn, handle))
    return resolved, ambiguous_handles


def _running_handle(response):
    handle = response.get("session_id")
    if "exit_code" not in response and type(handle) is int and 0 < handle <= 2_147_483_647:
        return str(handle)
    return None


def _polled_commands(calls, outputs, unmatched, results, wrapper_outputs, duplicate_outputs,
                     completions_by_id, resolved, ambiguous_handles, grouped) -> set[int]:
    """Attribute confirmed polls and reserve completions for recorded running handles."""
    launches, polls, children = defaultdict(list), defaultdict(list), defaultdict(list)
    for call, (payload, turn, start) in calls.items():
        if not turn or not _is_exec(payload):
            continue
        script = payload.get("input")
        if not isinstance(script, str):
            continue
        script = _EXEC_PRAGMA.sub("", script, count=1)
        raw = wrapper_outputs.get(call)
        end, response = resolved.get(call, (outputs.get(call), _poll_output(raw)))
        if call in duplicate_outputs:
            if response and (handle := _running_handle(response)):
                ambiguous_handles.add((turn, handle))
                results[call]["clear_ms"] = True
            end, response = None, None
        bound = _BOUND_POLL_CALL.fullmatch(script)
        poll = _STDIN_POLL.fullmatch(script)
        if call in grouped:
            handle, polled, _ = grouped[call]
            # An unreadable group contributes no chunks. A later poll can still
            # match the full native output, but duplicate replies are ambiguous.
            if handle and (polled is not None or call in duplicate_outputs):
                polls[turn, handle].append((start, end, None if end is None else polled))
        elif poll or (bound and bound["tool"] == "write_stdin"):
            if handle := _poll_handle(poll[1] if poll else bound["args"]):
                polls[turn, handle].append((start, end, response))
        elif bound or (_EXEC_CALL.fullmatch(script) and script.count("tools.") == 1):
            handle = _running_handle(response) if response else None
            if handle or _running_cell(raw):
                # On replay, later evidence can invalidate a previous attribution.
                results[call]["clear_ms"] = True
            if handle:
                command = _literal_command(script)
                launches[turn, handle].append((call, start, end, command, response["output"]))

    for turn, completions in unmatched.items():
        for line, item in completions:
            handle = item.get("process_id")
            if isinstance(handle, str):
                children[turn, handle].append((line, item))

    reserved = set()
    for key in ambiguous_handles:
        reserved.update(line for line, _ in children[key])
    for key, driving_calls in launches.items():
        continuations, completed_here = polls.get(key), children.get(key, ())
        first_launch = min(call[1] for call in driving_calls)
        reserved.update(line for line, _ in completed_here if line > first_launch)
        if key in ambiguous_handles or len(driving_calls) != 1 or not continuations or len(completed_here) != 1:
            continue
        (launch, launched_at, previous, command, initial_output), = driving_calls
        (when, child), = completed_here
        child_ids = _completion_ids(child)
        if (command is None or "ms" in results[launch] or not child_ids
                or any(completions_by_id[key] != 1 for key in child_ids)):
            continue
        chunks = [initial_output]
        for start, end, response in continuations[:-1]:
            if (end is None or not previous < start < end or not response or "exit_code" in response
                    or type(response.get("session_id")) is not int or str(response["session_id"]) != key[1]):
                break
            previous = end
            chunks.append(response["output"])
        else:
            start, end, response = continuations[-1]
            if (end is None or not previous < start < end or not launched_at < when < end
                    or not response or "session_id" in response):
                continue
            chunks.append(response["output"])
            exit_code = response.get("exit_code")
            argv = child.get("command")
            if (type(exit_code) is int and type(child.get("exit_code")) is int and exit_code == child["exit_code"]
                    and child.get("status") == ("failed" if exit_code else "completed")
                    and "".join(chunks) == child.get("aggregated_output")
                    and isinstance(argv, list) and len(argv) == 3 and argv[1] in ("-c", "-lc") and argv[2] == command
                    and (duration := _duration(child)) is not None):
                results[launch].update(error=int(bool(exit_code)), ms=duration)
    return reserved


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
    return _helper_result_matches(result, child)


def _helper_result_matches(result, child: dict) -> bool:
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
            and child.get("status") == ("failed" if code else "completed")
            and isinstance(result["output"], str) and result["output"] == child.get("aggregated_output")
            and type(wall) in (float, int) and wall >= 0 and (wall > 0 or seconds == 0)
            and seconds - 0.00005 <= wall <= seconds + 0.00005)


def _completion_ids(item):
    return {key for key in (item.get("call_id"), item.get("id")) if isinstance(key, str) and key}


def _terminal_completion(children, command, response, completions_by_id):
    """Find the unique native completion corroborated by a terminal wait."""
    matches = []
    code = response["exit_code"]
    for when, child in children:
        argv = child.get("command")
        if (not isinstance(argv, list) or len(argv) != 3 or argv[1] not in ("-c", "-lc") or argv[2] != command
                or type(child.get("exit_code")) is not int or child["exit_code"] != code
                or child.get("status") != ("failed" if code else "completed")
                or child.get("aggregated_output") != response["output"]):
            continue
        matches.append((when, child))
    if len(matches) != 1:
        return None
    (when, child), = matches
    child_ids = _completion_ids(child)
    duration = _duration(child)
    if child_ids and all(completions_by_id[key] == 1 for key in child_ids) and duration is not None:
        return when, duration
    return None


def _command_results(calls, outputs, completed, results, wrapper_outputs, duplicate_outputs):
    """Resolve native completion IDs within one rollout; skip ambiguous child executions."""
    aliases: dict[str, set[str]] = defaultdict(set)
    for key, (payload, _, _) in calls.items():
        aliases[key].add(key)
        if isinstance(alias := payload.get("id"), str):
            aliases[alias].add(key)

    inferred: dict[str, list] = defaultdict(list)
    completions_by_id = Counter(key for _, _, item in completed for key in _completion_ids(item))
    for line, turn, item in completed:
        key = item.get("call_id") or item.get("id")
        matched = aliases.get(key, set()) if isinstance(key, str) else set()
        if len(matched) == 1:
            call, = matched
            results.setdefault(call, {}).update(error=int(bool(item.get("exit_code"))), ms=_duration(item))
        elif not matched and item.get("source") == "unified_exec_startup":
            inferred[turn].append((line, item))

    grouped = {}
    for call, (payload, _, _) in calls.items():
        if _is_exec(payload) and isinstance(script := payload.get("input"), str):
            script = _EXEC_PRAGMA.sub("", script, count=1)
            if (group := _grouped_poll(script, wrapper_outputs.get(call))) is not None:
                grouped[call] = group
    resolved, ambiguous_handles = _cell_responses(calls, outputs, wrapper_outputs, duplicate_outputs)
    reserved = _polled_commands(calls, outputs, inferred, results, wrapper_outputs, duplicate_outputs,
                                completions_by_id, resolved, ambiguous_handles, grouped)
    terminal_cells = {
        call: (end, response) for call, (end, response) in resolved.items()
        if type(response.get("exit_code")) is int and "session_id" not in response
    }
    wrappers: dict[str, list] = defaultdict(list)
    literals = {}
    for key, (payload, turn, start) in calls.items():
        if turn and _is_exec(payload):
            wrappers[turn].append((key, payload, start))
            script = payload.get("input")
            if isinstance(script, str):
                literals[key] = _literal_command(script)
    for call, (payload, turn, start) in calls.items():
        if call not in wrapper_outputs or call in duplicate_outputs or not turn or not _is_exec(payload):
            continue
        yielded = _running_cell(wrapper_outputs[call])
        if yielded and call in resolved and _running_handle(resolved[call][1]):
            continue
        if yielded:
            results[call]["clear_ms"] = True
        children = [(line, item) for line, item in inferred[turn]
                    if line not in reserved and start < line < outputs[call]]
        if call in grouped and len(children) > 1:
            _, _, helper = grouped[call]
            children = [(line, item) for line, item in children if _duration(item) is not None
                        and _helper_result_matches(helper, item)]
        if len(children) != 1:
            continue
        (when, child), = children
        if "ms" in results[call] or (results[call].get("clear_ms") and not yielded):
            continue
        overlapping = sum(began < when < outputs.get(other, math.inf) for other, _, began in wrappers[turn])
        command = child.get("command")
        if (overlapping != 1 or child.get("status") not in {"completed", "failed"}
                or not isinstance(command, list) or len(command) != 3 or command[1] not in {"-c", "-lc"}
                or not isinstance(command[2], str) or not isinstance(script := payload.get("input"), str)
                or (duration := _duration(child)) is None):
            continue
        if any(other in terminal_cells and outputs[other] < when < terminal_cells[other][0]
               and literals.get(other) == command[2] for other, _, _ in wrappers[turn]):
            continue
        if _COMMAND_KEY.search(script):
            if literals.get(call) != command[2]:
                continue
        else:
            # Even a second wrapper that ended before the child makes the interval ambiguous.
            if yielded or any(other != call and began < outputs[call] and start < outputs.get(other, math.inf)
                   for other, _, began in wrappers[turn]):
                continue
            if not _helper_matches(wrapper_outputs.get(call), child):
                continue
        results.setdefault(call, {}).update(error=int(bool(child.get("exit_code"))), ms=duration)

    # A terminal wait only extends the search for its own literal command.
    for call, (end, response) in terminal_cells.items():
        command = literals.get(call)
        if command is None or "ms" in results[call]:
            continue
        _, turn, _ = calls[call]
        children = ((line, item) for line, item in inferred[turn]
                    if line not in reserved and outputs[call] < line < end)
        if (match := _terminal_completion(children, command, response, completions_by_id)) is None:
            continue
        when, duration = match
        if any(other != call and began < when
               and ((when < outputs.get(other, math.inf) and literals.get(other) in (None, command))
                    or (other in terminal_cells and when < terminal_cells[other][0] and literals.get(other) == command))
               for other, _, began in wrappers[turn]):
            continue
        results[call].update(error=int(bool(response["exit_code"])), ms=duration)

    # Only an attributed shell completion supplies duration. The wrapper's
    # own failure still counts when the shell succeeded or never ran.
    for call, parts in wrapper_outputs.items():
        if call not in duplicate_outputs and _is_exec(calls[call][0]) and _script_failed(parts):
            results[call]["error"] = 1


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
        wrapper_outputs, duplicate_outputs = {}, set()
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
                    duplicate_outputs.add(key)
                elif key in native_calls:
                    call_payload, call_turn, _ = native_calls[key]
                    if call_turn == turn and ((sort == "custom_tool_call_output" and _is_exec(call_payload))
                                              or (sort == "function_call_output" and _is_wait(call_payload))):
                        wrapper_outputs[key] = payload.get("output")
                outputs[key] = line_no
                known = results.setdefault(key, {})
                known.setdefault("error", int(bool(_FAILED.search(text))))
                known["text"] = text[:RESULT_LIMIT]
        _command_results(native_calls, outputs, completed, results, wrapper_outputs, duplicate_outputs)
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
    conn.executemany(
        "UPDATE tool_calls SET is_error = ?, result = COALESCE(?, result), "
        "duration_ms = CASE WHEN ? THEN NULL ELSE COALESCE(?, duration_ms) END WHERE session_id = ? AND call_id = ?",
        [(r.get("error"), r.get("text"), r.get("clear_ms", False) and r.get("ms") is None, r.get("ms"), sid, call)
         for call, r in results.items()],
    )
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
