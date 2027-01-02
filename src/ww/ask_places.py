"""Where a tool's program may lie, and what of the caller's environment it gets (walter-worker-swarm PRD-AP, DSGN-Y).

A session can put a program of a tool's name into a folder that it can write in. Such a program is not started.
Everything here compares paths: no program is started to find out, also not `git`, which reads settings of the folder.
"""
from __future__ import annotations

import os
from pathlib import Path

from . import places

#: Codex lets a session write here, whatever TMPDIR says.
SYSTEM_TMP = Path("/tmp")
SYSTEM_PATH = ("/usr/local/bin", "/usr/bin", "/bin")
#: The file of this running code; a test puts one of its own here.
CODE = __file__
#: What the user agreed to with the rule for Codex, in our folder.
RECORD = "codex-rule.json"
_PASSED_ON = ("HOME", "USER", "LOGNAME", "SHELL", "TERM", "TMPDIR", "LANG", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
              "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy",
              "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS")


def own_folder() -> Path | None:
    """The folder of walter-worker that the running code was built into, or None for the files of a checkout."""
    return next((at.parent for at in Path(CODE).resolve().parents if at.name == "tools"), None)


def agreed_variables() -> dict[str, str]:
    """The variables that the allowed form of `ww ask` works with later: those that a tool gets, and the two folders with a login.

    A login that is itself in a variable is not among them: it would stand in a file, or a session could put in one of its own.
    """
    return {name: value for name, value in os.environ.items()
            if name in _PASSED_ON + ("CLAUDE_CONFIG_DIR", "XDG_DATA_HOME") and name not in ("TMPDIR", "TERM") or name.startswith("LC_")}


def below(path: Path, top: Path) -> bool:
    return path == top or top in path.parents


def projects() -> list[Path]:
    """The folders of the catalog. The home folder and what lies above it are no project, as for the settings."""
    from . import config

    try:
        tops = [Path(os.path.expanduser(p.local_path)).resolve() for p in config.load_project_catalog().projects]
    except Exception:  # noqa: BLE001 - a catalog that cannot be read lists nothing
        return []
    home = Path.home().resolve()
    return [top for top in tops if not below(home, top)]


def _checkout(folder: Path) -> tuple[Path, Path] | None:
    """The checkout a folder is in, and the one that it is a worktree of: the same when it is none. The home folder is no checkout."""
    home = Path.home().resolve()
    for at in (folder, *folder.parents):
        if below(home, at):
            return None
        mark = at / ".git"
        if mark.is_dir():
            return at, at
        # Here what the file says is enough: a false one only leads to one more refusal.
        if shared := places.named_by_git_file(at):
            return at, shared.parent.parent.parent if shared.parent.name == "worktrees" else at
    return None


def _hops(path: Path) -> list[Path]:
    """The place of the file and of every link on the way to it, also of one in the place of a folder."""
    found, at, todo = [], Path("/"), list(path.absolute().parts[1:])
    while todo and len(found) < 40:
        part = todo.pop(0)
        if part == "..":
            at = at.parent
        elif not (at / part).is_symlink():
            at /= part
        else:
            found.append(at / part)
            goes = Path(os.readlink(at / part))
            at, todo = Path("/") if goes.is_absolute() else at, [*goes.parts[goes.is_absolute():], *todo]
    return [*found, path.resolve()]


def lies_in(path: Path, tops: list[Path]) -> Path | None:
    """The first of these folders, or the worktree of a project of the catalog, in which the file or a link on the way to it lies."""
    catalog = projects()
    for hop in _hops(path):
        for top in tops:
            if below(hop, top):
                return top
        found = _checkout(hop.parent)
        if found and any(below(found[1], top) for top in catalog):
            return found[0]
    return None


def session_can_write(path: Path, cwd: Path) -> Path | None:
    """The folder in which a session writes and in which this file, or a link on the way to it, lies."""
    cwd = cwd.resolve()
    tops = [*projects(), SYSTEM_TMP.resolve()]
    if named := os.environ.get("TMPDIR"):
        tops.append(Path(named).resolve())
    if not below(Path.home().resolve(), cwd):
        tops += [cwd, *(_checkout(cwd) or ())]
    return lies_in(path, tops)


def find(program: str, cwd: Path) -> tuple[Path | None, str]:
    """The first program of this name on the PATH, or why it cannot be started. No later one takes the place of a refused one."""
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        path = Path(cwd, entry, program)
        if not path.is_file() or not os.access(path, os.X_OK):
            continue
        if not os.path.isabs(entry):
            return None, f"it is not started, because the entry {entry!r} of the PATH is no full path: the first `{program}` is {path}"
        if top := session_can_write(path, cwd):
            return None, f"it is not started, because a session can write where it lies: the first `{program}` on the PATH is {path}, in {top}"
        return path, ""
    return None, f"there is no program `{program}` on the PATH"


def fixed(program: str, at: str | None, cwd: Path) -> tuple[Path | None, str]:
    """The program at the path that the user agreed to, or why it is not started. The PATH has no say."""
    if not at:
        return None, f"`{program}` was not there when you agreed to the rule for Codex; run `ww setup` again"
    if not os.path.isfile(at) or not os.access(at, os.X_OK):
        return None, f"there is no program at {at} any more, where it was when you agreed to the rule for Codex; run `ww setup` again"
    if top := session_can_write(Path(at), cwd):
        return None, f"it is not started, because a session can write where it lies: {at} is in {top}"
    return Path(at), ""


def environment(program: Path, folder: Path, also: tuple[str, ...] = ()) -> dict[str, str]:
    """The variables a tool gets: a short list of the caller's, a PATH without the caller's other folders, and its own folder."""
    env = {name: value for name, value in os.environ.items() if name in _PASSED_ON + also or name.startswith("LC_")}
    return {**env, "PATH": os.pathsep.join([str(program.parent), *SYSTEM_PATH]), "PWD": str(folder),
            "GIT_CEILING_DIRECTORIES": str(folder.parent)}  # a repository above the folder is none of the tool's
