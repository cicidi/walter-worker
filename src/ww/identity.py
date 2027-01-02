"""For whom a comment on GitHub speaks: role, agent, session and model (walter-worker-swarm DSGN-Q).

All sessions write with one account, so each comment of an agent has this line. It proves nothing, and programs go on
using the hidden marks. What cannot be found is `unknown`. The line is public, so it holds no path and no account.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from contextlib import closing, suppress
from pathlib import Path
from typing import NamedTuple

from . import asks, places

ROLES = {"lead": "Issue lead", "worker": "Issue worker", "reviewer": "PR reviewer"}
UNKNOWN = "unknown"
WAIT_S = 1.0  # for an agent to write down the call that runs this command
RUNS_S = 11 * 60  # a helper's file that is older holds no running command: Claude Code stops one after 10 minutes
_OURS = re.compile(r"\b(?:ww|coworker)\b")
_MODEL = re.compile(r"(?!arn:)[A-Za-z0-9][\w.:@\[\]-]*(?:/[A-Za-z0-9][\w.:@\[\]-]*){0,3}")


class Who(NamedTuple):
    agent: str  # "" is a person
    session: str = ""
    model: str = ""
    helper: bool = False  # an agent that the session started


def line(role: str = "", who: Who | None = None) -> str:
    """The visible line for `who`, or for the caller: a lead when its session has a lead's skill, else a worker. "" for a person.

    A helper never signs as the lead, whose session's id it sees."""
    who = who or current()
    if not who.agent:
        return ""
    if not role or who.helper and role == ROLES["lead"]:
        role = ROLES["lead" if leads(who) else "worker"]
    model = who.model if len(who.model) <= 100 and _MODEL.fullmatch(who.model) else UNKNOWN
    return f"{role} · {who.agent} · {'subagent of' if who.helper else 'session'} {who.session or UNKNOWN} · model {model}"


def leads(who: Who) -> bool:
    """Whether the session started a lead's skill; on-pre-tool.sh and on-user-prompt.sh note that."""
    return bool(who.session) and not who.helper and (places.folder() / "analytics" / "sessions" / who.session / "lead").exists()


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

    `read` gives the model and the running commands of the session and then of each helper. When it stays open who of
    them it is, the session is unknown.
    """
    end = time.monotonic() + WAIT_S
    while True:
        family = read()
        ours = [n for n, (_, commands) in enumerate(family) if any(map(_OURS.search, commands))]
        if ours or len(family) < 2 or time.monotonic() > end:
            break
        time.sleep(0.05)
    if not family:
        return Who(agent, sid)
    if not ours and not any(commands for _, commands in family[1:]):
        ours = [0]
    return Who(agent, sid, family[ours[0]][0], ours[0] > 0) if len(ours) == 1 else Who(agent)


# ── Claude Code ─────────────────────────────────────────────────────────────


def _claude(sid: str) -> list[tuple[str, list[str]]]:
    from .migrate import claude_dir

    try:
        found = sorted((claude_dir(Path.home()) / "projects").glob(f"*/{sid}.jsonl"), key=lambda p: p.stat().st_mtime)
        helpers = [p for p in found[-1].with_suffix("").glob("subagents/**/*.jsonl") if time.time() - p.stat().st_mtime < RUNS_S]
    except (OSError, IndexError):  # one went away meanwhile, or there is none
        return []
    return [_reply(found[-1]), *(_reply(p, helper=True) for p in helpers)]


def _reply(transcript: Path, helper: bool = False) -> tuple[str, list[str]]:
    """The model of the newest reply, and the commands of that reply that still run."""
    from .analytics.auto_import import _entry

    model, reply, running = "", None, {}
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
                running.update({p.get("id"): str((p.get("input") or {}).get("command")) for p in parts if p.get("name") == "Bash"})
            for part in parts:
                if part.get("type") == "tool_result":
                    running.pop(part.get("tool_use_id"), None)
    return model, list(running.values())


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


def started(agent: str, sid: str, folder: Path, before: set[Path]) -> Who:
    """A session that `ww task run` started in `folder`. Without an id it is the one file of Codex that was not there
    `before`; of two new ones nobody can say which it is."""
    if agent == "claude":
        family = _claude(sid) if sid else []
        return Who(agent, sid, family[0][0] if family else "")
    from .analytics import codex

    if sid:
        return Who(agent, sid, _turn(file) if (file := codex.file_of(sid)) else "")
    new = [(file, meta["id"]) for file in codex_files() - before if (meta := codex.about(file)) and codex.session_of(meta) == meta["id"]
           and meta.get("cwd") == str(folder)]
    return Who(agent, new[0][1], _turn(new[0][0])) if len(new) == 1 else Who(agent)


# ── OpenCode ────────────────────────────────────────────────────────────────


def _opencode(sid: str) -> list[tuple[str, list[str]]]:
    path = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "opencode" / "opencode.db"
    family, since = [], (time.time() - RUNS_S) * 1000
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as conn:
            for (one,) in conn.execute("""WITH RECURSIVE kin(id, depth) AS (SELECT id, 0 FROM session WHERE id = ?
                    UNION SELECT s.id, depth + 1 FROM session s JOIN kin ON s.parent_id = kin.id) SELECT id FROM kin ORDER BY depth""", (sid,)).fetchall():
                reply = conn.execute("""SELECT id, json_extract(data, '$.providerID') || '/' || json_extract(data, '$.modelID') FROM message
                    WHERE session_id = ? AND json_extract(data, '$.role') = 'assistant' ORDER BY time_created DESC LIMIT 1""", (one,)).fetchone()
                parts = conn.execute("SELECT data FROM part WHERE message_id = ? AND time_updated > ?", (reply[0], since)) if reply else ()
                family.append((reply and reply[1] or "", [str(p["state"]["input"].get("command")) for (data,) in parts
                                                          if (p := json.loads(data)).get("tool") == "bash" and p["state"]["status"] == "running"]))
    except (sqlite3.Error, ValueError, LookupError, TypeError, AttributeError):  # not installed, or its database is another one by now
        return []
    return family
