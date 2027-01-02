"""The line that says for whom a comment speaks: role, agent, session and model (walter-worker-swarm DSGN-Q, #443)."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from datetime import datetime, timezone

import pytest
from click.testing import CliRunner

from ww import identity, tasks
from ww.cli import main

SID = "3ebbef04-f3c8-4000-8000-000000000001"
CODEX, HELPER = "01a2bbd5-d328-74e1-a660-a02422cd7e58", "01a2bbd5-d328-74e1-a660-0000000000a9"
WHOAMI = "ww task whoami"
BEGAN = time.time()  # a fixed moment: the cases below are made when the tests are collected, long before they run in a large run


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
    for name, value in (("START", time.time()), ("SETTLE_S", 0), ("WAIT_S", 0.1)):
        monkeypatch.setattr(identity, name, value)
    return tmp_path


def write(path, *entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")
    return path


def reply(model, *commands, mid="m1", tool="Bash", given=None, **more):
    """A reply of Claude Code that runs `commands`."""
    calls = [{"type": "tool_use", "id": f"{mid}-{n}", "name": tool, "input": {"command": c, **(given or {})}} for n, c in enumerate(commands)]
    return {"type": "assistant", "message": {"id": mid, "model": model, "content": calls or [{"type": "text", "text": "Yes."}]}, **more}


def result(call, ago=0.0):
    return {"type": "user", "timestamp": datetime.fromtimestamp(BEGAN - ago, timezone.utc).isoformat().replace("+00:00", "Z"),
            "message": {"content": [{"type": "tool_result", "tool_use_id": call, "content": "ok"}]}}


def behind(model, command, ago=0.0, tool="Bash", mid="m1"):
    """A call in the background: its result comes at once, and the agent goes on."""
    return [reply(model, command, mid=mid, tool=tool, given={"run_in_background": True} if tool == "Bash" else {}), result(f"{mid}-0", ago),
            reply(model, mid=f"{mid}-next")]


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
NOBODY = "session unknown · model unknown"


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
    (CLAUDE_ENV, f"claude · {NOBODY}"),  # without the files it can be a helper, which sees the same id
    ({"CLAUDECODE": "1"}, "claude · session unknown · model unknown"),
    (CODEX_ENV, f"codex · session {CODEX} · model unknown"),
    ({"CODEX_TOOL_CALL_ID": "c1"}, "codex · session unknown · model unknown"),
    ({"CODEX_SESSION_ID": "../../etc"}, "codex · session unknown · model unknown"),
    (OPENCODE_ENV, f"opencode · {NOBODY}"),
    ({"OPENCODE": "1"}, "opencode · session unknown · model unknown"),
])
def test_what_cannot_be_found_is_unknown(monkeypatch, env, line):
    assert whoami(monkeypatch, env) == "Issue worker · " + line


@pytest.mark.parametrize("agent, model", [
    *((agent, model) for agent in ("claude", "opencode") for model in (
        "/home/ann/models/x.gguf", "C:/Users/ann/x.gguf", "C:\\Users\\ann\\x.gguf", "models/ann/x.gguf", "@ann", "ann@corp.com", "ann@corp.com/gpt",
        "a b", "", "arn:aws:bedrock:us-east-1:123456789012:profile/x", "arn:aws:bedrock:us-east-1:123456789012:x", "x" * 200)),
    ("claude", "ann/x.gguf"), ("claude", None),
])
def test_a_model_that_is_no_plain_name_is_unknown(home, monkeypatch, agent, model):
    if agent == "claude":
        transcript(home, reply(model))
    else:
        opencode(home, ("ses_main", None, model, WHOAMI))
    assert whoami(monkeypatch, CLAUDE_ENV if agent == "claude" else OPENCODE_ENV).endswith("· model unknown")


@pytest.mark.parametrize("model", ["claude-opus-5-6", "claude-opus-5-6[1m]", "us.anthropic.claude-opus-4-5-20251101-v1:0", "claude-opus-4@20250514", "qwen3:8b"])
def test_a_plain_name_of_a_model_is_written(home, monkeypatch, model):
    transcript(home, reply(model))
    assert whoami(monkeypatch, CLAUDE_ENV).endswith(f"· model {model}")


def test_a_person_is_no_agent():
    done = CliRunner().invoke(main, ["task", "whoami"])
    assert done.exit_code == 1 and "no session of an agent" in done.output and identity.line() == ""


# ── roles ──


def test_a_session_with_the_skill_of_a_lead_is_the_lead_and_a_reviewer_says_so(home, monkeypatch):
    lead = home / ".ww/analytics/sessions" / SID / "lead"
    lead.parent.mkdir(parents=True)
    lead.touch()
    (home / ".ww/.walter-worker").touch()
    assert whoami(monkeypatch, CLAUDE_ENV, "--as", "lead") == f"Issue worker · claude · {NOBODY}"
    transcript(home, reply("big"))
    assert whoami(monkeypatch, CLAUDE_ENV) == f"Issue lead · claude · session {SID} · model big"
    assert whoami(monkeypatch, {}, "--as", "reviewer").startswith("PR reviewer · claude")
    transcript(home, reply("big"))
    transcript(home, reply("small", WHOAMI, isSidechain=True), helper="a1")
    assert whoami(monkeypatch, {}) == f"Issue worker · claude · subagent of {SID} · model small"
    assert whoami(monkeypatch, {}, "--as", "lead").startswith("Issue worker · claude · subagent of")  # it never signs as its lead
    transcript(home, reply("big", WHOAMI))
    assert whoami(monkeypatch, {}, "--as", "lead") == f"Issue worker · claude · {NOBODY}"  # nor when it can be one


# ── a subagent has the marks of its lead ──


@pytest.mark.parametrize("own, helper, line", [
    ([reply("big", "sleep 9")], [reply("small", WHOAMI)], f"subagent of {SID} · model small"),
    ([reply("big", WHOAMI)], [reply("small", "make test")], f"session {SID} · model big"),
    ([reply("big", WHOAMI)], [reply("small", WHOAMI), result("m1-0")], f"session {SID} · model big"),
    ([reply("big", WHOAMI)], [reply("small", WHOAMI), reply("small", mid="m2")], f"session {SID} · model big"),
    ([reply("big", "./claim.sh")], [reply("small")], f"session {SID} · model big"),
    ([reply("big", WHOAMI)], [reply("small", WHOAMI)], NOBODY),
    ([reply("big")], [reply("small", "./claim.sh")], NOBODY),
    ([reply("big")], [reply("small")], NOBODY),
    ([reply("big", WHOAMI)], [reply("small", "grep x src/ww/tasks.py; cat coworker/project.yaml")], f"session {SID} · model big"),
    ([reply("big", "grep x src/ww/tasks.py")], [reply("small", "cd /shop && ~/.local/bin/ww  task claim 5")], f"subagent of {SID} · model small"),
], ids=["the helper", "the lead", "a helper whose call ended", "a helper that went on", "a script of the lead", "both", "a script of the helper",
        "nobody is seen to run it", "a helper that reads files of ours", "a lead that reads files of ours"])
def test_who_of_a_claude_session_runs_the_command(home, monkeypatch, own, helper, line):
    transcript(home, *own)
    transcript(home, *helper, helper="a1")
    assert whoami(monkeypatch, CLAUDE_ENV) == f"Issue worker · claude · {line}"


@pytest.mark.parametrize("own, helper, line", [
    ([reply("big")], behind("small", "ww task claim 5"), f"subagent of {SID} · model small"),
    ([reply("big")], behind("small", "ww task claim 5", tool="Monitor"), f"subagent of {SID} · model small"),
    (behind("big", "ww task run 5 --with codex"), [reply("small", "make test")], f"session {SID} · model big"),
    (behind("big", "ww task run 5 --with codex", ago=1200), [reply("small", WHOAMI)], f"subagent of {SID} · model small"),
    ([reply("big", WHOAMI)], behind("small", "ww task claim 5", ago=300), f"session {SID} · model big"),
    ([reply("big")], behind("small", "sleep 60; ww task claim 5", ago=60), NOBODY),
    ([reply("big", "make")], behind("small", "sleep 60; ww task claim 5", ago=60), NOBODY),
    (behind("big", "ww task run 5 --with codex"), behind("small", "ww task claim 5"), NOBODY),
], ids=["the helper", "the helper with the tool Monitor", "the lead, while a helper tests", "a helper, while the lead's run goes on",
        "the lead, after a helper's claim", "a helper that waited first", "a helper that waited first, while the lead is busy", "both"])
def test_a_call_in_the_background_is_known_by_the_time_it_began(home, monkeypatch, own, helper, line):
    monkeypatch.setattr(identity, "START", BEGAN)
    transcript(home, *own)
    transcript(home, *helper, helper="a1")
    assert whoami(monkeypatch, CLAUDE_ENV) == f"Issue worker · claude · {line}"


@pytest.mark.parametrize("first, line", [([], f"session {SID} · model big"), ([WHOAMI], NOBODY)], ids=["alone", "after one of the helper"])
def test_a_call_that_is_written_down_late_is_waited_for(home, monkeypatch, first, line):
    transcript(home, reply("big"))
    transcript(home, reply("small", *first), helper="a1")
    monkeypatch.setattr(identity, "SETTLE_S", 30)
    monkeypatch.setattr(identity, "WAIT_S", 60)

    def later(_seconds):
        transcript(home, reply("big", WHOAMI))
        monkeypatch.setattr(identity, "SETTLE_S", 0)
    monkeypatch.setattr(identity.time, "sleep", later)
    assert whoami(monkeypatch, CLAUDE_ENV) == f"Issue worker · claude · {line}"


def test_a_helper_that_was_killed_long_ago_runs_nothing(home, monkeypatch):
    transcript(home, reply("big", WHOAMI))
    os.utime(transcript(home, reply("small", WHOAMI), helper="a1"), (1, 1))
    assert whoami(monkeypatch, CLAUDE_ENV).endswith(f"session {SID} · model big")


@pytest.mark.parametrize("own, helper, line", [
    ([WHOAMI], [], f"session {SID} · model big"), ([], [WHOAMI], f"subagent of {SID} · model small"), ([], [], NOBODY),
], ids=["the lead", "the helper", "nobody is seen to run it"])
def test_a_file_that_goes_away_meanwhile_hides_no_other(home, monkeypatch, own, helper, line):
    transcript(home, reply("big", *own))
    (transcript(home, reply("small", *helper), helper="a1").parent / "agent-gone.jsonl").symlink_to("nowhere")
    assert whoami(monkeypatch, CLAUDE_ENV) == f"Issue worker · claude · {line}"


def test_a_helper_that_was_quiet_for_long_can_have_left_something_in_the_background(home, monkeypatch):
    transcript(home, reply("big", "ls"))
    old = transcript(home, *behind("small", "make test && ww task done 5", ago=720), helper="a1")
    os.utime(old, (time.time() - 720,) * 2)
    assert whoami(monkeypatch, CLAUDE_ENV) == f"Issue worker · claude · {NOBODY}"
    transcript(home, reply("small", "ls"), helper="a1")
    os.utime(old, (time.time() - 800,) * 2)
    assert whoami(monkeypatch, {}) == f"Issue worker · claude · session {SID} · model big"


def test_a_transcript_that_appears_late_is_waited_for(home, monkeypatch):
    monkeypatch.setattr(identity, "WAIT_S", 30)
    monkeypatch.setattr(identity.time, "sleep", lambda _s: transcript(home, reply("big", WHOAMI)))
    assert whoami(monkeypatch, CLAUDE_ENV).endswith(f"session {SID} · model big")


@pytest.mark.parametrize("env", [{"CODEX_SESSION_ID": CODEX, "CODEX_THREAD_ID": HELPER}, {"CODEX_THREAD_ID": HELPER}])
def test_an_agent_that_codex_started_names_its_session(home, monkeypatch, env):
    rollout(home, CODEX, "gpt-big")
    rollout(home, HELPER, "gpt-small", source={"subagent": {"thread_spawn": {"parent_thread_id": CODEX}}})
    assert whoami(monkeypatch, env) == f"Issue worker · codex · subagent of {CODEX} · model gpt-small"


def test_an_agent_that_opencode_started_names_its_session(home, monkeypatch):
    opencode(home, ("ses_main", None, "big", "make"), ("ses_kid", "ses_main", "mid", None), ("ses_grandkid", "ses_kid", "small", WHOAMI))
    assert whoami(monkeypatch, OPENCODE_ENV) == "Issue worker · opencode · subagent of ses_main · model deepseek/small"


def test_a_call_of_opencode_that_was_cut_off_long_ago_runs_nothing(home, monkeypatch):
    opencode(home, ("ses_main", None, "big", WHOAMI), ("ses_kid", "ses_main", "small", WHOAMI))
    with sqlite3.connect(home / "data/opencode/opencode.db") as conn:
        conn.execute("UPDATE part SET time_updated = 1 WHERE session_id = 'ses_kid'")
    assert whoami(monkeypatch, OPENCODE_ENV) == "Issue worker · opencode · session ses_main · model deepseek/big"


def test_the_session_of_a_run_is_the_one_that_was_told_its_mark(home):
    def told(sid, text):
        with rollout(home, sid, "gpt").open("a") as file:
            file.write(json.dumps({"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"text": text}]}}) + "\n")

    told(HELPER, "another task")
    assert identity.started("codex", "", "mark-1", set()) == ("codex", "", "", False)
    told(CODEX, "Do it. mark-1")
    assert identity.started("codex", "", "mark-1", set()) == ("codex", CODEX, "gpt", False)
    assert identity.started("codex", "", "mark-1", identity.codex_files()).session == ""  # it was there before
    told(HELPER, "look for mark-1")
    assert identity.started("codex", "", "mark-1", set()).session == ""


def test_a_file_of_codex_that_goes_away_does_not_stop_the_worker(home, monkeypatch):
    file = rollout(home, CODEX, "gpt")
    monkeypatch.setattr("ww.analytics.codex.about", lambda _file: file.unlink(missing_ok=True) or {"id": CODEX})
    assert identity.started("codex", "", "mark-1", set()) == ("codex", "", "", False)


# ── the short id of the claim's first line ──


def test_the_claim_names_opencode_too():
    assert tasks.me({"WW_OPENCODE_SESSION": "ses_d2a822687ffeUsWSK5NhqUfvRn"}) == ("opencode", "NhqUfvRn")
    assert tasks.me({"CODEX_SESSION_ID": CODEX, "CODEX_THREAD_ID": HELPER}) == ("codex", "22cd7e58")
