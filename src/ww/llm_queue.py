"""Model jobs that wait for Haiku, in ~/.ww/llm-queue/ (DSGN-D).

When Haiku fails and no cloud model may stand in (`cloud_llm` is off), a job
that can be redone later is written here as one JSON file: its kind, the
payload needed to redo it, the failed attempts so far and when it was made.
Three kinds can wait: memory extraction (`capture`), the session summary
(`summary`) and the handoff (`handoff`). A capture also waits here for the
search model, for as long as its download takes (memory/search_model.py), and for the lesson store while another
process has it open. `ww memory train` leaves a session here whose model gave no answer, as a capture without a
transcript: its text is read from the database. Interactive callers (the dashboard
button, `knowledge`) are told the model is not available instead.

`ww llm-queue retry`, which the SessionStart and SessionEnd hooks run in
the background, redoes each job once. A job that fails three retries is
dropped with one log line. When it is the model that does not answer, the run
ends there, and the job is charged with it once a day at most: the hooks run
several times an hour, and three runs during one outage emptied the queue.
A run starts no job after RUN_SECONDS; the others wait for the next one.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Callable
from uuid import uuid4

from . import config, places, settings

MAX_ATTEMPTS = 3
RUN_SECONDS = 300


def queue_dir() -> Path:
    return config.GLOBAL_DIR / "llm-queue"


def _path(kind: str, key: str) -> Path:
    return queue_dir() / f"{kind}-{re.sub(r'[^A-Za-z0-9_.-]', '_', key)}.json"


def _write(path: Path, job: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".job.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False)
    os.replace(tmp, path)


@contextmanager
def _job_updates(folder: Path):
    """Serialize file updates without holding a lock while a model runs."""
    with (folder / ".updates.lock").open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def put(kind: str, key: str, payload: dict) -> Path:
    """Queue a job, preserving the attempts of one already waiting under the same key."""
    path = _path(kind, key)
    places.mkdir(path.parent)
    with _job_updates(path.parent):
        job = {"kind": kind, "payload": payload, "attempts": 0,
               "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        if path.exists():
            if kind != "summary":
                return path
            job = _read(path) or job
        if kind == "summary":
            # A retry that already read this file cannot finish a later request.
            job.update(kind=kind, payload=payload, revision=uuid4().hex)
        _write(path, job)
    return path


def waits(kind: str, key: str) -> bool:
    return _path(kind, key).exists()


def count() -> int:
    """How many jobs wait."""
    folder = queue_dir()
    return sum(1 for _ in folder.glob("*.json")) if folder.is_dir() else 0


def _capture(payload: dict) -> None:
    if not settings.get("memory.capture"):
        return  # switched off while the job waited
    from .memory.capture import capture_session

    result = capture_session(payload["session_id"], payload["transcript_path"], payload.get("cwd") or "",
                             project=payload.get("project") or "")
    if result.error:
        raise result.unavailable or RuntimeError(result.error)


def _summary(payload: dict) -> bool:
    """Return whether the queued summary covers the current input."""
    from .analytics import outcome

    session_id, transcript = payload["session_id"], Path(payload["transcript"])
    try:
        if outcome.due(session_id, transcript):
            outcome.generate(session_id)
            return not outcome.due(session_id, transcript)
    except outcome.Unknown:
        pass  # nothing left to summarise
    return True


def _handoff(payload: dict) -> None:
    from . import handoff
    from .memory.llm import EXHAUSTED, ModelUnavailable

    failed = [line for line in handoff.auto(payload["session"], payload["transcript"]) if ": failed: " in line]
    if failed:
        message = "; ".join(failed)
        raise ModelUnavailable(message) if EXHAUSTED in message else RuntimeError(message)


HANDLERS: dict[str, Callable[[dict], bool | None]] = {"capture": _capture, "summary": _summary, "handoff": _handoff}


def _read(path: Path) -> dict | None:
    """The job in a file, or None when it holds none that can be run."""
    try:
        job = json.loads(path.read_text(encoding="utf-8"))
        job["attempts"] = int(job.get("attempts") or 0)
        return job if job["kind"] in HANDLERS and isinstance(job["payload"], dict) else None
    except FileNotFoundError:
        raise  # done by an earlier run
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def _last_tried(path: Path) -> tuple[int, str]:
    try:
        return path.stat().st_mtime_ns, path.name  # written again after each try
    except OSError:
        return 0, path.name


def retry() -> list[str]:
    """Redo the waiting jobs, each once, the one not tried for longest first, until RUN_SECONDS are over.

    Returns a log line for each done or dropped.

    Costs one directory listing when the queue is empty. A second run while one
    is at work returns at once.
    """
    folder = queue_dir()
    jobs = sorted(folder.glob("*.json"), key=_last_tried) if folder.is_dir() else []
    if not jobs:
        return []
    from .memory.llm import ModelUnavailable
    from .memory.mem0_client import SearchModelMissing, StoreBusy

    lines, busy, end = [], False, time.monotonic() + RUN_SECONDS
    with open(folder / ".lock", "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return []
        for path in jobs:
            if time.monotonic() >= end:
                break
            stamp = time.strftime("%Y-%m-%d %H:%M")
            with _job_updates(folder):
                try:
                    job = _read(path)
                except FileNotFoundError:
                    continue
                if job is None:
                    path.unlink(missing_ok=True)
                    lines.append(f"{stamp} dropped {path.stem}: the job file cannot be read")
                    continue
            if busy and job["kind"] == "capture":
                continue
            failure, complete = None, None
            try:
                complete = HANDLERS[job["kind"]](job["payload"])
            except (SearchModelMissing, StoreBusy) as exc:
                busy = isinstance(exc, StoreBusy)
                continue  # nothing was tried
            except Exception as exc:  # noqa: BLE001 - any failure is one failed attempt
                failure = exc
            away = isinstance(failure, ModelUnavailable)
            with _job_updates(folder):
                if job["kind"] == "summary":
                    try:
                        current = _read(path)
                    except FileNotFoundError:
                        current = None
                    if current is None or current.get("revision") != job.get("revision"):
                        if away:
                            break
                        continue
                if failure is None:
                    if complete is False:
                        _write(path, job)  # input changed without another enqueue
                        continue
                    path.unlink(missing_ok=True)
                    lines.append(f"{stamp} done {path.stem}")
                    continue
                today = _today()
                attempts = job["attempts"] + (0 if away and job.get("away") == today else 1)
                if attempts >= MAX_ATTEMPTS:
                    path.unlink(missing_ok=True)
                    reason = " ".join(str(failure).split())[:300]
                    lines.append(f"{stamp} dropped {path.stem} after {attempts} failed attempts: {reason}")
                else:
                    _write(path, {**job, "attempts": attempts, **({"away": today} if away else {})})
            if away:
                break  # the next job would ask the same model
    return lines
