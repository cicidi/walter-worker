"""Which session a call belongs to (walter-worker-swarm PRD-BF; TST-DM, TST-DN)."""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

from test_ask_run import wait_until

HERE = str(os.getpid())
#: What the tools put into the environment of a command, as the trial of 2026-12-28 saw it; the numbers of processes are ours.
CLAUDE = {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "0c11a0de-0000-4000-8000-000000000001", "CLAUDE_PID": HERE}
CODEX = {"CODEX_SESSION_ID": "01990000-0000-7000-8000-00000000c0de", "CODEX_THREAD_ID": "01990000-0000-7000-8000-00000000c0de",
         "CODEX_TOOL_CALL_ID": "call_1", "CODEX_VERSION": "0.180.0"}
OPENCODE = {"OPENCODE": "1", "OPENCODE_PID": HERE, "AGENT": "1"}
PLUGIN = {**OPENCODE, "WW_OPENCODE_SESSION": "ses_main"}
IDS = {"claude-code": CLAUDE["CLAUDE_CODE_SESSION_ID"], "codex": CODEX["CODEX_SESSION_ID"], "opencode": "ses_main", None: None}


@pytest.fixture
def gone():
    """The number of a process that has ended."""
    child = subprocess.Popen([sys.executable, "-c", ""])
    child.wait()
    return str(child.pid)


def caller(world, env):
    assert world.ask("astra", env=env).code == 0
    (record,) = world.kept()
    return record["agent"], record["session"]


@pytest.mark.parametrize("env, agent", [
    (CLAUDE, "claude-code"),  # a subagent has the same marks
    (CODEX, "codex"),
    ({**CODEX, "CODEX_THREAD_ID": "01990000-0000-7000-8000-00000000a9e7"}, "codex"),
    ({"CODEX_THREAD_ID": IDS["codex"]}, "codex"),
    (PLUGIN, "opencode"),
    (OPENCODE, None),
    ({}, None),
], ids=["claude", "codex", "an agent of codex", "codex with one id", "opencode with the plugin", "opencode without", "a terminal"])
def test_the_caller_of_each_row(world, env, agent):
    assert caller(world, env) == (agent, IDS[agent])


@pytest.mark.parametrize("env, agent", [
    ({**CLAUDE, **CODEX}, "codex"),
    ({**CLAUDE, **PLUGIN}, "opencode"),
    ({**CLAUDE, **OPENCODE}, None),
    ({**CLAUDE, **CODEX, **PLUGIN}, "codex"),
    ({**CLAUDE, "CODEX_TOOL_CALL_ID": "call_1"}, None),
], ids=["claude and codex", "claude and opencode", "claude and opencode without the plugin", "all three", "a codex without an id"])
def test_the_order_of_the_tools(world, env, agent):
    assert caller(world, env) == (agent, IDS[agent])


def test_an_ended_session_is_no_caller(world, gone):
    assert caller(world, {**CLAUDE, "CLAUDE_PID": gone}) == (None, None)


def test_an_ended_opencode_does_not_hide_claude_code(world, gone):
    assert caller(world, {**CLAUDE, **PLUGIN, "OPENCODE_PID": gone}) == ("claude-code", IDS["claude-code"])


@pytest.mark.parametrize("value", ["../../etc", "a b", "x" * 81, "é"])
def test_an_id_of_another_form_counts_as_missing(world, value):
    assert caller(world, {"CODEX_SESSION_ID": value}) == (None, None)


def test_a_script_that_runs_on_keeps_its_session(world):
    call = world.start("ask", "astra", "--input", "q.md", "--out", "out", env=CLAUDE, start_new_session=True)
    call.communicate(timeout=30)
    wait_until(world.kept)
    assert (world.kept()[0]["agent"], world.kept()[0]["session"]) == ("claude-code", IDS["claude-code"])
