"""Starts the tools of `ww ask` and ends them with all that they started (walter-worker-swarm PRD-AN, DSGN-Y)."""
from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import threading
import time
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path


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


@contextlib.contextmanager
def ended_from_outside() -> Iterator[None]:
    """Turns the three signals into Ended. A second one while the call cleans up changes nothing."""
    names = [s for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP) if signal.getsignal(s) != signal.SIG_IGN]

    def end(number, frame):
        for s in names:
            signal.signal(s, signal.SIG_IGN)
        raise Ended

    before = {s: signal.signal(s, end) for s in names}
    try:
        yield
    finally:
        for s, handler in before.items():
            signal.signal(s, handler)


def _started_by(pids: set[int]) -> set[int]:
    """These processes and all that come from them, by the list of processes."""
    said = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True).stdout
    pairs = [(int(pid), int(parent)) for pid, parent in (line.split() for line in said.splitlines())]
    found = set(pids)
    while more := {pid for pid, parent in pairs if parent in found} - found:
        found |= more
    return found


def _signal(pids: set[int], number: int) -> None:
    for pid in pids:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.kill(pid, number)


def end_all_of(pid: int) -> None:
    """End a program and every program it started, also one with a session of its own.

    They are stopped first, so that none can start another between the look at the list and the end.
    """
    found: set[int] = {pid}
    while True:
        _signal(found, signal.SIGSTOP)
        now = _started_by(found)
        if now == found:
            break
        found = now
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(pid, signal.SIGKILL)
    _signal(found, signal.SIGKILL)


class Programs:
    """The running programs of one call."""

    def __init__(self) -> None:
        self._running: set[int] = set()
        self._stopping = False
        self._lock = threading.Lock()

    def run(self, argv: list[str], env: dict[str, str], folder: Path, seconds: float, text: str = "") -> Done:
        """Run a program to its end. Raises OSError when it cannot be started, and Stopped when the call was ended."""
        started = time.monotonic()
        with self._lock:
            if self._stopping:
                raise Stopped
            child = subprocess.Popen(argv, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, start_new_session=True)
            self._running.add(child.pid)
        late = False
        try:
            try:
                out, err = child.communicate(text.encode(), timeout=seconds)
            except subprocess.TimeoutExpired:
                late = True
                end_all_of(child.pid)
                out, err = child.communicate()
            except BaseException:  # a signal, when the program runs in the main thread
                end_all_of(child.pid)
                child.communicate()
                raise
        finally:
            with self._lock:
                self._running.discard(child.pid)
        if self._stopping:
            raise Stopped
        return Done(None if late else child.returncode, out.decode(errors="replace"), err.decode(errors="replace"),
                    round(time.monotonic() - started))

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
            running = list(self._running)
        for pid in running:
            end_all_of(pid)
