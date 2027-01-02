"""Append one hook record to a session's JSONL file.

Usage: record.py <before|after|prompt> <seq_file> <out_file>, payload on stdin.
For `before` it prints three lines, the tool's name, what the call is for, and
the spec folder of the document it writes; for `prompt` the prompt on one line, and for `after` what the user answered in
a choice dialog. The hook puts them in the session's
live state record (common.sh, record_state), which the Sessions page shows.

The hooks used to print one field per line from Python and read them back with
read -r, then splice them into JSON with printf. A field holding a newline
(Cursor's tool_use_id does) shifted every later field, so the line was invalid.
And next_seq read and rewrote .seq with no lock: tool calls run in parallel, so
two hooks took the same number, or one read the file mid-write and wrote
"seq":, which no importer can parse. Here the whole record is built by one
json.dumps, and the number is taken and the line appended under one lock.
fcntl is in the standard library on Linux and macOS; flock(1) is not on macOS.

The key of the stand-in that llm.auth names is taken out of everything first, and
the file is mode 600 (core-cli DSGN-AB): a tool result can hold any file it read.
"""
import fcntl
import json
import os
import re
import stat
import sys
import time
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

# The argument that says most about a call, in the order they are looked for.
# A command or a prompt is not among them: the line is shown on the Sessions
# page for as long as the call runs, and either can hold a secret.
TELLING = ("description", "file_path", "pattern", "skill", "query", "url")
PROMPT_LIMIT = 200  # characters of the user's last prompt the page shows
# A document of a feature's spec, and the tools that write a file. The folder before the document type is
# the feature's (dashboard/spec_progress.py reads the same folders).
SPEC = re.compile(r"^(/.+/docs/features/.+?)/(?:prd|design|impl-plan|test-plan|decision-history|"
                  r"proposal|synthesis|judgment-log|monitoring-plan|verification|spec)/[^/]+\.md$")
WRITERS = ("Edit", "Write", "MultiEdit")
QUESTION_LIMIT = 600  # of a choice dialog: its questions and the answers they offer


REMOVED = "[secret removed]"  # as in ww/settings.py
KEY_LEAST, KEY_FILE_MOST = 16, 4096  # as in ww/settings.py: a shorter text is no key, a bigger file holds none


def known_keys() -> list:
    """The key that llm.auth names: as text, in a file of its own or in a variable. No command is run: that would ask
    a key store at every tool call. Only the standard library: the hook may run with the system's Python."""
    spec = spec_from_file_location("places", Path(__file__).resolve().parents[2] / "places.py")
    places = module_from_spec(spec)
    spec.loader.exec_module(places)
    file = Path(places.env("WW_CONFIG") or places.folder() / "walter-worker.json")
    data = json.loads(file.read_text(encoding="utf-8"))
    llm = data.get("llm") if isinstance(data.get("llm"), dict) else {}
    found = []
    for raw in (data.get("llm.auth"), llm.get("auth")):
        kind, held = next(iter(raw.items())) if isinstance(raw, dict) and len(raw) == 1 else ("text", raw)
        if not isinstance(held, str):
            continue
        if kind == "env":
            held = os.environ.get(held, "")
        elif kind == "path":
            at = Path(os.path.expanduser(held))
            fd = os.open(at if at.is_absolute() else file.parent / at, os.O_RDONLY | os.O_NONBLOCK)
            try:
                held = os.read(fd, KEY_FILE_MOST + 1).decode("utf-8") if stat.S_ISREG(os.fstat(fd).st_mode) else ""
            finally:
                os.close(fd)
        held = held.strip()
        if len(held) >= KEY_LEAST and held != REMOVED:
            found.append(held)
    return found


def cleaned(value, keys):
    """`value` with each key replaced, however deep it stands."""
    if isinstance(value, str):
        for key in keys:
            value = value.replace(key, REMOVED)
        return value
    if isinstance(value, dict):
        return {cleaned(k, keys): cleaned(v, keys) for k, v in value.items()}
    if isinstance(value, list):
        return [cleaned(v, keys) for v in value]
    return value


def purpose(args) -> str:
    """One line that says what a tool call is for, from its arguments."""
    if not isinstance(args, dict):
        return ""
    for key in TELLING:
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            if key == "file_path":
                value = os.path.basename(value)
            elif key == "url":
                value = value.split("?")[0]  # what follows can hold a key or a token
            return " ".join(value.split())[:80]
    return ""


def spec_written(tool, args) -> str:
    """The spec folder of the document a call writes. Nothing for any other call."""
    path = args.get("file_path") if tool in WRITERS and isinstance(args, dict) else None
    found = SPEC.match(path) if isinstance(path, str) else None
    return " ".join(found[1].split()) if found else ""


def asked(args) -> str:
    """The questions of a choice dialog, each with the answers it offers, numbered as the dialog numbers them."""
    questions = args.get("questions") if isinstance(args, dict) else None
    texts = []
    for q in questions if isinstance(questions, list) else []:
        if not isinstance(q, dict) or not isinstance(q.get("question"), str):
            continue
        options = q.get("options") if isinstance(q.get("options"), list) else []
        labels = [o["label"] for o in options if isinstance(o, dict) and isinstance(o.get("label"), str)]
        offered = " / ".join(f"{n}. {label}" for n, label in enumerate(labels, 1))
        texts.append(q["question"] + (" — " + offered if offered else ""))
    return " ".join(" · ".join(texts).split())[:QUESTION_LIMIT]


def answered(response) -> str:
    """What the user answered in a choice dialog, on one line."""
    answers = response.get("answers") if isinstance(response, dict) else None
    given = [a for a in answers.values() if isinstance(a, str)] if isinstance(answers, dict) else []
    return " ".join(" · ".join(given).split())[:PROMPT_LIMIT]


kind, seq_file, out_file = sys.argv[1:4]
try:
    d = json.load(sys.stdin)
except ValueError:
    d = {}
if not isinstance(d, dict):
    d = {}
try:
    d = cleaned(d, known_keys())
except Exception:  # noqa: BLE001 - a settings file or key file that cannot be read stops no tool call
    pass

if kind == "prompt":
    # prompt is a top-level sibling of session_id; there is no data wrapper.
    rec = {"type": "user", "content": d.get("prompt", "")}
elif kind == "before":
    rec = {"phase": "before", "tool": d.get("tool_name", ""), "tool_type": "builtin",
           "call_id": d.get("tool_use_id", ""), "args": d.get("tool_input", {})}
else:
    out = d.get("tool_response")
    out = d.get("tool_output", "") if out is None else out
    # The full output stays in the transcript, which is kept; the record keeps
    # the first 10,000 characters.
    rec = {"phase": "after", "tool": d.get("tool_name", ""), "tool_type": "builtin",
           "call_id": d.get("tool_use_id", ""), "result": str(out)[:10000],
           "duration_ms": d.get("duration_ms", 0)}

with open(seq_file, "a+") as s:
    fcntl.flock(s, fcntl.LOCK_EX)
    s.seek(0)
    try:
        seq = int(s.read().strip() or 0) + 1
    except ValueError:
        seq = 1
    s.seek(0)
    s.truncate()
    s.write(str(seq))
    s.flush()
    line = json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "seq": seq, **rec},
                      ensure_ascii=False)
    with open(os.open(out_file, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as o:
        os.fchmod(o.fileno(), 0o600)  # one that an older version made is mode 664
        o.write(line + "\n")

if kind == "before":
    print(" ".join(str(rec["tool"]).split()))
    # A choice dialog waits for the user, who has to know what it asks.
    print(asked(rec["args"]) if rec["tool"] == "AskUserQuestion" else purpose(rec["args"]))
    print(spec_written(rec["tool"], rec["args"]))
elif kind == "prompt":
    # Claude Code also sends this event for what it puts in itself, such as the
    # notice that a background task has ended. Those start with a tag, and are
    # not what the user asked: nothing is printed for them.
    said = " ".join(str(rec["content"]).split())
    print("" if said.startswith("<") else said[:PROMPT_LIMIT])
elif rec["tool"] == "AskUserQuestion":
    print(answered(d.get("tool_response")))
