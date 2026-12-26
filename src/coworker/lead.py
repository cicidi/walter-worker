"""What a tech lead reads when it starts, and the commands that open sessions (walter-worker-swarm design).

The brief (DSGN-B) lists one project of the catalog, its checkouts, the
feature each checkout works on and the sessions of the last days, the newest
first (DSGN-C). Everything here reads; only `start_argv`, `enter_command` and
`reopen_command` describe a program to run, and none runs it.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DAYS = 10  # the window of the brief (ARD-J)
TODO_LINES = 3  # unticked lines of a checkout's todo shown in the brief
TABLE_ROWS = 40  # sessions listed in the Markdown brief; --json has them all
CONTAINER = "-worktrees"  # <repo>-worktrees holds the checkouts of <repo>
FEATURE_MARK = re.compile(r"<!--\s*FEATURE:(\S+)\s+START\s*-->")
OWN_MARK = re.compile(r"<!--\s*WW-FEATURE:(\S+)\s+START\s*-->")  # walter-worker's own word counts first
TRACKER_LINE = re.compile(r"^Tracker issue:\s*(\S+)", re.M)
SWITCHES = {"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1", "CLAUDE_CODE_ENABLE_TODO_TOOLS": "1"}
NEEDED = ("prd", "design", "impl-plan", "test-plan")  # the documents a lead cuts its tasks and checks from
OPEN_QUESTIONS = re.compile(r"^#{1,6} +(?:\d+\.? +)?\**Open Questions[\s*]*$", re.I)
NEXT = re.compile(r"(?m)^- (?:下一步|next)[^:：\n]*[:：](.*(?:\n(?!- |<!--|## ).*)*)", re.I)  # of a handoff
LAYOUT_HOOK = (
    "tmux set-hook -g after-split-window "
    "'run-shell -b \"sleep 2; tmux select-layout main-vertical\"'; "
    "tmux set-option -g main-pane-width 50%"
)


def _git(folder: str | Path, *args: str) -> str:
    try:
        done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=10)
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
    """The project whose folder of checkouts `folder` is, so that a session there is its tech lead; "" for any other folder."""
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
    """The feature a checkout works on and its main tracker issue, from the block in its CLAUDE.local.md."""
    try:
        text = (Path(checkout) / "CLAUDE.local.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"feature": "", "tracker_issue": ""}
    names = OWN_MARK.findall(text) or FEATURE_MARK.findall(text)
    # Only inside the chosen block: another harness's block can name an issue of its own.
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


def _place(cwd: str, places: list[tuple[str, str, str]]) -> tuple[str, str]:
    """The project and checkout a folder is in: the longest known folder that holds it."""
    best = ("", "", "")
    for folder, project, checkout in places:
        if (cwd == folder or cwd.startswith(folder + "/")) and len(folder) > len(best[0]):
            best = (folder, project, checkout)
    return best[1], best[2]


def brief(conn: sqlite3.Connection, catalog: list[dict], live: list[dict], name: str,
          days: int | None = DAYS, now: datetime | None = None) -> dict:
    """The brief of the project `name` as data. `catalog` is name and local_path per project; `live` the Live page's sessions."""
    from . import handoff

    now = now or datetime.now(timezone.utc)
    project, places = {}, []
    for entry in catalog:
        path = str(Path(entry["local_path"]).expanduser())
        if container := checkouts_folder(path):
            places.append((str(container), entry["name"], ""))
        if entry["name"] != name:
            places.append((path, entry["name"], ""))  # known, so that a session there is not taken for this project's
            continue
        found = checkouts(path) if Path(path).is_dir() else []
        remark = "" if found else ("folder is missing" if not Path(path).is_dir() else "not a git repository")
        for one in found:
            one.update(feature_of(one["path"]), todos=open_todos(one["path"]), sessions=0, running=0)
            places.append((one["path"], entry["name"], one["path"]))
        for one, kept in zip(found, handoff.newest([(c["feature"], c["path"]) for c in found])):
            one["handoff"] = kept
        project = {"name": name, "path": path, "remark": remark, "checkouts": found}
    running = {s["id"]: s for s in live if s.get("state") != "ended"}
    by_path = {c["path"]: c for c in project["checkouts"]}
    sessions = recent_sessions(conn, days, now)
    stored = {s["id"] for s in sessions}
    # A session that runs now is listed whether or not the importer has stored it yet, and first.
    sessions[:0] = [{"id": sid, "name": r.get("name"), "project": r.get("project"), "cwd": r.get("cwd"), "model": None,
                     "feature": None, "team": r.get("team"), "agent_name": r.get("agent_name"),
                     "lead_session": r.get("lead_session"), "created_at": "", "last": _stamp(r.get("last"), now)}
                    for sid, r in running.items() if sid not in stored]
    sessions.sort(key=lambda s: s["last"], reverse=True)
    of_project = []
    for s in sessions:
        now_ = running.get(s["id"], {})
        s["state"] = now_.get("state") or "ended"
        s["tmux"] = now_.get("tmux") or ""
        s["cwd"] = now_.get("cwd") or s["cwd"] or ""
        s["asked"] = (now_.get("question") or now_.get("prompt") or "").strip()
        owner, checkout = _place(s["cwd"], places)
        s["project"], s["checkout"] = owner or s["project"] or "", checkout
        if s["project"] != name:
            continue
        of_project.append(s)
        if checkout:
            by_path[checkout]["sessions"] += 1
            by_path[checkout]["running"] += s["state"] != "ended"
    return {"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "days": days, "project": project, "sessions": of_project}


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
    where = Path(s["checkout"]).name if s["checkout"] else ("(folder of checkouts)" if Path(s["cwd"]).name.endswith(CONTAINER) else Path(s["cwd"]).name)
    team = f"{s['agent_name']} in {s['team']}" if s["team"] else ""
    return (f"| {_ago(s['last'], at)} | {s['state']} | {_cell(s['name'], 34)} | "
            f"{_cell(where, 30)} | {s['tmux']} | {team} | {s['id'][:8]} |")


def _handoff_lines(kept: dict) -> list[str]:
    """A checkout's handoff in the Markdown brief: its time and what comes next; the text is in --json and `handoff show`."""
    if kept["body"]:
        found = NEXT.search(kept["body"])
        then = re.sub(r"\n\s*- ", "; ", found[1]).strip(" ;") if found else ""
        lines = [f"  - handoff of {kept['at']}, next: {_cell(then or '(not said)', 150)}"]
        lines += [f"    - {kept['remark']}"] if kept["remark"] else []
    else:
        lines = [f"  - handoff: {kept['remark'] or 'none about the feature itself'}"]
    tasks = list(dict.fromkeys(t["task"] for t in kept["tasks"]))
    return lines + ([f"    - later ones about single tasks: {', '.join(tasks)}"] if tasks else [])


def render(data: dict) -> str:
    """The brief as Markdown: running sessions, then the checkouts, then the recent sessions."""
    window = f"the last {data['days']} days" if data["days"] is not None else "all time"
    project, sessions, at = data["project"], data["sessions"], data["at"]
    running = [s for s in sessions if s["state"] != "ended"]
    head = "| last | state | name | checkout | tmux | team | id |\n|---|---|---|---|---|---|---|"
    out = [f"# Brief of {project['name']} at {at}", "",
           project["path"] + (f" ({project['remark']})" if project["remark"] else ""), "",
           f"Sessions of {window}, the newest first: {len(sessions)}, of which {len(running)} run now.", ""]
    out += [f"## Running now ({len(running)})", "", head] + [_session_row(s, at) for s in running] + [""]
    asked = [f"- {_cell(s['name'] or s['id'][:8], 40)}: {_cell(s['asked'], 160)}" for s in running if s["asked"]]
    out += (["Last asked or asking:", ""] + asked + [""]) if asked else []
    out += [f"## Checkouts ({len(project['checkouts'])})", ""]
    for c in project["checkouts"]:
        feature = f"feature {c['feature']}" + (f" ({c['tracker_issue']})" if c["tracker_issue"] else "") if c["feature"] else "no feature"
        counts = f"{c['sessions']} session{'s' * (c['sessions'] != 1)}, {c['running']} running" if c["sessions"] else "no session"
        out.append(f"- `{c['path']}` · branch {c['branch'] or '(none)'}{' · locked' if c['locked'] else ''} · {feature} · {counts}")
        out += _handoff_lines(c["handoff"]) if c["handoff"] else []
        out += [f"  - open: {_cell(line, 150)}" for line in c["todos"][:TODO_LINES]]
        if len(c["todos"]) > TODO_LINES:
            out.append(f"  - and {len(c['todos']) - TODO_LINES} more in {c['path']}/docs/state/todo.md")
    out.append("")
    out += [f"## Recent sessions ({len(sessions)})", "", head] + [_session_row(s, at) for s in sessions[:TABLE_ROWS]]
    if len(sessions) > TABLE_ROWS:
        out.append(f"\n{len(sessions) - TABLE_ROWS} older ones are left out here; `coworker lead brief --json` has them all.")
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


def find_session(conn: sqlite3.Connection, wanted: str) -> list[dict]:
    """The sessions `wanted` may mean: an id or its start, or a name; the newest first."""
    rows = conn.execute(
        "SELECT id, name, cwd, ide FROM sessions WHERE id = ? OR id LIKE ? OR name = ? OR agent_name = ? "
        "ORDER BY COALESCE(NULLIF(closed_at, ''), created_at) DESC",
        (wanted, wanted.replace("%", "") + "%", wanted, wanted)).fetchall()
    return [dict(zip(("id", "name", "cwd", "ide"), row)) for row in rows]


def reopen_command(session: dict, live: list[dict]) -> str:
    """One command that resumes an ended session in a tmux pane of its checkout (DSGN-F). Runs nothing."""
    cwd = session["cwd"] or str(Path.home())
    resume = "claude --resume " + shlex.quote(session["id"])
    here = [s["tmux"] for s in live
            if s.get("state") != "ended" and cwd in (s.get("checkout"), s.get("cwd")) and s.get("tmux")]
    if here:
        return f"tmux split-window -t {shlex.quote(here[0].split(':')[0] + ':')} -c {shlex.quote(cwd)} {shlex.quote(resume)}"
    return f"tmux new-session -d -s {shlex.quote(Path(cwd).name)} -c {shlex.quote(cwd)} {shlex.quote(resume)}"


def task_hook() -> dict:
    """The settings of the hook that refuses a task (ARD-AD): this Python and this coworker's script, by full path.

    Without onFailure a hook that crashes, runs out of time or cannot be started lets the task through (QUES-N).
    """
    script = Path(__file__).resolve().parent / "analytics" / "hooks" / "task_gate.py"
    return {"TaskCreated": [{"hooks": [{"type": "command", "command": shlex.join([sys.executable, "-I", str(script)]),
                                        "timeout": 10, "onFailure": "block"}]}]}


def start_argv(checkout: str | Path, panes: bool = True, checked: bool = True) -> list[str]:
    """The command that starts a worktree lead in `checkout` (DSGN-H); `checked` gives it the hook that refuses a task."""
    return ["claude", "--teammate-mode", "auto" if panes else "in-process",
            "--settings", json.dumps({"env": SWITCHES, **({"hooks": task_hook()} if checked else {})}),
            "-n", Path(checkout).name + "-lead",
            "Use the worktree-lead skill, then tell me the tasks you would hand out and wait for my go."]


def enter_command(checkout: str | Path) -> str:
    """One shell line that makes the tmux session named after the checkout's folder when there is none, and goes to it (DSGN-H)."""
    name = re.sub(r"[.:]", "_", Path(checkout).name)  # as tmux itself changes the name
    # "=" asks for this exact name. It stands in quotes, because zsh reads a bare =word as the path of a program.
    target = "'='" + shlex.quote(name + ":")
    return (f"tmux has-session -t {target} 2>/dev/null || "
            f"tmux new-session -d -s {shlex.quote(name)} -c {shlex.quote(str(checkout))}; "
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
    from .dashboard.spec_progress import named

    folder = Path(checkout)
    top = _git(folder, "rev-parse", "--show-toplevel").strip()
    if not top or Path(top).resolve() != folder.resolve():
        return [f"{folder} is not the top folder of a git checkout"]
    name = feature_of(folder)["feature"]
    if not name:
        return [f"no feature context: {folder / 'CLAUDE.local.md'} is not there or does not name one feature "
                f"(coworker feature activate <name> -p {folder})"]
    lacks = []
    try:
        known = load_feature(name) is not None
    except ValueError:  # a name no record can have
        known = False
    if not known:
        lacks.append(f"no feature: {name} has no record (coworker feature list)")
    spec = named(folder, name)
    absent = [kind for kind in NEEDED if not (spec and any((spec / kind).glob("*.md")))]
    if absent:
        lacks.append(f"no spec: docs/features/{name}/ lacks {', '.join(absent)}")
    return lacks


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
    """
    from .dashboard.spec_progress import named

    path = (named(Path(checkout), feature) or Path(checkout) / "docs" / "features" / feature) / "design" / f"{feature}-design.md"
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
