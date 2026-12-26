"""Model jobs that wait for Haiku, in ~/.coworker/llm-queue/ (DSGN-D).

When Haiku fails and no cloud model may stand in (`cloud_llm` is off), a job
that can be redone later is written here as one JSON file: its kind, the
payload needed to redo it, the failed attempts so far and when it was made.
Three kinds can wait: memory extraction (`capture`), the session summary
(`summary`) and the handoff (`handoff`). A capture also waits here for the
search model, for as long as its download takes (memory/search_model.py). Interactive callers (the dashboard
button, `knowledge`) are told the model is not available instead.

`coworker llm-queue retry`, which the SessionStart and SessionEnd hooks run in
the background, redoes each job once. A job that fails three retries is
dropped with one log line.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Callable

from . import config, settings

MAX_ATTEMPTS = 3


def queue_dir() -> Path:
    return config.GLOBAL_DIR / "llm-queue"


def _path(kind: str, key: str) -> Path:
    return queue_dir() / f"{kind}-{re.sub(r'[^A-Za-z0-9_.-]', '_', key)}.json"


def _write(path: Path, job: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".job.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False)
    os.replace(tmp, path)


def put(kind: str, key: str, payload: dict) -> Path:
    """Queue a job. One already waiting under the same kind and key is kept as it is, attempts and all."""
    path = _path(kind, key)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        _write(path, {"kind": kind, "payload": payload, "attempts": 0,
                      "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    return path


def count() -> int:
    """How many jobs wait."""
    folder = queue_dir()
    return sum(1 for _ in folder.glob("*.json")) if folder.is_dir() else 0


def _capture(payload: dict) -> None:
    if not settings.get("memory.capture"):
        return  # switched off while the job waited
    from .memory.capture import process_session_end
    from .memory.llm import LLMClient
    from .memory.mem0_client import Mem0Client

    result = process_session_end(mem0_client=Mem0Client.from_config(), llm_client=LLMClient(),
                                 session_id=payload["session_id"], transcript_path=payload["transcript_path"],
                                 audit_dir="~/.coworker/memory/", cwd=payload.get("cwd") or "")
    if result.error:
        raise RuntimeError(result.error)


def _summary(payload: dict) -> None:
    from .analytics import outcome

    try:
        if outcome.due(payload["session_id"], Path(payload["transcript"])):
            outcome.generate(payload["session_id"])
    except outcome.Unknown:
        pass  # nothing left to summarise


def _handoff(payload: dict) -> None:
    from . import handoff

    failed = [line for line in handoff.auto(payload["session"], payload["transcript"]) if ": failed: " in line]
    if failed:
        raise RuntimeError("; ".join(failed))


HANDLERS: dict[str, Callable[[dict], None]] = {"capture": _capture, "summary": _summary, "handoff": _handoff}


def retry() -> list[str]:
    """Redo every waiting job once. Returns a log line for each job done or dropped.

    Costs one directory listing when the queue is empty. A second run while one
    is at work returns at once.
    """
    folder = queue_dir()
    jobs = sorted(folder.glob("*.json")) if folder.is_dir() else []
    if not jobs:
        return []
    from .memory.mem0_client import SearchModelMissing

    lines = []
    with open(folder / ".lock", "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return []
        for path in jobs:
            stamp = time.strftime("%Y-%m-%d %H:%M")
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue  # done by an earlier run
            except (OSError, ValueError) as exc:
                job = exc
            if not isinstance(job, dict):
                path.unlink(missing_ok=True)
                lines.append(f"{stamp} dropped {path.stem}: the job file cannot be read")
                continue
            try:
                HANDLERS[job["kind"]](job["payload"])
            except SearchModelMissing:
                continue  # nothing was tried
            except Exception as exc:  # noqa: BLE001 - any failure is one failed attempt
                attempts = int(job.get("attempts", 0)) + 1
                if attempts >= MAX_ATTEMPTS:
                    path.unlink(missing_ok=True)
                    reason = " ".join(str(exc).split())[:300]
                    lines.append(f"{stamp} dropped {path.stem} after {attempts} failed attempts: {reason}")
                else:
                    _write(path, {**job, "attempts": attempts})
            else:
                path.unlink(missing_ok=True)
                lines.append(f"{stamp} done {path.stem}")
    return lines
