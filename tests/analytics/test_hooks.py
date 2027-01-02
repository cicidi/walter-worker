"""The analytics hooks run on every prompt and tool call, but had no tests.

They are shell, they write the session record, and they run unattended — so a
quoting mistake silently corrupts telemetry rather than failing loudly.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

from ww import places

REPO = Path(__file__).resolve().parents[2]
HOOKS = REPO / "src" / "ww" / "analytics" / "hooks"


def _home_env(home: Path) -> dict:
    """The environment of a hook run in `home`, whose ~/.ww/bin/coworker is this checkout's.

    The hooks call only that coworker (install-and-uninstall DSGN-B, IMPL-K), never one on the PATH.
    """
    link = home / ".ww" / "bin" / "coworker"
    if not link.exists():
        link.parent.mkdir(parents=True, exist_ok=True)
        (home / ".ww" / ".walter-worker").touch()
        link.symlink_to(Path(sys.executable).with_name("coworker"))
    return {**os.environ, "HOME": str(home)}


def _run_hook(hook: str, payload: dict, home: Path, cwd: Path) -> Path:
    """Run a hook with `payload` on stdin, a temp HOME, and a chosen cwd."""
    env = {**_home_env(home)}
    proc = subprocess.run(
        ["bash", str(HOOKS / hook)],
        input=json.dumps(payload), text=True, env=env, cwd=str(cwd),
        capture_output=True, timeout=60,
    )
    assert proc.returncode == 0, f"{hook} failed: {proc.stderr}"
    return home / ".ww" / "analytics" / "sessions"


def test_session_yaml_is_valid_when_cwd_contains_a_quote(tmp_path):
    """A cwd with a `"` used to close the YAML scalar early.

    session.yaml is written with double-quoted scalars, so an unescaped quote
    made the whole file unparseable — every real YAML reader lost the session's
    metadata, and the line-based reader in this repo silently truncated the path.
    """
    home = tmp_path / "home"
    home.mkdir()
    quoted = tmp_path / 'dir-with-"quote"'
    quoted.mkdir()

    sessions = _run_hook(
        "on-user-prompt.sh",
        {"session_id": "quote-test", "prompt": "hi"},
        home, quoted,
    )

    written = sessions / "quote-test" / "session.yaml"
    assert written.is_file()
    data = yaml.safe_load(written.read_text())
    assert data["cwd"] == str(quoted), "cwd must round-trip exactly"
    assert data["session_id"] == "quote-test"


def test_concurrent_codex_hooks_recover_missing_session_yaml(tmp_path):
    env = _home_env(tmp_path / "home")
    folder = tmp_path / "home/.ww/analytics/sessions/recovered"
    folder.mkdir(parents=True)
    metadata = folder / "session.yaml"
    payload = json.dumps({"session_id": "recovered", "turn_id": "turn"})
    command = ["bash", "-ec", 'source "$1"; ensure_session "$2"; cat "$SESSIONS/$SESSION_ID/session.yaml"',
               "hook", str(HOOKS / "common.sh"), payload]
    writers = [subprocess.Popen(command, cwd=tmp_path, env=env, stdout=subprocess.PIPE, text=True)
               for _ in range(2)]
    snapshots = [writer.communicate(timeout=10)[0] for writer in writers]
    assert all(writer.returncode == 0 for writer in writers)
    assert snapshots == [metadata.read_text()] * 2
    data = yaml.safe_load(snapshots[0])
    assert data["created"]
    assert data["session_id"] == "recovered" and data["ide"] == "codex"
    assert data["cwd"] == str(tmp_path)
    assert list(folder.iterdir()) == [metadata]

    original = snapshots[0].replace(data["created"], "2020-01-01T00:00:00+0000")
    metadata.write_text(original)
    subprocess.run(command, cwd=folder, env=env, check=True, capture_output=True, timeout=10)
    assert metadata.read_text() == original


def test_plain_cwd_still_writes_valid_yaml(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    plain = tmp_path / "plain"
    plain.mkdir()

    sessions = _run_hook(
        "on-user-prompt.sh",
        {"session_id": "plain-test", "prompt": "hi"},
        home, plain,
    )

    data = yaml.safe_load((sessions / "plain-test" / "session.yaml").read_text())
    assert data["cwd"] == str(plain)


@pytest.mark.parametrize(
    "prompt",
    [
        'he said "hi"',
        "back\\slash and `tick`",
        "multi\nline\twith %s and $VAR",
        "unicode 中文 🎯",
    ],
)
def test_prompt_content_is_json_escaped(tmp_path, prompt):
    """Arbitrary prompt text must not break the messages.jsonl record."""
    home = tmp_path / "home"
    home.mkdir()
    cwd = tmp_path / "plain"
    cwd.mkdir()

    sessions = _run_hook(
        "on-user-prompt.sh",
        {"session_id": "escape-test", "prompt": prompt},
        home, cwd,
    )

    lines = (sessions / "escape-test" / "messages.jsonl").read_text().splitlines()
    assert lines, "the hook wrote nothing"
    for line in lines:
        record = json.loads(line)  # raises if the escaping is wrong
        assert prompt in record["content"]


def test_tool_args_with_quotes_stay_valid_json(tmp_path):
    """tool_input is arbitrary; the record must survive a nested awkward value."""
    home = tmp_path / "home"
    home.mkdir()
    cwd = tmp_path / "plain"
    cwd.mkdir()

    tool_input = {"command": 'echo "hi" && ls \\tmp', "nested": {"a": [1, 2]}}
    sessions = _run_hook(
        "on-pre-tool.sh",
        {
            "session_id": "tool-test",
            "tool_name": "Bash",
            "tool_use_id": "call_abc",
            "tool_input": tool_input,
        },
        home, cwd,
    )

    lines = (sessions / "tool-test" / "tools.jsonl").read_text().splitlines()
    assert lines
    record = json.loads(lines[0])
    assert record["tool"] == "Bash"
    assert record["args"] == tool_input


class TestPayloadShapeMatchesClaudeCode:
    """The hooks parsed a `data` wrapper that Claude Code has never sent.

    Every hook event delivers flat top-level keys — `prompt`, `tool_name`,
    `tool_response` — as siblings of `session_id`, not nested under `data`.
    (Reference: https://code.claude.com/docs/en/hooks, which shows `prompt` as
    a sibling of `session_id` and contains no `data` container at all.)

    The fixtures in this file were written from the same wrong belief as the
    code, so the suite stayed green while production recorded nothing: every
    user prompt in ~/.ww/analytics was the string "\\n", and 97% of the
    tool results Claude Code produced were empty. OpenCode's own plugin, which
    reads the fields correctly, had 100% of its results populated — the data
    was always there.
    """

    def test_user_prompt_is_recorded(self, tmp_path):
        home = tmp_path / "home"
        home.mkdir()
        cwd = tmp_path / "proj"
        cwd.mkdir()

        sessions = _run_hook(
            "on-user-prompt.sh",
            {"session_id": "flat-1", "hook_event_name": "UserPromptSubmit",
             "cwd": str(cwd), "prompt": "the deploy broke at midnight"},
            home, cwd,
        )

        lines = (sessions / "flat-1" / "messages.jsonl").read_text().splitlines()
        record = json.loads(lines[0])
        assert record["content"] == "the deploy broke at midnight"

    def test_tool_result_is_recorded(self, tmp_path):
        home = tmp_path / "home"
        home.mkdir()
        cwd = tmp_path / "proj"
        cwd.mkdir()

        sessions = _run_hook(
            "on-post-tool.sh",
            {"session_id": "flat-2", "hook_event_name": "PostToolUse",
             "cwd": str(cwd), "tool_name": "Bash", "tool_use_id": "toolu_1",
             "tool_input": {"command": "pytest"}, "tool_response": "3 passed",
             "duration_ms": 12},
            home, cwd,
        )

        lines = (sessions / "flat-2" / "tools.jsonl").read_text().splitlines()
        record = json.loads(lines[0])
        assert record["tool"] == "Bash"
        assert "3 passed" in record["result"]


class TestPayloadFieldsAreEscaped:
    """common.sh defined escape_json and nothing called it.

    The hooks interpolated tool, call_id, session_id and created straight into
    a hand-built JSON string. A quote or backslash in any of them broke the
    line, and both importers skip a line they cannot parse — so the record
    disappeared without a word.
    """

    def test_a_quote_in_the_tool_name_still_parses(self, tmp_path):
        home = tmp_path / "home"
        home.mkdir()
        cwd = tmp_path / "proj"
        cwd.mkdir()

        sessions = _run_hook(
            "on-pre-tool.sh",
            {"session_id": "esc-1", "tool_name": 'We"ird',
             "tool_use_id": 'call_"x"', "tool_input": {}},
            home, cwd,
        )

        lines = (sessions / "esc-1" / "tools.jsonl").read_text().splitlines()
        assert lines, "the hook wrote nothing"
        record = json.loads(lines[0])  # raises if the escaping is wrong
        assert record["tool"] == 'We"ird'
        assert record["call_id"] == 'call_"x"'

    def test_a_quote_in_the_session_id_still_parses(self, tmp_path):
        home = tmp_path / "home"
        home.mkdir()
        cwd = tmp_path / "proj"
        cwd.mkdir()

        _run_hook(
            "on-stop.sh", {"session_id": 'ses"sion'}, home, cwd,
        )

        index = home / ".ww" / "analytics" / "index.jsonl"
        assert index.exists()
        record = json.loads(index.read_text().splitlines()[0])
        assert record["session_id"] == 'ses"sion'


class TestHooksParseThePayloadOnce:
    """Each hook started one interpreter per field it wanted.

    on-post-tool.sh ran four — tool, call_id, result, duration — and
    on-pre-tool.sh three, so a single tool call started seven python processes
    (both hooks fire) to read one JSON object. Measured at about 12ms each,
    that is most of what the hook costs, and these run on every tool call.

    Asserted as a count because that is the property: one parse per hook. A
    behavioural timing test would be flaky on a loaded machine.
    """

    def test_each_hook_starts_at_most_one_interpreter(self):
        import re

        counts = {}
        for hook in sorted(HOOKS.glob("on-*.sh")):
            counts[hook.name] = len(
                re.findall(r"python3 -c", hook.read_text(encoding="utf-8"))
            )

        over = {name: n for name, n in counts.items() if n > 1}
        assert not over, (
            f"hooks starting more than one interpreter per invocation: {over}. "
            f"Parse the payload once and read the fields from that."
        )


def _records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_parallel_tool_calls_get_valid_unique_seqs(tmp_path):
    """Claude Code runs tool calls in parallel, and next_seq read and rewrote
    .seq with no lock. A hook that read the file mid-write got no number and
    wrote "seq":, — a line no importer can parse, so the record vanished."""
    home = tmp_path / "home"
    home.mkdir()
    env = {**_home_env(home)}
    procs = []
    for i in range(24):
        hook = "on-pre-tool.sh" if i % 2 else "on-post-tool.sh"
        payload = {"session_id": "par", "tool_name": "Bash", "tool_use_id": f"c{i}",
                   "tool_input": {"command": "ls"}, "tool_response": {"stdout": "x"}}
        p = subprocess.Popen(["bash", str(HOOKS / hook)], stdin=subprocess.PIPE,
                             env=env, cwd=str(tmp_path), text=True)
        p.stdin.write(json.dumps(payload))
        p.stdin.close()
        procs.append(p)
    for p in procs:
        assert p.wait(timeout=60) == 0

    recs = _records(home / ".ww/analytics/sessions/par/tools.jsonl")
    assert len(recs) == 24
    assert sorted(r["seq"] for r in recs) == list(range(1, 25))


def test_tool_id_with_newline_keeps_fields_in_place(tmp_path):
    """Cursor's tool_use_id can hold a newline. The fields came back one per
    line through read -r, so a newline shifted every later field: the args
    landed in duration_ms and the line was invalid."""
    home = tmp_path / "home"
    home.mkdir()
    payload = {"session_id": "nl", "tool_name": "Shell", "tool_use_id": "call_1\nfc_2",
               "tool_input": {"command": "ls"}, "tool_response": "out", "duration_ms": 7}
    sessions = _run_hook("on-pre-tool.sh", payload, home, tmp_path)
    _run_hook("on-post-tool.sh", payload, home, tmp_path)

    before, after = _records(sessions / "nl" / "tools.jsonl")
    assert before["call_id"] == "call_1\nfc_2"
    assert before["args"] == {"command": "ls"}
    assert after["result"] == "out"
    assert after["duration_ms"] == 7


def _live(home: Path, sid: str = "s1") -> dict:
    text = (home / ".ww" / "analytics" / "live" / sid).read_text(encoding="utf-8")
    return dict(line.split("=", 1) for line in text.splitlines())


def _event(event: str, home: Path, sid: str = "s1", tmux: str = "") -> dict:
    """Record one event the way a hook does, without the rest of the hook."""
    env = {**_home_env(home), "SESSION_ID": sid}
    env.pop("TMUX", None)
    if tmux:
        env.update(TMUX=tmux, TMUX_PANE="%999")
    subprocess.run(
        ["bash", "-c", 'source "$0/common.sh"; record_state "$1"', str(HOOKS), event],
        env=env, cwd=str(home), check=True, capture_output=True, timeout=30,
    )
    return _live(home, sid)


def test_codex_live_write_survives_lock_near_deadline(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT", "codex")
    _event("prompt", tmp_path)
    # Simulate a lock released near the cutoff, then deliver any alarm left armed
    # as the lock helper shuts down. No wall-clock race is needed.
    (tmp_path / "sitecustomize.py").write_text("""
import atexit
import fcntl
import signal
import time

flock = fcntl.flock
elapsed = 0.0

def take_lock(fd, flags):
    if flags & fcntl.LOCK_NB and elapsed == 0.0:
        raise BlockingIOError
    flock(fd, flags)
    atexit.register(deliver_pending_alarm)

def deliver_pending_alarm():
    if signal.alarm(0):
        signal.raise_signal(signal.SIGALRM)

def end_contention(delay):
    global elapsed
    elapsed = 1.99

fcntl.flock = take_lock
time.monotonic = lambda: elapsed
time.sleep = end_contention
""")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))

    assert _event("tool-start", tmp_path)["tools"] == "1"


def test_codex_live_lock_times_out_quietly(tmp_path, monkeypatch):
    import fcntl

    monkeypatch.setenv("AGENT", "codex")
    _event("prompt", tmp_path)
    with (tmp_path / ".ww" / "locks" / "live" / "s1").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        proc = subprocess.run(
            ["bash", "-c", 'source "$0/common.sh"; record_state tool-start', str(HOOKS)],
            env={**_home_env(tmp_path), "SESSION_ID": "s1"},
            cwd=tmp_path, capture_output=True, timeout=5,
        )

    assert (proc.returncode, proc.stdout, proc.stderr) == (0, b"", b"")
    assert _live(tmp_path)["tools"] == "0"


def test_the_live_state_follows_the_events(tmp_path):
    """The dashboard shows working, waiting or idle from this record (DSGN-J)."""
    assert _event("start", tmp_path)["state"] == "idle"

    state = _event("prompt", tmp_path)
    assert (state["state"], state["prompts"], state["tools"]) == ("working", "1", "0")
    assert state["turn"] == state["since"] and state["cwd"] == str(tmp_path)

    assert _event("tool-start", tmp_path)["tools"] == "1"
    assert _event("notify", tmp_path)["state"] == "waiting"  # Claude needs the user
    assert _event("tool-end", tmp_path)["state"] == "working"  # the user answered

    # Stop is when the database is brought up to date, so the counts start again.
    state = _event("stop", tmp_path)
    assert (state["state"], state["prompts"], state["tools"]) == ("idle", "0", "0")
    assert _event("notify", tmp_path)["state"] == "idle"  # only a reminder at the prompt
    assert _event("end", tmp_path)["state"] == "ended"
    assert not list((tmp_path / ".ww" / "analytics" / "live").glob(".*")), "a half-written record was left"


def test_the_live_state_keeps_its_start_time_until_the_state_changes(tmp_path):
    _event("prompt", tmp_path)
    record = tmp_path / ".ww" / "analytics" / "live" / "s1"
    record.write_text(record.read_text(encoding="utf-8").replace("since=", "since=100\nwas="), encoding="utf-8")
    assert _event("tool-start", tmp_path)["since"] == "100"
    assert _event("notify", tmp_path)["since"] != "100"


def test_the_live_state_keeps_the_tmux_name_when_the_window_is_closed(tmp_path):
    """SessionEnd runs after the pane has gone, so tmux can no longer say which session it was in."""
    _event("start", tmp_path)
    record = tmp_path / ".ww" / "analytics" / "live" / "s1"
    record.write_text(record.read_text(encoding="utf-8").replace("tmux=", "tmux=main"), encoding="utf-8")
    gone = str(tmp_path / "no-such-socket") + ",1,0"
    assert _event("end", tmp_path, tmux=gone)["tmux"] == "main"
    assert _event("start", tmp_path)["tmux"] == ""  # started again outside tmux


def test_the_hooks_record_the_live_state(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    payload = {"session_id": "s1", "prompt": "hi", "tool_name": "Bash", "tool_use_id": "t1",
               "tool_input": {"command": "ls"}, "cwd": str(tmp_path), "message": "Claude needs your permission"}
    _run_hook("on-user-prompt.sh", payload, home, tmp_path)
    _run_hook("on-pre-tool.sh", payload, home, tmp_path)
    state = _live(home)
    assert (state["state"], state["prompts"], state["tools"]) == ("working", "1", "1")
    assert (state["tool"], state["detail"]) == ("Bash", "")  # a command can hold a secret

    # Alerts are switched off here; the state is recorded all the same.
    proc = subprocess.run(
        ["bash", str(HOOKS / "on-notification.sh")], input=json.dumps(payload), text=True,
        env={**_home_env(home), "WW_NOTIFY": "0"}, cwd=str(tmp_path),
        capture_output=True, timeout=60,
    )
    assert proc.returncode == 0 and proc.stdout == ""
    assert _live(home)["state"] == "waiting"

    _run_hook("on-post-tool.sh", payload, home, tmp_path)
    assert _live(home)["state"] == "working"


def test_the_live_state_says_what_the_session_is_doing(tmp_path):
    """The page shows the last tool of the turn and what the call was for."""
    home = tmp_path / "home"
    home.mkdir()

    def call(tool, **args):
        payload = {"session_id": "s1", "prompt": "hi", "tool_name": tool, "tool_use_id": "t1", "tool_input": args}
        _run_hook("on-pre-tool.sh", payload, home, tmp_path)
        state = _live(home)
        return state["tool"], state["detail"]

    # The description says more than the command, and a record is one line per field.
    assert call("Bash", command="pytest -q", description="Run the\ntests") == ("Bash", "Run the tests")
    assert call("Edit", file_path="/repo/src/live.py", old_string="a") == ("Edit", "live.py")
    assert call("Grep", pattern="x" * 200) == ("Grep", "x" * 80)
    assert call("TaskList") == ("TaskList", "")
    assert call("WebFetch", url="https://example.com/a?token=abc") == ("WebFetch", "https://example.com/a")
    assert call("Bash", command="curl -H 'Authorization: Bearer abc'") == ("Bash", "")

    call("Read", file_path="/repo/a=b.md")
    _run_hook("on-post-tool.sh", {"session_id": "s1", "tool_name": "Read", "tool_use_id": "t1"}, home, tmp_path)
    state = _live(home)
    assert (state["tool"], state["detail"]) == ("Read", "a=b.md")  # kept until the next call

    _run_hook("on-user-prompt.sh", {"session_id": "s1", "prompt": "next"}, home, tmp_path)
    state = _live(home)
    assert (state["tool"], state["detail"]) == ("", "")  # a new turn has called no tool yet


def test_the_live_state_holds_no_text_of_a_command(tmp_path):
    """PRD-I: a command can hold a secret. The file is read whole, after each event of a call that waits for permission."""
    home = tmp_path / "home"
    home.mkdir()
    for tool, args, detail in (
        ("Bash", {"command": "deploy --password hunter2", "description": "Deploy the site"}, "Deploy the site"),
        ("Bash", {"command": "deploy --password hunter2"}, ""),
        ("Monitor", {"command": "deploy --password hunter2", "persistent": True}, ""),
        ("mcp__box__run", {"command": "deploy --password hunter2", "cmd": ["deploy", "hunter2"]}, ""),
    ):
        payload = {"session_id": "s1", "prompt": "hi", "tool_name": tool, "tool_use_id": "t1", "tool_input": args,
                   "tool_response": {"stdout": "deploy: hunter2"}, "message": f"Claude needs your permission to use {tool}"}
        for hook in ("on-user-prompt.sh", "on-pre-tool.sh", "on-notification.sh", "on-post-tool.sh"):
            env = {**_home_env(home), "WW_NOTIFY": "0"}
            subprocess.run(["bash", str(HOOKS / hook)], input=json.dumps(payload), text=True, env=env, cwd=str(tmp_path),
                           check=True, capture_output=True, timeout=60)
            text = (home / ".ww" / "analytics" / "live" / "s1").read_text(encoding="utf-8")
            assert "deploy" not in text and "hunter2" not in text, (tool, hook)
            if hook == "on-notification.sh":
                assert (_live(home)["state"], _live(home)["tool"], _live(home)["detail"]) == ("waiting", tool, detail)


def _ending(reply) -> list[str]:
    """The first two lines question.py prints: the question a reply ends with, if any, and what it ends with."""
    proc = subprocess.run(
        ["python3", str(HOOKS / "question.py")], input=json.dumps({"last_assistant_message": reply}),
        text=True, capture_output=True, timeout=30, check=True,
    )
    lines = proc.stdout.split("\n")
    assert len(lines) == 4 and lines[3] == "", "three lines, whatever the reply holds"
    return lines[:2]


def _question(reply) -> str:
    return _ending(reply)[0]


def test_a_reply_that_asks_to_pick_is_a_question():
    """TST-EY (PRD-DI): it asks the owner to pick among the answers it lists, without a question mark."""
    for picks in ("Which way? A. Keep the cache B. Drop it. Reply with A or B.", "Two ways are open.\n\nA. Keep\nB. Drop\n\nPick one.",
                  "两个方案都写好了，回复 A 或 B。", "你选 1 还是 2"):
        assert _question("Done half.\n\n" + picks), picks
    assert _question("Two ways are open.\n\nA. Keep\nB. Drop\n\nPick one.") == "Pick one. — A. Keep / B. Drop"
    for says in ("I fixed it. Tests pass.", "Answer with care: the reply is done.", "I chose option B."):
        assert _question("Done half.\n\n" + says) == "", says


def test_a_reply_that_ends_with_a_question_gives_the_question():
    """Claude Code calls such a session idle; the page shows it waiting for the user, with the question."""
    assert _question("Both checks passed.\n\nShould I merge\nPR #76 and PR #77?") == "Should I merge PR #76 and PR #77?"
    assert _question("改好了。\n\n要不要我合并 PR #76，然后重启服务？") == "要不要我合并 PR #76，然后重启服务？"
    assert _question("Done.\n\n**Want me to push it?**  \n") == "**Want me to push it?**"
    # The answers to choose from can follow the question as a list: they are shown with it, under their own numbers.
    assert _question("Two ways.\n\nWhich one do you want?\n\n- the fast one\n- the safe one") == (
        "Which one do you want? — the fast one / the safe one")
    assert _question("Which one do you want?\n1. the fast one\n2. the safe one") == (
        "Which one do you want? — 1. the fast one / 2. the safe one")
    listed = _question("Which one?\n" + "\n".join(f"{n}. " + "word " * 10 for n in range(1, 10)))
    assert listed.startswith("Which one? — 1. word") and listed.endswith("…") and len(listed) < 320
    assert _question("Next:\n\n- Merge it?") == "- Merge it?"
    # A long paragraph keeps its end, where the question is, on one line.
    long = _question("word " * 100 + "shall I go on?")
    assert len(long) == 300 and long.startswith("…") and long.endswith("shall I go on?")


def test_a_reply_that_reports_gives_no_question():
    assert _question("Why did it fail? The port was taken.\n\nFixed and verified.") == ""
    assert _question("Done:\n\n- tests pass\n- lint is clean") == ""
    assert _question("") == "" and _question(None) == ""
    proc = subprocess.run(["python3", str(HOOKS / "question.py")], input="not json", text=True, capture_output=True)
    assert (proc.returncode, proc.stdout) == (0, "\n\n\n")


def test_a_reply_that_reports_gives_the_paragraph_it_ends_with():
    """The page shows what Claude said last, so the user sees whether a session needs them."""
    assert _ending("Why did it fail? The port was taken.\n\nFixed and\nverified.") == ["", "Fixed and verified."]
    assert _ending("Done:\n\n- tests pass\n- lint is clean") == ["", "- tests pass - lint is clean"]
    assert _ending("Merged.\n\nShall I deploy it?") == ["Shall I deploy it?"] * 2
    # The user's output style marks a question for the user with ❓, whatever it ends with.
    assert _ending("Merged.\n\n❓ Deploy now, or wait for the review") == ["❓ Deploy now, or wait for the review"] * 2
    assert _ending("Merged.\n\n> ❓ **Deploy now**") == ["> ❓ **Deploy now**"] * 2
    said = _ending("word " * 100 + "and it is done.")[1]
    assert len(said) == 300 and said.startswith("…") and said.endswith("and it is done.")


def _ready(reply) -> str:
    proc = subprocess.run(["python3", str(HOOKS / "question.py")], input=json.dumps({"last_assistant_message": reply}),
                          text=True, capture_output=True, timeout=30, check=True)
    return proc.stdout.split("\n")[2]


def test_a_reply_that_finishes_the_work_says_what_it_is_ready_for():
    """The page shows such a session as ready: what is left is the user's word. The replies are real ones, shortened."""
    # A question about the last step of the work.
    assert _ready("## 🟢 已推到 PR，CI 全绿\n\n要我现在合并 PR #74 到 master 并运行升级吗？") == "merge"
    assert _ready("🟢 整理完成。\n\n要不要我更新分支、跑测试,然后开一个 pull request?") == "pr"
    assert _ready("文档写好了。\n\n❓ 要我把改动提交到 `feat/x` 分支吗（只提交，不推送）？") == "commit"
    assert _ready("Fixed.\n\nWant me to run a code review?") == "review"
    # The question is in the middle of the last paragraph.
    assert _ready("All 🟢.\n\n❓ 要我合并 PR #13 吗？安装会更新三处的 skill。") == "merge"
    # The word alone is not enough: these are questions about the code.
    for other in ("Should I merge these two helper functions into one?", "Should I write the release notes first?",
                  "Should the commit hook run the linter?"):
        assert _ready("🟢 Done.\n\n" + other) == "", other
    # Any other question comes before the end of the work.
    assert _ready("🟢 Research 已完成。\n\n❓ 先做哪个：看板，还是时间线？") == ""
    assert _ready("计划如下。\n\n要我按这个计划改 design 文档吗？不提交、不推送。") == ""
    # With no question, the reply itself says that the work is finished.
    assert _ready("> `[PromptClean]` 合并\n\n## 🟢 已合并并升级完成\n\n还剩一个旧分支。") == "done"
    assert _ready("🎉 全部上线。") == "done"
    assert _ready("## 🟢 四个项目的 spec 已补完,等你 review") == "review"
    for going_on in ("## 🟢 GoPro 已识别，真实导入正在跑", "🔵 已改完,正在写测试。", "🟢 没有删，相机里的内容都还在",
                     "⏳ 还没完成。", "The port was taken.", "", None):
        assert _ready(going_on) == "", going_on


def test_a_statement_that_waits_for_the_user_is_a_question():
    """It has no question mark, and the session stood as idle while it waited. Real replies, shortened."""
    for waits in ("可以的话，关掉那个窗口，回复「**可以，复制全部**」。我就开始复制 497.7G。",
                  "你确认后我就开始。", "这三点没问题的话，回我“确认”，或者告诉我要改哪里。",
                  "要不要做方案 B 由你定。", "⏸️ 仍等你决定 `gold/` 是否用 run1 定稿。", "等你回答的两件事不变：build 号，以及是否重跑。",
                  "还有几件事等你定：\n\n- 名字，我推荐 `a`。\n- 要不要补一项。",
                  "**Next step:** tell me which variant you want, and I'll write the spec."):
        assert _question("做了一半。\n\n" + waits), waits
        assert _ready("做了一半。\n\n" + waits) == "", waits
    for goes_on in ("如果哪一条不对劲，告诉我是哪条。", "随时说一声即可。", "PR #4 已经全绿，不用你做什么。",
                    "只剩两个目录缺失的提示，这是你定的本轮不写。", "两路调研在跑，回来后我汇总给你。",
                    "If the bar is not dark, tell me and I'll look again."):
        assert _question("做了一半。\n\n" + goes_on) == "", goes_on


def test_only_a_question_for_the_last_step_makes_the_work_ready():
    """What stands beside the question, or is merged already, was read as the step asked for. Real replies, shortened."""
    for other in ("❓ 要不要我把英伟达页面也更新到合并后的版本？那里的总报告还没列出 ai-future。",
                  "❓ 要我删掉这两个已合并的分支和它们的工作目录吗？",
                  "❓ GitHub Pages 怎么处理？我建议关掉自动部署，免得每次合并都报失败。",
                  "1. 要不要合并 PR #61？合并后我跑一次升级。\n2. 要不要接着做 G2？它会拦住命令。",
                  "Which one do you want? Also, should I merge the branch?"):
        assert _ready("🟢 Done.\n\n" + other) == "", other
    assert _ready("改好了。\n\n提交前要不要先跑一遍 spec-review？要我提交并推送吗？") == "commit"
    assert _ready("还没提交。\n\n要不要我把那批未提交的研究提交掉？") == "commit"


def test_what_the_work_is_ready_for_is_recorded_until_the_next_turn(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    payload = {"session_id": "s1", "prompt": "yes", "cwd": str(tmp_path), "tool_name": "Bash", "tool_input": {},
               "last_assistant_message": "CI is green.\n\nShall I merge it?"}
    for script in ("on-user-prompt.sh", "on-pre-tool.sh"):
        _run_hook("on-stop.sh", payload, home, tmp_path)
        assert (_live(home)["ready"], _live(home)["question"]) == ("merge", "Shall I merge it?")
        _run_hook(script, payload, home, tmp_path)
        assert _live(home)["ready"] == ""


def test_the_question_is_recorded_at_stop_and_dropped_when_the_user_answers(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    payload = {"session_id": "s1", "prompt": "yes", "cwd": str(tmp_path),
               "last_assistant_message": "All merged.\n\nShall I restart\nthe service = now?"}
    _run_hook("on-user-prompt.sh", payload, home, tmp_path)
    _run_hook("on-stop.sh", payload, home, tmp_path)
    state = _live(home)
    assert (state["state"], state["question"]) == ("idle", "Shall I restart the service = now?")

    # A reminder at the prompt leaves it; the answer removes it.
    env = {**_home_env(home), "WW_NOTIFY": "0"}
    subprocess.run(["bash", str(HOOKS / "on-notification.sh")], input=json.dumps(payload), text=True,
                   env=env, cwd=str(tmp_path), capture_output=True, timeout=60)
    assert _live(home)["question"] == "Shall I restart the service = now?"
    _run_hook("on-user-prompt.sh", payload, home, tmp_path)
    assert _live(home)["question"] == ""

    _run_hook("on-stop.sh", {**payload, "last_assistant_message": "Restarted."}, home, tmp_path)
    assert (_live(home)["state"], _live(home)["question"], _live(home)["reply"]) == ("idle", "", "Restarted.")

    # What Claude said last stays through the next turn, so the page can show it with the user's answer to it.
    _run_hook("on-stop.sh", {**payload, "last_assistant_message": "Why = so?\n\nIt is\ndone = now."}, home, tmp_path)
    assert (_live(home)["question"], _live(home)["reply"]) == ("", "It is done = now.")
    _run_hook("on-user-prompt.sh", payload, home, tmp_path)
    assert _live(home)["reply"] == "It is done = now."


def test_the_live_state_keeps_the_spec_written_last(tmp_path):
    """The page names the feature a session works on by the spec document it wrote last."""
    home = tmp_path / "home"
    home.mkdir()
    spec = "/p/repo/docs/features/shop/features/login"

    def call(tool, path):
        _run_hook("on-pre-tool.sh", {"session_id": "s1", "cwd": str(tmp_path), "tool_name": tool, "tool_use_id": "t",
                                     "tool_input": {"file_path": path}}, home, tmp_path)
        return _live(home)

    assert call("Read", spec + "/prd/login-prd.md")["spec"] == ""  # reading is not working on it
    record = call("Edit", spec + "/design/login-design.md")
    assert record["spec"] == spec and (record["tool"], record["detail"]) == ("Edit", "login-design.md")
    assert call("Write", "/p/repo/src/a.py")["spec"] == spec  # code for it; the feature stays
    assert call("Write", spec + "/raw/notes.md")["spec"] == spec
    _run_hook("on-stop.sh", {"session_id": "s1", "cwd": str(tmp_path), "last_assistant_message": "Done."}, home, tmp_path)
    assert _live(home)["spec"] == spec
    assert call("Write", "/p/repo/docs/features/cart/prd/cart-prd.md")["spec"] == "/p/repo/docs/features/cart"
    assert call("Write", "/p/repo/docs/features/talks/spec/talks-spec.md")["spec"] == "/p/repo/docs/features/talks"


def test_the_live_state_keeps_the_last_prompt(tmp_path):
    """The page shows what the user last asked of each session, on one line."""
    home = tmp_path / "home"
    home.mkdir()
    payload = {"session_id": "s1", "prompt": "Fix the\nlogin = bug" + " please" * 60, "cwd": str(tmp_path),
               "tool_name": "Bash", "tool_use_id": "t1", "tool_input": {"command": "ls"},
               "last_assistant_message": "Fixed."}
    _run_hook("on-user-prompt.sh", payload, home, tmp_path)
    said = _live(home)["prompt"]
    assert said.startswith("Fix the login = bug please") and len(said) == 200

    # It stays through the turn and after it, until the next prompt.
    _run_hook("on-pre-tool.sh", payload, home, tmp_path)
    _run_hook("on-stop.sh", payload, home, tmp_path)
    assert _live(home)["prompt"] == said
    _run_hook("on-user-prompt.sh", {**payload, "prompt": "now the tests"}, home, tmp_path)
    assert _live(home)["prompt"] == "now the tests"

    # Claude Code sends the same event for a message of its own, such as the end of a background task.
    # The session works again; the user's prompt and the count of prompts stay as they were.
    _run_hook("on-stop.sh", payload, home, tmp_path)
    _run_hook("on-user-prompt.sh", {**payload, "prompt": "now the tests"}, home, tmp_path)
    notice = "<task-notification>\n<task-id>b1</task-id>\n</task-notification>"
    _run_hook("on-user-prompt.sh", {**payload, "prompt": notice}, home, tmp_path)
    state = _live(home)
    assert (state["state"], state["prompt"], state["prompts"], state["reply"]) == ("working", "now the tests", "1", "Fixed.")


def test_a_choice_dialog_records_its_question_and_answers(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    dialog = {"questions": [{"question": "Which port should\nthe server use?", "header": "Port", "multiSelect": False,
                             "options": [{"label": "8099", "description": "as now"}, {"label": "8100"}]},
                            {"question": "And the host?", "options": []}]}
    payload = {"session_id": "s1", "tool_name": "AskUserQuestion", "tool_use_id": "t1", "tool_input": dialog}
    _run_hook("on-pre-tool.sh", payload, home, tmp_path)
    state = _live(home)
    assert (state["tool"], state["detail"]) == ("AskUserQuestion", "Which port should the server use? — 1. 8099 / 2. 8100 · And the host?")

    # The answer is what the user said last, and the question what Claude said last.
    _run_hook("on-post-tool.sh", {**payload, "tool_response": {**dialog, "answers": {
        "Which port should\nthe server use?": "8100", "And the host?": "my own = host"}}}, home, tmp_path)
    after = _live(home)
    assert (after["state"], after["reply"], after["prompt"]) == ("working", state["detail"], "8100 · my own = host")
    # No other tool, and no dialog the user left without an answer, changes them.
    _run_hook("on-post-tool.sh", {**payload, "tool_name": "Bash", "tool_response": {"answers": {"a": "b"}}}, home, tmp_path)
    _run_hook("on-post-tool.sh", {**payload, "tool_response": "The user declined."}, home, tmp_path)
    assert _live(home)["prompt"] == "8100 · my own = host"

    _run_hook("on-pre-tool.sh", {**payload, "tool_input": {"questions": "broken"}}, home, tmp_path)
    assert _live(home)["detail"] == ""


# ── our folder under its new name, its old one, and both (walter-worker DSGN-L, TST-AB) ─────────────────────


OLD, NEW = places.OLD_FOLDER, places.FOLDER


def _layout(home: Path, kind: str) -> Path:
    """The home folder of a machine with only the old folder, only the new one, or the new one and its link."""
    folder = home / (OLD if kind == "old" else NEW)
    folder.mkdir(parents=True)
    if kind != "old":
        (folder / places.MARKER).touch()
    if kind == "link":
        (home / OLD).symlink_to(NEW)
    return folder


def _hook(home: Path, hook: str, root: Path = HOOKS, args=(), env=None, **payload) -> str:
    """What a hook prints, with a payload of session s1. It may say nothing on standard error."""
    program = "bash" if hook.endswith(".sh") else sys.executable
    done = subprocess.run([program, str(root / hook), *args], input=json.dumps({"session_id": "s1", **payload}), text=True,
                          capture_output=True, timeout=60, cwd=home,
                          env={"HOME": str(home), "PATH": f"{home}/path:/usr/bin:/bin", **(env or {})})
    assert (done.returncode, done.stderr) == (0, ""), (hook, done)
    return done.stdout


def _a_session(home: Path, kind: str) -> tuple[dict, dict]:
    """What every hook of one session prints, and the files it leaves in our folder: each a name and its text."""
    own = _layout(home, kind)
    repo = home / "project/app"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "CLAUDE.local.md").write_text("<!-- FEATURE:shop START -->\n<!-- FEATURE:shop END -->\n")
    for name, text in {
        "project.yaml": f"projects:\n- name: app\n  local_path: {repo}\n",
        "walter-worker.json": json.dumps({"skills": {"auto_apply": ["guardrail"], "rules_file": "~/order.json"}}),
        "flags.json": '{"skill:switched-off": false}',
        "status/harness-check.json": json.dumps({"ts": time.time(), "time": "today", "checks": [{"name": "hooks", "ok": False}]}),
        "tracker/shop/issues/IMPL-A-pay.md": "# IMPL-A pay\nStatus: open\n",
        "memory/feature-notes/shop.md": "- [lesson] a note of old\n",
        "llm-queue/job.json": "{}",
    }.items():
        (own / name).parent.mkdir(parents=True, exist_ok=True)
        (own / name).write_text(text)
    (home / "order.json").write_text('{"implement": ["spec-write"]}')
    (own / "bin").mkdir()
    (own / "bin/python").write_text(f'#!/bin/sh\nPYTHONPATH="{REPO}/src" exec "{sys.executable}" "$@"\n')
    # The mock says what it was asked; the last command of the session end tells that the work is over.
    (own / "bin/ww").write_text(f'#!/bin/sh\n[ "$1" = memory ] || echo "ran $*"\n[ "$2" != auto ] || touch "{home}/over"\n')
    (home / "path").mkdir()
    (home / "path/notify-send").write_text(f'#!/bin/sh\necho "$*" >> "{home}/alerts"\n')
    for program in (own / "bin/python", own / "bin/ww", home / "path/notify-send"):
        program.chmod(0o755)

    here = {"cwd": str(repo)}
    call = {**here, "tool_use_id": "t1", "transcript_path": "/t.jsonl"}
    said = {
        "start": _hook(home, "on-session-start.sh", **here, source="resume"),
        "prompt": _hook(home, "on-user-prompt.sh", **here, prompt="go on"),
        "correction": _hook(home, "on-correction.py", **here, prompt="you should have asked, that is wrong"),
        "edit": _hook(home, "on-pre-tool.sh", **call, tool_name="Edit", tool_input={"file_path": str(repo / "a.py")}),
        "edited": _hook(home, "on-post-tool.sh", **call, tool_name="Edit", tool_input={}, tool_response="ok"),
        "skill off": _hook(home, "on-pre-tool.sh", **call, tool_name="Skill", tool_input={"skill": "switched-off"}),
        "skill order": _hook(home, "on-pre-tool.sh", **call, tool_name="Skill", tool_input={"skill": "implement"}),
        "ask mode": _hook(home, "on-user-prompt.sh", **here, prompt="/pr-mode ask"),
        "ask": _hook(home, "on-pre-tool.sh", **call, tool_name="Bash", tool_input={"command": "gh pr create"}),
        "mode": _hook(home, "on-user-prompt.sh", **here, prompt="/pr-mode auto"),
        "repo's mode": _hook(home, "on-user-prompt.sh", **here, prompt="/pr-mode ask --repo"),
        "asks no more": _hook(home, "on-pre-tool.sh", **call, tool_name="Bash", tool_input={"command": "gh pr create"}),
        "status line": _hook(home, "status_line.py", args=["cost=2.5"], model={"display_name": "Opus"}),
        "alert": _hook(home, "on-notification.sh", **here, message="Claude waits"),
        "stop": _hook(home, "on-stop.sh", **here, last_assistant_message="Done."),
        "end": _hook(home, "on-session-end.sh", **here, reason="exit", env={"TMPDIR": str(home / "path")}),
    }
    for _ in range(100):
        if (home / "over").exists() and not list((home / "path").glob("*session-end.*")) and (own / "logs/llm-queue.log").exists():
            break
        time.sleep(0.05)
    said["alerts"] = (home / "alerts").read_text()
    said = {k: v.replace(str(own), "OURS").replace(str(home), "HOME") for k, v in said.items()}
    kept = {re.sub(r"correction-[\d-]+", "correction", str(p.relative_to(own))):
            p.read_text(errors="replace").replace(str(own), "OURS").replace(str(home), "HOME")
            for p in own.rglob("*") if p.is_file() and p.name != places.MARKER}
    assert {p.name for p in home.iterdir() if p.name in places.FOLDERS} == ({OLD, NEW} if kind == "link" else {own.name})
    return said, kept


def test_every_hook_reads_and_writes_the_same_data_in_each_layout(tmp_path):
    said, kept = _a_session(tmp_path / "old", "old")
    told = json.loads(said["start"])
    assert "Harness check today failed: hooks." in told["systemMessage"]
    for text in ("ran feature facts shop", "guardrail. Load each one", "Next: IMPL-A pay", "a note of old"):
        assert text in told["hookSpecificOutput"]["additionalContext"], text
    assert "OURS/analytics/traces/correction-" in said["correction"]
    assert "belongs to the feature shop" in said["edit"]
    assert "switched off by the user" in said["skill off"] and "needs spec-write" in said["skill order"]
    assert '"ask"' in said["ask"] and "PR mode: auto (session)" in said["mode"] and said["asks no more"] == ""
    assert "Claude waits" in said["alerts"]
    for name in ("session.yaml", "messages.jsonl", "tools.jsonl", "edits.jsonl", "pr-mode", "process"):
        assert f"analytics/sessions/s1/{name}" in kept
    for name in ("analytics/live/s1", "analytics/status/s1.json", "analytics/notify/s1", "analytics/index.jsonl", "pr-mode.json",
                 "analytics/traces/correction.md", "logs/handoff.log", "logs/summaries.log", "logs/llm-queue.log"):
        assert name in kept

    for kind in ("new", "link"):
        said_here, kept_here = _a_session(tmp_path / kind, kind)
        cut = re.compile(r"correction-[\d-]+")
        assert {k: cut.sub("", v) for k, v in said_here.items()} == {k: cut.sub("", v) for k, v in said.items()}
        assert set(kept_here) == set(kept)


def test_the_first_hook_on_a_new_machine_makes_the_folder_with_its_marker_and_link(tmp_path):
    """The session start writes before a build exists; the other two run without one."""
    for hook, payload in {"on-session-start.sh": {}, "on-correction.py": {"prompt": "you should have asked"}, "status_line.py": {}}.items():
        home = tmp_path / hook
        home.mkdir()
        _hook(home, hook, **payload)
        assert (home / NEW / places.MARKER).is_file() and os.readlink(home / OLD) == NEW, hook
        assert (home / NEW / "analytics").is_dir()


def test_a_hook_that_has_no_build_makes_nothing(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    for hook in ("on-user-prompt.sh", "on-pre-tool.sh", "on-post-tool.sh", "on-stop.sh", "on-notification.sh", "on-session-end.sh"):
        assert _hook(home, hook, tool_name="Edit", prompt="hi") == ""
    assert list(home.iterdir()) == []


def test_a_folder_of_somebody_else_is_left_alone(tmp_path):
    """A ~/.ww without the marker: the old name counts, and no hook speaks of it (`ww check` does)."""
    (tmp_path / NEW).mkdir()
    said = json.loads(_hook(tmp_path, "on-session-start.sh"))
    assert NEW + " " not in json.dumps(said)
    _hook(tmp_path, "status_line.py")
    _hook(tmp_path, "on-correction.py", prompt="you should have asked")
    assert list((tmp_path / NEW).iterdir()) == []
    assert {p.name for p in (tmp_path / OLD / "analytics").iterdir()} >= {"sessions", "status", "traces"}


@pytest.mark.parametrize("kind", ["old", "new", "link"])
def test_with_the_old_install_only_its_own_copies_go_on(tmp_path, kind):
    """They lie in our folder. After a move settings.json still calls them by the old name, which is a link then."""
    own = _layout(tmp_path, kind)
    (own / "old-install-present").touch()
    (own / "bin").mkdir()
    (own / "bin/ww").write_text("#!/bin/sh\n")
    (own / "bin/ww").chmod(0o755)
    _hook(tmp_path, "on-post-tool.sh")
    assert not (own / "analytics").exists(), "the plugin's hook stops"
    shutil.copytree(HOOKS, own / "analytics/hooks", ignore=shutil.ignore_patterns("__pycache__"))
    for n, name in enumerate(p for p in places.FOLDERS if (tmp_path / p).exists()):
        _hook(tmp_path, "on-post-tool.sh", root=tmp_path / name / "analytics/hooks", session_id=f"by-{n}")
        assert (own / f"analytics/sessions/by-{n}/tools.jsonl").is_file(), name


# ---- walter-worker TST-AG: the rules of a project in Codex ----

ROLLOUT = {"transcript_path": "/home/u/.codex/sessions/2026/12/28/rollout-2026-12-28T00-00-00-1.jsonl"}


def _told_at_the_start(home: Path, local: str = "", rules=(), **payload) -> str:
    """What the model is told in a project of the catalog that has these files."""
    if not (home / ".ww").exists():
        _layout(home, "new")
    repo = home / "project/app"
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (home / ".ww/project.yaml").write_text(f"projects:\n- name: app\n  local_path: {repo}\n")
    for name in rules:
        (repo / name).write_text("the rules\n")
    if local:
        (repo / "CLAUDE.local.md").write_text(local)
    said = json.loads(_hook(home, "on-session-start.sh", cwd=str(repo), source="resume", **payload))
    return said["hookSpecificOutput"].get("additionalContext", "")


def test_codex_is_given_the_private_file_and_claude_is_not(tmp_path):
    local = "Answer in French.\n<!-- FEATURE:shop START -->\n<!-- FEATURE:shop END -->\n"
    told = _told_at_the_start(tmp_path, local, ["AGENTS.md", "CLAUDE.md"], **ROLLOUT)
    assert told.index("Answer in French.") < told.index("Feature: shop")
    assert "does not load" not in told
    assert "Answer in French." not in _told_at_the_start(tmp_path, transcript_path="/home/u/.claude/projects/x/s1.jsonl")


def test_a_long_private_file_is_cut_and_says_so(tmp_path):
    told = _told_at_the_start(tmp_path, "x" * 12000 + "THE END", **ROLLOUT)
    assert "THE END" not in told and "characters are missing; read the rest in the file" in told


def test_codex_is_pointed_to_rules_that_only_claude_loads(tmp_path):
    assert "CLAUDE.md, the rules of this project" in _told_at_the_start(tmp_path, rules=["CLAUDE.md"], **ROLLOUT)
    assert "the rules of this project" not in _told_at_the_start(tmp_path)


def test_codex_is_given_the_files_of_the_parent_folders_too(tmp_path):
    """DSGN-R: Claude Code reads them by itself, so every agent gets them."""
    (tmp_path / "CLAUDE.local.md").write_text("of the home folder\n")
    for more in (ROLLOUT, {}):
        told = _told_at_the_start(tmp_path, **more)
        assert "comes from a parent folder" in told and ("of the home folder" in told) is bool(more)


# ---- walter-worker TST-AH: the start of a session of OpenCode ----

def test_opencode_is_given_the_private_file_and_nothing_that_does_not_hold_there(tmp_path):
    (tmp_path / "CLAUDE.local.md").write_text("of the home folder\n")
    local = "Answer in French.\n<!-- FEATURE:shop START -->\n<!-- FEATURE:shop END -->\n"
    told = _told_at_the_start(tmp_path, local, ["CLAUDE.md"], agent="opencode")
    assert told.index("Answer in French.") < told.index("Feature: shop")
    assert "of the home folder" in told and "Codex does not" not in told
    assert "the rules of this project" not in told, "OpenCode reads CLAUDE.md when there is no AGENTS.md"
    assert "ww handoff write shop" in told and "automatic one" not in told
    ours = tmp_path / ".ww/analytics"
    assert not (ours / "live").exists() and not list(ours.glob("sessions/*/*.yaml"))


# ---- analytics-listener TST-AA: the records of a session of Codex ----

def test_a_session_of_codex_is_recorded_as_one(tmp_path):
    home, codex = tmp_path / "home", {"session_id": "c1", **ROLLOUT}
    home.mkdir()
    _run_hook("on-user-prompt.sh", {**codex, "prompt": "go", "turn_id": "t1"}, home, tmp_path)
    folder = _run_hook("on-stop.sh", {"session_id": "c1", "transcript_path": None, "turn_id": "t1"}, home, tmp_path)
    _run_hook("on-stop.sh", {"session_id": "s1", "transcript_path": "/home/u/.claude/projects/rollout-x/s1.jsonl",
                             "tool_input": {"turn_id": "not at the top"}}, home, tmp_path)
    for sid, agent in (("c1", "codex"), ("s1", "claude-code")):
        assert yaml.safe_load((folder / sid / "session.yaml").read_text())["ide"] == agent
        assert _live(home, sid)["agent"] == agent
    index = [json.loads(line) for line in (home / ".ww/analytics/index.jsonl").read_text().splitlines()]
    assert {row["session_id"]: row["ide"] for row in index} == {"c1": "codex", "s1": "claude-code"}


def test_codex_captures_feature_only_on_original_session_start(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    checkouts = [tmp_path / "shop", tmp_path / "checkout"]
    for folder in checkouts:
        folder.mkdir()
        subprocess.run(["git", "init", "-q", str(folder)], check=True)
        (folder / "CLAUDE.local.md").write_text(f"<!-- FEATURE:{folder.name} START -->\n<!-- FEATURE:{folder.name} END -->\n")
    for folder in checkouts:
        payload = {**ROLLOUT, "session_id": folder.name, "cwd": str(folder), "source": "startup"}
        sessions = _run_hook("on-session-start.sh", payload, home, folder)
        marker = sessions / folder.name / "feature-at-start"
        assert marker.read_text() == folder.name
        (folder / "CLAUDE.local.md").write_text("<!-- FEATURE:new-feature START -->\n")
        _run_hook("on-session-start.sh", {**payload, "source": "resume"}, home, folder)
        assert marker.read_text() == folder.name
        _run_hook("on-session-start.sh", {**payload, "session_id": folder.name + "-old", "source": "resume"}, home, folder)
        assert not (sessions / (folder.name + "-old") / marker.name).exists()


def test_codex_waits_for_a_permission_and_is_idle_after_an_interrupt(tmp_path, monkeypatch):
    home, codex = tmp_path / "home", {"session_id": "c1", "turn_id": "t1", **ROLLOUT}
    home.mkdir()
    monkeypatch.setenv("WW_NOTIFY", "off")
    seen = []
    for hook, payload in (("on-user-prompt.sh", {"prompt": "go"}),
                          ("on-notification.sh", {"hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "rm secret"}}),
                          ("on-post-tool.sh", {"tool_name": "Bash", "tool_input": {}, "tool_response": "ok"}),
                          ("on-interrupt.sh", {"hook_event_name": "Interrupt"})):
        _run_hook(hook, {**codex, **payload}, home, tmp_path)
        seen.append(_live(home, "c1"))
    assert [record["state"] for record in seen] == ["working", "waiting", "working", "idle"]
    assert {record["agent"] for record in seen} == {"codex"}
    assert "secret" not in str(seen)


def _entries():
    """hooks.json: the entries of the hand-over, and the older ones, each by its event."""
    new, old = {}, {}
    for event, groups in json.loads((REPO / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"].items():
        for group in groups:
            (new if "on-private-context.sh" in json.dumps(group) else old).setdefault(event, []).append(group)
    return new, old


def test_the_private_context_has_entries_of_its_own():
    """walter-worker TST-AR. The script itself leaves out the helpers that run without the project's rules."""
    new, _ = _entries()
    assert set(new) == {"SessionStart", "SubagentStart"}
    for groups in new.values():
        hooks = [hook for group in groups for hook in group["hooks"]]
        assert [hook["command"].rsplit(" ", 1)[1] for hook in hooks] == ["own", "above"] and len(groups) == 2
        assert all(hook["additionalContextLimit"] == 12000 for hook in hooks)
        assert not any("matcher" in group for group in groups), "every source of a start gets it"


def test_the_older_entries_are_unchanged():
    """walter-worker TST-AR. Codex skips an entry that changed until the user approves it with /hooks, the edit gate too.

    When an entry has to change, write the new sum here and tell the users of Codex in the release.
    """
    _, old = _entries()
    assert hashlib.sha256(json.dumps(old, sort_keys=True).encode()).hexdigest()[:16] == "e18c237530b0c69b"


def test_concurrent_codex_tools_both_reach_live(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setenv("AGENT", "codex")
    _event("prompt", tmp_path)
    # Hold the first replacement until another process can read the old file.
    move = tmp_path / "mv"
    move.write_text("""#!/bin/sh
if mkdir "$HOME/first" 2>/dev/null; then
    sleep 0.3
fi
exec /bin/mv "$@"
""")
    move.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    with ThreadPoolExecutor(2) as pool:
        events = [pool.submit(_event, "tool-start", tmp_path) for _ in range(2)]
        for event in events:
            assert event.result()["agent"] == "codex"
    assert _live(tmp_path)["tools"] == "2"
