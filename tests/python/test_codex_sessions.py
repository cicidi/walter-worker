"""Sessions of Codex in the analytics database (analytics-listener DSGN-G).

The lines are those of Codex 0.154.0, with the fields the importer reads.
"""
import json
import os
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import handoff
from ww.analytics import auto_import, codex, outcome
from ww.analytics.db import get_db
from ww.cli import main
from ww.dashboard import resume
from ww.memory import capture
from ww.memory.llm import LLMResponse

SID = "01a2bb98-55d7-71b2-8c8e-8091a4182f32"
SUB = "01a2bb99-1111-71b2-8c8e-8091a4182f33"


class Rollout:
    """A session's file, written line by line as Codex does."""

    def __init__(self, home, sid=SID, day="2026/12/28", cwd="/home/u/project/shop", **meta):
        folder = home / "sessions" / day
        folder.mkdir(parents=True, exist_ok=True)
        self.path, self.sid, self.second = folder / f"rollout-2026-12-28T00-14-29-{sid}.jsonl", sid, 0
        self.line("session_meta", {"id": sid, "session_id": sid, "timestamp": "2026-12-28T08:00:00.000Z", "cwd": cwd, "source": "cli", **meta})
        self.line("turn_context", {"turn_id": "t1", "model": "gpt-5.6-sol"})

    def line(self, kind, payload):
        self.second += 1
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps({"timestamp": f"2026-12-28T08:00:{self.second:02}.000Z", "type": kind, "payload": payload}) + "\n")

    def item(self, kind, **item):
        self.line("event_msg", {"type": "item_completed", "turn_id": "t1", "item": {"type": kind, **item}})

    def said(self, user, agent=None):
        self.item("UserMessage", id="u", content=[{"type": "text", "text": user}])
        if agent:
            self.item("AgentMessage", id="a", content=[{"type": "Text", "text": agent}])

    def command(self, call, cmd, output="Process exited with code 0", name="exec_command", key="cmd", code=None):
        self.line("response_item", {"type": "function_call", "name": name, "arguments": json.dumps({key: cmd}), "call_id": call})
        if code is not None:
            self.item("CommandExecution", id=call, exit_code=code, duration={"secs": 1, "nanos": 500_000_000})
        self.line("response_item", {"type": "function_call_output", "call_id": call, "output": output})

    def used(self, response, thread=None, **usage):
        self.line("token_usage_record", {"thread_id": thread or self.sid, "turn_id": "t1", "response_id": response, "usage": usage})


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.setattr(auto_import, "CLAUDE_PROJECTS", tmp_path / "claude")
    monkeypatch.setattr(auto_import, "SESSIONS", tmp_path / "hooks")
    monkeypatch.setattr(auto_import, "OPCODE_DB", tmp_path / "none.db")
    return tmp_path / "codex"


@pytest.fixture
def conn(home, tmp_path, monkeypatch):
    monkeypatch.setenv("WW_ANALYTICS_DB", str(tmp_path / "a.db"))
    conn = get_db()
    yield conn
    conn.close()


def rows(conn, sql):
    return [tuple(row) for row in conn.execute(sql)]


def test_a_session_comes_with_its_words_calls_files_and_tokens(home, conn):
    one = Rollout(home, git={"branch": "feat/cart"})
    # What Codex adds to the conversation is not the user's.
    one.line("response_item", {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "# AGENTS.md instructions"}]})
    one.said("add a cart", "It is there.")
    one.command("c1", "pytest", code=1)
    one.line("response_item", {"type": "custom_tool_call", "name": "apply_patch", "call_id": "c2", "input": "*** Begin Patch"})
    one.item("FileChange", id="c2", status="completed", changes={"/home/u/project/shop/cart.py": {"type": "add"},
                                                                "/home/u/project/shop/app.py": {"type": "update"}})
    one.used("r1", input_tokens=100, cached_input_tokens=80, output_tokens=7, reasoning_output_tokens=3)
    one.used("r2", input_tokens=5, cached_input_tokens=80, output_tokens=1)  # a maker that leaves the cache out of the input

    assert codex.import_all(conn) == (1, {SID})
    assert rows(conn, "SELECT id, ide, project, cwd, model, branch, created_at, closed_at FROM sessions") == [
        (SID, "codex", "shop", "/home/u/project/shop", "gpt-5.6-sol", "feat/cart", "2026-12-28T08:00:00.000Z", "2026-12-28T08:00:12.000Z")]
    assert rows(conn, "SELECT type, content FROM messages ORDER BY seq") == [("user", "add a cart"), ("assistant", "It is there.")]
    assert rows(conn, "SELECT tool, json_extract(args, '$.command'), is_error, duration_ms FROM tool_calls ORDER BY seq_before") == [
        ("Bash", "pytest", 1, 1500), ("Edit", None, 0, None)]
    assert rows(conn, "SELECT op, path, file_type FROM file_ops ORDER BY op") == [
        ("edit", "/home/u/project/shop/app.py", "py"), ("write", "/home/u/project/shop/cart.py", "py")]
    assert rows(conn, "SELECT tokens_input, tokens_cache_read, tokens_output, tokens_reasoning, turn_count, bash_count, write_count "
                      "FROM session_stats") == [(25, 160, 8, 3, 1, 1, 1)]


@pytest.mark.parametrize("output, error", [
    ("Exit code: 0\nWall time: 0 seconds", 0), ("Wall time: 1\nProcess exited with code 128", 1),
    ("Command blocked by PreToolUse hook: no feature", 1), ("the text says Exit code: 1 somewhere", 0)])
def test_a_call_that_failed_or_was_refused_is_an_error(home, conn, output, error):
    one = Rollout(home)
    one.said("go")
    one.command("c1", ["git", "status"], output, name="shell", key="command")
    codex.import_all(conn)
    assert rows(conn, "SELECT json_extract(args, '$.command'), is_error, result FROM tool_calls") == [("git status", error, output)]


def test_recorded_feature_survives_checkout_changes_and_history_reimport(home, conn, tmp_path, monkeypatch):
    from ww import places
    from ww.dashboard import spec_progress

    monkeypatch.setenv("HOME", str(tmp_path))
    for sid, feature in ((SID, "checkout-one"), (SUB, "checkout-two")):
        checkout = tmp_path / feature
        checkout.mkdir()
        (checkout / "CLAUDE.local.md").write_text("<!-- FEATURE:new-feature START -->\n")
        trace = Rollout(home, sid=sid, cwd=str(checkout))
        trace.said("fixture")
        snapshot = places.folder() / "analytics" / "sessions" / sid / "feature-at-start"
        places.mkdir(snapshot.parent)
        snapshot.write_text(feature)
        spec, _, _ = spec_progress.of_session(None, str(checkout), captured=codex.captured_feature(sid))
        assert spec["feature"] == feature
        assert codex.import_file(trace.path, conn)
        snapshot.unlink()
        assert codex.import_file(trace.path, conn)
    assert rows(conn, "SELECT feature FROM sessions ORDER BY feature") == [("checkout-one",), ("checkout-two",)]
    unrecorded = Rollout(home, sid="historical", cwd=str(tmp_path / "checkout-one"), git={"branch": "feat/today"})
    unrecorded.said("old fixture")
    assert codex.import_file(unrecorded.path, conn)
    assert rows(conn, "SELECT feature FROM sessions WHERE id = 'historical'") == [(None,)]


def _wrapper(trace, call="wrapper", command="sleep 0.5"):
    trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": call,
                                "input": f'text(await tools.exec_command({{cmd: "{command}"}}));'})


def _child(trace, command="sleep 0.5", *, name="exec-native", status="completed", exit_code=0):
    trace.item("CommandExecution", id=name, source="unified_exec_startup", status=status, exit_code=exit_code,
               command=["/bin/zsh", "-lc", command], duration={"secs": 0, "nanos": 512_000_000})


def _wrapper_output(trace, call="wrapper"):
    trace.line("response_item", {"type": "custom_tool_call_output", "call_id": call, "output": "fixture result"})


def test_native_wrapper_duration_reaches_the_tool_and_dashboard(home, conn):
    from ww.dashboard import queries_v2

    trace = Rollout(home)
    trace.said("Run one test command")
    _wrapper(trace)
    assert codex.import_all(conn, force=True)[0] == 1
    assert rows(conn, "SELECT duration_ms FROM tool_calls") == [(None,)]
    _child(trace)
    _wrapper_output(trace)
    for _ in range(2):
        assert codex.import_all(conn, force=True)[0] == 1
        assert rows(conn, "SELECT call_id, duration_ms, is_error FROM tool_calls") == [("wrapper", 512, 0)]
    tool, = queries_v2.tools(queries_v2.Filters())["tools"]
    assert tool["median_ms"] == 512 and tool["calls"] == 1
    coverage = next(row for row in queries_v2.health()["checks"] if row["name"] == "Tool call duration")
    assert (coverage["covered"], coverage["total"]) == (1, 1)


@pytest.mark.parametrize("case", ["concurrent", "different", "interrupted", "multiple", "subagent", "later-turn"])
def test_native_completion_without_unique_identity_stays_unknown(home, conn, case):
    trace = Rollout(home)
    trace.said("fixture")
    _wrapper(trace)
    finishing = trace
    if case == "concurrent":
        _wrapper(trace, "another")
    if case == "subagent":
        finishing = Rollout(home, sid=SUB, session_id=SID)
    if case == "later-turn":
        trace.line("turn_context", {"turn_id": "t2", "model": "fixture"})
        trace.line("event_msg", {"type": "item_completed", "turn_id": "t2", "item": {
            "type": "CommandExecution", "id": "exec-native", "source": "unified_exec_startup", "status": "completed",
            "command": ["/bin/zsh", "-lc", "sleep 0.5"], "duration": {"secs": 1},
        }})
    else:
        _child(finishing, "echo other" if case == "different" else "sleep 0.5")
    if case == "multiple":
        _child(trace, name="second-native")
    if case == "concurrent":
        _wrapper_output(trace, "another")
    if case != "interrupted":
        _wrapper_output(trace)
    assert codex.import_all(conn, force=True)[0] == 1
    assert rows(conn, "SELECT duration_ms FROM tool_calls") == [(None,)] * (2 if case == "concurrent" else 1)


def test_a_confirmed_failed_wrapper_keeps_the_native_duration(home, conn):
    trace = Rollout(home)
    trace.said("fixture")
    _wrapper(trace, command="false")
    _child(trace, command="false", status="failed", exit_code=1)
    _wrapper_output(trace)
    assert codex.import_all(conn, force=True)[0] == 1
    assert rows(conn, "SELECT is_error, duration_ms FROM tool_calls") == [(1, 512)]


@pytest.mark.parametrize("timing", ["0.0 seconds", "0.002 seconds (code-mode 0.003 seconds; overhead -0.001 seconds)"])
def test_exec_script_failure_is_counted_without_a_shell_completion(home, conn, timing):
    trace = Rollout(home)
    trace.said("fixture")
    for call, handle, status, result in (
        ("failed-poll", '"123"', "failed", "write_stdin: invalid type: string, expected integer"),
        ("retry", "123", "completed", "Script failed\nWall time 0.0 seconds\nOutput:\n"),
    ):
        trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": call,
                                     "input": f'text(await tools.write_stdin({{session_id: {handle}, chars: ""}}))'})
        trace.line("response_item", {"type": "custom_tool_call_output", "call_id": call, "output": [
            {"type": "input_text", "text": f"Script {status}\nWall time {timing}\nOutput:\n"},
            {"type": "input_text", "text": result},
        ]})
    for _ in range(2):
        assert codex.import_file(trace.path, conn)
        assert rows(conn, "SELECT call_id, is_error, duration_ms FROM tool_calls ORDER BY call_id") == [
            ("failed-poll", 1, None), ("retry", 0, None),
        ]


@pytest.mark.parametrize("case,code", [
    ("early", 1), ("late", 0), ("late", 1), ("wrong-output", 1),
    ("wrong-code", 1), ("overlap", 1), ("duplicate-native", 1),
])
def test_a_yielded_launch_can_return_a_finished_shell_without_a_handle(home, conn, case, code):
    trace = Rollout(home)
    trace.said("Run the fixture")
    shell = f"printf sample; exit {code}"
    script = (
        '// @exec: {"yield_time_ms": 10}\n'
        f'const r = await tools.exec_command({{cmd: "{shell}"}}); '
        + ('store("r", r); ' if case == "early" else "") + "text(r);"
    )
    trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": "launch", "input": script})
    yielded = "Script running with cell ID g2:91\nWall time 0.01 seconds\nOutput:\n"
    if case != "early":
        trace.line("response_item", {"type": "custom_tool_call_output", "call_id": "launch", "output": yielded})
    if case == "overlap":
        _wrapper(trace, "other", command=shell)
    for _ in range(2 if case == "duplicate-native" else 1):
        trace.item("CommandExecution", id="native", source="unified_exec_startup",
                   command=["/bin/sh", "-lc", shell], status="failed" if code else "completed",
                   exit_code=code, duration={"nanos": 625_000_000}, aggregated_output="sample")
    if case == "early":
        trace.line("response_item", {"type": "custom_tool_call_output", "call_id": "launch", "output": yielded})
    if case in {"early", "late"}:
        assert codex.import_file(trace.path, conn)
        before_wait = (code, 625) if case == "early" else (0, None)
        assert rows(conn, "SELECT is_error, duration_ms FROM tool_calls WHERE call_id = 'launch'") == [before_wait]
    trace.line("response_item", {"type": "function_call", "name": "wait", "call_id": "wait",
                                 "arguments": '{"cell_id":"g2:91"}'})
    result = {"wall_time_seconds": 0.625, "exit_code": 0 if case == "wrong-code" else code,
              "output": "other" if case == "wrong-output" else "sample"}
    trace.line("response_item", {"type": "function_call_output", "call_id": "wait", "output": [
        {"type": "input_text", "text": "Script completed\nWall time 0.45 seconds\nOutput:\n"},
        {"type": "input_text", "text": json.dumps(result)},
    ]})
    if case == "overlap":
        _wrapper_output(trace, "other")
    expected = (code, 625) if case in {"early", "late"} else (0, None)
    for _ in range(2):
        assert codex.import_file(trace.path, conn)
        assert rows(conn, "SELECT is_error, duration_ms FROM tool_calls WHERE call_id = 'launch'") == [expected]
        if case == "overlap":
            assert rows(conn, "SELECT is_error, duration_ms FROM tool_calls WHERE call_id = 'other'") == [(0, None)]
    if case == "late":
        trace.line("response_item", {"type": "function_call_output", "call_id": "wait", "output": yielded})
        assert codex.import_file(trace.path, conn)
        assert rows(conn, "SELECT is_error, duration_ms FROM tool_calls WHERE call_id = 'launch'") == [(0, None)]


@pytest.mark.parametrize("finishes_before_yield", [True, False])
def test_a_terminal_wait_preserves_an_interleaved_exec_result(home, conn, finishes_before_yield):
    trace = Rollout(home)
    trace.said("Run two commands")
    command = "printf sample; exit 4"

    def finish_launch():
        trace.item("CommandExecution", id="launch-native", source="unified_exec_startup",
                   command=["/bin/sh", "-lc", command], status="failed", exit_code=4,
                   duration={"nanos": 625_000_000}, aggregated_output="sample")

    _wrapper(trace, "launch", command=command)
    if finishes_before_yield:
        finish_launch()
    trace.line("response_item", {"type": "custom_tool_call_output", "call_id": "launch",
                                 "output": "Script running with cell ID 5\nWall time 0.01 seconds\nOutput:\n"})
    _wrapper(trace, "other", command="false")
    _child(trace, command="false", status="failed", exit_code=1, name="other-native")
    _wrapper_output(trace, "other")
    query = "SELECT call_id, is_error, duration_ms FROM tool_calls WHERE call_id IN ('launch', 'other') ORDER BY call_id"
    assert codex.import_file(trace.path, conn)
    initial = (1, 625) if finishes_before_yield else (0, None)
    assert rows(conn, query) == [("launch", *initial), ("other", 1, 512)]

    trace.line("response_item", {"type": "function_call", "name": "wait", "call_id": "wait",
                                 "arguments": '{"cell_id":"5"}'})
    if not finishes_before_yield:
        finish_launch()
    trace.line("response_item", {"type": "function_call_output", "call_id": "wait", "output": [
        {"type": "input_text", "text": "Script completed\nWall time 0.45 seconds\nOutput:\n"},
        {"type": "input_text", "text": json.dumps({"wall_time_seconds": 0.625, "exit_code": 4, "output": "sample"})},
    ]})
    for _ in range(2):
        assert codex.import_file(trace.path, conn)
        assert rows(conn, query) == [("launch", 1, 625), ("other", 1, 512)]
    conn.execute("DELETE FROM tool_calls")
    assert codex.import_file(trace.path, conn)
    assert rows(conn, query) == [("launch", 1, 625), ("other", 1, 512)]


@pytest.mark.parametrize("case,code", [
    ("launch", 1), ("launch", 0), ("intermediate", 1), ("terminal", 1), ("all", 1),
    ("explicit-namespace", 1), ("colon-cell", 1),
    ("wrong-cell", 1), ("reused-cell", 1), ("reused-handle", 1), ("duplicate-native-id", 1),
    ("duplicate-wait-output", 1), ("wrong-wait-namespace", 1), ("wrong-turn", 1),
    ("wrong-output", 1), ("overlapping-waits", 1), ("late-reuse", 1), ("late-duplicate-output", 1),
])
def test_yielded_exec_polling_uses_the_matching_wait(home, conn, case, code):
    trace = Rollout(home)
    trace.said("Run the fixture")
    handle = 73125
    command = f"sleep 3; exit {code}"
    header = "Script completed\nWall time 0.1 seconds\nOutput:\n"

    def running(cell):
        return f"Script running with cell ID {cell}\nWall time 0.0 seconds\nOutput:\n"

    def reply(key, output, kind="custom_tool_call_output"):
        trace.line("response_item", {"type": kind, "call_id": key, "output": output})

    def wait(key, cell):
        payload = {"type": "function_call", "name": "wait", "call_id": key, "status": "completed",
                   "arguments": json.dumps({"cell_id": cell, "yield_time_ms": 20})}
        if case in {"explicit-namespace", "wrong-wait-namespace"}:
            payload["namespace"] = "functions" if case == "explicit-namespace" else "other"
        trace.line("response_item", payload)

    def exec_call(key, script, cell, result):
        yielded = case in {key, "all", "colon-cell", "explicit-namespace"} or key == "launch" and case in {
            "wrong-cell", "reused-cell", "reused-handle", "duplicate-native-id",
            "duplicate-wait-output", "wrong-wait-namespace", "wrong-turn", "wrong-output",
            "overlapping-waits", "late-reuse", "late-duplicate-output",
        }
        if yielded:
            script = '// @exec: {"yield_time_ms": 20}\n' + script
        trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": key, "input": script})
        if key == "terminal":
            for child_handle in (handle, handle + 1) if case == "duplicate-native-id" else (handle,):
                trace.item("CommandExecution", id="native", source="unified_exec_startup", process_id=str(child_handle),
                            command=["/bin/sh", "-lc", command], status="failed" if code else "completed",
                            exit_code=code, duration={"secs": 3}, aggregated_output="first middle last\n")
        response = [
            {"type": "input_text", "text": header},
            {"type": "input_text", "text": json.dumps({"chunk_id": "fixture", "wall_time_seconds": 0.4, **result})},
        ]
        if not yielded:
            reply(key, response)
            return
        reply(key, running(cell))
        if case == "wrong-turn":
            trace.line("turn_context", {"turn_id": "t2"})
        if case == "reused-cell":
            trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": "other", "input": script})
            reply("other", running(cell))
        wait(key + "-first", cell)
        if case == "overlapping-waits":
            wait("overlap", cell)
        reply(key + "-first", running(cell), "function_call_output")
        if case == "overlapping-waits":
            reply("overlap", running(cell), "function_call_output")
        wait(key + "-wait", "99" if case == "wrong-cell" else cell)
        reply(key + "-wait", response, "function_call_output")
        if case == "duplicate-wait-output":
            reply(key + "-wait", response, "function_call_output")

    launch = f"const result = await tools.exec_command({{cmd: {json.dumps(command)}}}); text(result);"
    poll = f'text(await tools.write_stdin({{session_id: {handle}, chars: ""}}));'
    cells = ("g2:91", "g2:98", "g4:33") if case == "colon-cell" else ("1", "2", "3")
    exec_call("launch", launch, cells[0], {"session_id": handle, "output": "first "})
    if case == "reused-handle":
        exec_call("second", launch, "9", {"session_id": handle, "output": ""})
    exec_call("intermediate", poll, cells[1], {"session_id": handle, "output": "middle "})
    exec_call("terminal", poll, cells[2], {"exit_code": code, "output": "bad" if case == "wrong-output" else "last\n"})

    sql = "SELECT call_id, is_error, duration_ms FROM tool_calls ORDER BY seq_before"
    matches = case in {"launch", "intermediate", "terminal", "all", "late-reuse", "late-duplicate-output",
                       "explicit-namespace", "colon-cell"}
    assert codex.import_file(trace.path, conn)
    first = rows(conn, sql)
    assert first[0] == ("launch", code if matches else 0, 3000 if matches else None)
    assert all((error, ms) == (0, None) for _, error, ms in first[1:])
    assert codex.import_file(trace.path, conn)
    assert rows(conn, sql) == first
    if case == "late-reuse":
        trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": "other", "input": launch})
        reply("other", running("1"))
        assert codex.import_file(trace.path, conn)
        assert rows(conn, sql) == [(call, 0, None) for call, _, _ in first] + [("other", 0, None)]
    if case == "late-duplicate-output":
        reply("launch", running("1"))
        assert codex.import_file(trace.path, conn)
        assert rows(conn, sql) == [(call, 0, None) for call, _, _ in first]


@pytest.mark.parametrize("case,code", [
    ("match", 0), ("match", 1), ("colon-header", 1), ("between-polls", 1), ("single-poll", 1), ("chunked", 1),
    ("bound-launch", 1), ("bound-polls", 1), ("bound-both", 1), ("wrong-launch-binding", 1),
    ("wrong-poll-binding", 1), ("multiple-bound-launch", 1), ("dynamic-bound-command", 1),
    ("dynamic-bound-handle", 1), ("reused-bound-handle", 1),
    ("wrong-handle", 1), ("reused-handle", 1), ("duplicate-native", 1), ("wrong-command", 1), ("dynamic-command", 1),
    ("wrong-turn", 1), ("wrong-output", 1), ("wrong-exit", 1), ("plain-stdout", 1), ("overlapping-command", 1),
    ("wrong-intermediate", 1), ("duplicate-result", 1), ("dynamic-handle", 1), ("other-rollout", 1),
    ("independent-completion", 1), ("independent-helper", 1),
])
def test_exec_polling_attributes_the_native_completion_once(home, conn, case, code):
    trace = Rollout(home)
    trace.said("Run the fixture")
    command = f"sleep 3; exit {code}"
    handle = 73125

    def call(key, script):
        trace.line("response_item", {
            "type": "custom_tool_call", "name": "exec", "call_id": key, "input": script,
        })

    def output(key, **result):
        structured = json.dumps({"chunk_id": "fixture", "output": "", **result})
        separator = ":" if case == "colon-header" else ""
        parts = [
            {"type": "input_text", "text": f"Script completed\nWall time{separator} 0.1 seconds\nOutput:\n"},
            {"type": "input_text", "text": structured},
        ]
        trace.line("response_item", {"type": "custom_tool_call_output", "call_id": key,
                                    "output": structured if key == "terminal" and case == "plain-stdout" else parts})

    chunks = ("first\n", "middle\n", "last\n") if case in {"chunked", "wrong-output"} else ("", "", "")
    source = "dynamicCommand" if case in {"dynamic-command", "dynamic-bound-command"} else json.dumps(command)
    launch = f"await tools.exec_command({{cmd: {source}, yield_time_ms: 250}})"
    if case in {"bound-launch", "bound-both", "wrong-launch-binding", "dynamic-bound-command", "reused-bound-handle"}:
        printed = "other" if case == "wrong-launch-binding" else "result"
        call("launch", f"const result = {launch};\ntext({printed});")
    elif case == "multiple-bound-launch":
        call("launch", f"const result = {launch}; await run(); text(result);")
    else:
        call("launch", f"text({launch});")
    output("launch", session_id=handle, wall_time_seconds=0.25, output=chunks[0])
    if case in {"reused-handle", "reused-bound-handle"}:
        call("second-launch", f"text(await tools.exec_command({{cmd: {json.dumps(command)}}}));")
        output("second-launch", session_id=handle, wall_time_seconds=0.25)
    poll_handle = "handle" if case in {"dynamic-handle", "dynamic-bound-handle"} else handle
    read = f'await tools.write_stdin({{session_id: {poll_handle}, chars: "", yield_time_ms: 250}})'
    if case in {"bound-polls", "bound-both", "wrong-poll-binding", "dynamic-bound-handle"}:
        printed = "other" if case == "wrong-poll-binding" else "$poll"
        poll = f"const $poll = {read}\ntext({printed})"
    else:
        poll = f"text({read});"
    if case != "single-poll":
        call("intermediate", poll)
        output("intermediate", session_id=handle + (case == "wrong-intermediate"), wall_time_seconds=0.25, output=chunks[1])
    if case == "wrong-turn":
        trace.line("turn_context", {"turn_id": "t2"})
    independent = case in {"independent-completion", "independent-helper"}
    interleaved = independent or case == "overlapping-command"
    early_completion = interleaved or case in {"between-polls", "single-poll"}
    wrapper_command = "printf ok" if independent else command
    if interleaved:
        script = "await run(command)" if case == "independent-helper" else (
            f"text(await tools.exec_command({{cmd: {json.dumps(wrapper_command)}}}));"
        )
        call("wrapper", script)
    if not early_completion:
        call("terminal", poll)
    native = Rollout(home, sid=SUB, session_id=SID) if case == "other-rollout" else trace
    for native_id in ("native", "second-native") if case == "duplicate-native" else ("native",):
        native.item("CommandExecution", id=native_id, source="unified_exec_startup",
                    process_id=str(handle + (case == "wrong-handle")), status="failed" if code else "completed", exit_code=code,
                    command=["/bin/sh", "-lc", "another command" if case == "wrong-command" else command],
                    aggregated_output="".join(chunks), duration={"secs": 3})
    if independent:
        trace.item("CommandExecution", id="wrapper-native", source="unified_exec_startup", status="completed", exit_code=0,
                   command=["/bin/sh", "-lc", wrapper_command], duration={"nanos": 12_000_000}, aggregated_output="")
    if interleaved:
        output("wrapper", exit_code=0, wall_time_seconds=0.012, original_token_count=0)
        assert codex.import_file(trace.path, conn)
        expected_ms = 12 if independent else None
        assert rows(conn, "SELECT is_error, duration_ms FROM tool_calls WHERE call_id = 'wrapper'") == [(0, expected_ms)]
    if early_completion:
        call("terminal", poll)
    output("terminal", exit_code=code + (case == "wrong-exit"), wall_time_seconds=2.5, original_token_count=0,
           output="another command" if case == "wrong-output" else chunks[2])
    if case == "duplicate-result":
        output("terminal", exit_code=code, wall_time_seconds=2.5, original_token_count=0)

    matched = {"match", "colon-header", "between-polls", "single-poll", "chunked", "overlapping-command",
               "independent-completion", "independent-helper", "bound-launch", "bound-polls", "bound-both"}
    expected = [("launch", code, 3000)] if case in matched else [("launch", 0, None)]
    if case in {"reused-handle", "reused-bound-handle"}:
        expected.append(("second-launch", 0, None))
    if case != "single-poll":
        expected.append(("intermediate", 0, None))
    if interleaved:
        expected.append(("wrapper", 0, expected_ms))
    expected.append(("terminal", 0, None))
    for _ in range(2):
        assert codex.import_file(trace.path, conn)
        assert rows(conn, "SELECT call_id, is_error, duration_ms FROM tool_calls ORDER BY seq_before") == expected


@pytest.mark.parametrize("case", [
    "failure", "success", "poll-last", "for-of", "wrong-handle", "missing-handle", "wrong-output",
    "wrong-exit", "missing-native", "duplicate-native", "missing-result", "swapped-results", "wrong-print-order",
    "no-neighbor-native", "same-command", "neighbor-failure", "mismatched-neighbor",
    "yielded-launch", "duplicate-group-output", "braced-for-of", "json-stringify",
    "unreadable-then-standalone", "running-then-standalone", "unreadable-missing-chunk", "duplicate-then-standalone",
])
def test_exec_grouped_poll_keeps_shell_results_with_their_own_calls(home, conn, case):
    trace = Rollout(home, cli_version="0.180.0")
    trace.said("Check both commands")
    handle = 73125
    code = 0 if case == "success" else 1
    command, neighbor = f"sleep 2; exit {code}", "printf neighbor"
    if case == "same-command":
        neighbor = command
    neighbor_code = 2 if case in {"neighbor-failure", "json-stringify", "mismatched-neighbor"} else 0

    def call(key, script):
        trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": key, "input": script})

    def output(key, *values, kind="custom_tool_call_output"):
        blocks = ["Script completed\nWall time: 0.5 seconds\nOutput:\n", *map(json.dumps, values)]
        trace.line("response_item", {"type": kind, "call_id": key,
                                    "output": [{"type": "input_text", "text": block} for block in blocks]})

    def complete(key, cmd, code, nanos, text, **fields):
        secs, nanos = divmod(nanos, 1_000_000_000)
        trace.item("CommandExecution", id=key, source="unified_exec_startup",
                   status="failed" if code else "completed", command=["/bin/sh", "-lc", cmd],
                   exit_code=code, duration={"secs": secs, "nanos": nanos},
                   aggregated_output=text, **fields)

    call("launch", f'text(await tools.exec_command({{cmd: "{command}", yield_time_ms: 250}}))')
    launch_result = {"wall_time_seconds": 0.25, "session_id": handle, "output": "start\n"}
    if case == "yielded-launch":
        trace.line("response_item", {"type": "custom_tool_call_output", "call_id": "launch",
                                    "output": "Script running with cell ID g2:91\nWall time 0.0 seconds\nOutput:\n"})
        trace.line("response_item", {"type": "function_call", "name": "wait", "call_id": "wait",
                                    "arguments": '{"cell_id":"g2:91"}'})
        output("wait", launch_result, kind="function_call_output")
    else:
        output("launch", launch_result)
    poll = f'tools.write_stdin({{session_id: {handle}, chars: "", yield_time_ms: 1000}})'
    helper = f'tools.exec_command({{cmd: "{neighbor}"}})'
    if case == "poll-last":
        poll, helper = helper, poll
    unreadable = case in {"json-stringify", "unreadable-then-standalone", "unreadable-missing-chunk"}
    standalone = case in {"unreadable-then-standalone", "running-then-standalone",
                          "unreadable-missing-chunk", "duplicate-then-standalone"}
    middle = "middle\n" if case in {"running-then-standalone", "unreadable-missing-chunk"} else ""
    prints = {
        "wrong-print-order": "text(results[1]); text(results[0]);",
        "for-of": "for (const entry of results) text(entry);",
        "braced-for-of": "for (const entry of results) { text(entry); }",
    }.get(case, "text(JSON.stringify(results));" if unreadable else "text(results[0]); text(results[1]);")
    call("grouped", f"const results = await Promise.allSettled([\n  {poll},\n  {helper},\n]);\n{prints}")
    if case not in {"no-neighbor-native", "same-command"}:
        complete("neighbor", neighbor, neighbor_code, 12_000_000, "neighbor")
    if case != "missing-native" and not standalone:
        process = {} if case == "missing-handle" else {"process_id": str(handle + (case == "wrong-handle"))}
        complete("shell", command, code, 1_879_000_000, "start\nend\n", **process)
        if case == "duplicate-native":
            complete("duplicate", command, code, 1_879_000_000, "start\nend\n", **process)
    polled = {"chunk_id": "poll", "wall_time_seconds": 0.31, "exit_code": code + (case == "wrong-exit"),
              "original_token_count": 1,
              "output": "unrelated\n" if case == "wrong-output" else "end\n"}
    if standalone:
        polled = {"chunk_id": "poll", "wall_time_seconds": 0.31, "session_id": handle, "output": middle}
    independent = {"chunk_id": "neighbor", "wall_time_seconds": 0.012, "exit_code": neighbor_code,
                   "original_token_count": 1, "output": "changed" if case == "mismatched-neighbor" else "neighbor"}
    settled = [{"status": "fulfilled", "value": value} for value in (polled, independent)]
    if case in {"poll-last", "swapped-results"}:
        settled.reverse()
    if case == "missing-result":
        settled.pop()
    if unreadable:
        output("grouped", settled)
    else:
        output("grouped", *settled)
    duplicated = case in {"duplicate-group-output", "duplicate-then-standalone"}
    if duplicated:
        output("grouped", *settled)
    if standalone:
        call("terminal", f"text(await {poll});")
        complete("shell", command, code, 1_879_000_000, f"start\n{middle}end\n", process_id=str(handle))
        output("terminal", {"wall_time_seconds": 0.31, "exit_code": code, "output": "end\n"})

    matched = {"failure", "success", "poll-last", "for-of", "no-neighbor-native", "same-command",
               "neighbor-failure", "mismatched-neighbor", "yielded-launch", "braced-for-of",
               "unreadable-then-standalone", "running-then-standalone"}
    expected_launch = (code, 1879) if case in matched else (0, None)
    expected_neighbor = ((0, None) if duplicated or case in {"no-neighbor-native", "same-command"}
                         else (int(bool(neighbor_code)), 12))
    expected = [("launch", *expected_launch)]
    if case == "yielded-launch":
        expected.append(("wait", 0, None))
    expected.append(("grouped", *expected_neighbor))
    if standalone:
        expected.append(("terminal", 0, None))
    for _ in range(2):
        assert codex.import_file(trace.path, conn)
        assert rows(conn, "SELECT call_id, is_error, duration_ms FROM tool_calls ORDER BY seq_before") == expected


def test_failed_template_command_keeps_its_result_after_reimport(home, conn):
    trace = Rollout(home)
    trace.said("fixture")
    trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": "wrapper",
                                "input": r"""text(await tools.exec_command({cmd:`printf '%s\\n' demo; exit 1`}))"""})
    trace.item("CommandExecution", id="child", source="unified_exec_startup", status="failed", exit_code=1,
               command=["/bin/zsh", "-lc", r"printf '%s\n' demo; exit 1"], duration={"nanos": 58_886_388})
    trace.line("response_item", {"type": "custom_tool_call_output", "call_id": "wrapper",
                                "output": '{"exit_code":1}'})
    for _ in range(2):
        assert codex.import_all(conn, force=True)[0] == 1
    assert rows(conn, "SELECT call_id, is_error, duration_ms FROM tool_calls") == [("wrapper", 1, 59)]


@pytest.mark.parametrize("source", [
    "cmd:`echo${value}`",
    "cmd:`echo` + suffix",
    r"cmd:`echo \x41`",
    "cmd:`echo`}); tools.exec_command({cmd:`echo`",
    "cmd:`echo`}); tools.exec_command({cmd:variable",
])
def test_uncertain_template_commands_do_not_inherit_a_failure(home, conn, source):
    trace = Rollout(home)
    trace.said("fixture")
    trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": "wrapper",
                                "input": "tools.exec_command({" + source + "})"})
    _child(trace, "echo", status="failed", exit_code=1)
    _wrapper_output(trace)
    assert codex.import_all(conn, force=True)[0] == 1
    assert rows(conn, "SELECT is_error, duration_ms FROM tool_calls") == [(0, None)]


def test_a_second_import_adds_only_what_is_new(home, conn):
    one = Rollout(home)
    one.said("first")
    one.used("r1", input_tokens=1, output_tokens=1)
    assert codex.import_file(one.path, conn) and codex.import_all(conn)[0] == 0
    one.said("second", "done")
    one.used("r2", input_tokens=1, output_tokens=1)
    assert codex.import_file(one.path, conn) and codex.import_file(one.path, conn)
    assert rows(conn, "SELECT content FROM messages ORDER BY seq") == [("first",), ("second",), ("done",)]
    assert rows(conn, "SELECT tokens_output, message_count FROM session_stats") == [(2, 3)]


def test_a_sub_agent_counts_in_the_session_it_works_for(home, conn):
    Rollout(home).said("ask somebody")
    sub = Rollout(home, SUB, "2026/12/29", session_id=SID, source={"subagent": {"thread_spawn": {"parent_thread_id": SID, "depth": 1}}})
    sub.said("a prompt that the user did not write")
    sub.command("s1", "ls")
    sub.used("r0", thread=SID, output_tokens=50)  # copied from the session that started it
    sub.used("r9", output_tokens=5)
    assert codex.import_all(conn) == (1, {SID})
    assert rows(conn, "SELECT content FROM messages") == [("ask somebody",)]
    assert rows(conn, "SELECT session_id, parent_call_id FROM tool_calls") == [(SID, SUB)]
    assert rows(conn, "SELECT reply_id, agent_id, tokens_output FROM replies") == [("r9", SUB, 5)]


@pytest.mark.parametrize("thread_spawn", ["invalid", [SID], 42, None, {}, {"parent_thread_id": [SID]},
                                          {"parent_thread_id": 42}])
def test_a_malformed_thread_spawn_does_not_break_other_session_families(home, thread_spawn):
    malformed = Rollout(home, "malformed", source={"subagent": {"thread_spawn": thread_spawn}})
    main = Rollout(home)
    child = Rollout(home, SUB, source={"subagent": {"thread_spawn": {"parent_thread_id": SID}}})

    assert codex.families([malformed.path, main.path, child.path]) == {SID: [main.path, child.path]}


@pytest.mark.parametrize("source, kept", [("exec", True), ({"custom": "my-tool"}, True),
                                          ({"subagent": "review"}, False), ({"internal": "memory_consolidation"}, False)])
def test_what_codex_does_for_itself_is_no_session(home, conn, source, kept):
    Rollout(home, source=source).said("hello")
    assert codex.import_all(conn)[0] == kept


def test_an_older_file_and_one_that_was_opened_and_left(home, conn):
    old = Rollout(home)
    old.line("event_msg", {"type": "user_message", "message": "from before"})
    old.line("event_msg", {"type": "agent_message", "message": "yes"})
    Rollout(home, SUB)
    (home / "sessions/2026/12/28/rollout-broken.jsonl").write_text('{"type": "sess')
    assert codex.import_all(conn)[0] == 1
    assert rows(conn, "SELECT type, content FROM messages ORDER BY seq") == [("user", "from before"), ("assistant", "yes")]


@pytest.mark.parametrize("value,expected", [("", "demo"), ("  ", "demo"), ("\tshop", "shop")])
def test_codex_hook_only_feature_stays_on_the_heading_line(home, conn, tmp_path, value, expected):
    (tmp_path / "CLAUDE.local.md").write_text(f"## Active Feature:{value}\n## Notes\n")
    hooks = tmp_path / "hooks" / SID
    hooks.mkdir(parents=True)
    (hooks / "session.yaml").write_text(
        f'session_id: "{SID}"\nide: "codex"\ncwd: "{tmp_path}"\nbranch: "feat/demo"\n'
    )
    (hooks / "messages.jsonl").write_text('{"content": "go"}\n')
    auto_import.run_once(force=True)
    assert rows(conn, "SELECT ide, feature FROM sessions") == [("codex", expected)]


@pytest.mark.parametrize("missing", ["a.jsonl", "a/subagents/agent-x.jsonl"])
def test_transcript_stat_failure_does_not_block_codex(home, conn, monkeypatch, missing):
    Rollout(home).said("go")
    project = auto_import.CLAUDE_PROJECTS / "p"
    (project / "a/subagents").mkdir(parents=True)
    for sid in ("a", "b"):
        (project / f"{sid}.jsonl").touch()
        conn.execute("INSERT INTO sessions (id, ide, created_at) VALUES (?, 'claude-code', '')", (sid,))
    conn.execute("INSERT INTO session_stats (session_id, updated_at) VALUES ('a', '2000-01-01')")
    conn.commit()
    if missing != "a.jsonl":
        os.utime(project / "a.jsonl", (1, 1))  # Only the sub-agent changed.
        (project / missing).touch()

    imported = []
    monkeypatch.setattr(auto_import, "import_claude_jsonl", lambda path, db: imported.append(path.stem))
    stat = Path.stat

    def unavailable(path, *args, **kwargs):
        if path == project / missing:
            raise FileNotFoundError(path)
        return stat(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "stat", unavailable)
        stats = auto_import.run_once()
    assert stats["claude_jsonl"] == 1
    assert imported == ["b"]
    assert stats["codex"] == 1
    assert rows(conn, "SELECT id FROM sessions WHERE ide = 'codex'") == [(SID,)]
    imported.clear()
    auto_import.run_once()
    assert "a" in imported


def test_the_hook_and_the_general_import_know_codex(home, conn, tmp_path):
    one = Rollout(home)
    one.said("go")
    # The hooks run in Codex too and leave a folder; the session is stored once, from its own file.
    hooks = tmp_path / "hooks" / SID
    hooks.mkdir(parents=True)
    (hooks / "session.yaml").write_text(f'session_id: "{SID}"\nide: "claude-code"\n')
    (hooks / "messages.jsonl").write_text('{"content": "go"}\n')
    done = CliRunner().invoke(main, ["analytics", "import-session"], input=json.dumps({"transcript_path": str(one.path)}))
    assert done.exit_code == 0, done.output
    assert rows(conn, "SELECT id, ide FROM sessions") == [(SID, "codex")]
    assert auto_import.run_once(force=True)["codex"] == 1
    assert rows(conn, "SELECT id, ide FROM sessions") == [(SID, "codex")]
    one.said("more")
    os.utime(one.path, (time.time() + 1,) * 2)  # the time of a file is kept less exactly than that of an import
    assert auto_import.catch_up(conn) == 1


def test_the_command_that_resumes_it(home, tmp_path):
    Rollout(home)
    here = {"id": SID, "ide": "codex", "cwd": str(tmp_path)}
    gone = {"id": SUB, "ide": "codex", "cwd": str(tmp_path)}
    told = resume.commands([here, gone])
    assert told[SID] == {"command": f"cd {tmp_path} && codex resume {SID}", "reason": None}
    assert told[SUB]["command"] is None and "Codex no longer holds" in told[SUB]["reason"]


# ── What reads the file itself: handoff, memory, summaries (DSGN-G) ───────────


def talked(home, **meta):
    one = Rollout(home, **meta)
    one.line("response_item", {"type": "message", "role": "developer", "content": [{"type": "input_text", "text": "INSTRUCTIONS"}]})
    one.line("response_item", {"type": "reasoning", "encrypted_content": "BLOB"})
    one.said("add a cart", "It is there.")
    one.command("c1", "pytest", output="3 passed")
    return one


def test_the_handoff_reads_what_was_said(home):
    assert handoff.digest(str(talked(home).path)) == "[user] add a cart\n[assistant] It is there."


def test_the_talk_of_an_older_codex_is_read_too(home):
    one = Rollout(home)
    one.line("event_msg", {"type": "user_message", "message": "add a cart"})
    one.line("event_msg", {"type": "agent_message", "message": "It is there."})
    assert codex.talk(one.path) == [("user", "add a cart"), ("assistant", "It is there.")]


def test_memory_gets_the_talk_and_the_calls_and_nothing_else(home):
    class Model:
        def chat(self, messages, **kw):
            self.read = messages[-1]["content"]
            return LLMResponse(content='{"lessons": [{"memory": "Run pytest."}]}', model="m", provider="p")

    class Store:
        def add(self, **kw):
            self.project = kw["metadata"]["project"]

    model, store = Model(), Store()
    done = capture.process_session_end(store, model, SID, str(talked(home).path), cwd="/home/u/project/shop")
    assert done.error is None and store.project == "shop"
    assert "add a cart" in model.read and "pytest" in model.read and "3 passed" in model.read
    assert "INSTRUCTIONS" not in model.read and "BLOB" not in model.read


def test_a_killed_session_is_found_for_its_summary(home, conn, tmp_path, monkeypatch):
    monkeypatch.setattr(handoff, "_running", lambda folder: False)
    one = talked(home)
    assert codex.import_file(one.path, conn)
    conn.execute("UPDATE sessions SET closed_at = ?", (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),))
    conn.commit()
    assert outcome.killed() == [(SID, one.path)]


def test_legacy_talk_keeps_tools_between_messages(home):
    one = Rollout(home)
    for i in range(2):
        one.line("event_msg", {"type": "user_message", "message": f"ask {i}"})
        one.line("response_item", {"type": "function_call", "name": "shell", "arguments": "{}"})
        one.line("response_item", {"type": "function_call_output", "output": f"result {i}"})
        one.line("event_msg", {"type": "agent_message", "message": f"reply {i}"})
    assert [role for role, _ in codex.talk(one.path)] == ["user", "call", "result", "assistant"] * 2
    one.said("modern", "answer")
    assert [msg for msg in codex.talk(one.path) if msg[0] in ("user", "assistant")] == [
        ("user", "modern"), ("assistant", "answer")]


def test_memory_sql_counts_only_literal_tool_prefixes(home, conn):
    from ww.analytics.lookups import LOOKUP_SQL, questions, register

    one = Rollout(home)
    one.said("check memory")
    tools = ["mcp__memory_search", "memory-graph_search", "mcpXXmemory_search",
             "memory-graphXsearch", "MCP__memory_search"]
    for name in tools:
        one.command(name, "fixture", name=name, key="query")
    assert codex.import_file(one.path, conn)
    register(conn)
    selected = rows(conn, f"SELECT tool FROM tool_calls tc WHERE {LOOKUP_SQL} ORDER BY tool")
    assert selected == sorted((name,) for name in tools if questions(name, {"query": "fixture"}))


@pytest.mark.parametrize("case", [
    "failed", "success", "timer-skew", "zero-wrapper-time", "exit", "output", "time", "overlap", "multiple", "stdout", "missing",
    "no-child", "wrong-turn", "nested", "duplicate", "duplicate-key", "header", "literal", "dynamic", "malformed", "bool", "no-duration",
])
def test_exec_helper_needs_one_matching_native_result(home, conn, case):
    trace = Rollout(home)
    trace.said("fixture")
    script = {"literal": 'run({cmd:"other"})', "dynamic": "run({cmd:variable})"}.get(case, "await run(command)")
    trace.line("response_item", {"type": "custom_tool_call", "name": "exec", "call_id": "wrapper", "input": script})
    if case in ("overlap", "nested"):
        _wrapper(trace, "other")
        if case == "nested":
            _wrapper_output(trace, "other")
    code = 0 if case == "success" else 1
    if case != "no-child":
        trace.item("CommandExecution", id="native", source="unified_exec_startup", status="failed" if code else "completed",
                   command=["/bin/sh", "-lc", f"exit {code}"], exit_code=code, aggregated_output="",
                   duration=None if case == "no-duration" else {"secs": 0, "nanos": 10064913 if case == "zero-wrapper-time" else 4000})
    if case == "multiple":
        _child(trace, name="extra")
    if case == "wrong-turn":
        trace.line("turn_context", {"turn_id": "t2"})
    result = {"chunk_id": "abc123", "wall_time_seconds": 0.000004, "exit_code": code, "original_token_count": 0, "output": ""}
    result.update({"exit": {"exit_code": 2}, "output": {"output": "conflict"}, "time": {"wall_time_seconds": 0.0002},
                   "timer-skew": {"wall_time_seconds": 0.000024519}, "zero-wrapper-time": {"wall_time_seconds": 0},
                   "bool": {"exit_code": True}}.get(case, {}))
    if case == "missing":
        del result["output"]
    if case == "duplicate":
        _wrapper_output(trace)
    header = "ordinary stdout" if case == "header" else "Script completed\nWall time 0.0 seconds\nOutput:\n"
    parts = [{"type": "input_text", "text": header},
             {"type": "input_text", "text": "{" if case == "malformed" else json.dumps(result)}]
    if case == "duplicate-key":
        parts[1]["text"] = '{"exit_code": 0, ' + json.dumps(result)[1:]
    trace.line("response_item", {"type": "custom_tool_call_output", "call_id": "wrapper",
                                 "output": json.dumps(result) if case == "stdout" else parts})
    for _ in range(2):
        assert codex.import_file(trace.path, conn)
        expected = (code, 0) if case in ("failed", "success", "timer-skew") else (0, None)
        assert rows(conn, "SELECT is_error, duration_ms FROM tool_calls WHERE call_id = 'wrapper'") == [expected]
