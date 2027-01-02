"""`ww upgrade` gives a project's files their new names (walter-worker DSGN-T to DSGN-V).

Here are the private files, what makes the whole machine wait, and the report. project_files.py decides about one file
and moves it.
"""
from __future__ import annotations

import filecmp
import json
import os
import re
import stat
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import click

from . import backup, cli_check, config, migrate, places, project_files, shared_file
from .analytics.hooks import private_context
from .config import load_project_catalog
from .dashboard import live
from .features.worktree import _git, checkouts
from .models import ProjectEntry

PRIVATE, OLD_PRIVATE, SHARED = project_files.PRIVATE, project_files.OLD_PRIVATE, project_files.SHARED


@dataclass
class Report:
    old: list[str] = field(default_factory=list)     # what is older, so nothing is moved
    again: list[str] = field(default_factory=list)   # the sessions that have to be started again
    moved: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)  # a shared file outside git
    left: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    look: list[str] = field(default_factory=list)
    todo: list[str] = field(default_factory=list)

    def lines(self, dry_run: bool) -> list[str]:
        out = []
        if self.old:
            out += ["Nothing was moved, because an older session or program does not know the new names. Then run ww upgrade again; in a "
                    "terminal it asks whether to move the files although older sessions run:",
                    *(f"  {line}" for line in self.old)]
        for title, lines in (("Would be moved" if dry_run else "Moved", self.moved), ("Would be changed" if dry_run else "Changed", self.changed),
                             ("Left as it is", self.left), ("Errors", self.errors),
                             ("To look at", self.look), ("To start again, each edit is refused in them until then", self.again), ("Still to do", self.todo)):
            if lines:
                out += [f"{title}:", *(f"  {line}" for line in dict.fromkeys(lines))]
        return out + (["Nothing was changed: this was a dry run."] if dry_run else [])


def _is_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


# ── what is there ───────────────────────────────────────────────────────────


def real_checkouts(project: ProjectEntry) -> list[Path]:
    folder = Path(project.local_path).expanduser()
    found = [Path(os.path.realpath(c)) for c in (folder, *checkouts(folder)) if c.is_dir()]
    return list(dict.fromkeys(c for c in found if ".git" not in c.parts))  # for a submodule git names its folder in .git/modules


def old_private(folders: list[Path]) -> list[Path]:
    """The private files under their old name in these checkouts, their subfolders and the folders above them."""
    found = []
    for folder in folders:
        if (folder / ".git").exists():
            # Without --exclude-standard: also what git ignores. It does not look into another repository.
            listed = _git(folder, "ls-files", "-z", "--cached", "--others", "--", OLD_PRIVATE, f"**/{OLD_PRIVATE}").stdout.split("\0")
            found += [folder / name for name in listed if name]
        elif folder != Path(os.path.realpath(Path.home())):
            for at, inside, files in os.walk(folder):
                inside[:] = [name for name in inside if not os.path.lexists(os.path.join(at, name, ".git"))]
                found += [Path(at, OLD_PRIVATE)] if OLD_PRIVATE in files else []
        found += [up / OLD_PRIVATE for up in project_files.way_up(folder)]
    return [file for file in dict.fromkeys(found) if file.is_file() or file.is_symlink()]


# ── who is older (DSGN-V) ───────────────────────────────────────────────────


def _older_sessions(home: Path) -> tuple[list[str], str]:
    """The sessions that run with hooks from before the new names, wherever they are, and why nobody can say it, or ""."""
    folder = migrate.claude_dir(home) / "sessions"
    unreadable = "the list of the running sessions of Claude Code cannot be read, so nobody can say whether one is older: {}"
    out = []
    if folder.is_dir() or live._claude():
        try:
            for file in os.scandir(folder) if folder.is_dir() else ():
                if file.name.endswith(".json"):
                    json.loads(Path(file.path).read_text(encoding="utf-8"))
        except FileNotFoundError:  # that one ended just now
            pass
        except (OSError, ValueError) as error:
            return [], unreadable.format(error)
        running = live._quick() if live._processes() else None
        if running is None:
            return [], unreadable.format(folder)
        out = [f"the session of Claude Code {sid} in {entry.get('cwd') or 'an unknown folder'}: end it, or end it and go on with claude --resume {sid}"
               for sid, entry in running.items() if not private_context.handed_over(sid)]
    now = time.time()
    for path in live.live_dir().glob("*"):  # Codex has no list: the records of its hooks, as on the Live page
        try:
            record = live._read(path)
        except OSError:
            continue
        kept = places.folder() / "analytics" / "sessions" / path.name
        if record.get("agent") == "codex" and record.get("state") in live.OPEN and now - live._int(record.get("last")) <= live.RECENT_S \
                and kept.is_dir() and live.process_runs(kept) is not False and not private_context.handed_over(path.name):
            out.append(f"the session of Codex {path.name} in {record.get('cwd') or 'an unknown folder'}: end it, or end it and go on with "
                       f"codex resume {path.name}")
    return out, ""


def codex_plugin(home: Path) -> Path | None:
    """The folder of walter-worker's plugin in Codex, when it is installed and on. Codex keeps one version of it."""
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    try:
        text = (codex / "config.toml").read_text(encoding="utf-8")
    except OSError:
        return None
    for market, said in re.findall(r'(?ms)^\[plugins\."walter-worker@([^"\n]+)"\](.*?)(?=^\[|\Z)', text):
        folders = [f for f in (codex / "plugins" / "cache" / market / "walter-worker").glob("*") if f.is_dir()]
        if folders and not re.search(r"(?m)^\s*enabled\s*=\s*false", said):
            return max(folders, key=lambda f: f.stat().st_mtime)
    return None


def older_programs(home: Path) -> list[str]:
    """What on this machine does not know the new names and would start older sessions, each with what the user does about it."""
    out = []
    if (migrate.claude_dir(home) / "sessions").is_dir() or live._claude():
        if why := cli_check.no_hand_over(home, "shared"):
            out.append(f"Claude Code would not get the files under their new names: {why}")
    codex = codex_plugin(home)
    if codex and not cli_check.hands_over(codex, "shared"):
        out.append(f"the walter-worker plugin of Codex in {codex} is older: codex plugin marketplace upgrade walter-worker, "
                   "and codex plugin add walter-worker@walter-worker")
    try:
        opencode = config.opencode_enabled()
    except Exception:  # noqa: BLE001 - a damaged coworker.yaml does not say that the support is off
        opencode = True
    for plugin in cli_check._registered_plugins(home) if opencode else []:
        if plugin.is_dir() and not cli_check.hands_over(plugin.parents[1], "shared"):
            out.append(f"OpenCode loads an older walter-worker from {plugin.parents[1]}: update that checkout, and start OpenCode again")
    return out


# ── the move ────────────────────────────────────────────────────────────────


_kept: dict[Path, Path] = {}  # of this run: a file, and the folder that holds its copy from before the run


def copy(files: list[Path], label: str) -> Path:
    """Copies that only the user can read. OSError when one is not the same as its file. A file copied already in this
    run is not copied again: its first copy is the state before the run, and a second would go to a folder of its own,
    which `ww restore <label>` would take as the newest (review of part 2, probe p9)."""
    new = [file for file in files if file not in _kept]
    if not new:
        return _kept[files[0]]
    before = os.umask(0o077)
    try:
        folder = backup.snapshot(new, label, same_run=bool(_kept))  # one folder for the run, however long it takes
    finally:
        os.umask(before)
    for file in new:
        if not filecmp.cmp(file, folder / backup._mirror(file), shallow=False):
            raise OSError(f"the copy of {file} in {folder} is not the same")
        _kept[file] = folder
    return folder


def destination(old: Path, kinds: dict[Path, tuple[str, str]]) -> tuple[str, str]:
    """(the name the text of an old private file goes to, "") or ("", why nobody can say it) (DSGN-T, ARD-AL).

    AGENTS.local.md where git has an AGENTS.md for the folder, or the commit of a personal project will make one; else the
    user's own AGENTS.md. `kinds`: {top of a checkout: (name of its project, its kind)}.
    """
    folder = old.parent
    if os.path.lexists(folder / PRIVATE) or project_files.shared_in_git(folder):
        return PRIVATE, ""
    if not project_files.in_git(folder):
        return SHARED, ""
    said = _git(folder, "rev-parse", "--show-toplevel")
    top = Path(os.path.realpath(said.stdout.strip())) if said.returncode == 0 else None
    # Only at the top can the commit of a personal project make an AGENTS.md of its CLAUDE.md (DSGN-U). Whether it does is
    # seen in the commit it starts from, not in this checkout: a worktree's branch can be older than the CLAUDE.md.
    if top != Path(os.path.realpath(folder)):
        return (SHARED, "") if top else (PRIVATE, "")
    if project_files.tracked(folder / project_files.OLD_SHARED) is False and not _claude_at_start(top):
        return SHARED, ""
    name, kind = kinds.get(top, ("", ""))
    if kind in shared_file.KINDS:
        return (PRIVATE if kind == "personal" else SHARED), ""
    how = f"ww project edit {name} --kind personal, or --kind company" if name else "it is in no catalog project, so move it by hand"
    return "", f"where its text goes depends on the kind of {name or 'its repository'}, which is not known: {how}"


def _claude_at_start(top: Path) -> bool:
    """Whether the commit that the branch of `ww upgrade` would start from has a CLAUDE.md at the top. It is found from
    the main checkout of the repository, as shared_file does: without a remote it is the branch checked out there."""
    said = project_files._git(top, "worktree", "list", "--porcelain")
    main = Path(said.stdout.splitlines()[0][9:]) if said and said.returncode == 0 and said.stdout.startswith("worktree ") else top
    try:
        start, _, why = shared_file.start_of(main)
        return not why and project_files.OLD_SHARED in shared_file.files_at(main, start)
    except (OSError, shared_file.GitFailed):
        return False


def _append(old: Path, agents: Path) -> None:
    """The bytes of the old file at the end of the user's own AGENTS.md, in one step, then the old file goes. Its text
    stays in front byte for byte. A run stopped after the write finds the bytes there and appends nothing."""
    text, there = old.read_bytes(), agents.read_bytes()
    # Whoever may not read the old file may not read AGENTS.md once it holds the text: its mode becomes the narrower one,
    # before the text is written.
    mode = stat.S_IMODE(os.stat(agents).st_mode)
    narrower = mode & stat.S_IMODE(os.stat(old).st_mode) | stat.S_IRUSR | stat.S_IWUSR
    if narrower != mode:
        os.chmod(agents, narrower)
    if not project_files.ends_with(there, text):  # a run stopped after the write left the text at the end
        end = b"\r\n" if b"\r\n" in there else b"\n"
        config.write_whole(agents, (there + (end if there and not there.endswith(b"\n") else b"") + text).decode("utf-8"))
    os.unlink(old)


def move_private_files(folders: list[Path], report: Report, dry_run: bool,
                       kinds: dict[Path, tuple[str, str]] | None = None) -> tuple[list[Path], set[Path]]:
    """Move what is clearly a private file of the user. Returns the files that stay under the old name, and the folders
    whose text goes to AGENTS.local.md."""
    stay, go, local = [], [], set()
    for old in old_private(folders):
        into, why = destination(old, kinds or {})
        what, why = project_files.fate(old, into) if into else ("left", why)
        new = old.with_name(into or PRIVATE)
        if what in ("left", "error"):
            (report.errors if what == "error" else report.left).append(f"{old}: {why}")
            stay.append(old)
            continue
        local.update([old.parent] if into == PRIVATE else [])
        if not dry_run:
            try:
                project_files.make_ignored(new)
            except OSError as error:
                report.left.append(f"{old}: {error}")
                stay.append(old)
                continue
        at_end = into == SHARED and new.is_file() and what == "move"
        go.append((old, new, f"{old} -> {new}" + (", which had the same text" if what == "same" else ", at its end" if at_end else "")))
    if dry_run:
        report.moved += [line for *_, line in go]
        return stay, local
    if go:
        try:  # the user's own AGENTS.md too, before the text is appended to it
            copy([file for old, new, _ in go for file in (old, *([new] if new.name == SHARED and new.is_file() else []))], "project-files")
        except OSError as error:
            report.errors.append(f"no private file was moved, because the copies could not be made: {error}")
            return stay + [old for old, *_ in go], local
    if go or folders and not stay:  # before the first file: a run that is stopped goes on. Not when every file was left
        _switch()
    for old, new, line in go:
        try:
            if new.name == SHARED and new.is_file():
                _append(old, new)
                done = True
            else:
                done = project_files.move_private(old, new.name)
        except (OSError, UnicodeDecodeError) as error:
            done, why = False, getattr(error, "strerror", None) or str(error)
        else:
            why = f"a {new.name} with another text came in between"
        if done:
            report.moved.append(line)
        else:
            report.left.append(f"{old}: {why}")
            stay.append(old)
    return stay, local


# ── what to look at ─────────────────────────────────────────────────────────


def _lines(file: Path, wanted: re.Pattern) -> list[str]:
    try:
        text = file.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    return [f"{file}:{n}: {line.strip()[:160]}" for n, line in enumerate(text.splitlines(), 1) if wanted.search(line)]


def look_at(folders: list[Path], report: Report) -> None:
    home = Path(os.path.realpath(Path.home()))
    old, either = re.compile(re.escape(OLD_PRIVATE)), re.compile(rf"\b({re.escape(OLD_PRIVATE)}|{re.escape(project_files.OLD_SHARED)})")
    for line in report.moved:
        paths = [Path(part) for part in line.partition(", which")[0].partition(", at its end")[0].split(" -> ")]
        file = next((path for path in reversed(paths) if path.is_file()), None)
        report.look += [f"{said} (the text of that file is not taken in any more)" for said in _lines(file, project_files._TAKES_IN)] if file else []
    for folder in folders:
        for name in (project_files.SHARED, project_files.OLD_SHARED):
            report.look += [f"{said} (the file has a new name)" for said in _lines(folder / name, old)]
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    for file in (migrate.claude_dir(home) / project_files.OLD_SHARED, codex / project_files.SHARED):
        report.look += [f"{said} (your own file; it was only read)" for said in _lines(file, either)]


# ── all of it ───────────────────────────────────────────────────────────────


def own_in_git(projects, folders: dict[str, list[Path]], report: Report) -> None:
    """One line for each project whose own AGENTS.md in git this run wrote: a pull can put the team's in its place (ARD-AM)."""
    said = "\n".join(report.moved + report.changed)
    for project in projects:
        if any(str(own) in said for checkout in folders[project.name] for own in private_context.own_agents_in(str(checkout))):
            report.todo.append(f"{project.name}: a git pull that brings an {SHARED} of the team puts it in the place of yours without a "
                               f"word. The start of each session keeps a copy of yours in {places.folder() / 'backups' / 'own-agents-md'}, "
                               f"but rules that must not be lost are safer in {PRIVATE}")


def _switch() -> None:
    """From now on new private files have the new name too."""
    mark = project_files.switched()
    places.mkdir(mark.parent)
    mark.touch()


def _may_move(home: Path, report: Report, dry_run: bool) -> bool:
    """Whether every program knows the new names, and the user agrees to start the older sessions again."""
    report.old = older_programs(home)
    sessions, unknown = _older_sessions(home)
    report.old += [unknown] if unknown else []
    if sessions and not report.old and not dry_run and _is_terminal():
        click.echo("These sessions were started before walter-worker knew the new names. Once the files are moved, every edit is refused "
                   "in them until they are started again:")
        for line in sessions:
            click.echo(f"  {line}")
        if click.confirm("Move the files now?", default=False):
            report.again = sessions
            return True
    report.old += sessions
    return not report.old


def run(dry_run: bool, auto_confirm: bool = False) -> Report:
    # config took its paths from the home of the moment it was loaded. Is that another home than the one that counts now,
    # the catalog and the copies would be of another machine's files (the test that moved 46 real files, 2027-01-01).
    if Path(os.path.realpath(config.GLOBAL_DIR)) != Path(os.path.realpath(places.folder())):
        raise SystemExit(f"Nothing was moved: the folder of walter-worker is {places.folder()} for this home, but the program read "
                         f"its settings from {config.GLOBAL_DIR}. Start ww upgrade again from a shell with the home it is meant for.")
    home, report = Path.home(), Report()
    _kept.clear()
    projects = load_project_catalog().projects
    folders = {project.name: real_checkouts(project) for project in projects}
    report.left += [f"{p.name}: {p.local_path} is not there" for p in projects if not folders[p.name]]
    every = list(dict.fromkeys(folder for found in folders.values() for folder in found))
    if every and not _may_move(home, report, dry_run) and not dry_run:
        return report
    # --yes is no answer about the kind of a project, and neither is a run without a terminal (DSGN-U). It is asked before
    # the move, because where a private text goes can depend on it (ARD-AL).
    found = shared_file.kinds(projects, folders, report, ask=not dry_run and not auto_confirm and _is_terminal())
    kinds = {checkout: (p.name, found.get(p.name) or (p.kind if p.kind in shared_file.KINDS else "")) for p in projects
             for checkout in folders[p.name]}
    stay, local = move_private_files(every, report, dry_run, kinds)
    if every:
        look_at(every, report)
    shared_file.run(projects, folders, stay, report, dry_run, found, local)
    own_in_git(projects, folders, report)
    if report.moved and codex_plugin(home):
        report.todo.append("In Codex, approve the new hooks once: start codex and enter /hooks")
    return report
