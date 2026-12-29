"""The record of the models that sessions asked with `ww ask` (walter-worker-swarm PRD-BD to PRD-BL, DSGN-AC to DSGN-AH).

A call is one file, <our folder>/analytics/asks/<call id>.json, and holds the lock on <call id>.lock while it lives.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import queue
import re
import secrets
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from . import places
from .ask_run import Ended
from .redact import redact_for_review

# ── why a seat failed; nothing else is kept as a reason (PRD-BH) ────────────

SWITCHED_OFF = "switched off"
NOT_LOGGED_IN = "not logged in"
TOOL_MISSING = "tool missing"
NO_SUCH_MODEL = "no such model"
NOT_READY = "not ready"
TIME_WAS_UP = "time was up"
STOPPED = "stopped"
ANOTHER_MODEL = "another model answered"
NOT_SAVED = "answer not saved"
NO_ANSWER = "no complete answer"

#: The labels of a call and how long each can be.
LABELS = {"role": 40, "team": 40, "about": 200}
#: How long the command waits for the last writing.
LAST_SECOND = 1


def folder() -> Path:
    return places.folder() / "analytics" / "asks"


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id() -> str:
    return f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{secrets.token_hex(3)}"


# ── who called (PRD-BF, DSGN-AD) ────────────────────────────────────────────


def _is_gone(pid: str | None) -> bool:
    try:
        os.kill(int(pid or os.getpid()), 0)
    except ProcessLookupError:
        return True
    except (OSError, ValueError, OverflowError):
        pass
    return False


def caller() -> tuple[str | None, str | None]:
    """The tool and the session that this command runs in. The first tool that left a mark is the caller's."""
    env = os.environ.get
    if env("CODEX_SESSION_ID") or env("CODEX_THREAD_ID") or env("CODEX_TOOL_CALL_ID"):
        agent, session = "codex", env("CODEX_SESSION_ID") or env("CODEX_THREAD_ID")
    elif (env("WW_OPENCODE_SESSION") or env("OPENCODE_PID") or env("OPENCODE") == "1") and not _is_gone(env("OPENCODE_PID")):
        agent, session = "opencode", env("WW_OPENCODE_SESSION")
    else:
        agent, session = "claude-code", None if _is_gone(env("CLAUDE_PID")) else env("CLAUDE_CODE_SESSION_ID")
    return (agent, session) if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", session or "") else (None, None)


# ── the file of a call ──────────────────────────────────────────────────────


def _clean(text: str) -> str:
    """The text without line ends, control characters and what cannot be written."""
    return "".join(c if c.isprintable() else " " for c in text)


def _known(value: object) -> object:
    return None if value == "unknown" else value


def _seat(facts: dict, phrase: str | None, ended: str | None) -> dict:
    """A seat of facts.json as the record has it."""
    state = {None: "running", True: "done", False: "failed"}[facts["ok"]]
    answered = _known(facts["model_answered"])
    return {"seat": _clean(facts["seat"]), "tool": facts["tool"], "provider": _clean(facts["provider"]), "model_asked": _clean(facts["model_asked"]),
            "model_answered": _clean(answered.split()[0]) if answered else None, "level": facts["level_asked"] or None,
            "state": state, "reason": phrase if state == "failed" else None, "ended": None if state == "running" else ended, "found": None,
            "seconds": facts["seconds"], "tokens_in": _known(facts["tokens_in"]), "tokens_out": _known(facts["tokens_out"])}


def _put(file: Path, data: bytes) -> None:
    """Write a file in one step, so that nobody sees half of it. Its draft has a name with a dot."""
    draft = file.with_name(f".{file.name}")
    try:
        with open(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as held:
            held.write(data)
        os.replace(draft, file)
    finally:
        draft.unlink(missing_ok=True)


class Record:
    """The record of one call. Nothing here ends the call or holds it up (PRD-BI).

    A thread of its own does all the work with copies of the state; what goes wrong there is said once, at the end. The
    lock belongs to this object and not to the thread, because the system frees it when its file is closed.
    """

    def __init__(self, call: str, characters: int, started: str, labels: dict[str, str]) -> None:
        self.call, self.characters, self.started, self.labels = call, characters, started, labels
        self._head: dict = {}
        self._lock = None
        self._trouble = ""
        self._cut: list[str] = []
        self._states: queue.SimpleQueue = queue.SimpleQueue()
        self._thread: threading.Thread | None = None
        self._done = threading.Event()

    def write(self, seats: list[dict], ends: dict[str, tuple[str | None, str]]) -> None:
        """Hand over how the seats stand: as facts.json has them, and for each that has ended its phrase and the time."""
        try:
            self._states.put(([dict(seat) for seat in seats], dict(ends)))
            if not self._thread:
                self._start()
        except Exception as exc:  # noqa: BLE001 - the call goes on, whatever happens to its record
            self._trouble = str(exc)

    def finish(self, say: Callable[[str], None]) -> None:
        """Wait for the last writing, for a second at most, and say what went wrong. A signal ends only the waiting."""
        try:
            if self._thread:
                self._states.put(None)
                self._done.wait(LAST_SECOND)  # not join(): a signal in it makes Python 3.12 take the thread for ended
        except Ended:
            pass
        if self._thread and not self._done.is_set():
            self._trouble = "it was still being written at the end of the call"
        for line in [*self._cut, *([f"this call is not recorded: {_clean(self._trouble)}"] if self._trouble else [])]:
            say(line)

    def _start(self) -> None:
        thread = threading.Thread(target=self._work, daemon=True)
        thread.start()
        self._thread = thread

    def _work(self) -> None:
        while state := self._states.get():
            try:
                self._write(*state)
                self._trouble = ""
            except Exception as exc:  # noqa: BLE001
                self._trouble = str(exc) or type(exc).__name__
        if self._lock:
            with contextlib.suppress(OSError):
                self._lock_file.unlink()
        self._done.set()

    @property
    def _lock_file(self) -> Path:
        return folder() / f"{self.call}.lock"

    def _write(self, seats: list[dict], ends: dict) -> None:
        if not self._head:
            self._head = self._first()
        if not self._lock:
            self._lock = self._take_lock()
        record = {**self._head, "seats": [_seat(seat, *ends.get(seat["seat"], (None, None))) for seat in seats]}
        _put(folder() / f"{self.call}.json", (json.dumps(record, indent=1, ensure_ascii=False) + "\n").encode())

    def _first(self) -> dict:
        """What stays the same for the whole call."""
        agent, session = caller()
        labels: dict[str, str | None] = {}
        cut = []
        for name, longest in LABELS.items():
            text = _clean(redact_for_review(self.labels.get(name) or "")[0]).strip()
            if len(text) > longest:
                cut.append(f"--{name} was cut to {longest} characters")
            labels[name] = text[:longest] or None
        self._cut = cut
        return {"call": self.call, "agent": agent, "session": session, **labels, "characters": self.characters, "started": self.started}

    def _take_lock(self):
        """The lock that says that this call lives. Raises OSError when it cannot be had, or when it keeps nobody out."""
        places.mkdir(folder().parent)
        folder().mkdir(mode=0o700, exist_ok=True)
        held = open(os.open(self._lock_file, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600), "wb")
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with open(self._lock_file, "rb") as second, contextlib.suppress(BlockingIOError):
                fcntl.flock(second, fcntl.LOCK_SH | fcntl.LOCK_NB)
                raise OSError("the file system gives the same lock to everybody")
        except BaseException:
            self._lock_file.unlink(missing_ok=True)
            held.close()
            raise
        return held
