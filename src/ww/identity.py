"""For whom a comment on GitHub speaks: role, agent, session and model (walter-worker-swarm DSGN-Q).

All sessions write with one account, so each comment of an agent has this line. It proves nothing, and programs go on
using the hidden marks. What cannot be found is `unknown`. The line is public, so it holds no path and no account.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sqlite3
import time
from contextlib import closing, suppress
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from . import asks, places

ROLES = {"lead": "Issue lead", "worker": "Issue worker", "reviewer": "PR reviewer"}
UNKNOWN = "unknown"
START = time.time()  # of this command, nearly
SETTLE_S, WAIT_S = 0.5, 1.5  # after START: how long an agent may take to write down the call that runs this command
NEAR_S = 5  # a call in the background began this close to START, or it is another one
RUNS_S = 11 * 60  # a helper whose file is older waits for no command: Claude Code stops one after 10 minutes
_OURS = re.compile(r"\b(?:ww|coworker)(?:\.cli)?\s+task\s+(?:claim|done|release|run|whoami|worker)\b")
# A plain name only, because the line is public: a model can also be called by a path or by an address with an account in it.
_NAME = r"[A-Za-z0-9][A-Za-z0-9._-]{0,59}(?::[A-Za-z0-9._-]{1,20})?(?:@\d{8})?(?:\[1m\])?"
_MODEL = re.compile(_NAME)
_MODEL_OF_OPENCODE = re.compile(rf"[A-Za-z0-9][A-Za-z0-9._-]{{0,39}}/{_NAME}")  # with its provider


class Who(NamedTuple):
    agent: str  # "" is a person
    session: str = ""
    model: str = ""
    helper: bool | None = False  # an agent that the session started; None when it can be one


class Member(NamedTuple):
    """The session, or a helper of it: its model and what it runs."""
    model: str = ""
    commands: tuple[str, ...] = ()  # that run, or that began in the background when this command did
    behind: bool = False  # it started something else in the background, which may still run


def line(role: str = "", who: Who | None = None) -> str:
    """The visible line for `who`, or for the caller: a lead when its session has a lead's skill, else a worker. "" for a person.

    A helper never signs as the lead, whose session's id it sees."""
    who = who or current()
    if not who.agent:
        return ""
    if not role or who.helper is not False and role == ROLES["lead"]:
        role = ROLES["lead" if leads(who) else "worker"]
    model = who.model if (_MODEL_OF_OPENCODE if who.agent == "opencode" else _MODEL).fullmatch(who.model) else UNKNOWN
    return f"{role} · {who.agent} · {'subagent of' if who.helper else 'session'} {who.session or UNKNOWN} · model {model}"


def leads(who: Who) -> bool:
    """Whether the session started a lead's skill; on-pre-tool.sh and on-user-prompt.sh note that."""
    return bool(who.session) and not who.helper and os.path.exists(places.folder() / "analytics" / "sessions" / who.session / "lead")


def current() -> Who:
    """The agent that runs this command."""
    agent, sid = asks.marks()
    if agent == "codex" and sid:
        return _codex(sid, os.environ.get("CODEX_THREAD_ID") or sid)
    if agent == "opencode" and sid:
        return _of_family(agent, sid, lambda: _opencode(sid))
    if agent and sid:
        return _of_family("claude", sid, lambda: _claude(sid))
    return Who({"claude-code": "claude"}.get(agent, agent or ""))


def _of_family(agent: str, sid: str, read) -> Who:
    """The session, or the helper of it that runs this command: both see the session's id.

    `read` gives the session and then each helper. When it stays open who of them it is, the session is unknown: a
    helper must not sign as its lead.
    """
    while True:
        family, age = read(), time.time() - START
        ours = [n for n, member in enumerate(family) if any(map(_OURS.search, member.commands))]
        if len(family) == 1 or ours and age >= SETTLE_S or age >= WAIT_S:
            break
        time.sleep(0.05)
    if not family:
        return Who(agent, helper=None)
    session, *helpers = family
    if not ours and (not helpers or session.commands and not any(h.commands or h.behind for h in helpers)):  # a script of the session
        ours = [0]
    return Who(agent, sid, family[ours[0]].model, ours[0] > 0) if len(ours) == 1 else Who(agent, helper=None)


# ── Claude Code ─────────────────────────────────────────────────────────────


def _claude(sid: str) -> list[Member]:
    from .migrate import claude_dir

    try:
        found = sorted((claude_dir(Path.home()) / "projects").glob(f"*/{sid}.jsonl"), key=lambda p: p.stat().st_mtime)
    except OSError:  # it went away meanwhile
        found = []
    return [_member(found[-1]), *map(_helper, found[-1].with_suffix("").glob("subagents/**/*.jsonl"))] if found else []


def _helper(transcript: Path) -> Member:
    try:
        changed = transcript.stat().st_mtime
    except OSError:  # it went away meanwhile
        return Member()
    return _member(transcript, helper=True) if time.time() - changed < RUNS_S else _quiet(transcript, changed)


@functools.cache  # there can be hundreds of them
def _quiet(transcript: Path, _changed: float) -> Member:
    """A helper that wrote nothing for long: no call of it runs, but for one that it left in the background."""
    return Member(behind=_member(transcript, helper=True).behind)


def _began_now(at: object) -> bool:
    try:
        return abs(datetime.fromisoformat(str(at)).timestamp() - START) < NEAR_S
    except ValueError:
        return False


def _member(transcript: Path, helper: bool = False) -> Member:
    """The model of the newest reply, and the commands that run.

    A call ends with its result, or when the agent goes on without one. One in the background has its result as soon as
    it began, and only its time tells whether it is this command. The tool Monitor works like that too.
    """
    from .analytics.auto_import import _entry

    model, reply, running, began, behind = "", None, {}, [], {}
    with suppress(OSError), transcript.open(encoding="utf-8", errors="replace") as lines:
        for text in lines:
            if '"assistant"' not in text and '"tool_result"' not in text:
                continue
            entry = _entry(text)
            message = entry.get("message")
            if not isinstance(message, dict) or entry.get("isSidechain") and not helper:
                continue
            content = message.get("content")
            parts = [p for p in content if isinstance(p, dict)] if isinstance(content, list) else []
            if entry.get("type") == "assistant":
                if message.get("id") != reply:
                    reply, running = message.get("id"), {}
                if message.get("model") != "<synthetic>":  # Claude Code's own words, such as an API error
                    model = str(message.get("model") or "")
            for part in parts:
                name, given = part.get("name"), part.get("input") or {}
                if name in ("Bash", "Monitor"):
                    (behind if name == "Monitor" or given.get("run_in_background") else running)[part.get("id")] = str(given.get("command"))
                elif part.get("type") == "tool_result":
                    running.pop(part.get("tool_use_id"), None)
                    if part.get("tool_use_id") in behind and _began_now(entry.get("timestamp")):
                        began.append(behind.pop(part["tool_use_id"]))
    return Member(model, (*running.values(), *began), bool(behind))


# ── Codex ───────────────────────────────────────────────────────────────────


def _codex(sid: str, thread: str) -> Who:
    """A helper of Codex has a thread and a file of its own, whose first line names the session."""
    from .analytics import codex

    file = codex.file_of(thread) if asks.SESSION.fullmatch(thread) else None
    if not file:
        return Who("codex", sid, "", thread != sid)
    session = codex.session_of(meta) if thread == sid and (meta := codex.about(file)) else sid
    return Who("codex", session or sid, _turn(file), thread != (session or sid))


def _turn(rollout: Path) -> str:
    """The model of the last turn in a session's file."""
    from .analytics.auto_import import _entry

    model = ""
    with suppress(OSError), rollout.open(encoding="utf-8", errors="replace") as lines:
        for text in lines:
            if '"turn_context"' in text and (entry := _entry(text)).get("type") == "turn_context" and isinstance(entry.get("payload"), dict):
                model = str(entry["payload"].get("model") or model)
    return model


def codex_files() -> set[Path]:
    from .analytics import codex

    return set(codex.files())


def started(agent: str, sid: str, mark: str, before: set[Path]) -> Who:
    """A session that `ww task run` started. Without an id it is the one of Codex whose file was not there `before`
    and holds `mark`, which its prompt ends with: others can start in the same folder meanwhile."""
    if agent == "claude":
        family = _claude(sid) if sid else []
        return Who(agent, sid, family[0].model if family else "")
    from .analytics import codex

    if sid:
        return Who(agent, sid, _turn(file) if (file := codex.file_of(sid)) else "")
    try:
        new = [(file, meta["id"]) for file in codex_files() - before if (meta := codex.about(file)) and codex.session_of(meta) == meta["id"]
               and mark in file.read_text(encoding="utf-8", errors="replace")]
    except OSError:  # one went away meanwhile; it is asked again
        new = []
    return Who(agent, new[0][1], _turn(new[0][0])) if len(new) == 1 else Who(agent)


# ── OpenCode ────────────────────────────────────────────────────────────────


def _opencode(sid: str) -> list[Member]:
    path = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "opencode" / "opencode.db"
    family, since = [], (time.time() - RUNS_S) * 1000
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as conn:
            for (one,) in conn.execute("""WITH RECURSIVE kin(id, depth) AS (SELECT id, 0 FROM session WHERE id = ?
                    UNION SELECT s.id, depth + 1 FROM session s JOIN kin ON s.parent_id = kin.id) SELECT id FROM kin ORDER BY depth""", (sid,)).fetchall():
                reply = conn.execute("""SELECT id, json_extract(data, '$.providerID') || '/' || json_extract(data, '$.modelID') FROM message
                    WHERE session_id = ? AND json_extract(data, '$.role') = 'assistant' ORDER BY time_created DESC LIMIT 1""", (one,)).fetchone()
                parts = conn.execute("SELECT data FROM part WHERE message_id = ? AND time_updated > ?", (reply[0], since)) if reply else ()
                family.append(Member(reply and reply[1] or "", tuple(str(p["state"]["input"].get("command")) for (data,) in parts
                                                                     if (p := json.loads(data)).get("tool") == "bash" and p["state"]["status"] == "running")))
    except (sqlite3.Error, ValueError, LookupError, TypeError, AttributeError):  # not installed, or its database is another one by now
        return []
    return family
