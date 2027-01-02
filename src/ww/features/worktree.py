"""One git worktree per feature.

The project's own checkout stays on its default branch. Each feature gets a
copy beside it, on its own branch. When the original checkout already sits in
its own `<name>-worktrees` folder, features go next to it there, named with
the project as prefix so every folder says which project it belongs to:

    ~/project/app-worktrees/app/              the original checkout
    ~/project/app-worktrees/app-<feature>/    branch feat/<feature>

Otherwise the `-worktrees` folder is made beside the original:

    ~/project/app/                        the original checkout
    ~/project/app-worktrees/<feature>/    branch feat/<feature>

Sessions that share one checkout switch branches under each other. A worktree
per feature gives every piece of work its own folder, its own branch and its
own CLAUDE.local.md, while paths that point at the original keep working.
"""
from __future__ import annotations

import os
import shlex
import subprocess
from contextlib import suppress
from pathlib import Path

from .. import project_files
from ..config import write_whole


def _git(cwd: Path, *args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "safe.bareRepository=explicit", "-C", str(cwd), *args], capture_output=True, text=True, timeout=timeout
    )


def main_checkout(project_dir: Path) -> Path | None:
    """The original checkout that `project_dir` belongs to, or None.

    `project_dir` must itself be the top folder of a checkout (the original or
    one of its worktrees). A subfolder of some larger repository is not a
    project of its own, so it gets no worktree.
    """
    project_dir = Path(project_dir).resolve()
    top = _git(project_dir, "rev-parse", "--show-toplevel")
    # Only the line end goes: a folder named ".git" and a tab is not ".git".
    if top.returncode != 0 or Path(top.stdout.removesuffix("\n")).resolve() != project_dir:
        return None
    common = _git(project_dir, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common.returncode != 0:
        return None
    git_dir = Path(common.stdout.removesuffix("\n"))
    return git_dir.parent if git_dir.name == ".git" else None


def checkouts(project_dir: Path) -> list[Path]:
    """Every checkout of a repo: the original and each of its worktrees.

    A folder that is not a git checkout comes back alone; a missing folder
    gives an empty list.
    """
    if not project_dir.is_dir():
        return []
    listed = _git(project_dir, "worktree", "list", "--porcelain")
    if listed.returncode != 0:
        return [project_dir]
    prefix = "worktree "
    paths = [Path(line[len(prefix):]) for line in listed.stdout.splitlines() if line.startswith(prefix)]
    return paths or [project_dir]


def worktree_dir(main: Path, feature: str) -> Path:
    if main.parent.name == f"{main.name}-worktrees":
        return main.parent / f"{main.name}-{feature}"
    return main.parent / f"{main.name}-worktrees" / feature


def feature_branch(feature: str) -> str:
    return f"feat/{feature}"


def _has_branch(main: Path, branch: str) -> bool:
    return _git(main, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0


def _base_ref(main: Path) -> str:
    """Where a new feature branch starts: the remote's default branch when
    there is one, else whatever the original checkout has checked out."""
    if _git(main, "remote", "get-url", "origin").returncode == 0:
        try:
            _git(main, "fetch", "--quiet", "origin", timeout=30)
        except subprocess.TimeoutExpired:
            pass
        head = _git(main, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
        if head.returncode == 0 and head.stdout.strip():
            return head.stdout.strip()
    return "HEAD"


def _on_origin(main: Path, branch: str) -> bool:
    """Whether the remote has the branch: another machine pushed it. Asked after `_base_ref` has fetched.

    What git keeps here of a remote branch stays when the branch is deleted there, so
    the remote is asked. When it cannot be reached, what is known here counts.
    """
    if _git(main, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{branch}").returncode != 0:
        return False
    try:
        asked = _git(main, "ls-remote", "--exit-code", "--heads", "origin", f"refs/heads/{branch}", timeout=30)
    except subprocess.TimeoutExpired:
        return True
    return asked.returncode != 2  # 2: the remote answered and has no such branch


def ensure_worktree(project_dir: Path, feature: str) -> tuple[Path, str] | None:
    """Make sure the feature has its worktree; return (path, what happened).

    Returns None when `project_dir` is not a git checkout with at least one
    commit. Raises RuntimeError when git refuses, for example because the
    branch is checked out somewhere else.
    """
    main = main_checkout(Path(project_dir))
    if main is None:
        return None
    if _git(main, "rev-parse", "--verify", "--quiet", "HEAD").returncode != 0:
        return None

    target = worktree_dir(main, feature)
    branch = feature_branch(feature)
    if (target / ".git").exists():
        return target, f"worktree already at {target}"

    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists() and target in checkouts(main):
        _git(main, "worktree", "remove", str(target))  # its folder was deleted by hand; git still lists it
    taken = ""
    if _has_branch(main, branch):
        made = _git(main, "worktree", "add", str(target), branch)
    else:
        base = _base_ref(main)
        if _on_origin(main, branch):
            taken = f", taken from origin/{branch}"
            made = _git(main, "worktree", "add", "--track", "-b", branch, str(target), f"origin/{branch}")
        else:
            made = _git(main, "worktree", "add", "-b", branch, str(target), base)
    if made.returncode != 0:
        raise RuntimeError(made.stderr.strip() or "git worktree add failed")

    copy_notes(target)
    return target, f"created worktree {target} on branch {branch}{taken}"


def left_over(repos: list[Path], feature: str, had_block: set[Path]) -> tuple[list[str], list[str]]:
    """What a removed feature leaves in these repos: lines that name it, and the commands that remove it.

    Its worktrees are the folder `ensure_worktree` makes, the checkouts of its
    branch, and those whose private file named it (`had_block`). The original
    checkout is none. Of the branches only the feature's own is named: another
    one that held the feature may hold other work.
    """
    lines, commands = [], []
    branch = feature_branch(feature)
    for main in repos:
        for path in checkouts(main)[1:]:
            on = current_branch(path) if path.is_dir() else None
            if path.is_dir() and (path == worktree_dir(main, feature) or on == branch or path in had_block):
                lines.append(f"worktree {path}" + (f" on branch {on}" if on else ""))
                commands.append(shlex.join(["git", "-C", str(main), "worktree", "remove", str(path)]))
        if _has_branch(main, branch):
            lines.append(f"branch {branch} in {main}")
            commands.append(shlex.join(["git", "-C", str(main), "branch", "-d", branch]))
    return lines, commands


def copy_notes(target: Path) -> None:
    """Give a worktree the project notes of the original checkout.

    A private file is not tracked, so git does not carry it over. The copy has the name the
    file has there. The feature block stays behind: the original's feature is not the worktree's.
    """
    from ..templates.local_claude_md import drop_feature_blocks

    main = main_checkout(target)
    if main is None or main == Path(target).resolve():
        return
    # The user's own AGENTS.md, which git ignores and does not bring either (walter-worker DSGN-U). It is a private file
    # too (ARD-AL), so its feature stays behind.
    own = main / project_files.SHARED
    if own.is_file() and not own.is_symlink() and not os.path.lexists(target / own.name) and project_files.is_ours(own) \
            and project_files.ignored(target, own.name):
        with suppress(FileExistsError, UnicodeDecodeError):  # another command was faster; a file that is no text stays where it is
            write_whole(target / own.name, drop_feature_blocks(own.read_text(encoding="utf-8")), like=own)
    if any(file.name in project_files.PRIVATE_NAMES for file in project_files.private_files(target)):
        return
    for source in (file for file in project_files.private_files(main) if file.name in project_files.PRIVATE_NAMES):
        with suppress(FileExistsError):  # another command was faster
            write_whole(target / source.name, drop_feature_blocks(source.read_text(encoding="utf-8")), like=source)


def current_branch(path: Path) -> str | None:
    """The branch checked out at `path`, or None outside git or on a detached HEAD."""
    shown = _git(Path(path), "branch", "--show-current")
    return (shown.stdout.strip() or None) if shown.returncode == 0 else None
