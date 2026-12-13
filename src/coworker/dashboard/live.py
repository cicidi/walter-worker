"""Live session states for the Sessions page (analytics-dashboard DSGN-J).

The hook scripts replace one small record per session at every Claude Code
event (analytics/hooks/common.sh, record_state). This module reads those
records and adds the database's totals, so the page can show which sessions
are working right now and how far they have got.

No hook fires when a session's process is killed, so the records are checked
against Claude Code's own list of running sessions (`claude agents --json`).
A session the list no longer holds is closed, and the list's state replaces
the one the events led to.

Two things the list does not say are added. A session whose reply ended with a
question is waiting for the user, though Claude Code calls it idle; so is one
that put a choice before the user, and both give the question. And a
session left open with no event for two days is taken as closed: it is a
window that was forgotten, and it is no longer listed.

The page can also give one answer: to a choice a session has put before the
user, by pressing the key of the answer's number in the session's tmux pane
(`answer`). Nothing else is ever typed into a pane.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from collections import Counter
from pathlib import Path

from . import queries_v2

RECENT_S = 48 * 3600  # a session with no event for this long is no longer listed, running or not
STALE_S = 30 * 60  # the list cannot be asked, and a working or waiting record is silent for this long: unknown
LIST_S = 2  # the list is asked at most this often, however many pages are open
WATCHED_S = 10  # the list was asked this recently: a session that left it closed just now
NEW_S = 5  # a record with an event this recent is believed: the list may not hold a new session yet

PROMPT_CHARS = 200  # of the user's last prompt
OPEN = ("working", "waiting", "idle")
STATUS = {"busy": "working", "waiting": "waiting", "idle": "idle"}  # the list's word, and ours

_list = {"at": 0.0, "before": 0.0, "sessions": None}


def live_dir() -> Path:
    return Path.home() / ".coworker" / "analytics" / "live"


def _read(path: Path) -> dict[str, str]:
    record = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        key, sep, value = line.partition("=")
        if sep:
            record[key] = value
    return record


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _claude() -> str | None:
    """The claude command. The dashboard service's PATH leaves out the folders it is installed to."""
    found = shutil.which("claude")
    if found:
        return found
    for folder in (".local/bin", ".npm-global/bin"):
        path = Path.home() / folder / "claude"
        if path.is_file():
            return str(path)
    return None


def _run(*command: str) -> str:
    """What a command prints. Nothing when it cannot be run."""
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=5,
                              stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _panes() -> dict[int, tuple[str, str]]:
    """Where each tmux pane is and its id, by the id of the process tmux started in it.

    The place is the tmux session's name. When the session has several panes
    the window and pane follow, as tmux itself writes a target: `name:0.1`.
    The id, `%7`, is what tmux takes to send a key to that pane and no other.
    """
    rows = [line.split("\t") for line in _run(
        "tmux", "list-panes", "-a", "-F",
        "#{pane_pid}\t#{session_name}\t#{window_index}.#{pane_index}\t#{pane_id}").splitlines()]
    rows = [row for row in rows if len(row) == 4 and row[0].isdigit()]
    panes = Counter(name for _, name, _, _ in rows)
    return {int(pid): (name if panes[name] == 1 else f"{name}:{at}", pane) for pid, name, at, pane in rows}


def _place(pid, panes: dict[int, tuple[str, str]], parents: dict[int, int]) -> tuple[str, str] | tuple[None, None]:
    """The tmux pane a process runs in: the one tmux started it in, or started a process above it in."""
    for _ in range(20):  # a shell or two lie between the pane and the session
        if pid in panes:
            return panes[pid]
        pid = parents.get(pid)
        if not pid:
            break
    return None, None


def _ask_claude() -> dict[str, dict] | None:
    """The sessions whose process is alive, by id, each with its tmux pane. None when Claude Code cannot be asked."""
    command = _claude()
    if not command:
        return None
    try:
        entries = json.loads(_run(command, "agents", "--json"))
    except ValueError:
        return None
    if not isinstance(entries, list):
        return None
    # A background session that has stopped is listed too; only a live one has a process id.
    alive = {e["sessionId"]: e for e in entries
             if isinstance(e, dict) and e.get("sessionId") and e.get("pid")}
    panes = _panes() if alive else {}
    if panes:
        pairs = [line.split() for line in _run("ps", "-eo", "pid=,ppid=").splitlines()]
        parents = {int(p[0]): int(p[1]) for p in pairs if len(p) == 2 and p[0].isdigit() and p[1].isdigit()}
        for entry in alive.values():
            entry["tmux"], entry["pane"] = _place(entry["pid"], panes, parents)
    return alive


def running(now: float) -> tuple[dict[str, dict] | None, bool]:
    """The running sessions, and whether the list had been asked a moment before this time."""
    if now - _list["at"] >= LIST_S:
        _list.update(before=_list["at"], at=now, sessions=_ask_claude())
    return _list["sessions"], now - _list["before"] <= WATCHED_S


def _close(path: Path, record: dict[str, str], since: int) -> None:
    """Rewrites a record whose session has gone, so the time it closed is kept."""
    record.update(state="ended", since=str(since), tool="", detail="")
    text = "".join(f"{key}={value}\n" for key, value in record.items())
    try:
        mid = path.with_name(f".{path.name}.{os.getpid()}")
        mid.write_text(text, encoding="utf-8")
        mid.replace(path)
    except OSError:
        pass  # shown as closed all the same; the next request tries again


def _choices(record: dict[str, str]) -> list[str] | None:
    """The answers of the choice a record holds, as the hook wrote them."""
    try:
        labels = json.loads(record.get("choices") or "null")
    except ValueError:
        return None
    if isinstance(labels, list) and labels and all(isinstance(label, str) for label in labels):
        return labels
    return None


def answer(sid: str, choice: int, question: str) -> str:
    """Gives one answer of the choice a session waits on. Returns what stopped it, or nothing.

    The key of the answer's number is pressed in the session's pane; in the
    dialog of a single choice that key alone gives the answer. The question
    the user saw must be the one the session still waits on, so a click that
    comes late answers nothing else.
    """
    _list["at"] = 0.0  # ask again: a key must not go to a session that has moved on
    now = time.time()
    session = next((s for s in live_sessions(now)["sessions"] if s["id"] == sid), None)
    pane = ((running(now)[0] or {}).get(sid) or {}).get("pane")
    if not session or not session["choices"] or not pane:
        return "This session is not waiting on a choice."
    if session["question"] != question:
        return "The session has moved on to another question."
    if not 0 <= choice < len(session["choices"]):
        return "The choice has no such answer."
    try:
        sent = subprocess.run(["tmux", "send-keys", "-t", pane, "-l", str(choice + 1)],
                              capture_output=True, timeout=5, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return "tmux could not be run."
    return "" if sent.returncode == 0 else "tmux could not reach the session's pane."


def live_sessions(now: float | None = None) -> dict:
    """Every session that had an event in the last two days: its state and its totals so far.

    A record counts the prompts and tool calls since the last Stop, and the
    database holds everything up to that Stop, so the two are added. Active
    time grows with the turn that is running. A running session no hook has
    written a record for is listed with the state Claude Code gives it, and
    the time it started stands for its last event.
    """
    now = time.time() if now is None else now
    try:
        paths = [p for p in live_dir().iterdir() if not p.name.startswith(".")]
    except OSError:
        paths = []  # no hook has written a record yet
    records, files, silent = {}, {}, set()
    for path in paths:
        try:
            record = _read(path)
        except OSError:
            continue  # replaced or removed while it was being read
        if not record.get("state"):
            continue
        if now - _int(record.get("last")) <= RECENT_S:
            records[path.name], files[path.name] = record, path
        else:
            silent.add(path.name)
    alive, watched = running(now)
    for sid, entry in (alive or {}).items():
        if sid in records or sid in silent:
            continue
        started = _int(entry.get("startedAt")) / 1000  # Claude Code gives it in milliseconds
        if not started or now - started <= RECENT_S:
            records[sid] = {"state": STATUS.get(entry.get("status"), "unknown"), "cwd": entry.get("cwd") or ""}
    totals = queries_v2.session_totals(list(records))
    sessions = []
    for sid, record in records.items():
        state, last = record["state"], _int(record.get("last"))
        since = _int(record.get("since")) or last or None
        entry = (alive or {}).get(sid, {})
        if entry:
            if STATUS.get(entry.get("status"), state) != state:
                state, since = STATUS[entry["status"]], last or None
        elif state not in OPEN or now - last <= NEW_S:
            pass
        elif alive is None:
            if state != "idle" and now - last > STALE_S:
                # No event fires when a process is killed, so a silent record is not trusted.
                state, since = "unknown", last
        else:
            # Closed with no SessionEnd. Seen running a moment ago: it closed now.
            # Otherwise the last event is the latest it is known to have run.
            state, since = "ended", int(now) if watched else last
            _close(files[sid], record, since)
        question = record.get("question") or None
        if state == "idle" and question:
            state = "waiting"  # the reply ended with a question; since is when it was asked
        elif record.get("tool") == "AskUserQuestion":
            question = record.get("detail") or None  # a choice the session has put before the user
        # A key can be pressed only in a pane, and only while the dialog is open.
        choices = _choices(record) if state == "waiting" and question and entry.get("pane") else None
        db = totals.get(sid, {})
        active = db.get("duration_min")
        turn = _int(record.get("turn"))
        if state == "working" and turn:
            active = (active or 0) + (now - turn) / 60
        sessions.append({
            "id": sid,
            "state": state,
            "since": since,
            "last": last,
            # The pane the process is in now; for a closed session, the name its last event recorded.
            "tmux": entry.get("tmux") or record.get("tmux") or None,
            "name": entry.get("name") or None,
            "waiting_for": entry.get("waitingFor") if state == "waiting" else None,
            "question": question if state == "waiting" else None,
            "choices": choices,
            # What Claude said last, for a session that has stopped and asks nothing.
            "reply": (record.get("reply") or None) if state == "idle" else None,
            # The record has the prompt of the turn that runs; the database, the one before the last Stop.
            "prompt": record.get("prompt") or " ".join((db.get("last_prompt") or "").split())[:PROMPT_CHARS] or None,
            "tool": record.get("tool") or None,
            "detail": record.get("detail") or None,
            "project": db.get("project") or Path(record.get("cwd") or "").name or None,
            "prompts": (db.get("prompts") or 0) + _int(record.get("prompts")),
            "tool_count": (db.get("tool_count") or 0) + _int(record.get("tools")),
            "active_min": active,
        })
    return {"now": now, "sessions": sessions}
