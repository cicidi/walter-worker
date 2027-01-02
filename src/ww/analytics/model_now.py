"""The model of the answer in which a session runs a command (walter-worker-swarm PRD-BN, DSGN-AK).

It is read from what the tool itself keeps. Our own database has an answer only when it has ended. Nothing is written.
"""
from __future__ import annotations

import contextlib
import sqlite3
import time
from pathlib import Path

from .. import asks
from ..migrate import claude_dir
from . import codex
from .auto_import import _entry, opencode_db
from .normalize import model_name

#: Claude Code writes the running answer a moment after its command has begun: when we look first and last, in seconds.
SOONEST, LATEST = 1, 10


class Unknown(Exception):
    """The model was not found; the message says why."""


def model_now(tool: str, session: str | None, began: float) -> str:
    """The model that runs the command which began at this time of time.monotonic(). Raises Unknown."""
    if not asks.is_id(session):
        raise Unknown("the id of the session is not known")
    if tool == "claude":
        time.sleep(max(0, began + SOONEST - time.monotonic()))
    while True:
        try:
            return {"claude": _of_claude, "codex": _of_codex, "opencode": _of_opencode}[tool](session)
        except (Unknown, OSError, sqlite3.Error) as exc:
            if tool != "claude" or time.monotonic() >= began + LATEST:
                raise Unknown(str(exc)) from exc
        time.sleep(0.1)


def _backwards(file: Path | None):
    """The entries of a file of lines, the last one first."""
    if not file:
        raise Unknown("the tool has no file of this session")
    for line in reversed(file.read_bytes().split(b"\n")):
        yield _entry(line.decode(errors="replace"))


def _name(model: object) -> str:
    return model_name(model) if isinstance(model, str) and model != "<synthetic>" else ""


def _of_claude(session: str) -> str:
    # Of two files the one written last has the running answer.
    files = (claude_dir(Path.home()) / "projects").glob(f"*/{session}.jsonl")
    for entry in _backwards(max(files, key=lambda file: file.stat().st_mtime, default=None)):
        message = entry.get("message")
        if entry.get("isSidechain") or not isinstance(message, dict):
            continue
        if entry.get("type") == "assistant" and (model := _name(message.get("model"))):
            return model
        if entry.get("type") == "user" and not _is_result(message.get("content")):
            break
    raise Unknown("the file of the session has no answer with a model after the last message of the user")


def _is_result(content: object) -> bool:
    return isinstance(content, list) and bool(content) and all(isinstance(part, dict) and part.get("type") == "tool_result" for part in content)


def _of_codex(session: str) -> str:
    for entry in _backwards(codex.file_of(session)):
        payload = entry.get("payload")
        if entry.get("type") == "turn_context":  # the newest counts alone: one without a model does not take the one before
            if isinstance(payload, dict) and (model := _name(payload.get("model"))):
                return model
            break
    raise Unknown("the file of the session names no model for its newest turn")


def _of_opencode(session: str) -> str:
    with contextlib.closing(sqlite3.connect(f"{opencode_db().absolute().as_uri()}?mode=ro", uri=True)) as db:
        for (data,) in db.execute("SELECT data FROM message WHERE session_id = ? ORDER BY time_created DESC, id DESC", (session,)):
            message = _entry(str(data))
            if message.get("role") == "assistant":  # the newest answer counts alone
                if model := _name(message.get("modelID")):
                    return model
                break
    raise Unknown("OpenCode's database has no answer of this session that names its model")
