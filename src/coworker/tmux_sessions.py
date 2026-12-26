"""The Claude Code sessions of the tmux panes, kept beside each save and offered again after a restore (tmux DSGN-F).

`note` writes which session runs in which pane; `resume` types the command
that resumes it into that pane, without Enter. Both work only for the tmux
server named `default`, because only that one is saved.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import shlex
import socket
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

WAIT_S = 30  # a pane whose shell is still starting is looked at again for this long
AGAIN_S = 1  # and this often
MARK = "@coworker-resume"  # the pane option that holds the session typed there
SHELLS = {"sh", "bash", "zsh", "fish", "dash", "ash", "ksh", "mksh", "csh", "tcsh", "nu", "xonsh", "elvish", "pwsh"}
SESSION_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
TEAMMATE = re.compile(r"\s--parent-session-id[\s=]")  # Claude Code starts a teammate with its lead's session
PANE = "\t".join(("#{pane_id}", "#{window_index}", "#{pane_index}", "#{pane_current_command}", "#{pane_in_mode}",
                  f"#{{{MARK}}}", "#{session_name}", "#{pane_current_path}"))


def notes_dir() -> Path:
    return Path.home() / ".coworker" / "tmux" / "claude"


def log(text: str) -> None:
    path = Path.home() / ".coworker" / "logs" / "tmux.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as out:
        out.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}\n")


def tmux(*args: str) -> str:
    """What a tmux command prints. -u: without a locale the names would lose their letters."""
    return subprocess.run(["tmux", "-u", *args], capture_output=True, encoding="utf-8", errors="replace",
                          timeout=10, check=True).stdout


def _is_saved_server() -> bool:
    return tmux("display-message", "-p", "#{b:socket_path}").strip() == "default"


def _panes() -> dict[tuple, dict]:
    """Every pane by its place: tmux session, window number, pane number."""
    panes = {}
    for line in tmux("list-panes", "-a", "-F", PANE).splitlines():
        row = line.split("\t", 7)
        if len(row) == 8:
            pane, window, number, command, mode, typed, session, folder = row
            panes[session, int(window), int(number)] = {
                "id": pane, "shell": command in SHELLS and mode == "0", "typed": typed, "folder": folder}
    return panes


def _running() -> dict[str, dict] | None:
    """The running Claude Code sessions as the Live page finds them. None when Claude Code cannot be asked."""
    from .dashboard import live
    return live.running(time.time())[0]


def _teammates(entries: list[dict]) -> set[int] | None:
    """The processes of these sessions that are teammates of a team. None when the processes cannot be read."""
    if not entries:
        return set()
    pids = ",".join(str(entry["pid"]) for entry in entries)
    # One -o each: by POSIX all that follows the = is the title of that column.
    listed = subprocess.run(["ps", "-ww", "-o", "pid=", "-o", "args=", "-p", pids],
                            capture_output=True, encoding="utf-8", errors="replace", timeout=10, check=False)
    rows = [line.split(None, 1) for line in listed.stdout.splitlines()]
    return {int(row[0]) for row in rows if len(row) == 2 and TEAMMATE.search(row[1])} if rows else None


def saves_dir() -> Path:
    """The folder of the saves, by tmux-resurrect's own rule (scripts/helpers.sh)."""
    at = tmux("show-options", "-gqv", "@resurrect-dir").strip()
    if at:
        home = str(Path.home())
        return Path(at.replace("$HOME", home).replace("$HOSTNAME", socket.gethostname()).replace("~", home))
    old = Path.home() / ".tmux" / "resurrect"
    data = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return old if old.is_dir() else Path(data) / "tmux" / "resurrect"


def _last_save() -> Path | None:
    last = saves_dir() / "last"
    return last.resolve() if last.exists() else None


def _read(path: Path) -> list[dict]:
    """The entries of a note. None of them when it is missing or broken: the next one is written anew."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return []


def _place(entry: dict) -> tuple:
    return entry["tmux"], entry["window"], entry["pane"]


def note() -> None:
    """Write the sessions of the panes beside the last save, and delete the notes whose save is gone."""
    if not _is_saved_server():
        return
    save = _last_save()
    if not save:
        return
    folder = notes_dir()
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    path = folder / f"{save.stem}.json"
    # The names hold the time of the save, so the last of them is the newest.
    before = _read(path if path.exists() else max(folder.glob("*.json"), default=path))
    entries = _entries(before)
    # Under the new name also when it holds the old entries: a restore reads the note of the last save.
    handle, part = tempfile.mkstemp(dir=folder, prefix=".note.")  # which only the user can read
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump(entries, out, ensure_ascii=False, indent=1)
    os.replace(part, path)
    for old in folder.glob("*.json"):
        if not (save.parent / f"{old.stem}.txt").exists():
            old.unlink()


def _entries(before: list[dict]) -> list[dict]:
    """What to note now. `before` as it is when Claude Code cannot be asked."""
    alive = _running()
    if alive is None:
        return before
    inside = {sid: entry for sid, entry in alive.items() if entry.get("pane")}
    teammates = _teammates(list(inside.values()))
    if teammates is None:
        return before
    panes = _panes()
    places = {pane["id"]: place for place, pane in panes.items()}
    now: dict[tuple, dict] = {}
    # A session can run `claude -p` in its own pane. The one that started first is the pane's.
    for sid, entry in sorted(inside.items(), key=lambda item: item[1].get("startedAt") or 0):
        place = places.get(entry["pane"])
        if place and entry["pid"] not in teammates:
            now.setdefault(place, dict(zip(("tmux", "window", "pane"), place), session=sid, cwd=entry.get("cwd") or ""))
    # Not started again yet after a restore: still offered while its pane is there and no other session took it.
    taken = {places.get(entry["pane"]) for entry in inside.values()}
    for entry in before:
        place = _place(entry)
        if entry["session"] not in alive and place in panes and place not in taken:
            now.setdefault(place, entry)
    return list(now.values())


def command(entry: dict, folder: str) -> str:
    """The line that resumes a noted session from a pane that stands in `folder`."""
    resume = f"claude --resume {entry['session']}"
    if os.path.realpath(folder) == os.path.realpath(entry["cwd"]):
        return resume
    return f"cd {shlex.quote(entry['cwd'])} && {resume}"


def _fault(entry: dict) -> str:
    """Why an entry may never be typed. A line break in a folder's name would press Enter."""
    if not SESSION_ID.fullmatch(entry["session"]):
        return "the id has not the form of a session id"
    if not entry["cwd"].startswith("/") or not entry["cwd"].isprintable():
        return "the folder cannot be typed"
    return ""


def resume(only_list: bool = False, say=print) -> None:
    """Type the resume command of each noted session into its pane, without Enter. `only_list` types nothing."""
    if not _is_saved_server():
        return
    save = _last_save()
    if not save:
        return
    waiting = []
    for entry in _read(notes_dir() / f"{save.stem}.json"):
        fault = _fault(entry)
        if fault:
            log(f"resume: {_name(entry)}: {fault}")
        else:
            waiting.append((entry, ""))
    if not waiting:
        return
    # Two restores at the same moment: the second looks once the first is done, and finds the marks.
    with (notes_dir() / ".resume.lock").open("w") as lock:
        if not only_list:
            fcntl.flock(lock, fcntl.LOCK_EX)
        end = time.monotonic() + WAIT_S
        while True:
            waiting = _round([entry for entry, _ in waiting], only_list, say)
            if only_list or not waiting or time.monotonic() >= end:
                break
            time.sleep(AGAIN_S)
    if not only_list:
        for entry, why in waiting:
            log(f"resume: {_name(entry)}: given up, {why}")


def _name(entry: dict) -> str:
    return f"{entry['tmux']}:{entry['window']}.{entry['pane']} {entry['session']}"


def _round(entries: list[dict], only_list: bool, say) -> list[tuple[dict, str]]:
    """Look at each pane once. Returns the entries to look at again, each with what stood in the way."""
    alive, panes, again = _running(), _panes(), []
    for entry in entries:
        pane = panes.get(_place(entry))
        if alive is None:
            again.append((entry, "Claude Code cannot be asked which sessions run"))
        elif entry["session"] in alive or (pane and pane["typed"] == entry["session"]):
            continue
        elif not pane:
            again.append((entry, "the pane is gone"))
        elif not pane["shell"]:
            again.append((entry, "no shell waits in the pane"))
        else:
            line = command(entry, pane["folder"])
            if not only_list:
                # Marked first: a line that is not typed can be asked for by hand, one typed twice is broken.
                tmux("set-option", "-p", "-t", pane["id"], MARK, entry["session"])
                tmux("send-keys", "-t", pane["id"], "-l", "--", line)
            say(f"{entry['tmux']}:{entry['window']}.{entry['pane']}  {line}")
    return again
