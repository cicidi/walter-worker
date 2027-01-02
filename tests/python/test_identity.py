"""The line that says for whom a comment speaks: role, agent, session and model (walter-worker-swarm DSGN-Q, #443)."""
from __future__ import annotations

import json
import os
import sqlite3
import time

import pytest
from click.testing import CliRunner

from ww import identity, tasks
from ww.cli import main

SID = "3ebbef04-f3c8-4000-8000-000000000001"
CODEX, HELPER = "01a2bbd5-d328-74e1-a660-a02422cd7e58", "01a2bbd5-d328-74e1-a660-0000000000a9"
WHOAMI = "ww task whoami"


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    """Folders of its own for each agent, and no mark of the agent that runs the tests."""
    for name in list(os.environ):
        if name.startswith(("CLAUDE", "CODEX", "OPENCODE", "WW_")):
            monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(identity, "WAIT_S", 0.1)
    return tmp_path


def write(path, *entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")
    return path


def reply(model, *commands, mid="m1", **more):
    """A reply of Claude Code that runs `commands`."""
    calls = [{"type": "tool_use", "id": f"{mid}-{n}", "name": "Bash", "input": {"command": c}} for n, c in enumerate(commands)]
    return {"type": "assistant", "message": {"id": mid, "model": model, "content": calls or [{"type": "text", "text": "Yes."}]}, **more}


def result(call):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": call, "content": "ok"}]}}


def transcript(home, *entries, helper=None):
    folder = home / "claude/projects/-shop"
    return write(folder / SID / f"subagents/agent-{helper}.jsonl" if helper else folder / f"{SID}.jsonl", *entries)


def rollout(home, sid, *models, **meta):
    return write(home / f"codex/sessions/2027/01/02/rollout-2027-01-02T00-00-00-{sid}.jsonl",
                 {"type": "session_meta", "payload": {"id": sid, "cwd": "/shop", "source": "exec", **meta}},
                 *({"type": "turn_context", "payload": {"model": m}} for m in models))


def opencode(home, *sessions):
    """OpenCode's database: for each session its id, its parent, its model and the command that runs."""
    path = home / "data/opencode/opencode.db"
    path.parent.mkdir(parents=True)
    conn, now = sqlite3.connect(path), int(time.time() * 1000)
    conn.executescript("CREATE TABLE session (id, parent_id); CREATE TABLE message (id, session_id, time_created, data);"
                       "CREATE TABLE part (id, message_id, session_id, time_updated, data);")
    for n, (sid, parent, model, command) in enumerate(sessions):
        conn.execute("INSERT INTO session VALUES (?, ?)", (sid, parent))
        conn.execute("INSERT INTO message VALUES (?, ?, 1, ?)", (f"old{n}", sid, json.dumps({"role": "assistant", "providerID": "x", "modelID": "old"})))
        conn.execute("INSERT INTO message VALUES (?, ?, 2, ?)", (f"m{n}", sid, json.dumps({"role": "assistant", "providerID": "deepseek", "modelID": model})))
        if command:
            conn.execute("INSERT INTO part VALUES (?, ?, ?, ?, ?)", (f"p{n}", f"m{n}", sid, now, json.dumps(
                {"type": "tool", "tool": "bash", "state": {"status": "running", "input": {"command": command}}})))
    conn.commit()
    conn.close()


def whoami(monkeypatch, env, *args):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    done = CliRunner().invoke(main, ["task", "whoami", *args])
    return done.output.strip()


CLAUDE_ENV, CODEX_ENV = {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": SID}, {"CODEX_SESSION_ID": CODEX, "CODEX_THREAD_ID": CODEX}
OPENCODE_ENV = {"OPENCODE": "1", "WW_OPENCODE_SESSION": "ses_main"}


# ── each agent ──


def test_claude_code_is_named_with_the_model_of_its_newest_reply(home, monkeypatch):
    transcript(home, reply("claude-old"), reply("claude-opus-5-6", WHOAMI, mid="m2"), reply("<synthetic>", mid="m3"),
               reply("claude-helper", mid="m4", isSidechain=True))
    assert whoami(monkeypatch, CLAUDE_ENV) == f"Issue worker · claude · session {SID} · model claude-opus-5-6"


def test_codex_is_named_with_the_model_of_its_last_turn(home, monkeypatch):
    rollout(home, CODEX, "gpt-old", "gpt-6.2-sol")
    assert whoami(monkeypatch, {**CLAUDE_ENV, **CODEX_ENV}) == f"Issue worker · codex · session {CODEX} · model gpt-6.2-sol"


def test_opencode_is_named_with_the_session_its_plugin_gives(home, monkeypatch):
    opencode(home, ("ses_main", None, "deepseek-flash", WHOAMI))
    assert whoami(monkeypatch, OPENCODE_ENV) == "Issue worker · opencode · session ses_main · model deepseek/deepseek-flash"


@pytest.mark.parametrize("env, line", [
    (CLAUDE_ENV, f"claude · session {SID} · model unknown"),
    ({"CLAUDECODE": "1"}, "claude · session unknown · model unknown"),
    (CODEX_ENV, f"codex · session {CODEX} · model unknown"),
    ({"CODEX_TOOL_CALL_ID": "c1"}, "codex · session unknown · model unknown"),
    ({"CODEX_SESSION_ID": "../../etc"}, "codex · session unknown · model unknown"),
    (OPENCODE_ENV, "opencode · session ses_main · model unknown"),
    ({"OPENCODE": "1"}, "opencode · session unknown · model unknown"),
])
def test_what_cannot_be_found_is_unknown(monkeypatch, env, line):
    assert whoami(monkeypatch, env) == "Issue worker · " + line


@pytest.mark.parametrize("model", ["/home/ann/models/x.gguf", "@ann", "a b", "arn:aws:bedrock:us-east-1:123456789012:profile/x", None])
def test_a_model_that_names_a_path_an_account_or_a_person_is_unknown(home, monkeypatch, model):
    transcript(home, reply(model))
    assert whoami(monkeypatch, CLAUDE_ENV).endswith("· model unknown")


def test_a_person_is_no_agent():
    done = CliRunner().invoke(main, ["task", "whoami"])
    assert done.exit_code == 1 and "no session of an agent" in done.output and identity.line() == ""


# ── roles ──


def test_a_session_with_the_skill_of_a_lead_is_the_lead_and_a_reviewer_says_so(home, monkeypatch):
    lead = home / ".ww/analytics/sessions" / SID / "lead"
    lead.parent.mkdir(parents=True)
    lead.touch()
    (home / ".ww/.walter-worker").touch()
    assert whoami(monkeypatch, CLAUDE_ENV).startswith("Issue lead · claude")
    assert whoami(monkeypatch, {}, "--as", "reviewer").startswith("PR reviewer · claude")
    transcript(home, reply("big"))
    transcript(home, reply("small", WHOAMI, isSidechain=True), helper="a1")
    assert whoami(monkeypatch, {}) == f"Issue worker · claude · subagent of {SID} · model small"
    assert whoami(monkeypatch, {}, "--as", "lead").startswith("Issue worker · claude · subagent of")  # it never signs as its lead


# ── a subagent has the marks of its lead ──


@pytest.mark.parametrize("own, helper, line", [
    ([reply("big", "sleep 9")], [reply("small", WHOAMI)], f"subagent of {SID} · model small"),
    ([reply("big", WHOAMI)], [reply("small", "make test")], f"session {SID} · model big"),
    ([reply("big", WHOAMI)], [reply("small", WHOAMI), result("m1-0")], f"session {SID} · model big"),
    ([reply("big", WHOAMI)], [reply("small", WHOAMI), reply("small", mid="m2")], f"session {SID} · model big"),
    ([reply("big")], [reply("small")], f"session {SID} · model big"),
    ([reply("big", WHOAMI)], [reply("small", WHOAMI)], "session unknown · model unknown"),
    ([reply("big")], [reply("small", "./claim.sh")], "session unknown · model unknown"),
], ids=["the helper", "the lead", "a helper whose call ended", "a helper that went on", "nobody runs a command", "both", "a script of the helper"])
def test_who_of_a_claude_session_runs_the_command(home, monkeypatch, own, helper, line):
    transcript(home, *own)
    transcript(home, *helper, helper="a1")
    assert whoami(monkeypatch, CLAUDE_ENV) == f"Issue worker · claude · {line}"


def test_a_helper_that_was_killed_long_ago_runs_nothing(home, monkeypatch):
    transcript(home, reply("big", WHOAMI))
    os.utime(transcript(home, reply("small", WHOAMI), helper="a1"), (1, 1))
    assert whoami(monkeypatch, CLAUDE_ENV).endswith(f"session {SID} · model big")


def test_a_file_that_goes_away_meanwhile_stops_nothing(home, monkeypatch):
    transcript(home, reply("big", WHOAMI))
    folder = home / "claude/projects/-shop" / SID / "subagents"
    folder.mkdir(parents=True)
    (folder / "agent-gone.jsonl").symlink_to("nowhere")
    assert whoami(monkeypatch, CLAUDE_ENV).endswith(f"session {SID} · model unknown")


@pytest.mark.parametrize("env", [{"CODEX_SESSION_ID": CODEX, "CODEX_THREAD_ID": HELPER}, {"CODEX_THREAD_ID": HELPER}])
def test_an_agent_that_codex_started_names_its_session(home, monkeypatch, env):
    rollout(home, CODEX, "gpt-big")
    rollout(home, HELPER, "gpt-small", source={"subagent": {"thread_spawn": {"parent_thread_id": CODEX}}})
    assert whoami(monkeypatch, env) == f"Issue worker · codex · subagent of {CODEX} · model gpt-small"


def test_an_agent_that_opencode_started_names_its_session(home, monkeypatch):
    opencode(home, ("ses_main", None, "big", "make"), ("ses_kid", "ses_main", "mid", None), ("ses_grandkid", "ses_kid", "small", WHOAMI))
    assert whoami(monkeypatch, OPENCODE_ENV) == "Issue worker · opencode · subagent of ses_main · model deepseek/small"


# ── the short id of the claim's first line ──


def test_the_claim_names_opencode_too():
    assert tasks.me({"WW_OPENCODE_SESSION": "ses_d2a822687ffeUsWSK5NhqUfvRn"}) == ("opencode", "NhqUfvRn")
    assert tasks.me({"CODEX_SESSION_ID": CODEX, "CODEX_THREAD_ID": HELPER}) == ("codex", "22cd7e58")
