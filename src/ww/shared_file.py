"""`ww upgrade` and the shared file, by the kind of the project (walter-worker DSGN-U).

A personal project's CLAUDE.md becomes AGENTS.md. A company's stays as it is (ARD-AL): the user's own AGENTS.md leads
to it, and only an AGENTS.md that the team tracks gets a sentence. Either change is one commit on a local branch, made in
a temporary worktree outside the project: the user's checkout is not touched, and nothing is pushed. Without an answer
about the kind nothing is done.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import click

from . import cli_check, config, places, project_files
from .models import ProjectEntry

SHARED, OLD_SHARED = project_files.SHARED, project_files.OLD_SHARED
PRIVATE, OLD_PRIVATE = project_files.PRIVATE, project_files.OLD_PRIVATE
KINDS = ("personal", "company")
BRANCH = project_files.BRANCH
#: The sentence at the end of a company's AGENTS.md, the team's or the user's own.
AGENTS_LINE = f"Read {OLD_SHARED} and {PRIVATE} in this folder too, when they are there."
#: The sentence at the end of a personal project's AGENTS.md when the private text went to AGENTS.local.md (ARD-AL).
PRIVATE_LINE = f"Read {PRIVATE} in this folder too, when it is there."
_NAMES_CLAUDE = re.compile(rb"(?<![\w.])" + re.escape(OLD_SHARED.encode()) + rb"\b")
LINK = "120000"
#: What other people of a personal project notice when CLAUDE.md is gone.
OTHERS = (f"other people of the project notice the change: a Claude Code older than 2.1.277 finds no shared rules any more, and "
          f"neither does somebody who keeps a {OLD_PRIVATE} of their own, because that file hides {SHARED}. They can rename it to "
          f"{PRIVATE}, or set \"Project instructions\" to {project_files.BOTH} in /config. Whether a service that reviews pull "
          f"requests with Claude reads {SHARED} is not known: if the project uses one, ask first")


class GitFailed(OSError):
    """Git did not do what it was asked; the message says what it said."""


@dataclass
class Plan:
    """What one commit does to the shared files."""
    change: dict[str, bytes | None] = field(default_factory=dict)  # the new bytes of a file; None: it goes
    did: list[str] = field(default_factory=list)      # in words
    by_hand: list[str] = field(default_factory=list)  # the same, as the user would do it
    takes_away: bool = False                          # CLAUDE.md goes
    renamed: bool = False                             # its text is AGENTS.md now
    why_not: str = ""                                 # there is no commit, and why


# ── the kind ────────────────────────────────────────────────────────────────


def needs_kind(folder) -> bool:
    """Whether what happens to the shared file depends on the kind: a committed CLAUDE.md, or an AGENTS.md that names the
    old private file."""
    claude = Path(folder, OLD_SHARED)
    if (claude.is_file() or claude.is_symlink()) and (not project_files.in_git(folder) or project_files.tracked(claude)):
        return True
    agents = Path(folder, SHARED)
    try:  # the user's own is a private file, whose text is no shared rule (ARD-AL)
        return OLD_PRIVATE in agents.read_text(encoding="utf-8", errors="replace") and not project_files.is_private(agents)
    except OSError:
        return False


def unknown(project: ProjectEntry) -> str:
    """What the report says about a project without a kind."""
    odd = f"the kind '{project.kind}' is neither personal nor company, so " if project.kind else ""
    return f"{project.name}: {odd}its kind is not known: ww project edit {project.name} --kind personal, or --kind company"


def _ask(project: ProjectEntry, folder: Path) -> str:
    about = [f"team {project.team}"] * bool(project.team) + [f"owners {', '.join(project.owners)}"] * bool(project.owners)
    said = click.prompt(f"Is {project.name} ({', '.join([str(folder), *about])}) a project of your own or of your company? personal: "
                        f"its {OLD_SHARED} becomes {SHARED}; company: it stays as it is, and your own {SHARED} leads to it. "
                        "[personal/company, Enter: not now]",
                        default="", show_default=False)
    return said.strip().lower() if said.strip().lower() in KINDS else ""


def _keep(name: str, kind: str) -> None:
    with config.catalog_alone():
        catalog = config.load_project_catalog()
        for project in catalog.projects:
            if project.name == name:
                project.kind = kind
        config.save_project_catalog(catalog)


def kinds(projects: list[ProjectEntry], folders: dict[str, list[Path]], report, ask: bool) -> dict[str, str]:
    """The kind of each project whose shared file depends on it. At a terminal the user is asked once and the answer kept."""
    found = {}
    for project in projects:
        if not folders[project.name] or not needs_kind(folders[project.name][0]):
            continue
        kind = project.kind if project.kind in KINDS else _ask(project, folders[project.name][0]) if ask else ""
        if kind and kind != project.kind:
            _keep(project.name, kind)
        if kind:
            found[project.name] = kind
        else:
            report.todo.append(f"{unknown(project)}. Until then nothing is done with its {OLD_SHARED}")
    return found


# ── what the commit does ────────────────────────────────────────────────────


def names_claude(text: bytes) -> bool:
    return bool(_NAMES_CLAUDE.search(text))


def _appended(text: bytes, lines: list[str]) -> bytes:
    end = b"\r\n" if b"\r\n" in text else b"\n"
    return text + (end if text and not text.endswith(b"\n") else b"") + b"".join(line.encode() + end for line in lines)


def _only_takes_in(text: bytes) -> bool:
    return text.decode("utf-8-sig", errors="replace").strip() == f"@{SHARED}"


def plan(kind: str, found: dict[str, tuple[str, bytes]], agents_tracked: bool = True, names_private: bool = False) -> Plan:
    """What the commit does, from the two files as they are where it starts: {name: (mode, bytes)}. `names_private`: a
    checkout has an AGENTS.local.md, which the AGENTS.md of the commit has to name (ARD-AL)."""
    links = [name for name, (mode, _) in found.items() if mode == LINK]
    if links:
        return Plan(why_not=f"{links[0]} is a link, so nothing is changed")
    claude, agents = (found[name][1] if name in found else None for name in (OLD_SHARED, SHARED))
    out = Plan()
    if kind == "company":  # the team's CLAUDE.md is not changed (ARD-AL)
        if claude is None:  # Claude Code reads AGENTS.md by itself
            return out
        if agents_tracked and agents is not None and (not names_claude(agents) or names_private and PRIVATE.encode() not in agents):
            out.change[SHARED] = _appended(agents, [AGENTS_LINE])
            out.did.append(f"adds at the end of {SHARED} that {OLD_SHARED} is to be read too")
            out.by_hand.append(f"add at the end of {SHARED} the line: {AGENTS_LINE}")
        return out
    if claude is not None and agents is not None and agents.strip() and not _only_takes_in(claude):
        return Plan(why_not=f"both {OLD_SHARED} and {SHARED} have text of their own. Move what is still needed into {SHARED} "
                            f"by hand, and remove {OLD_SHARED}")
    if claude is not None:
        out.takes_away, out.change[OLD_SHARED] = True, None
        if _only_takes_in(claude):
            out.did.append(f"removes {OLD_SHARED}, which only took in {SHARED}")
            out.by_hand.append(f"git rm {OLD_SHARED}")
        else:
            agents = out.change[SHARED] = claude
            out.renamed = True
            out.did.append(f"renames {OLD_SHARED} to {SHARED}")
            out.by_hand.append(f"git mv {OLD_SHARED} {SHARED}")
    if agents is not None and OLD_PRIVATE.encode() in agents:
        agents = out.change[SHARED] = agents.replace(OLD_PRIVATE.encode(), PRIVATE.encode())
        out.did.append(f"names {PRIVATE} in the lines of {SHARED} that named {OLD_PRIVATE}")
        out.by_hand.append(f"in {SHARED} write {PRIVATE} for {OLD_PRIVATE}")
    if agents is not None and names_private and PRIVATE.encode() not in agents:
        out.change[SHARED] = _appended(agents, [PRIVATE_LINE])
        out.did.append(f"adds at the end of {SHARED} that {PRIVATE} is to be read too")
        out.by_hand.append(f"add at the end of {SHARED} the line: {PRIVATE_LINE}")
    return out


def _below(name: str) -> bool:
    """A CLAUDE.md in a subfolder, or a .claude/CLAUDE.md anywhere."""
    return name.endswith(f"/{OLD_SHARED}")


def obstacles(folders: list[Path], stay: list[Path], top: Path | None = None, start: str = "") -> list[str]:
    """What keeps a personal project from losing its CLAUDE.md: a session would lose the shared rules by it."""
    from .move_files import old_private
    kept = set(stay)
    out = [f"{file} is a private file under its old name, and it would hide {SHARED}; the report says why it was not moved"
           for file in old_private(folders) if file in kept]
    if top:
        there = [name for name in _run(top, "ls-tree", "-r", "-z", "--name-only", start).stdout.decode(errors="surrogateescape").split("\0")
                 if _below(name)]
        out += [f"git tracks {name} in the commit it would start from, and in a session there it would hide {SHARED}: move its text "
                "by hand" for name in there]
        for folder in folders:
            listed = _run(folder, "ls-files", "-z").stdout.decode(errors="surrogateescape").split("\0")
            out += [f"git tracks {folder / name}, and in a session there it would hide {SHARED}: move its text by hand"
                    for name in listed if _below(name) and name not in there]
    if old := cli_check._old_claude(Path.home()):
        out.append(old)
    if why := project_files.claude_settings(top or folders[0])[1]:
        out.append(f"{why} keeps Claude Code from reading {SHARED}")
    return list(dict.fromkeys(out))


# ── git ─────────────────────────────────────────────────────────────────────


def _run(folder, *args, hooks: bool = False) -> subprocess.CompletedProcess:
    """Git in the folder. Only a commit runs the repository's hooks; nothing else starts a program of its config."""
    options = ("--no-optional-locks", "-c", "core.fsmonitor=false") if hooks else project_files.SAFE
    return subprocess.run(["git", *options, "-C", str(folder), *args], capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=600 if hooks else 60)


def _must(folder, *args) -> str:
    said = _run(folder, *args)
    if said.returncode:
        raise GitFailed(f"git {args[0]} in {folder} said: {said.stderr.decode(errors='replace').strip()}")
    return said.stdout.decode(errors="surrogateescape").strip()


def start_of(top: Path) -> tuple[str, str, str]:
    """(the commit the branch starts from, where it is, "") or ("", "", why it cannot be told and what to do).

    The remote's default branch as last fetched; the checked-out branch only when there is no remote, because that
    one can hold unfinished work.
    """
    remotes = _must(top, "remote").split()
    if not remotes:
        head = _run(top, "rev-parse", "--verify", "-q", "HEAD^{commit}").stdout.decode().strip()
        branch = _run(top, "symbolic-ref", "-q", "--short", "HEAD").stdout.decode().strip()
        return (head, f"the branch {branch or 'HEAD'} that is checked out", "") if head else ("", "", "the repository has no commit yet")
    remote = remotes[0]
    if len(remotes) > 1:
        remote = _run(top, "config", "checkout.defaultRemote").stdout.decode().strip()
        if remote not in remotes:
            return "", "", (f"it has {len(remotes)} remotes, and git's setting checkout.defaultRemote names none of them: "
                            f"git -C {top} config checkout.defaultRemote <the remote that counts>")
    ref = _run(top, "symbolic-ref", "-q", f"refs/remotes/{remote}/HEAD").stdout.decode().strip()
    commit = _run(top, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}").stdout.decode().strip() if ref else ""
    if not commit:
        return "", "", (f"git does not know which branch of {remote} is its default one, or it names a branch that is gone: "
                        f"git -C {top} remote set-head {remote} -a")
    return commit, ref.removeprefix("refs/remotes/"), ""


def files_at(top: Path, start: str) -> dict[str, tuple[str, bytes]]:
    """CLAUDE.md and AGENTS.md at the top of the commit: {name: (mode, bytes)}."""
    found = {}
    for entry in _run(top, "ls-tree", "-z", start, "--", OLD_SHARED, SHARED).stdout.split(b"\0"):
        meta, _, name = entry.partition(b"\t")
        if meta and meta.split()[1] == b"blob":
            found[name.decode()] = (meta.split()[0].decode(), _run(top, "cat-file", "blob", meta.split()[2].decode()).stdout)
    return found


def worktrees() -> Path:
    """Where the temporary worktrees are made; what a stopped run leaves there is named by the next one."""
    return Path(places.folder(), "shared-file")


def leftovers(top: Path) -> list[str]:
    inside = os.path.realpath(worktrees()) + os.sep
    listed = _run(top, "worktree", "list", "--porcelain").stdout.decode(errors="surrogateescape").splitlines()
    return [line[9:] for line in listed if line.startswith("worktree ") and os.path.realpath(line[9:]).startswith(inside)]


def _commit(tmp: Path, start: str, todo: Plan, message: str) -> tuple[str, str]:
    _must(tmp, "read-tree", start)  # the index of the start; of the files only those that change are written out
    for name, data in todo.change.items():
        if data is None:
            _must(tmp, "rm", "-q", "--cached", "--", name)
        else:
            (tmp / name).write_bytes(data)
            # -f: the exclude of the repository, which all its worktrees share, can name /AGENTS.md for the user's own
            # one of another checkout; what is added is the text of the plan, never that file
            _must(tmp, "add", "-f", "--", name)
    said = _run(tmp, "commit", "-q", "-m", message, hooks=True)
    if said.returncode:
        return "", (said.stdout + said.stderr).decode(errors="replace").strip()
    made = _must(tmp, "rev-parse", "HEAD")
    _must(tmp, "branch", "--no-track", BRANCH, made)
    return made, ""


def _drop(top: Path, tmp: Path) -> None:
    if _run(top, "worktree", "remove", "--force", str(tmp)).returncode:
        shutil.rmtree(tmp, ignore_errors=True)
        _run(top, "worktree", "prune")


def make(top: Path, start: str, todo: Plan, message: str) -> tuple[str, str]:
    """One commit on the new branch, made in a temporary worktree: (the commit, "") or ("", what refused it).

    The branch is made only after the commit, so a hook that refuses leaves neither a branch nor a worktree.
    """
    places.mkdir(worktrees())
    tmp = Path(tempfile.mkdtemp(prefix=f"{top.name}-", dir=worktrees()))
    try:
        _must(top, "worktree", "add", "-q", "--detach", "--no-checkout", str(tmp), start)  # no checkout: no post-checkout hook
    except GitFailed:
        tmp.rmdir()
        raise
    try:
        return _commit(tmp, start, todo, message)
    finally:
        _drop(top, tmp)


# ── the user's own AGENTS.md in a company project ───────────────────────────


def linked(folders: list[Path]) -> Path | None:
    """A checkout in which one of the two shared files is a link to the other: every agent reads the one text already."""
    return next((folder for folder in folders if project_files.same_file(folder / OLD_SHARED, folder / SHARED)
                 and (folder / OLD_SHARED).is_symlink() != (folder / SHARED).is_symlink()), None)


def own_agents(name: str, folders: list[Path], at_start: dict[str, tuple[str, bytes]] | None, report, dry_run: bool) -> bool:
    """The user's own AGENTS.md in each checkout of a company project (DSGN-U). It says that CLAUDE.md is to be read too,
    git ignores it, and it is in no commit. `at_start`: the shared files of the commit the branch starts from, or None
    outside git."""
    from .move_files import copy
    done = False
    for folder in folders:
        claude, agents = folder / OLD_SHARED, folder / SHARED
        if not claude.is_file() or claude.is_symlink() or agents.is_symlink():
            continue
        there = agents.is_file()
        if there and at_start is not None and project_files.tracked(agents) is not False:
            continue  # the company's: the commit on the branch adds the sentence
        if not there and at_start is not None and SHARED in at_start:
            continue  # git brings the team's with the next merge, and would put it in the place of a file made here
        text = agents.read_bytes() if there else b""
        try:
            new = None if names_claude(text) else _appended(text, [AGENTS_LINE]).decode("utf-8")
        except UnicodeDecodeError:
            report.left.append(f"{name}: {agents} is not text in UTF-8, so it does not get the sentence that leads to {OLD_SHARED}")
            continue
        done, what = True, f"{name}: {agents} " + ("gets at its end" if there else "is made, with") + f" the sentence that leads to {OLD_SHARED}"
        if dry_run:
            report.changed += [what] if new is not None else []
            continue
        # Also one that names CLAUDE.md already: it is the user's own
        if at_start is not None and not project_files.ignore(folder, SHARED, f".{SHARED}.*.tmp", anchored=True):
            report.left.append(f"{name}: {agents} was not {'changed' if there else 'made'}: {project_files.stays_visible(agents) or 'git does not ignore it'}")
            continue
        if new is not None:
            kept = copy([agents], "project-files") if there else None
            config.write_whole(agents, new)
            report.changed.append(f"{what}. Git ignores it, and it is in no commit" + (f"; the file as it was is in {kept}" if kept else ""))
    return done  # the line about a git pull is move_files.own_in_git's, for every kind


# ── one project ─────────────────────────────────────────────────────────────


def _in_git(name: str, kind: str, top: Path, folders: list[Path], stay: list[Path], report, dry_run: bool, local: bool = False) -> None:
    report.todo += [f"{name}: {left} is a temporary worktree that a stopped ww upgrade left: git -C {top} worktree remove --force {left}"
                    for left in leftovers(top)]
    start, where, why = start_of(top)
    if why:
        report.todo.append(f"{name}: no branch was made, because {why}")
        return
    found = files_at(top, start)
    todo = plan(kind, found, names_private=local)
    untracked = [folder / OLD_SHARED for folder in folders if (folder / OLD_SHARED).is_file() and project_files.tracked(folder / OLD_SHARED) is False]
    if kind == "personal" and untracked and todo.change:
        todo = Plan(why_not=f"{untracked[0]} is not tracked by git: it is somebody's private file")
    if todo.why_not:
        report.left.append(f"{name}: no branch was made: {todo.why_not}")
        return
    if kind == "company":
        if at := linked(folders):
            report.left.append(f"{name}: nothing was changed: in {at} one of {OLD_SHARED} and {SHARED} is a link to the other, so every "
                               "agent reads the one text")
            return
        own_agents(name, folders, found, report, dry_run)
    if not todo.change:
        return
    if todo.takes_away and (stops := obstacles(folders, stay, top, start)):
        report.left += [f"{name}: {OLD_SHARED} stays, and no branch was made, because {stop}" for stop in stops]
        return
    if kind == "personal" and todo.change.get(SHARED) is not None and (owns := _own_in_the_way(folders)):
        if not _to_private(name, owns, report, dry_run):
            return
        todo = plan(kind, found, names_private=True)
    if _run(top, "show-ref", "--verify", "-q", f"refs/heads/{BRANCH}").returncode == 0:
        report.todo.append(f"{name}: the branch {BRANCH} in {top} is there already and was left as it is. To look at it: git -C {top} "
                           f"show {BRANCH}; when it is merged or not wanted: git -C {top} branch -D {BRANCH}, and ww upgrade again")
        return
    short, date = _must(top, "log", "-1", "--format=%h%n%ci", start).split("\n")
    starts = f"It starts from {short} of {date} on {where}" + (", as git last fetched it" if "checked out" not in where else "")
    if dry_run:
        report.todo.append(f"{name}: would make the branch {BRANCH} in {top}, which {', and '.join(todo.did)}. {starts}")
        return
    message = f"chore: the shared rules are in {SHARED}" if kind == "personal" else f"chore: {OLD_SHARED} leads to {SHARED} and {PRIVATE}"
    made, refused = make(top, start, todo, f"{message}\n\nMade by ww upgrade: it {', and '.join(todo.did)}.")
    if refused:
        said = "\n      ".join(refused.splitlines())
        report.todo.append(f"{name}: no branch was made, because the commit was refused. Git said:\n      {said}\n    To make the change "
                           f"by hand, on a new branch from {where}: {'; '.join(todo.by_hand)}; then git commit")
        return
    report.todo.append(f"{name}: the branch {BRANCH} in {top} {', and '.join(todo.did)}. {starts}. To look at it: git -C {top} show "
                       f"{BRANCH}; to throw it away: git -C {top} branch -D {BRANCH}. It follows no remote branch and was not pushed: "
                       "merge it the way of every change, by a pull request where the project has them")
    if todo.takes_away:
        report.todo.append(f"{name}: {OTHERS}")


def _own_in_the_way(folders: list[Path]) -> list[Path]:
    """The user's own AGENTS.md at the top of each checkout, where the branch makes one that git tracks: git ignores the
    user's, so a merge puts the team's in its place without a word."""
    from .analytics.hooks import private_context
    return [own for folder in folders if (own := private_context.own_agents(str(folder))) is not None]


def _to_private(name: str, owns: list[Path], report, dry_run: bool) -> bool:
    """Move the text of each own AGENTS.md in the way to AGENTS.local.md, after a copy, as a private file is moved where
    git has an AGENTS.md (ARD-AL, ARD-AM). False, and nothing more is done for the project, when one cannot be moved."""
    from .move_files import _append, copy
    lines = [f"{own} -> {own.with_name(PRIVATE)}, because the branch {BRANCH} makes an {SHARED} that git tracks there"
             + (", at its end" if own.with_name(PRIVATE).is_file() else "") for own in owns]
    if dry_run:
        report.moved += lines
        return True
    try:
        for own in owns:
            project_files.make_ignored(own.with_name(PRIVATE))
        copy([file for own in owns for file in (own, own.with_name(PRIVATE)) if file.is_file()], "project-files")
        for own, line in zip(owns, lines):
            local = own.with_name(PRIVATE)
            if local.is_file() and not project_files.same_file(own, local):
                _append(own, local)
            elif not project_files.move_private(own, PRIVATE):
                raise OSError(f"a {PRIVATE} with another text came in between in {own.parent}")
            report.moved.append(line)
    except (OSError, UnicodeDecodeError) as error:
        report.left.append(f"{name}: no branch was made, because {own} could not be moved to {PRIVATE}: "
                           f"{getattr(error, 'strerror', None) or error}")
        return False
    return True


def _outside_git(name: str, kind: str, folder: Path, stay: list[Path], report, dry_run: bool) -> None:
    """There is no branch to look at: a copy, and then the file is changed."""
    from .move_files import copy
    found = {}
    for file in (folder / OLD_SHARED, folder / SHARED):
        if file.is_symlink() or file.is_file():
            found[file.name] = (LINK, b"") if file.is_symlink() else ("100644", file.read_bytes())
    todo = plan(kind, found, agents_tracked=False)
    if kind == "personal" and todo.why_not and not any(mode == LINK for mode, _ in found.values()):
        todo = _joined(found[OLD_SHARED][1], found[SHARED][1])
    if kind == "company" and not todo.why_not:
        own_agents(name, [folder], None, report, dry_run)
    if todo.why_not or not todo.change:
        report.left += [f"{name}: nothing was changed: {todo.why_not}"] if todo.why_not else []
        return
    if todo.takes_away and (stops := obstacles([folder], stay)):
        report.left += [f"{name}: {folder / OLD_SHARED} stays, because {stop}" for stop in stops]
        return
    what = f"{folder / OLD_SHARED} -> {folder / SHARED}" if todo.renamed else f"{folder}: {', and '.join(todo.did)}"
    if dry_run:
        report.changed.append(f"{name}: {what}, outside git")
        return
    try:
        texts = {file: data.decode("utf-8") for file, data in todo.change.items() if data is not None}
    except UnicodeDecodeError:
        report.left.append(f"{name}: nothing was changed: a shared file in {folder} is not text in UTF-8")
        return
    kept = copy([folder / file for file in todo.change if (folder / file).is_file()], "project-files")
    for file, text in texts.items():
        config.write_whole(folder / file, text)
    for file in (file for file, data in todo.change.items() if data is None):
        (folder / file).unlink()
    report.changed.append(f"{name}: {what}, outside git; the old file is in {kept}")
    if todo.takes_away:
        report.todo.append(f"{name}: {OTHERS}")


def _joined(claude: bytes, agents: bytes) -> Plan:
    """Outside git both files are the user's own, and the private text went into AGENTS.md before: the shared rules come
    first in one AGENTS.md, and CLAUDE.md goes (ARD-AM). A run stopped before CLAUDE.md went finds them at the top already."""
    joined = agents if agents.startswith(claude) else claude + (b"\n" if claude and not claude.endswith(b"\n") else b"") + agents
    return Plan(change={SHARED: joined, OLD_SHARED: None}, did=[f"puts the text of {OLD_SHARED} at the top of {SHARED}"],
                by_hand=[f"put the text of {OLD_SHARED} at the top of {SHARED}, then remove {OLD_SHARED}"], takes_away=True, renamed=True)


def run(projects: list[ProjectEntry], folders: dict[str, list[Path]], stay: list[Path], report, dry_run: bool, found: dict[str, str],
        local: set[Path] = frozenset()) -> None:
    """The shared file of each catalog project whose kind is known (`found`, from kinds). `stay`: the private files that
    keep their old name; `local`: the folders whose private text went to AGENTS.local.md in this run."""
    for name, kind in found.items():
        folder = folders[name][0]
        names_private = any(c in local or (c / PRIVATE).is_file() for c in folders[name])
        try:
            said = _run(folder, "rev-parse", "--show-toplevel")
            if said.returncode == 0:
                _in_git(name, kind, Path(said.stdout.decode().strip()), folders[name], stay, report, dry_run, names_private)
            elif project_files.in_git(folder):
                report.left.append(f"{name}: git does not answer in {folder}, so its shared file stays as it is: "
                                   f"{said.stderr.decode(errors='replace').strip()}")
            else:
                _outside_git(name, kind, folder, stay, report, dry_run)
        except (OSError, subprocess.SubprocessError) as error:
            report.errors.append(f"{name}: its shared file stays as it is: {error}")
