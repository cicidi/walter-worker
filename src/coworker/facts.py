"""What a new session needs and a handoff does not repeat (SDD ARD-DD, PIPE-H-M).

Where the code is, who is involved, what the work depends on, which documents
there are and what was decided last. All of it is read when the session starts,
so it cannot be out of date; people and dependencies come from the feature
record. A part that cannot be read is left out.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from .analytics.normalize import without_container
from .config import load_feature, load_project_catalog

LIMIT = 3000        # characters given to a session
CONTEXT = 900       # of them, the most the context of the projects in scope takes
CONTEXT_LINE = 260  # and the most one project's context takes
DECISIONS = 5
FILES = 14
FEW = 4
TYPES = ("prd", "proposal", "design", "synthesis", "spec", "decision-history", "judgment-log", "impl-plan", "test-plan")
DATE = re.compile(r"\d{4}-\d\d-\d\d")


def _git(root: str | Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def main_folder(root: str | Path) -> Path:
    """The original checkout of the repo `root` is in, or `root` itself outside git."""
    common = _git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common).parent if common.endswith("/.git") else Path(root)


def checkout(root: str) -> list[str]:
    branch = _git(root, "branch", "--show-current")
    if not branch:
        return [f"- This folder: {root} (no git branch checked out)"]
    state = [f"branch {branch}"]
    changed = len(_git(root, "status", "--porcelain").splitlines())
    state.append(f"{changed} files not committed" if changed else "nothing uncommitted")
    default = _git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD") or "origin/master"
    counts = _git(root, "rev-list", "--left-right", "--count", f"HEAD...{default}").split()
    if len(counts) == 2:
        state.append(f"{counts[0]} commits ahead of and {counts[1]} behind {default} at the last fetch")
    lines = [f"- This checkout: {root}; " + "; ".join(state)]
    main = main_folder(root)
    if str(main) != root:
        lines.append(f"- Main checkout of this repo: {main}")
    last = _git(root, "log", "-3", "--format=%h %cs %s")
    if last:
        lines.append("- Last commits: " + "; ".join(x[:110] for x in last.splitlines()))
    return lines


def other_checkouts(feature: str, root: str) -> list[str]:
    """The repo's other worktrees with their branch: all when they are few, else those on this feature.

    The work can be on a branch that this checkout does not have.
    """
    found, path = [], ""
    for line in _git(root, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            path = line[9:]
        elif line.startswith("branch ") and path not in (root, str(main_folder(root))):
            found.append((path, line[7:].removeprefix("refs/heads/")))
    if len(found) > FEW:
        def on_it(path: str) -> bool:
            try:
                text = (Path(path) / "CLAUDE.local.md").read_text(encoding="utf-8")
                return any(f"<!-- {word}:{feature} START" in text for word in ("WW-FEATURE", "FEATURE"))
            except OSError:
                return False
        found = [f for f in found if on_it(f[0])][:FEW]
    return [f"{path} [{branch}]" for path, branch in found]


def project_path(name: str, root: str, catalog: dict[str, str]) -> str:
    """Where a project's code is, or "" when no place is known."""
    home = Path.home() / "project"
    main = main_folder(root)
    for path in (catalog.get(name), main if main.name == name else None,
                 home / f"{name}-worktrees" / name, home / name):
        if path and Path(path).is_dir():
            return str(path)
    return ""


def docs_folder(feature: str, root: str) -> Path | None:
    """docs/features/**/<feature>, the one nearest the top."""
    level = [Path(root) / "docs" / "features"]
    while level:
        below = []
        for folder in level:
            try:
                below += sorted(e for e in folder.iterdir() if e.is_dir() and e.name != "raw")
            except OSError:
                continue
        for folder in below:
            if folder.name == feature:
                return folder
        level = below
    return None


def documents(folder: Path) -> list[str]:
    found = []
    for kind in TYPES:
        # The main document of a type has the shortest name; its parts add to it.
        found += sorted((f"{kind}/{p.name}" for p in (folder / kind).glob("*.md")), key=lambda n: (len(n), n))
    other = sorted(str(p.relative_to(folder)) for p in folder.rglob("*.md"))
    return found + [n for n in other if n not in found and not n.startswith(("raw/", "features/"))]


def _says_something(note: Path) -> bool:
    """False for a file that holds only headings, dates and the empty checkpoints of `coworker state-update`."""
    return any(line.strip() and not line.startswith(("#", "**Started", "**Status", "_Progress checkpoint"))
               for line in note.read_text(encoding="utf-8", errors="replace").splitlines())


def state_notes(root: str) -> list[str]:
    """The two newest notes about the state of the work, from before it was kept in the tracker."""
    notes = [p for p in (Path(root) / "docs" / "state").glob("*.md") if p.name != "INDEX.md" and _says_something(p)]
    return [str(p) for p in sorted(notes, key=lambda p: p.stat().st_mtime, reverse=True)[:2]]


def decisions(config, folder: Path | None) -> list[str]:
    """The latest decisions of the record and of the Decision Log, newest first."""
    rows = [(d.date, f"{d.date} {d.decision}" + (f" — {d.rationale}" if d.rationale else ""))
            for d in (config.decisions if config else [])]
    for path in [*folder.glob("decision-history/*.md"), *folder.glob("judgment-log/*.md")] if folder else []:
        in_log = False
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("## "):
                in_log = bool(re.match(r"## (Decision|Judgment) Log", line))
            elif in_log and line.startswith("|") and "~~" not in line and (date := DATE.search(line)):
                cells = [c.strip().strip("*") for c in line.strip("|").split("|")]
                said = [c for c in cells[1:] if c != date[0]]
                rows.append((date[0], f"{date[0]} {cells[0]}: {max(said, key=len, default='')}"))
    rows.sort(key=lambda r: r[0], reverse=True)
    return [" ".join(text.split())[:220] for _, text in rows[:DECISIONS]]


def context(name: str, entries: dict, path: str) -> str:
    """What the catalog says of a project and the stack found in its folder, on one line; "" when that is nothing.

    Upstream and downstream are read from both sides: when `api` names `web`
    downstream, `web` has `api` upstream, whether or not its own entry says so.
    The stack is a guess from the files in the folder, so it is marked as a scan.
    """
    entry = entries.get(name)
    up = [p.name for p in entry.upstream] if entry else []
    down = [p.name for p in entry.downstream] if entry else []
    for other in entries.values():
        if other.name != name:
            up += [other.name] if any(p.name == name for p in other.downstream) else []
            down += [other.name] if any(p.name == name for p in other.upstream) else []
    known = [f"{label} {value}" for label, value in (
        ("team", entry.team if entry else ""),
        ("owners", ", ".join(entry.owners) if entry else ""),
        ("on-call", entry.oncall if entry else ""),
        ("Slack", ", ".join(s.channel for s in entry.refs.slack) if entry else ""),
        ("upstream", ", ".join(dict.fromkeys(up))),
        ("downstream", ", ".join(dict.fromkeys(down))),
        ("deploy", ", ".join(f"{k}={v}" for k, v in entry.deploy.items()) if entry else ""),
    ) if value]
    if path:
        try:
            from .cli import _scan_project  # the scan `coworker init` shows

            stack = _scan_project(path)
        except Exception:  # noqa: BLE001 - a folder that cannot be scanned costs only its stack
            stack = {"language": "unknown"}
        if stack["language"] != "unknown":
            frameworks = f" ({', '.join(stack['framework'])})" if stack["framework"] else ""
            known.append(", ".join(part for part in (
                f"stack by scan {stack['language']}{frameworks}",
                f"tests {stack['test_command']}" if stack["test_command"] else "",
                f"lint {stack['lint_command']}" if stack["lint_command"] else "") if part))
    return " ".join("; ".join(known).split())


def contexts(projects, entries: dict, root: str, catalog: dict) -> list[str]:
    """One line for each project in scope of which something is known, within CONTEXT characters in all.

    The lines stand before people, documents and decisions, so they are kept
    short: a line ends at CONTEXT_LINE characters, and the projects that do not
    fit are named with the command that shows all of one.
    """
    lines, left_out, used = [], [], 0
    for p in projects:
        about = context(p.name, entries, project_path(p.name, root, catalog))
        if not about:
            continue
        line = f"- Context of {p.name}: " + (about if len(about) <= CONTEXT_LINE else about[:CONTEXT_LINE].rstrip() + "…")
        if used + len(line) > CONTEXT and lines:
            left_out.append(p.name)
        else:
            lines.append(line)
            used += len(line)
    if left_out:
        lines.append(f"- Context left out to keep this short, of: {', '.join(left_out)}. "
                     "All of one: coworker project show <name>")
    return lines


def _peers(root: str, session: str) -> tuple[dict[str, tuple[str, str]], set[str]]:
    """The other sessions that run now in this checkout, by id: the short name of each, and its line.

    And the ids of the session's own team, whichever side of it the session is on: Claude Code tells a
    team itself who came and who left.
    """
    from . import lead
    from .analytics.roster import PREFIX
    from .dashboard import live

    sessions = live.live_sessions()["sessions"]
    me = next((s for s in sessions if s["id"] == session), {})
    teams = {me.get("team") or PREFIX + session[:8], PREFIX + session[:8]}
    own = {s["id"] for s in sessions if s.get("team") in teams or s["id"] == me.get("lead_session")}
    return {s["id"]: (f"{' '.join((s.get('name') or s['id'][:8]).split())[:40]} (id {s['id'][:8]})", line)
            for s in sessions for line in lead.peers([s], root, session)}, own


def _peer_lines(peers: dict[str, tuple[str, str]]) -> list[str]:
    if not peers:
        return []
    return ["- Other sessions running now in this checkout, which share its files and its branch "
            "(say what you will change before you change a file one of them works on):"] + [
                "  - " + line for _, line in peers.values()]


def _told_file(session: str) -> Path:
    return Path.home() / ".coworker" / "analytics" / "sessions" / session / "peers.json"


def _keep_told(root: str, session: str, peers: dict[str, tuple[str, str]]) -> None:
    """Keeps which peers the session was told of. Only the hooks make a session's folder, so without one nothing is kept."""
    file = _told_file(session)
    if session and file.parent.is_dir():
        new = file.with_name(f".peers.{os.getpid()}")
        new.write_text(json.dumps({"checkout": root, "peers": {sid: name for sid, (name, _) in peers.items()}},
                                  ensure_ascii=False), encoding="utf-8")
        new.replace(file)


def running_here(root: str, session: str) -> list[str]:
    """The other sessions that run now in this checkout (walter-worker-swarm DSGN-J); nothing when there is none.

    The session is told of them with this, so they are what `told_again` compares with.
    """
    peers, own = _peers(root, session)
    try:
        _keep_told(root, session, {sid: peer for sid, peer in peers.items() if sid not in own})
    except OSError:
        pass  # it is told all the same, and once more at its next message
    return _peer_lines(peers)


def told_again(root: str, session: str) -> str:
    """What a session is told at a message when other peers run in its checkout than it was last told of; else ""
    (walter-worker-swarm DSGN-J).

    With no record for this checkout, who came cannot be said: the session started before the record was kept, or it
    moved here. It is then told who runs here, once. Its own team coming and going is no news to it.
    """
    peers, own = _peers(root, session)
    others = {sid: peer for sid, peer in peers.items() if sid not in own}
    try:
        kept = json.loads(_told_file(session).read_text(encoding="utf-8"))
        told = {sid: name for sid, name in kept["peers"].items() if sid not in own} if kept["checkout"] == root else None
    except (FileNotFoundError, ValueError, KeyError):
        told = None
    if told is not None and told.keys() == others.keys():
        return ""
    lines = _peer_lines(peers)
    if told is not None:
        came = ", ".join(name for sid, (name, _) in others.items() if sid not in told)
        left = ", ".join(name for sid, name in told.items() if sid not in others)
        lines.insert(0, "The sessions running in this checkout are not the ones this session was last told of."
                     + (f" Came: {came}." if came else "") + (f" Left: {left}." if left else "")
                     + ("" if peers else " No other session runs in it now."))
    text = "\n".join(lines)
    _keep_told(root, session, others)  # last: a check that is stopped before leaves the old set, and the next message tells it
    return text


def tech_lead(folder: str) -> str:
    """What a session started in a catalog project's folder of checkouts is told; "" for any other folder
    (walter-worker-swarm DSGN-D)."""
    from . import lead

    catalog = [{"name": p.name, "local_path": p.local_path} for p in load_project_catalog().projects]
    name = lead.led_project(folder, catalog)
    if not name:
        return ""
    return (f"This session is the tech lead of the project {name}, because it was started in {folder}, the folder that "
            "holds the project's checkouts. Before you answer the first message, use the skill `tech-lead`. A "
            "feature named in a CLAUDE.local.md of this folder is not this session's.")


def facts(feature: str, root: str, session: str = "") -> str:
    config = load_feature(feature)
    unread = ""
    try:
        entries = {p.name: p for p in load_project_catalog().projects}
    except Exception as error:  # a catalog that cannot be read only costs what it holds, and the session is told
        entries, unread = {}, type(error).__name__
    catalog = {name: p.local_path for name, p in entries.items()}
    lines = [f"Fixed facts of the feature {feature}, read just now from git, the feature record and the documents:"]
    lines += checkout(root)
    lines += running_here(root, session)
    others = other_checkouts(feature, root)
    if others:
        lines.append("- Other checkouts of this repo, where work of the feature can be too: " + "; ".join(others))
    if config and config.projects:
        lines.append("- Projects: " + "; ".join(
            f"{p.name} ({p.role}) at {project_path(p.name, root, catalog) or 'a place that is not known'}"
            for p in config.projects))
        # So that the first session need not ask who owns a project or what it is built with.
        lines += contexts(config.projects, entries, root, catalog)
        unlisted = [p.name for p in config.projects if p.name not in entries]
        if unread:
            lines.append(f"- The project catalog could not be read ({unread}), so what it holds of these projects "
                         "is missing. See: coworker project list")
        elif unlisted:
            lines.append(f"- Not in the project catalog: {', '.join(unlisted)}. "
                         "To record one: coworker project add <name> --path <folder>")
    if config:
        for label, noted in (("People", config.people), ("Depends on", config.dependencies)):
            text = "; ".join(f"{e.name} ({e.note})" if e.note else e.name for e in noted)
            option = "--add-person \"name|role\"" if label == "People" else "--add-dependency \"name|what for\""
            lines.append(f"- {label}: " + (text or f"none recorded. When you learn of one: coworker feature edit {feature} {option}"))
    folder = docs_folder(feature, root)
    if folder:
        names = documents(folder)
        more = f", and {len(names) - FILES} more" if len(names) > FILES else ""
        lines.append(f"- Documents in {folder}: " + (", ".join(names[:FILES]) + more if names else "none yet"))
    notes = state_notes(root)
    if notes:
        lines.append("- Newest state notes: " + ", ".join(notes))
    last = decisions(config, folder)
    if last:
        lines.append("- Latest decisions:\n" + "\n".join("  - " + d for d in last))
    text = "\n".join(lines)
    return text if len(text) <= LIMIT else text[:LIMIT].rstrip() + f"… (cut; all of it: coworker feature facts {feature})"


def memory_project(root: str) -> str:
    """The project name notes are kept under: one name for a repo, its worktrees, and the folder that holds them.

    A session can end after its worktree was removed. The folder that held it
    still names the repo; for another folder, the nearest one that is left does.
    """
    at = Path(root)
    there = next(p for p in (at, *at.parents) if p.is_dir())
    main = main_folder(there)
    in_repo = (main / ".git").exists()
    if not (there == at and in_repo):
        for part in at.parts:
            if (repo := without_container(part)) != part:
                return repo
    return without_container(main.name if in_repo else at.name)
