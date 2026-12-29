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
_PASSED_ON = ("HOME", "USER", "LOGNAME", "SHELL", "TERM", "TMPDIR", "LANG", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
              "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy",
              "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS")


def _below(path: Path, top: Path) -> bool:
    return path == top or top in path.parents


def _projects() -> list[Path]:
    """The folders of the catalog. The home folder and what lies above it are no project, as for the settings."""
    from . import config

    try:
        tops = [Path(os.path.expanduser(p.local_path)).resolve() for p in config.load_project_catalog().projects]
    except Exception:  # noqa: BLE001 - a catalog that cannot be read lists nothing
        return []
    home = Path.home().resolve()
    return [top for top in tops if not _below(home, top)]


def _checkout(folder: Path) -> tuple[Path, Path] | None:
    """The checkout a folder is in, and the one that it is a worktree of: the same when it is none. The home folder is no checkout."""
    home = Path.home().resolve()
    for at in (folder, *folder.parents):
        if _below(home, at):
            return None
        mark = at / ".git"
        if mark.is_dir():
            return at, at
        # Here what the file says is enough: a false one only leads to one more refusal.
        if shared := places.named_by_git_file(at):
            return at, shared.parent.parent.parent if shared.parent.name == "worktrees" else at
    return None


def _hops(path: Path) -> list[Path]:
    """The path and every link on the way to the file, each with the folder it really stands in."""
    found = []
    for _ in range(40):
        path = path.parent.resolve() / path.name
        found.append(path)
        if not path.is_symlink():
            break
        path = path.parent / os.readlink(path)
    return [*found, path.resolve()]


def session_can_write(path: Path, cwd: Path) -> Path | None:
    """The folder in which a session writes and in which this file, or a link on the way to it, lies."""
    cwd, home, projects = cwd.resolve(), Path.home().resolve(), _projects()
    tops = [*projects, SYSTEM_TMP.resolve()]
    if named := os.environ.get("TMPDIR"):
        tops.append(Path(named).resolve())
    if not _below(home, cwd):
        tops += [cwd, *(_checkout(cwd) or ())]
    for hop in _hops(path):
        for top in tops:
            if _below(hop, top):
                return top
        found = _checkout(hop.parent)
        if found and any(_below(found[1], top) for top in projects):
            return found[0]
    return None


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


def environment(program: Path, folder: Path, also: tuple[str, ...] = ()) -> dict[str, str]:
    """The variables a tool gets: a short list of the caller's, a PATH without the caller's other folders, and its own folder."""
    env = {name: value for name, value in os.environ.items() if name in _PASSED_ON + also or name.startswith("LC_")}
    return {**env, "PATH": os.pathsep.join([str(program.parent), *SYSTEM_PATH]), "PWD": str(folder),
            "GIT_CEILING_DIRECTORIES": str(folder.parent)}  # a repository above the folder is none of the tool's
