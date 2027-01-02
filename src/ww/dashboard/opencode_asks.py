"""What a waiting session of OpenCode asks, and how an answer from its card reaches it (web dashboard DSGN-EJ, DSGN-EK).

The plugin in OpenCode opens a socket, its door, and its state record names it. `read` asks there which permissions are
open and turns the first one into the form of `answers`: the question, the answers, all that "Allow once" lets through,
and a mark of it. `send` passes "once" or "reject" on, with the id of the request that was shown. The screen is not read
and no key is pressed.

A request is shown only when it is known what it lets through. Every other one gives the reason and is answered in the
terminal. The content can hold a secret: it is kept nowhere, and `answers.for_another_machine` takes it out.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import stat
import struct
import time

from .. import places
from . import answers

FORM = 1  # of the lines the door takes; door.ts of the plugin has the same
WAIT_S = 1  # for what is open, from the first moment on
REPLY_S = 10  # for the word that an answer was taken; same as WORK in door.ts, which closes the door then
SOCKET = re.compile(r"(\d+)-[0-9a-f]{12}\.sock")
MOST_ROWS, MOST_CHARS = 3_000, 200_000  # of a request that is shown here
MANY_ROWS = 30  # from here on the card says how many rows there are

QUESTION = "a question is answered in its window"
NOT_YET = "its plugin has opened no way for answers. Was OpenCode started before walter-worker was updated?"
NO_PANE = "its pane is in a tmux server that is not seen from here"
NO_DOOR = "the way for answers is not that of its OpenCode"
SILENT = "its plugin does not answer"
OTHER_FORM = "its plugin is of another version of walter-worker. Start OpenCode again"
NO_CALL = "it is not known which call asks"
UNKNOWN = "this kind of request is not shown here"
NEW_FIELD = "it holds a field that is not known here"
OTHER_COMMAND = "its command is not that of the call"
OVERWRITES = "it puts a file where one stands, and does not show what is lost"
HIDDEN = "it holds a sign that cannot be shown as it is"
TOO_LONG = "it is too long to be shown here"
TWICE = "it changes one file more than once"

REQUEST = {"id", "sessionID", "permission", "patterns", "metadata", "always", "tool"}
# What `metadata` holds, by the tool of the call and the name of the request.
KNOWN = {
    ("write", "edit"): {"filepath", "diff"},
    ("edit", "edit"): {"filepath", "diff"},
    ("apply_patch", "edit"): {"filepath", "diff", "files"},
    ("bash", "bash"): {"command"},
    ("bash", "external_directory"): {"command", "directories", "patterns"},
}
BASH = {"command", "description", "workdir", "timeout"}
ENTRY = {"filePath", "relativePath", "type", "patch", "additions", "deletions", "movePath"}
WORDS = {"add": "add", "update": "change", "delete": "delete", "move": "move"}
SURROGATE = re.compile(r"[\ud800-\udfff]")  # half a sign: it cannot even be sent to the page


class InTerminal(Exception):
    """Why a request is answered in the terminal."""


def read(sid: str, entry: dict, question: str | None) -> dict | None:
    """What a waiting session asks; None when nothing is open any more. `question` is one of the agent, or none for a permission."""
    if question:
        return _flagged(QUESTION, question)
    try:
        asked = _door(entry, {"ask": "open", "session": sid}).get("open")
        if not isinstance(asked, list) or not all(isinstance(one, dict) and isinstance(one.get("request"), dict) for one in asked):
            raise InTerminal(OTHER_FORM)
        return _shown(asked) if asked else None
    except InTerminal as why:
        return _flagged(str(why))


def send(sid: str, entry: dict, ask: dict, key: str | None, text: str | None) -> str:
    """Gives one answer to the request that was shown. Returns what went wrong, or nothing."""
    if ask["flag"]:
        return f"This is answered in its terminal: {ask['flag']}."
    if text is not None:
        return "A permission of OpenCode takes no typed answer here."
    reply = {"1": "once", "2": "reject"}.get(key)
    if not reply:
        return "The question has no such answer."
    try:
        said = _door(entry, {"reply": reply, "session": sid, "request": ask["request"]}, REPLY_S)
    except InTerminal as why:
        return f"It is not known whether the answer was taken: {why}. Look in its window." if str(why) == SILENT else f"Nothing was sent: {why}."
    return "" if said.get("done") is True else f"Nothing was sent: {OTHER_FORM}."


def _flagged(why: str, question: str | None = None) -> dict:
    """What takes no answer from here, with the reason."""
    kind, question = ("text", question) if question else ("permission", "OpenCode asks for a permission")
    return {"kind": kind, "question": question, "answers": [], "free": None, "command": None, "flag": why,
            "mark": answers.mark(kind, question, [], why)}


# ---- the request ---------------------------------------------------------------------------------

def _shown(asked: list[dict]) -> dict:
    first, *others = asked
    request = first["request"]
    what, text = _content(first)
    if answers.UNSEEN.search(re.sub(r"[\n\t]", "", text)) or SURROGATE.search(text):
        raise InTerminal(HIDDEN)
    rows = text.count("\n") + 1
    if rows > MOST_ROWS or len(text) > MOST_CHARS:
        raise InTerminal(TOO_LONG)
    who = "OpenCode"
    if first.get("subagent") is not None:
        name = str(first["subagent"])[:40]
        who = "The subagent" + (f" {name}" if name and not answers.UNSEEN.search(name) and not SURROGATE.search(name) else "")
    question = f"{who} asks to {what}" + (f" · {rows} rows" if rows > MANY_ROWS else "") + (f" · {len(others)} more after it" if others else "")
    # OpenCode rejects the others of the same session with it. A subagent is a session of its own.
    along = sum(one["request"].get("sessionID") == request.get("sessionID") for one in others)
    reject = (f"Reject, with {along} more request{'s' * (along > 1)} of this session; its turn ends" if along else "Reject; its turn ends")
    found = [{"key": key, "label": label, "hint": "", "recommended": False} for key, label in (("1", "Allow once"), ("2", reject))]
    seen = json.dumps([question, reject, first, text], sort_keys=True)
    return {"kind": "permission", "question": question, "answers": found, "free": None, "command": text, "flag": None,
            "mark": hashlib.sha256(seen.encode()).hexdigest()[:16], "request": request["id"],
            "tool": first.get("tool"), "detail": first.get("detail")}


def _content(one: dict) -> tuple[str, str]:
    """What a request lets through: in a few words, and all of it."""
    request, tool = one["request"], one.get("tool")
    if set(request) - REQUEST or not isinstance(request.get("id"), str):
        raise InTerminal(NEW_FIELD)
    if not tool:
        raise InTerminal(NO_CALL)
    about, name = request.get("metadata"), request.get("permission")
    if (tool, name) not in KNOWN:
        raise InTerminal(UNKNOWN)
    if not isinstance(about, dict) or set(about) != KNOWN[tool, name]:
        raise InTerminal(NEW_FIELD)
    if tool == "bash":
        return _command(about, one.get("args"))
    if tool == "apply_patch":
        return _patch(about["files"], request.get("patterns"))
    path = _path(about["filepath"])
    _, real = _link(path)
    text = path + (f"\n  through a link: {real}" if real else "") + f"\n\n{_text(about['diff'])}"
    return ("write a file" if tool == "write" else "change a file"), text


def _command(about: dict, args) -> tuple[str, str]:
    if not isinstance(args, dict):
        raise InTerminal(NO_CALL)
    if set(args) - BASH:
        raise InTerminal(NEW_FIELD)
    command = _text(about["command"])
    if args.get("command") != command:
        raise InTerminal(OTHER_COMMAND)
    # The folders stand above the command, and the question says so: a command can hold such a line itself.
    above = []
    if args.get("workdir"):
        above.append(f"folder: {_line(args['workdir'])}")
    for folder in _list(about.get("directories", [])):
        above.append(f"outside the project: {_line(folder)}")
    if not above:
        return "run a command", command
    lines = "line names a folder" if len(above) == 1 else f"{len(above)} lines name folders"
    return f"run a command; the first {lines}", "\n".join([*above, "", command])


def _link(path: str, delete: bool = False) -> tuple[str, str | None]:
    """The name a file is known by (folded, as a disk that ignores case does), and the real path when a link leads elsewhere.

    A deleted link itself goes: what is behind it is not touched."""
    if delete and os.path.islink(path):
        return os.path.normpath(path).casefold(), None
    real = os.path.realpath(path)
    key = os.path.normpath(real).casefold()
    return key, real if real != os.path.normpath(path) else None


def _patch(files, patterns) -> tuple[str, str]:
    if not files or len(_list(files)) != len(_list(patterns)):
        raise InTerminal(NEW_FIELD)
    parts, seen = [], set()
    for file in files:
        if not isinstance(file, dict) or set(file) - ENTRY or file.get("type") not in WORDS or ("movePath" in file) != (file["type"] == "move"):
            raise InTerminal(NEW_FIELD)
        path = _path(file.get("filePath"))
        to = _path(file["movePath"]) if "movePath" in file else None
        key, real = _link(path, delete=file["type"] == "delete")
        moved, moved_real = _link(to) if to else (None, None)
        for name in (key, moved):
            if name:
                if name in seen:
                    raise InTerminal(TWICE)
                seen.add(name)
        if os.path.lexists(to or path) and file["type"] in ("add", "move"):
            raise InTerminal(OVERWRITES)
        part = f"{WORDS[file['type']]} {path}"
        if to:
            part += f"\n  to {to}" + (f"\n  through a link: {moved_real}" if moved_real else "")
        if real:
            part += f"\n  through a link: {real}"
        parts.append(part + f"\n\n{_text(file.get('patch'))}")
    return f"change {len(files)} file{'s' * (len(files) > 1)}", "\n".join(parts)


def _text(value) -> str:
    if not isinstance(value, str):
        raise InTerminal(NEW_FIELD)
    return value


def _line(value) -> str:
    if answers.UNSEEN.search(_text(value)):
        raise InTerminal(HIDDEN)
    return value


def _path(value) -> str:
    value = _line(value)
    if not os.path.isabs(value):
        raise InTerminal(NEW_FIELD)
    return value


def _list(value) -> list:
    if not isinstance(value, list):
        raise InTerminal(NEW_FIELD)
    return value


# ---- the door ------------------------------------------------------------------------------------

def _own(path, is_kind) -> bool:
    """Whether a path is the user's own and closed to everybody else, and no link."""
    is_ = os.lstat(path)
    return is_kind(is_.st_mode) and is_.st_uid == os.getuid() and not is_.st_mode & 0o077


def _door(entry: dict, line: dict, wait: float = WAIT_S) -> dict:
    """What the door of the recorded process says to one line."""
    name, pid = entry.get("door") or "", entry.get("pid")
    found = SOCKET.fullmatch(name)
    if not found:  # the plugin wrote why there is none
        raise InTerminal(NOT_YET if not name or answers.UNSEEN.search(name) or name.endswith(".sock") else name[:200])
    if not entry.get("pane"):
        raise InTerminal(NO_PANE)
    folder = places.folder() / "opencode"
    until = time.monotonic() + wait
    said = b""
    try:
        if int(found[1]) != pid or not _own(folder, stat.S_ISDIR) or not _own(folder / name, stat.S_ISSOCK):
            raise InTerminal(NO_DOOR)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as door:
            door.settimeout(wait)
            door.connect(str(folder / name))
            if hasattr(socket, "SO_PEERCRED"):  # Linux tells which process listens there
                if struct.unpack("3i", door.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0] != pid:
                    raise InTerminal(NO_DOOR)
            door.sendall(json.dumps({"form": FORM, **line}).encode() + b"\n")
            while not said.endswith(b"\n"):
                door.settimeout(max(0.001, until - time.monotonic()))
                part = door.recv(1 << 20)
                if not part:
                    break
                said += part
    except OSError:
        raise InTerminal(SILENT) from None
    try:
        reply = json.loads(said)
    except ValueError:
        raise InTerminal(SILENT) from None
    if not isinstance(reply, dict) or reply.get("form") != FORM:
        raise InTerminal(OTHER_FORM)
    if "refused" in reply:
        raise InTerminal(str(reply["refused"])[:200])
    return reply
