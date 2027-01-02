"""What the lead of a feature reads when it starts, and the commands that open sessions (walter-worker-swarm design).

The brief (DSGN-B) is of one checkout: the feature it works on, where that
stands, and the sessions of the last days, the newest first (DSGN-C). `start_argv`, `enter_command` and `reopen_command` describe a
program to run, and none runs it. Everything here reads, but for `tell`, which
types one line into a running session's pane (DSGN-K).
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import project_files
from .cli_tmux import literal, session_name

DAYS = 10  # the window of the brief (ARD-J)
TODO_LINES = 3  # unticked lines of a checkout's todo shown in the brief
TABLE_ROWS = 40  # sessions listed in the Markdown brief; --json has them all
OPENED_S = 300  # so long a session of Claude Code that was opened counts as one that may run, when its start hook has written nothing
CONTAINER = "-worktrees"  # <repo>-worktrees holds the checkouts of <repo>
FEATURE_MARK = re.compile(r"<!--\s*FEATURE:(\S+)\s+START\s*-->")
OWN_MARK = re.compile(r"<!--\s*WW-FEATURE:(\S+)\s+START\s*-->")  # not written any more; counts first
TRACKER_LINE = re.compile(r"^Tracker issue:\s*(\S+)", re.M)
SWITCHES = {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1", "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"}
NEEDED = ("prd", "design", "impl-plan", "test-plan")  # the documents a lead cuts its tasks and checks from
OPEN_QUESTIONS = re.compile(r"^#{1,6} +(?:\d+\.? +)?\**Open Questions[\s*]*$", re.I)
NEXT = re.compile(r"(?m)^- (?:下一步|next)[^:：\n]*[:：](.*(?:\n(?!- |<!--|## ).*)*)", re.I)  # of a handoff
COMMAND_SIGNS = "/!#&@"  # what Claude Code takes, or took in some version, for a command, a shell line, a note or an address
LEAVES = ("exit", "quit", ":q", ":q!", ":wq", ":wq!")  # words that end a session when they are the whole message
PASTED = re.compile(r"\[Pastedtext#\d+(?:\+\d+lines?)?\]")  # how Claude Code shows a long pasted text, without its spaces


def _git(folder: str | Path, *args: str) -> str:
    try:
        done = subprocess.run(["git", "-c", "safe.bareRepository=explicit", "-C", str(folder), *args],
                              capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout if done.returncode == 0 else ""


def checkouts(folder: str | Path) -> list[dict]:
    """The checkouts of the repository `folder` is in: path, branch, and whether git marks it locked."""
    found, one = [], {}
    for line in _git(folder, "worktree", "list", "--porcelain").splitlines() + [""]:
        key, _, value = line.partition(" ")
        if key == "worktree":
            one = {"path": value, "branch": "", "locked": False}
        elif key == "branch":
            one["branch"] = value.removeprefix("refs/heads/")
        elif key == "locked":
            one["locked"] = True
        elif not line and one:
            found.append(one)
            one = {}
    return found


def checkouts_folder(local_path: str) -> Path | None:
    """A project's folder of checkouts: the folder that holds its path in the catalog, when it is a `<repo>-worktrees` (DSGN-D)."""
    parent = Path(local_path).expanduser().parent
    return parent if parent.name.endswith(CONTAINER) else None


def led_project(folder: str | Path, catalog: list[dict]) -> str:
    """The project whose folder of checkouts `folder` is, "" for any other folder."""
    at = Path(folder).resolve()
    if not at.name.endswith(CONTAINER):
        return ""
    return next((e["name"] for e in catalog if (held := checkouts_folder(e["local_path"])) and held.resolve() == at), "")


def project_at(folder: str | Path, catalog: list[dict]) -> str:
    """The project a folder belongs to: by its path, by the repository it is a checkout of, or by the folder of checkouts it is in."""
    at = Path(folder).resolve()
    paths = {e["name"]: Path(e["local_path"]).expanduser().resolve() for e in catalog}
    holding = [name for name, path in paths.items() if at.is_relative_to(path)]
    if holding:
        return max(holding, key=lambda name: len(paths[name].parts))
    repo = {Path(c["path"]).resolve() for c in checkouts(at)}
    return (next((name for name, path in paths.items() if path in repo), "")
            or next((name for up in (at, *at.parents) if (name := led_project(up, catalog))), ""))


def feature_of(checkout: str | Path) -> dict:
    """The feature a checkout works on and its main tracker issue, from the block in its private file."""
    said = [_feature_in(text) for _, text in project_files.feature_texts(checkout)] or [{"feature": "", "tracker_issue": ""}]
    # The old file can name the issue when the new one does not: both name the same feature.
    issue = next((one["tracker_issue"] for one in said if one["tracker_issue"]), "") if said[0]["feature"] else said[0]["tracker_issue"]
    return {**said[0], "tracker_issue": issue}


def _feature_in(text: str) -> dict:
    names = OWN_MARK.findall(text) or FEATURE_MARK.findall(text)
    # Only inside the chosen block: another block can name an issue of its own.
    if len(names) == 1:
        word = "WW-FEATURE" if OWN_MARK.search(text) else "(?:FEATURE|INITIATIVE)"
        text = re.split(rf"<!--\s*{word}:{re.escape(names[0])}\s+START\s*-->", text, maxsplit=1)[-1]
        text = re.split(rf"<!--\s*{word}:{re.escape(names[0])}\s+END\s*-->", text, maxsplit=1)[0]
    issue = TRACKER_LINE.search(text)
    return {"feature": names[0] if len(names) == 1 else "", "tracker_issue": issue.group(1) if issue else ""}


def open_todos(checkout: str | Path) -> list[str]:
    """The unticked lines of a checkout's docs/state/todo.md."""
    try:
        lines = (Path(checkout) / "docs" / "state" / "todo.md").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [line.strip()[5:].strip() for line in lines if line.strip().startswith("- [ ]")]


def live_now() -> list[dict]:
    """The Live page's sessions, each that runs in tmux with the id of its pane, such as %12 (DSGN-K)."""
    from .dashboard import live

    sessions = live.live_sessions()["sessions"]
    alive = live.running(time.time())[0] or {}
    return [{**s, "pane": (alive.get(s["id"]) or {}).get("pane")} for s in sessions]


def recent_sessions(conn: sqlite3.Connection, days: int | None = DAYS, now: datetime | None = None) -> list[dict]:
    """Sessions by their last activity, the newest first (DSGN-C). `days` None lists them all.

    The importer stores the time of a session's last message in `closed_at`;
    a session with no message has only the time it started.
    """
    keys = ("id", "name", "project", "cwd", "model", "feature", "team", "agent_name", "lead_session", "created_at", "last")
    sql = ("SELECT id, name, project, cwd, model, feature, team, agent_name, lead_session, created_at, "
           "COALESCE(NULLIF(closed_at, ''), created_at) AS last FROM sessions")
    args: tuple = ()
    if days is not None:
        since = (now or datetime.now(timezone.utc)) - timedelta(days=days)
        sql, args = sql + " WHERE last >= ?", (since.strftime("%Y-%m-%dT%H:%M:%S"),)
    return [dict(zip(keys, row)) for row in conn.execute(sql + " ORDER BY last DESC, id", args)]


def _stamp(seconds: object, now: datetime) -> str:
    """A Live record's time of last event as the database writes times; `now` when the record has none."""
    at = datetime.fromtimestamp(seconds, timezone.utc) if isinstance(seconds, (int, float)) and seconds else now
    return at.strftime("%Y-%m-%dT%H:%M:%S")


def brief(conn: sqlite3.Connection, live: list[dict], root: str | Path,
          days: int | None = DAYS, now: datetime | None = None) -> dict:
    """The brief of the checkout `root` and its one feature as data. `live` is the Live page's sessions."""
    from . import handoff

    now = now or datetime.now(timezone.utc)
    root = _checkout(root)
    checkout = next((c for c in checkouts(root) if c["path"] == root), {"path": root, "branch": "", "locked": False})
    checkout.update(feature_of(root), todos=open_todos(root))
    checkout["handoff"] = handoff.newest([(checkout["feature"], root)])[0]
    running = {s["id"]: s for s in live if s.get("state") != "ended"}
    sessions = recent_sessions(conn, days, now)
    stored = {s["id"] for s in sessions}
    # A session that runs now is listed whether or not the importer has stored it yet, and first.
    sessions[:0] = [{"id": sid, "name": r.get("name"), "project": r.get("project"), "cwd": r.get("cwd"), "model": None,
                     "feature": None, "team": r.get("team"), "agent_name": r.get("agent_name"),
                     "lead_session": r.get("lead_session"), "created_at": "", "last": _stamp(r.get("last"), now)}
                    for sid, r in running.items() if sid not in stored]
    sessions.sort(key=lambda s: s["last"], reverse=True)
    inside = []
    for s in sessions:
        now_ = running.get(s["id"], {})
        s["state"] = now_.get("state") or "ended"
        s["tmux"], s["pane"] = now_.get("tmux") or "", now_.get("pane") or ""
        s["cwd"] = now_.get("cwd") or s["cwd"] or ""
        s["asked"] = (now_.get("question") or now_.get("prompt") or "").strip()
        if s["cwd"] and _checkout(s["cwd"]) == root:  # not one of another checkout that lies inside this one
            inside.append(s)
    return {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "days": days, "checkout": checkout, "sessions": inside}


def _ago(stamp: str, now: str) -> str:
    try:
        then = datetime.fromisoformat(stamp[:19])
        minutes = int((datetime.fromisoformat(now[:19]) - then).total_seconds() // 60)
    except ValueError:
        return "?"
    if minutes < 60:
        return f"{max(minutes, 0)}m"
    return f"{minutes // 60}h" if minutes < 48 * 60 else f"{minutes // 1440}d"


def _cell(text: object, width: int = 60) -> str:
    one = " ".join(str(text or "").split()).replace("|", "/")
    return one if len(one) <= width else one[: width - 1] + "…"


def _session_row(s: dict, at: str) -> str:
    team = f"{s['agent_name']} in {s['team']}" if s["team"] else ""
    return f"| {_ago(s['last'], at)} | {s['state']} | {_cell(s['name'], 34)} | {s['tmux']} | {team} | {s['id'][:8]} |"


def _handoff_lines(kept: dict) -> list[str]:
    """The feature's handoff in the Markdown brief: its time and what comes next; the text is in --json and `handoff show`."""
    if kept["body"]:
        found = NEXT.search(kept["body"])
        then = re.sub(r"\n\s*- ", "; ", found[1]).strip(" ;") if found else ""
        lines = [f"- handoff of {kept['at']}, next: {_cell(then or '(not said)', 150)}"]
        lines += [f"  - {kept['remark']}"] if kept["remark"] else []
    else:
        lines = [f"- handoff: {kept['remark'] or 'none about the feature itself'}"]
    tasks = list(dict.fromkeys(t["task"] for t in kept["tasks"]))
    return lines + ([f"  - later ones about single tasks: {', '.join(tasks)}"] if tasks else [])


def render(data: dict) -> str:
    """The brief as Markdown: where the feature stands, the running sessions, then the recent ones."""
    window = f"the last {data['days']} days" if data["days"] is not None else "all time"
    c, sessions, at = data["checkout"], data["sessions"], data["at"]
    running = [s for s in sessions if s["state"] != "ended"]
    head = "| last | state | name | tmux | team | id |\n|---|---|---|---|---|---|"
    title = f"the feature {c['feature']}" if c["feature"] else "a checkout with no feature"
    out = [f"# Brief of {title} at {at}", "",
           f"- checkout `{c['path']}`, branch {c['branch'] or '(none)'}{', locked' if c['locked'] else ''}",
           f"- tracker issue: {c['tracker_issue'] or 'none is named in the private file'}"]
    out += _handoff_lines(c["handoff"]) if c["handoff"] else []
    out += [f"- open: {_cell(line, 150)}" for line in c["todos"][:TODO_LINES]]
    if len(c["todos"]) > TODO_LINES:
        out.append(f"- and {len(c['todos']) - TODO_LINES} more in {c['path']}/docs/state/todo.md")
    out += ["", f"Sessions of {window}, the newest first: {len(sessions)}, of which {len(running)} run now.", "",
            f"## Running now ({len(running)})", "", head] + [_session_row(s, at) for s in running] + [""]
    asked = [f"- {_cell(s['name'] or s['id'][:8], 40)}: {_cell(s['asked'], 160)}" for s in running if s["asked"]]
    out += (["Last asked or asking:", ""] + asked + [""]) if asked else []
    out += [f"## Recent sessions ({len(sessions)})", "", head] + [_session_row(s, at) for s in sessions[:TABLE_ROWS]]
    if len(sessions) > TABLE_ROWS:
        out.append(f"\n{len(sessions) - TABLE_ROWS} older ones are left out here; `ww lead brief --json` has them all.")
    return "\n".join(out) + "\n"


def peers(live: list[dict], checkout: str, session: str = "") -> list[str]:
    """One line per other session that runs now in `checkout`: its name, its team, what it was last asked (DSGN-J)."""
    lines = []
    for s in live:
        if s.get("state") == "ended" or (s.get("checkout") or s.get("cwd")) != checkout or s.get("id") == session:
            continue
        team = f", {s['agent_name']} in team {s['team']}" if s.get("team") else ""
        asked = _cell(s.get("prompt") or "", 90)
        lines.append(f"{_cell(s.get('name') or s['id'][:8], 40)} ({s.get('state')}{team}, id {s['id'][:8]})"
                     + (f", last asked: {asked}" if asked else ""))
    return lines


def _checkout(folder: str | Path) -> str:
    from .dashboard.spec_progress import checkout_of
    return str(checkout_of(Path(folder).resolve()))


def find_session(conn: sqlite3.Connection, wanted: str, here: str | Path = "") -> list[dict]:
    """The sessions `wanted` may mean: an id or its start, or a name; the newest first.

    With `here`, those of the checkout that folder is in come before the others (DSGN-O); a whole id comes first of all.
    """
    rows = conn.execute(
        "SELECT id, name, cwd, ide, agent_name FROM sessions WHERE id = ? OR LOWER(SUBSTR(id, 1, LENGTH(?))) = LOWER(?) OR name = ? OR agent_name = ? "
        "ORDER BY COALESCE(NULLIF(closed_at, ''), created_at) DESC",
        (wanted,) * 5).fetchall() if wanted else []  # "" is the start of every id
    found = [dict(zip(("id", "name", "cwd", "ide", "agent_name"), row)) for row in rows]
    if here:
        found.sort(key=lambda s: (s["id"] != wanted, not s["cwd"] or _checkout(s["cwd"]) != _checkout(here)))
    return found


def still_runs(session: dict, live: list[dict]) -> bool | None:
    """Whether a session runs now, None when that cannot be told: a second one must not start beside it (ARD-BJ).

    The Live records leave out a session without an event for 48 hours, and keep an idle one whose window is closed.
    So Claude Code is asked for its sessions. A process of Codex or OpenCode can serve other sessions: one that has
    gone shows the end, and only a window of Codex with the session's id as its title shows that it runs.
    """
    from .dashboard import live as page

    sid, state = session["id"], next((s.get("state") for s in live if s["id"] == session["id"]), None)
    folder = _opened(sid).parent
    if session["ide"] == "claude-code":
        alive = page.running(time.time())[0]
        entry = (alive or {}).get(sid)
        if entry is not None:
            return None if entry.get("unsure") else True
        if alive is not None and state not in (None, "ended", "unknown"):
            return True  # so new that the list may not hold it
        ended = state == "ended" or alive is not None and state is None
        # The list holds the sessions of one CLAUDE_CONFIG_DIR only, and the Live page calls the others ended.
        if os.path.exists(folder / "process") and page.process_runs(folder) is not False:
            return None
    else:
        if session["ide"] == "codex" and (window := page._codex_panes([sid]).get(sid)) is not None:
            return None if window.get("twice") else True
        ended = state == "ended" or page.process_runs(folder) is False
    return False if ended and not _unreadable(sid) and not _just_opened(sid, session["ide"]) else None


def where(sid: str, live: list[dict]) -> str:
    now = next((s for s in live if s["id"] == sid), {})
    return f"({now.get('state') or 'not on the Live page'}, tmux {now.get('tmux') or 'unknown'})"


def _opened(sid: str) -> Path:
    """Touched when `reopen_in` opens the session: its start hook writes down the new process only later."""
    from . import places
    return places.folder() / "analytics" / "sessions" / sid / "opened"


def _just_opened(sid: str, ide: str) -> bool:
    """Whether `reopen_in` opened it and its start hook has not written since. Codex seems to run that hook at the first
    prompt only, so its note and that of OpenCode have no end; Claude Code lists a session soon after its start."""
    try:
        at = _opened(sid).stat().st_mtime
    except OSError:
        return False
    process = _opened(sid).with_name("process")
    return (ide != "claude-code" or time.time() - at < OPENED_S) and not (process.exists() and process.stat().st_mtime > at)


def _unreadable(sid: str) -> str:
    """Why the notes of a session cannot be read, "" when they can or there are none."""
    try:
        (_opened(sid).with_name("process")).stat()
    except (FileNotFoundError, NotADirectoryError):
        pass
    except OSError as why:
        return f"{_opened(sid).parent} cannot be read ({why.strerror}). "
    return ""


def cannot_note(sid: str) -> str:
    """Why `reopen_in` could not make its note, as far as that shows without trying, or ""."""
    folder = _opened(sid).parent
    there = next(f for f in (folder, *folder.parents) if os.path.lexists(f))
    return "" if there.is_dir() and os.access(there, os.W_OK | os.X_OK) else f"{there} cannot be written."


def doubt(sid: str, ide: str) -> str:
    """Why it cannot be told whether a session runs, when its folder or the note of `reopen_in` is the reason, else ""."""
    if why := _unreadable(sid):
        return why
    if not _just_opened(sid, ide):
        return ""
    at = datetime.fromtimestamp(_opened(sid).stat().st_mtime).astimezone().strftime("%Y-%m-%d %H:%M %Z")
    return (f"It was opened by `ww lead reopen --run` at {at}, and has written nothing since. If its window is closed, the owner "
            "can open it again with the printed command. ")


def reopen_command(session: dict, live: list[dict]) -> str:
    """One command that resumes an ended session in a tmux pane of its checkout (DSGN-F). Runs nothing."""
    from .dashboard.resume import argv

    cwd = session["cwd"] or str(Path.home())
    resume = shlex.join(argv(session.get("ide", "claude-code"), session["id"]))
    here = [s["tmux"] for s in live
            if s.get("state") != "ended" and cwd in (s.get("checkout"), s.get("cwd")) and s.get("tmux")]
    if here:
        # The space makes shlex quote the target: zsh would take a bare =app for the path of a program.
        return f"tmux split-window -t {shlex.quote(' =' + here[0].split(':')[0] + ':').replace(' ', '', 1)} -c {shlex.quote(literal(cwd))} {shlex.quote(resume)}"
    name = session_name(Path(cwd).name)
    then = f"-c {shlex.quote(literal(cwd))} {shlex.quote(resume)}"
    # A tmux session of that name is there already, more often than not, and takes the session as a new window.
    return (f"tmux new-session -d -s {shlex.quote(literal(name))} {then} 2>/dev/null || "
            f"tmux new-window -t {shlex.quote(' =' + name + ':').replace(' ', '', 1)} {then}")


def _tmux(*args: str, data: bytes | None = None) -> subprocess.CompletedProcess | None:
    from .dashboard import answers
    return answers._tmux(*args, data=data)


#: What `reopen_in` returns when a window may be there all the same. After any other answer of it nothing was opened.
MAYBE_OPEN = ("another command opened it a moment ago", "tmux gave no answer in time, and may have opened its window")


def reopen_in(session: dict, team: str, say: str = "") -> str:
    """Resume an ended session in a new window of the tmux session `team`, made when there is none (ARD-BD).

    It types into no pane: the window is new, and the owner's current window stays. `say` is the session's first message.
    Returns why it did not start, or "".
    """
    from . import places
    from .dashboard.resume import argv

    note = _opened(session["id"])
    try:
        places.mkdir(note.parent)
        lock = os.open(note.parent, os.O_RDONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if _just_opened(session["id"], session["ide"]):
                return MAYBE_OPEN[0]
            note.touch()
        finally:
            os.close(lock)
    except OSError as why:
        return f"{note.parent} cannot be written ({why.strerror}), and without a note there a second one could start beside it"
    # Each word is an argument of its own, which tmux hands to the program without a shell. It ends a command at a ";".
    program = [f"{word[:-1]}\\;" if word.endswith(";") else word for word in argv(session["ide"], session["id"], say)]
    then = ["-c", literal(session["cwd"]), *program]
    there = _tmux("has-session", "-t", f"={team}")
    if there is None:
        note.unlink(missing_ok=True)
        return "tmux could not be started"
    done = (_tmux("new-window", "-d", "-t", f"={team}:", *then) if there.returncode == 0
            else _tmux("new-session", "-d", "-s", literal(team), *then))
    if done is None:
        return MAYBE_OPEN[1]
    if done.returncode == 0:
        return ""
    note.unlink(missing_ok=True)
    return (done.stderr or b"").decode(errors="replace").strip() or f"tmux ended with {done.returncode}"


def _named(s: dict) -> str:
    """A session in a list to choose from. Names are what sessions wrote: only what a terminal shows as it is stays."""
    line = f"{s['id']}  {_cell(s.get('name') or s.get('agent_name'), 40)}  {s.get('checkout') or s.get('cwd') or ''}"
    return "".join(c for c in line if c.isprintable())


def addressee(conn: sqlite3.Connection, live: list[dict], wanted: str, here: str | Path) -> tuple[dict | None, str]:
    """The one running session `wanted` means for `tell`, or None and why there is none (DSGN-K).

    An id, or its first 8 signs or more, counts everywhere. A name counts only in the checkout `here` is in:
    every feature has a task K, so the impl-k that runs elsewhere is another one.
    """
    stored = find_session(conn, wanted, here) if wanted else []
    names = {s["id"] for s in stored if not s["id"].startswith(wanted)}  # found by a name the database has
    running = [s for s in live if s.get("state") != "ended"]
    by_id = [s for s in running if len(wanted) >= 8 and s["id"].startswith(wanted)]
    named = [s for s in running if s not in by_id and wanted
             and (s["id"] in names or wanted in (s.get("name"), s.get("agent_name")))]
    at = _checkout(here)
    found = by_id + [s for s in named if (folder := s.get("checkout") or s.get("cwd")) and _checkout(folder) == at]
    if len(found) == 1:
        return found[0], ""
    if found:
        return None, f"{len(found)} running sessions match {wanted!r}. Give the id of one:\n  " + "\n  ".join(map(_named, found))
    if named:
        return None, (f"No session named {wanted!r} runs in {at}. A name counts only there; elsewhere give the id:\n  "
                      + "\n  ".join(map(_named, named)))
    if stored:
        return None, f"{_named(stored[0])} does not run now. `ww lead reopen {stored[0]['id']}` prints how to open it again."
    return None, f"No session has the id or the name {wanted!r}."


def unfit(text: str) -> str:
    """Why a text is not typed into a session as its user's message; "" when it is fit."""
    from .dashboard.answers import TEXT_LIMIT

    if not text.strip():
        return "the text is empty"
    if odd := next((c for c in text if not c.isprintable()), ""):
        return f"the text has to be one line of plain signs, and it holds U+{ord(odd):04X}"
    if text.rstrip().endswith("\\"):
        return "Claude Code may take a backslash at the end, with Enter, as a new line and not send the text"
    if len(text) > TEXT_LIMIT:
        return f"the text has {len(text)} signs, and {TEXT_LIMIT} can be sent"
    if unicodedata.normalize("NFKC", text.strip()[0]) in COMMAND_SIGNS:
        return f"Claude Code may take a text that begins with {text.strip()[0]} as a command and not as a message"
    if text.strip().lower() in LEAVES:
        return f"{text.strip()!r} ends a session"
    return ""


def _typed(screen: str) -> str | None:
    """What stands in the prompt line a screen ends with, without its spaces; None when no prompt line is there."""
    from .dashboard import answers

    lines = answers.plain(answers.DIM.sub("", screen)).split("\n")
    box = answers.prompt_box(lines)
    inside = "".join("".join(lines[box[0] + 1:box[1]]).split()) if box else ""
    return inside[1:] if inside.startswith("❯") else None


def _shows(pane: str, wanted, seconds: float) -> bool:
    """Whether what stands in the pane's prompt line comes to be as wanted within this time."""
    from .dashboard import answers

    until = time.monotonic() + seconds
    while True:
        found = answers.screen(pane)
        if found and wanted(_typed(found[0])):
            return True
        if time.monotonic() >= until:
            return False
        time.sleep(0.05)


def _guarded(pane: str, process: str, then: str, instead: str = "", first: tuple = (), data: bytes | None = None) -> str:
    """Has tmux do `then` only if the pane is still as it was checked. Returns what stopped it, or nothing.

    tmux itself looks and acts in one step, so nothing can open in the pane between the two that tmux knows of.
    """
    from .dashboard import answers

    same = (f"#{{&&:#{{==:#{{pane_in_mode}}#{{pane_synchronized}}#{{pane_dead}} #{{pane_pid}},000 {process}}},"
            f"#{{==:#{{C:{answers.CANCEL}}},0}}}}")
    done = answers._tmux(*first, "if-shell", "-F", "-t", pane, same, then, f"{instead}display-message -p changed", data=data)
    if not done or done.returncode != 0:
        return "tmux could not reach the session's pane"
    return (f"the pane changed at the last moment, or its screen holds the words {answers.CANCEL!r}, which stand below "
            "every question") if done.stdout.strip() else ""


def tell(sid: str, text: str) -> str:
    """Types one line into a session's pane and presses Enter (DSGN-K). Returns what stopped it, or nothing.

    Only at an empty prompt line, and only when it is certain that the pane is the session's: Enter would
    choose the highlighted answer of a question, and a digit a numbered one. The text is looked for in the
    prompt line before Enter is pressed, so that Enter never meets anything else.
    """
    from .dashboard import answers, live

    no = "Nothing was sent: "
    if why := unfit(text):
        return f"{no}{why}."
    if sid == os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return f"{no}that is the session this command runs in."
    text = text.strip()
    live._list["at"] = 0.0  # ask again: the session may have ended, or moved to another pane, since it was listed
    alive = live.running(time.time())[0]
    if alive is None:
        return f"{no}Claude Code did not say which sessions run."
    if sid not in alive:
        return f"{no}the session does not run any more, or Claude Code does not list it."
    pane = alive[sid].get("pane")
    if not pane:
        return f"{no}the session has no pane in this tmux server. It is reached in its own terminal."
    done = answers._tmux("display-message", "-p", "-t", pane,
                         "#{pane_in_mode} #{pane_synchronized} #{pane_dead} #{pane_pid} #{pane_tty}")
    found = done.stdout.decode().split() if done and done.returncode == 0 else []
    if len(found) != 5:
        return f"{no}tmux could not reach the session's pane {pane}."
    mode, synchronized, _, process, terminal = found
    if mode != "0":
        return f"{no}the pane {pane} is in copy mode, where a key scrolls. Leave that mode first (q)."
    if synchronized != "0":
        return f"{no}synchronize-panes is on there, so the line would go to every pane of the window."
    # The session that Claude Code started below another one, and the one that was put aside with ^Z, do not get the keys.
    group = live._run("ps", "-o", "pgid=,tpgid=,tty=", "-p", str(alive[sid]["pid"])).split()
    if len(group) != 3 or group[0] != group[1] or f"/dev/{group[2]}" != terminal:
        return f"{no}another program has the keys in the pane {pane}, not this session."
    ask = answers.read(pane, None)
    if not ask or ask["kind"] != "prompt":
        shown = {"choice": "a question", "permission": "a permission prompt"}.get(ask["kind"] if ask else "")
        return no + (f"the pane {pane} shows {shown}, which is the owner's to answer." if shown else
                     f"the pane {pane} shows no empty prompt line. Text may be half typed there, or something else is open.")
    buffer = f"coworker-tell-{time.monotonic_ns()}"
    if why := _guarded(pane, process, f"paste-buffer -p -d -b {buffer} -t {pane}", f"delete-buffer -b {buffer} ; ",
                       ("load-buffer", "-b", buffer, "-", ";"), text.encode()):
        return f"{no}{why}."
    signs = "".join(text.split())
    left = f"The text was put into the pane {pane}, but Enter was not pressed: "
    if not _shows(pane, lambda typed: typed == signs or PASTED.fullmatch(typed or ""), 3):
        return f"{left}the prompt line does not show just this text. Look at the pane."
    if why := _guarded(pane, process, f"send-keys -t {pane} Enter"):
        return f"{left}{why}. Look at the pane."
    if not _shows(pane, lambda typed: typed != signs and not PASTED.fullmatch(typed or ""), 3):
        return f"Enter was pressed, but the text still stands in the prompt line of the pane {pane}. Look at the pane."
    return ""


def told(s: dict) -> str:
    """What the caller of `tell` reads after the line was sent: to whom, and the question it may be taken as a reply to."""
    # A record that was closed while the session ran has no question any more, but still how the reply ended.
    asked = s.get("question") or (s.get("reply") if s.get("state") == "unknown" and re.search(r"[?？]", s.get("reply") or "") else "")
    line = f"Sent to {s.get('name') or s.get('agent_name') or 'the session'} (id {s['id']}, pane {s.get('pane') or 'unknown'})."
    if asked:
        line += f" Its last reply ended with a question, which stays the owner's to answer: {_cell(asked, 300)}"
    return "".join(c for c in line if c.isprintable())


def _script(name: str, *args: str) -> dict:
    """A hook that runs a script of this package with this Python, both by full path."""
    script = Path(__file__).resolve().parent / "analytics" / "hooks" / name
    return {"type": "command", "command": shlex.join([sys.executable, "-I", str(script), *args])}


def task_hook() -> dict:
    """The settings of the hook that refuses a task (ARD-AD): this Python and this coworker's script, by full path.

    Without onFailure a hook that crashes, runs out of time or cannot be started lets the task through (QUES-N).
    """
    return {"TaskCreated": [{"hooks": [{**_script("task_gate.py"), "timeout": 10, "onFailure": "block"}]}]}


def team_session(checkout: str | Path, project: str = "") -> str:
    """The tmux session of a checkout's teammates (ARD-AG): the project, the folder, "swarm"; a folder that begins with the project says it once."""
    folder = Path(checkout).name
    twice = not project or re.match(re.escape(project) + r"(?![a-z0-9])", folder, re.I)
    return re.sub(r"[.:]", "_", (folder if twice else f"{project}-{folder}") + "-swarm")  # as tmux itself changes a name


def panes_hook(session: str) -> dict:
    """The settings of the hook that moves a new teammate's pane out of the lead's window, into `session` (ARD-AG)."""
    return {"PostToolUse": [{"matcher": "Agent", "hooks": [{**_script("team_panes.py", session), "timeout": 30}]}]}


def start_argv(checkout: str | Path, panes: bool = True, checked: bool = True, project: str = "") -> list[str]:
    """The command that starts a worktree lead in `checkout` (DSGN-H); `checked` gives it the hook that refuses a task."""
    hooks = {**(task_hook() if checked else {}), **(panes_hook(team_session(checkout, project)) if panes else {})}
    return ["claude", "--teammate-mode", "auto" if panes else "in-process",
            "--settings", json.dumps({"env": SWITCHES, **({"hooks": hooks} if hooks else {})}),
            "-n", Path(checkout).name + "-lead",
            "Use the worktree-lead skill, then tell me the tasks you would hand out and wait for my go."]


def enter_command(checkout: str | Path) -> str:
    """One shell line that makes the tmux session named after the checkout's folder when there is none, and goes to it (DSGN-H)."""
    name = re.sub(r"[.:]", "_", Path(checkout).name)  # as tmux itself changes the name
    # "=" asks for this exact name. It stands in quotes, because zsh reads a bare =word as the path of a program.
    target = "'='" + shlex.quote(name + ":")
    return (f"tmux has-session -t {target} 2>/dev/null || "
            f"tmux new-session -d -s {shlex.quote(literal(name))} -c {shlex.quote(literal(str(checkout)))}; "
            f'if [ -n "$TMUX" ]; then tmux switch-client -t {target}; else tmux attach-session -t {target}; fi')


def in_tmux() -> bool:
    return bool(os.environ.get("TMUX"))


def held(folder: str | Path) -> list[Path]:
    """The checkouts directly inside a folder that is none itself, such as <repo>-worktrees."""
    folder = Path(folder)
    if (folder / ".git").exists():
        return []
    try:
        return sorted(at for at in folder.iterdir() if at.is_dir() and (at / ".git").exists())
    except OSError:
        return []


def missing(checkout: str | Path) -> list[str]:
    """What a folder lacks before a lead may hand out work in it; nothing when it is ready (DSGN-H)."""
    from .config import load_feature

    folder = Path(checkout)
    top = _git(folder, "rev-parse", "--show-toplevel").strip()
    if not top or Path(top).resolve() != folder.resolve():
        return [f"{folder} is not the top folder of a git checkout"]
    name = feature_of(folder)["feature"]
    if not name:
        return [f"no feature context: {project_files.named(folder)} is not there or does not name one feature "
                f"(ww feature activate <name> -p {folder})"]
    lacks = []
    try:
        known = load_feature(name) is not None
    except ValueError:  # a name no record can have
        known = False
    if not known:
        lacks.append(f"no feature: {name} has no record (ww feature list)")
    return lacks


def unwritten(checkout: str | Path, feature: str) -> list[str]:
    """The documents of NEEDED that the feature does not have. The owner is told and may go on without them (ARD-AY)."""
    from .dashboard.spec_progress import named

    spec = named(Path(checkout), feature)
    return [kind for kind in NEEDED if not (spec and any((spec / kind).glob("*.md")))]


def _blocking(path: Path) -> list[str]:
    """The questions marked blocking in a design's Open Questions table. ValueError or OSError when it cannot be read."""
    from .dashboard.spec_progress import _CELLS, _FENCE, _RULE, _sections

    found = [body for _, body in _sections(_FENCE.sub("", path.read_text(encoding="utf-8")), OPEN_QUESTIONS)]
    if len(found) != 1:
        raise ValueError(f"it has {len(found) or 'no'} section{'s' * (len(found) > 1)} named Open Questions")
    lines, header, tables, blocking = [line.strip() for line in found[0]], [], 0, []
    for line, below in zip(lines, lines[1:] + [""]):
        if not line or line.startswith("#"):
            header = []
            continue
        cells = [c.replace("\\|", "|").strip(" *") for c in _CELLS.split(line.removeprefix("|"))]
        if not cells[-1]:
            cells.pop()  # what follows the closing bar
        if not header:
            if not line.startswith("|"):
                continue  # a sentence beside the table
            header, tables = [c.lower() for c in cells], tables + 1
            asked = next((n for n, c in enumerate(header) if c in ("question", "问题")), None)
            if not _RULE.match(below) or "id" not in header or asked is None or "blocking" not in header:
                raise ValueError(f"a table there does not have the columns ID, Question and Blocking: {_cell(line)}")
        elif not _RULE.match(line):
            said = cells[header.index("blocking")].strip("`").lower() if len(cells) == len(header) else None
            if said is None:
                raise ValueError(f"a row has {len(cells)} cells where the table has {len(header)} columns: {_cell(line)}")
            if re.match(r"yes\b|是", said):
                blocking.append(f"{cells[header.index('id')]}: {cells[asked]}")
            elif said not in ("no", "否"):
                raise ValueError(f"Blocking is neither yes nor no but {said!r} in the row {_cell(line)}")
    if not tables:
        raise ValueError("there is no table under Open Questions")
    return blocking


def gate(checkout: str | Path, feature: str) -> str:
    """Why no task of the feature may be handed out now; "" when none of its open questions blocks (DSGN-H).

    Reads the one table in the feature's main design file. Prints nothing and raises nothing for a file it cannot read.
    A feature without any design file has no question that blocks (ARD-AY).
    """
    from .dashboard.spec_progress import named

    path = (named(Path(checkout), feature) or Path(checkout) / "docs" / "features" / feature) / "design" / f"{feature}-design.md"
    if not any(path.parent.glob("*.md")):
        return ""
    try:
        blocking = _blocking(path)
    except (OSError, ValueError) as why:
        return f"No task may be handed out: the Open Questions table of {path} cannot be read: {getattr(why, 'strerror', None) or why}"
    if not blocking:
        return ""
    return (f"No task may be handed out until the owner has answered what is marked blocking in {path}:\n  - "
            + "\n  - ".join(blocking))


def running_lead(live: list[dict], checkout: str | Path, session: str = "") -> dict | None:
    """The lead that runs now in `checkout`: a session named as `start_argv` names it, or one that has teammates (DSGN-H).

    `session` is the one that asks: a lead checks its own checkout first (DSGN-I) and is not stopped by itself.
    """
    at = Path(checkout).resolve()
    return next((s for s in live if s.get("state") != "ended" and not s.get("team") and s["id"] != session
                 and (s.get("lead") or s.get("name") == at.name + "-lead")
                 and (where := s.get("checkout") or s.get("cwd")) and Path(where).resolve() == at), None)
