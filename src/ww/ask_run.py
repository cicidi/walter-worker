"""Starts the tools of `ww ask` and ends them with all that they started (walter-worker-swarm PRD-AN, DSGN-Y)."""
from __future__ import annotations

import contextlib
import os
import secrets
import signal
import subprocess
import tempfile
import threading
import time
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from .ask_places import SYSTEM_PATH

#: Every program gets this variable with a value of its own; what it starts inherits it, and is found by it.
MARK = "WW_ASK_RUN"


class Ended(BaseException):
    """The call was ended from outside: Ctrl-C, the signal TERM, or a closed terminal."""


class Stopped(Exception):
    """A program was ended because the call was ended from outside."""


@dataclass
class Done:
    code: int | None  # None: its time was up
    out: str
    err: str
    seconds: int


class _held:
    now = came = False


@contextlib.contextmanager
def held_back() -> Iterator[None]:
    """A signal that comes in here raises Ended at the end, not in between. Signals reach only the main thread."""
    if threading.current_thread() is not threading.main_thread() or _held.now:
        yield
        return
    _held.now = True
    try:
        yield
    finally:
        _held.now = False
        if _held.came:
            _held.came = False
            raise Ended


@contextlib.contextmanager
def ended_from_outside() -> Iterator[None]:
    """Turns the three signals into Ended. A second one while the call cleans up changes nothing."""
    names = [s for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP) if signal.getsignal(s) != signal.SIG_IGN]

    def end(number, frame):
        for s in names:
            signal.signal(s, signal.SIG_IGN)
        if _held.now:
            _held.came = True
        else:
            raise Ended

    _held.now = _held.came = False
    before = {s: signal.signal(s, end) for s in names}
    try:
        yield
    finally:
        for s, handler in before.items():
            signal.signal(s, handler)


def _has_mark(pid: int, mark: str) -> bool:
    try:
        return f"{MARK}={mark}".encode() in Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
    except OSError:  # another user's, or gone; and macOS has no such files
        return False


def _started_by(pid: int, mark: str) -> set[int]:
    """What there is of a program and of all that it started, also when it has ended itself.

    They are known by their group, by their mark, and as children of one of these.
    """
    # The system's own `ps`: another one on the caller's PATH would run with what the caller may do.
    said = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,pgid="], capture_output=True, text=True, env={"PATH": os.pathsep.join(SYSTEM_PATH)}).stdout
    rows = [tuple(map(int, line.split())) for line in said.splitlines()]
    found = {p for p, _, group in rows if pid in (p, group) or _has_mark(p, mark)}
    while more := {p for p, parent, _ in rows if parent in found} - found:
        found |= more
    return found


def _signal(pids: set[int], number: int) -> None:
    for pid in pids:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, number)


def end_all_of(pid: int, mark: str) -> None:
    """End a program and every program it started, also one with a session of its own.

    They are stopped first, so that none can start another between the look at the list and the end.
    """
    found: set[int] = set()
    while (now := _started_by(pid, mark)) - found:
        found |= now
        _signal(found, signal.SIGSTOP)
    _signal(found, signal.SIGKILL)


class Programs:
    """The running programs of one call."""

    def __init__(self) -> None:
        self._running: dict[int, str] = {}  # the number of a program and its mark
        self._stopping = False
        self._lock = threading.Lock()

    def run(self, argv: list[str], env: dict[str, str], folder: Path, seconds: float, text: str = "") -> Done:
        """Run a program to its end, and end what it leaves behind.

        Raises OSError when it cannot be started, and Stopped when the call was ended. Its input and output are files
        without a name: a pipe would stay open as long as anything that it started holds it.
        """
        started, mark = time.monotonic(), secrets.token_hex(8)
        child, late = None, False
        with tempfile.TemporaryFile(dir=folder) as given, tempfile.TemporaryFile(dir=folder) as out, tempfile.TemporaryFile(dir=folder) as err:
            given.write(text.encode())
            given.seek(0)
            try:
                with held_back(), self._lock:
                    if self._stopping:
                        raise Stopped
                    child = subprocess.Popen(argv, cwd=folder, env={**env, MARK: mark}, stdin=given, stdout=out, stderr=err, start_new_session=True)
                    self._running[child.pid] = mark
                try:
                    child.wait(seconds)
                except subprocess.TimeoutExpired:
                    late = True
                took = round(time.monotonic() - started)
            finally:
                if child:
                    with held_back():
                        end_all_of(child.pid, mark)
                        child.wait()
                        with self._lock:
                            del self._running[child.pid]
            if self._stopping:
                raise Stopped
            said = []
            for file in (out, err):
                file.seek(0)
                said.append(file.read().decode(errors="replace"))
        return Done(None if late else child.returncode, *said, took)

    def results(self, pool: ThreadPoolExecutor, futures: list[Future]) -> list:
        """The results in their order. When the call is ended from outside, every program is ended before the threads are left."""
        try:
            return [future.result() for future in futures]
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            self.stop()
            raise

    def stop(self) -> None:
        """End every running program, and let none start any more."""
        with self._lock:
            self._stopping = True
            running = list(self._running.items())
        for pid, mark in running:
            end_all_of(pid, mark)
