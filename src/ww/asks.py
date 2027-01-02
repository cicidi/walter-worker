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
import sqlite3
import stat
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path

from . import places
from .ask_run import Ended
from .redact import redact_for_review
from .settings import Refused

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
BROKEN_OFF = "broken off"

#: The labels of a call and how long each can be.
LABELS = {"role": 40, "team": 40, "about": 200}
#: How long the command waits for the last writing.
LAST_SECOND = 1
#: How long the file of a call is kept, in seconds; the Live page looks back as far (RECENT_S in dashboard/live.py).
KEPT = 48 * 3600
#: The names in the folder: a record, its lock, or a draft of it.
_NAME = re.compile(r"(\.?)([0-9]{8}T[0-9]{6}Z)-[0-9a-f]{6}\.(json|lock)(?:\.\w+)?")
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
#: What a record holds beside texts.
_TIMES, _NUMBERS = ("started", "ended", "found"), ("characters", "seconds", "tokens_in", "tokens_out")
#: The largest number that the database can hold.
LARGEST = 2**63 - 1


def folder() -> Path:
    return places.folder() / "analytics" / "asks"


def now(at: datetime | None = None) -> str:
    return (at or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def marks() -> tuple[str | None, str | None]:
    """The tool that this command runs in, and what it left as the id of its session. The first tool that left a mark is the caller's."""
    env = os.environ.get
    if env("CODEX_SESSION_ID") or env("CODEX_THREAD_ID") or env("CODEX_TOOL_CALL_ID"):
        return "codex", env("CODEX_SESSION_ID") or env("CODEX_THREAD_ID")
    if (env("WW_OPENCODE_SESSION") or env("OPENCODE_PID") or env("OPENCODE") == "1") and not _is_gone(env("OPENCODE_PID")):
        return "opencode", env("WW_OPENCODE_SESSION")
    if (env("CLAUDE_CODE_SESSION_ID") or env("CLAUDECODE")) and not _is_gone(env("CLAUDE_PID")):
        return "claude-code", env("CLAUDE_CODE_SESSION_ID")
    return None, None


def is_id(session: str | None) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", session or ""))


def caller() -> tuple[str | None, str | None]:
    """The tool and the session that this command runs in, or neither."""
    agent, session = marks()
    return (agent, session) if is_id(session) else (None, None)


# ── the file of a call ──────────────────────────────────────────────────────


def plain(text: str) -> str:
    """The text without line ends, control characters and what cannot be written."""
    return "".join(c if c.isprintable() else " " for c in text)


def label(text: str, longest: int | None = None) -> str:
    """A name that somebody gave, for one line of a text: without keys, and cut to its length."""
    return plain(redact_for_review(text)[0]).strip()[:longest].strip()


def _known(value: object) -> object:
    return None if value == "unknown" else value


def _seat(facts: dict, phrase: str | None, ended: str | None) -> dict:
    """A seat of facts.json as the record has it."""
    state = {None: "running", True: "done", False: "failed"}[facts["ok"]]
    answered = _known(facts["model_answered"])
    return {"seat": plain(facts["seat"]), "tool": facts["tool"], "provider": plain(facts["provider"]), "model_asked": plain(facts["model_asked"]),
            "model_answered": plain(answered.split()[0]) if answered else None, "level": facts["level_asked"] or None,
            "state": state, "reason": phrase if state == "failed" else None, "ended": None if state == "running" else ended, "found": None,
            "seconds": facts["seconds"], "tokens_in": _known(facts["tokens_in"]), "tokens_out": _known(facts["tokens_out"])}


def _json(record: dict) -> bytes:
    return (json.dumps(record, indent=1, ensure_ascii=False) + "\n").encode()


def _put(file: Path, data: bytes) -> None:
    """Write a file in one step, so that nobody sees half of it. Its draft has a name with a dot."""
    draft = file.with_name(f".{file.name}.{secrets.token_hex(3)}")
    try:
        with open(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "wb") as held:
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

    def finish(self, say: Callable[[str], None]) -> bool:
        """Wait for the last writing, for a second at most, and say what went wrong. A signal ends only the waiting.

        Whether the call is recorded.
        """
        try:
            if self._thread:
                self._states.put(None)
                self._done.wait(LAST_SECOND)  # not join(): a signal in it makes Python 3.12 take the thread for ended
        except Ended:
            pass
        if self._thread and not self._done.is_set():
            self._trouble = "it was still being written at the end of the call"
        for line in [*self._cut, *([f"this call is not recorded: {plain(self._trouble)}"] if self._trouble else [])]:
            say(line)
        return not self._trouble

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
        _put(folder() / f"{self.call}.json", _json(record))

    def _first(self) -> dict:
        """What stays the same for the whole call."""
        agent, session = caller()
        labels: dict[str, str | None] = {}
        cut = []
        for name, longest in LABELS.items():
            text = label(self.labels.get(name) or "")
            if len(text) > longest:
                cut.append(f"--{name} was cut to {longest} characters")
            labels[name] = text[:longest] or None
        self._cut = cut
        return {"call": self.call, "agent": agent, "session": session, **labels, "characters": self.characters, "started": self.started}

    def _take_lock(self):
        """The lock that says that this call lives. Raises OSError when it cannot be had, or when it keeps nobody out."""
        places.mkdir(folder().parent)
        folder().mkdir(mode=0o700, exist_ok=True)
        folder().chmod(folder().stat().st_mode & 0o700)  # it can be there already, open to others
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


# ── reading the files (DSGN-AE) ─────────────────────────────────────────────


def _is_old(began: str, at: datetime | None = None) -> bool:
    """Whether a call began more than 48 hours ago, by the time in its name. Raises ValueError when that is no time."""
    return ((at or datetime.now(timezone.utc)) - datetime.fromisoformat(began)).total_seconds() > KEPT


def files(at: datetime | None = None) -> Iterator[tuple[Path, str, bool]]:
    """Each file of ours in the folder, its kind (record, lock or draft), and whether its call began more than 48 hours ago."""
    try:
        with os.scandir(folder()) as entries:
            names = sorted(entry.name for entry in entries if entry.is_file(follow_symlinks=False))
    except OSError:
        return
    for name in names:
        if found := _NAME.fullmatch(name):
            try:
                old = _is_old(found[2], at)
            except ValueError:  # no such date: none of ours
                continue
            yield folder() / name, "draft" if found[1] else {"json": "record", "lock": "lock"}[found[3]], old


def _seconds(text: str | None) -> float | None:
    """A time of a record in seconds since 1970. Raises ValueError when it is none."""
    if text is None:
        return None
    if not _TIME.fullmatch(text):
        raise ValueError(text)
    return datetime.fromisoformat(text).timestamp()


def _checked(part: dict, needed: tuple[str, ...]) -> dict:
    """The head or a seat of a record, its texts cleaned. Raises when a value is not of its kind."""
    for name, value in part.items():
        if value is None and name not in needed:
            continue
        if name in _NUMBERS:
            if type(value) is not int or not 0 <= value <= LARGEST:
                raise ValueError(name)
        elif not isinstance(value, str):
            raise ValueError(name)
        elif name in _TIMES:
            _seconds(value)
    return {name: plain(value) if isinstance(value, str) else value for name, value in part.items()}


def _read(file: Path) -> dict | None:
    """The record in a file, or None when it is none."""
    try:
        record = json.loads(file.read_bytes())
        json.dumps(record, ensure_ascii=False).encode()  # nothing in it that cannot be written
        seats = [_checked(seat, ("seat", "state")) for seat in record.pop("seats")]
        head = _checked(record, ("call", "started"))
        good = head["call"] == file.stem and head["started"] and seats and all(seat["seat"] and seat["state"] in ("running", "done", "failed") for seat in seats)
        return {**head, "seats": seats} if good else None
    except (OSError, ValueError, LookupError, TypeError, AttributeError, RecursionError):
        return None


def _open_seats(record: dict) -> list[dict]:
    return [seat for seat in record["seats"] if seat["state"] == "running"]


def _no_lock_file(lock: Path) -> bool:
    """Whether something else than a plain file stands where the lock belongs, such as a folder or a link. The lock file of
    the call is gone then, and nobody can hold its lock there."""
    try:
        return not stat.S_ISREG(os.lstat(lock).st_mode)
    except FileNotFoundError:
        return False


def _lives(file: Path) -> bool:
    """Whether the call of a record still holds its lock. A lock that cannot be looked at counts as held."""
    try:
        if _no_lock_file(file.with_suffix(".lock")):
            return False
        held = os.open(file.with_suffix(".lock"), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)  # it does not wait for a pipe
        try:
            fcntl.flock(held, fcntl.LOCK_SH | fcntl.LOCK_NB)
        finally:
            os.close(held)
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def lives(call: str) -> bool | None:
    """Whether a call still runs; None when it has no record and began less than 48 hours ago, so that nobody can know."""
    file = folder() / f"{call}.json"
    if not (found := _NAME.fullmatch(file.name)) or found[1]:
        return None
    if file.exists():
        return _lives(file)
    try:
        return False if _is_old(found[2]) else None
    except ValueError:
        return None


def answered(call: str) -> dict[str, str]:
    """The model that answered, by seat, as the record of a call has it: its file, or after 48 hours the table. Writes nothing."""
    from .analytics.db import _default_db_path

    if not _NAME.fullmatch(f"{call}.json"):
        return {}
    if record := _read(folder() / f"{call}.json"):
        return {seat["seat"]: seat["model_answered"] for seat in record["seats"] if seat.get("model_answered")}
    try:
        with contextlib.closing(sqlite3.connect(f"{_default_db_path().absolute().as_uri()}?mode=ro", uri=True)) as conn:
            return dict(conn.execute("SELECT seat, model_answered FROM asks WHERE call = ? AND model_answered IS NOT NULL", (call,)).fetchall())
    except sqlite3.Error:
        return {}


def look_at(file: Path) -> dict | None:
    """The record as it is to be shown: the open seats of a call that is gone are broken off. Writes nothing."""
    record = _read(file)
    if record and _open_seats(record) and not _lives(file):
        record = _read(file) or record  # the call may have written its end in the meantime
        for seat in _open_seats(record):
            seat |= {"state": "failed", "reason": BROKEN_OFF}
    return record


_kept: dict[Path, tuple[tuple, dict | None]] = {}  # the records read last, each with the marks its file had then
_found: dict[tuple[str, str], float] = {}  # when a broken-off seat that no import has closed yet was first seen so


def _read_once(file: Path) -> dict | None:
    """The record in a file, read again only when the file is another one."""
    try:
        stat = file.stat()
    except OSError:
        return None
    marks = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
    if _kept.get(file, ((), None))[0] != marks:
        _kept[file] = marks, _read(file)
    return _kept[file][1]


def on_cards(at: float) -> dict[str, list[dict]]:
    """For each session the seats it asked in the last 48 hours, in the order they stand on its card: running, failed, done, the newest call first."""
    cards: dict[str, list[dict]] = {}
    here = [file for file, kind, old in files(datetime.fromtimestamp(at, timezone.utc)) if kind == "record" and not old]
    for file in reversed(here):
        record = _read_once(file)
        gone = bool(record) and bool(_open_seats(record)) and not _lives(file)
        if gone:
            record = _read_once(file)  # the call may have written its end in the meantime
        if not record or not record.get("session"):
            continue
        for seat in record["seats"]:
            state, reason = seat["state"], seat.get("reason")
            started, ended, found = (_seconds(text) for text in (record["started"], seat.get("ended"), seat.get("found")))
            if gone and state == "running":
                state, reason, found = "failed", BROKEN_OFF, _found.setdefault((record["call"], seat["seat"]), at)
            cards.setdefault(record["session"], []).append({
                "call": record["call"], "seat": seat["seat"], "tool": seat.get("tool") or "", "model": seat.get("model_asked") or "",
                "role": record.get("role") or "", "reason": reason or "", "state": state, "started": started, "ended": ended, "found": found, "seconds": seat.get("seconds")})
    for file in set(_kept) - set(here):
        _kept.pop(file, None)
    calls = {file.stem for file in here}
    for key in [key for key in _found if key[0] not in calls]:
        _found.pop(key, None)
    order = ("running", "failed", "done")
    return {session: sorted(seats, key=lambda seat: order.index(seat["state"])) for session, seats in cards.items()}


#: How many lines a folded card and an open one have for asked models, and how long a folded one tells of a seat that has ended, in seconds.
OWN, OWN_OPEN, HOUR = 3, 12, 3600


def card(seats: list[dict], state: str, at: float) -> dict:
    """What the card of a session in this state says of the seats it asked, folded and open: those with a line of their own,
    and the last line, which counts the others (PRD-BG). Only that goes to the page, because a session can have thousands."""
    def said(counted: list[dict], own: list[dict]) -> dict:
        alone, rest = {seat["state"] for seat in own}, Counter(seat["state"] for seat in counted)
        rest.subtract(seat["state"] for seat in own)
        numbers = [f"{rest[name]} {'more ' if name in alone else ''}{name}" for name in ("running", "failed", "done") if rest[name]]
        return {"own": [{name: seat[name] for name in ("tool", "model", "role", "state", "reason", "started", "seconds")} for seat in own],
                "last": "asked models: " + ", ".join(numbers) if numbers else ""}

    fresh = [seat for seat in seats if seat["state"] == "running" or at - (seat["found"] or seat["ended"] or seat["started"]) <= HOUR]
    return {"folded": said(fresh, [] if state == "waiting" else [seat for seat in fresh if seat["state"] != "done"][:OWN]), "open": said(seats, seats[:OWN_OPEN])}


def look() -> list[dict]:
    """The records of the last 48 hours, the newest first."""
    found = [look_at(file) for file, kind, old in files() if kind == "record" and not old]
    return [record for record in reversed(found) if record]


# ── the import (PRD-BJ, DSGN-AF) ────────────────────────────────────────────


def _close(file: Path, found: str) -> dict | None:
    """Write down that a call was broken off, when nobody holds its lock. The record as the file then has it."""
    lock = file.with_suffix(".lock")
    if _no_lock_file(lock):  # nothing to hold, and nothing is opened through a link
        return _broken_off(file, found)
    with open(os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), "rb") as held:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:  # somebody looks at it just now, or closes it too
            return _read(file)
        record = _broken_off(file, found)
        lock.unlink(missing_ok=True)
    return record


def _broken_off(file: Path, found: str) -> dict | None:
    record = _read(file)
    if record and _open_seats(record):
        for seat in _open_seats(record):
            seat |= {"state": "failed", "reason": BROKEN_OFF, "found": found}
        _put(file, _json(record))
    return record


def _store(conn: sqlite3.Connection, record: dict) -> None:
    """One row for each seat. A row that has ended stays as it is, and what was noted of an answer stays always."""
    head = {name: record.get(name) for name in ("call", "agent", "session", *LABELS, "characters", "started")}
    for seat in record["seats"]:
        row = {**head, **{name: seat.get(name) for name in ("seat", "tool", "provider", "model_asked", "model_answered", "level", "state", "reason",
                                                            "ended", "found", "seconds", "tokens_in", "tokens_out")}}
        conn.execute(f"INSERT INTO asks ({', '.join(row)}) VALUES ({', '.join(f':{name}' for name in row)}) ON CONFLICT (call, seat) DO UPDATE SET "
                     + ", ".join(f"{name} = excluded.{name}" for name in row) + " WHERE asks.state = 'running'", row)


def take_in(conn: sqlite3.Connection, at: datetime | None = None) -> None:
    """Bring the record files into the table `asks`, close what was broken off, and remove what is older than 48 hours."""
    for file, kind, old in files(at):
        with contextlib.suppress(OSError):  # a file that cannot be removed holds up no other
            if kind != "record":
                if old and not (kind == "lock" and file.with_suffix(".json").exists()):
                    file.unlink(missing_ok=True)
                continue
            record = _read(file)
            if record and _open_seats(record) and not _lives(file):
                with contextlib.suppress(OSError):
                    record = _close(file, now(at))
            if record:
                _store(conn, record)
                conn.commit()
            if old and not (record and _open_seats(record)):
                file.unlink(missing_ok=True)
                file.with_suffix(".lock").unlink(missing_ok=True)
    for (call,) in conn.execute("SELECT DISTINCT call FROM asks WHERE state = 'running'").fetchall():
        if not (folder() / f"{call}.json").exists():
            conn.execute("UPDATE asks SET state = 'failed', reason = ?, found = ? WHERE call = ? AND state = 'running'", (BROKEN_OFF, now(at), call))
    conn.commit()


# ── what the two commands do (PRD-BK, PRD-BL, DSGN-AH) ──────────────────────


def rows(conn: sqlite3.Connection, session: str = "") -> list[dict]:
    """The asked seats of a session, or all of them, the newest call first. `session` is an id or its first 8 characters or more. Raises Refused."""
    if session:
        known = [row[0] for row in conn.execute("SELECT id FROM (SELECT id FROM sessions UNION SELECT session FROM asks) WHERE SUBSTR(id, 1, ?) = ?",
                                                (len(session), session))]
        if len(session) < 8 or not known or len(known) > 1 and session not in known:
            raise Refused(f"{len(known)} sessions have an id that starts with {session!r}. Give the whole id, or enough of its start, 8 characters at least.")
        session = session if session in known else known[0]
    found = conn.execute("SELECT * FROM asks WHERE ? = '' OR session = ? ORDER BY started DESC, call DESC, rowid", (session, session))
    return [{**row, "chosen": None if row["chosen"] is None else bool(row["chosen"])} for row in map(dict, found)]


def note(conn: sqlite3.Connection, call: str, seat: str, points: int | None = None, accepted: int | None = None, chosen: bool | None = None,
         keep: bool = False) -> None:
    """Add to a seat what came of its answer. What is None stays as it was, and with `keep` also what is stored already.
    Raises Refused, and then nothing is stored."""
    given = {name: value for name, value in (("points", points), ("accepted", accepted), ("chosen", chosen)) if value is not None}
    row = conn.execute("SELECT * FROM asks WHERE call = ? AND seat = ?", (call, seat)).fetchone()
    if not given:
        raise Refused("nothing is given to add")
    if not row:
        raise Refused(f"no call {call} with a seat {seat} is known")
    if row["state"] != "done" and row["reason"] != BROKEN_OFF:
        raise Refused(f"{seat} has no answer: it " + ("still runs" if row["state"] == "running" else f"failed, {row['reason']}"))
    points, accepted = given.get("points", row["points"]), given.get("accepted", row["accepted"])
    if min(points or 0, accepted or 0) < 0:
        raise Refused("a number of points is never negative")
    if max(points or 0, accepted or 0) > LARGEST:
        raise Refused("a number of points that large cannot be stored")
    if points is not None and accepted is not None and accepted > points:
        raise Refused(f"{accepted} points accepted are more than the {points} raised")
    if keep:  # in the write itself, so that a value stored meanwhile by another command stays too
        for name, value in given.items():
            conn.execute(f"UPDATE asks SET {name} = ? WHERE call = ? AND seat = ? AND {name} IS NULL", (value, call, seat))
    else:
        conn.execute(f"UPDATE asks SET {', '.join(f'{name} = :{name}' for name in given)} WHERE call = :call AND seat = :seat", {**given, "call": call, "seat": seat})
    conn.commit()
