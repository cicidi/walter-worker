"""Where walter-worker keeps its files, and what its variables hold (walter-worker DSGN-L).

The folder is ~/.ww and the variables are WW_<NAME>. The names from before, ~/.coworker and
COWORKER_<NAME>, still count after them. analytics/hooks/places.sh gives a shell the same answers.
No other code writes these names; tests/python/test_places.py looks for it.

Standard library only, and it runs on Python 3.9: a script outside the package loads this file by its path.
"""

from __future__ import annotations

import os
import re
import stat
from contextlib import suppress
from pathlib import Path
from typing import Iterator, Mapping

FOLDER = ".ww"
OLD_FOLDER = ".coworker"
#: Both names, in the order they count: in the home folder and in a project.
FOLDERS = (FOLDER, OLD_FOLDER)
#: The file in ~/.ww that says the folder is ours.
MARKER = ".walter-worker"


# ── the folder in the home folder ───────────────────────────────────────────


def _leads_to_new(path: Path) -> bool:
    """Whether `path` is a link to ~/.ww. ~/.ww itself is one when a move was stopped before its swap."""
    try:
        return os.readlink(path) in (FOLDER, str(Path.home() / FOLDER))
    except OSError:
        return False


def _is_there(path: Path) -> bool:
    return os.path.lexists(path) and not _leads_to_new(path)


def folder() -> Path:
    """The folder that counts. It may not exist yet, and asking creates nothing.

    Before a write use make_folder() or mkdir(): a ~/.ww made in another way has no marker, so it is not ours.
    """
    new, old = Path.home() / FOLDER, Path.home() / OLD_FOLDER
    if (new / MARKER).is_file():
        return new
    return old if _is_there(new) or _is_there(old) else new


def why_old() -> str:
    """One line that says why ~/.coworker counts although a ~/.ww is there; "" when that is not the case."""
    new, old = Path.home() / FOLDER, Path.home() / OLD_FOLDER
    if folder() == new or not _is_there(new) or (new.exists() and old.exists() and new.samefile(old)):
        return ""
    return f"{old} is used, because {new} has no file {MARKER} and so is not walter-worker's"


def make_folder() -> Path:
    """The folder that counts, made when it is missing: with its marker, and with ~/.coworker as a link to ~/.ww.

    The link comes first, so another session that asks or makes at any moment in between ends in the same folder.
    A ~/.coworker that exists is never replaced.
    """
    new, old = Path.home() / FOLDER, Path.home() / OLD_FOLDER
    at = folder()
    if at.is_dir() and not _leads_to_new(at):
        return at
    at.parent.mkdir(parents=True, exist_ok=True)
    if at == new:
        if _leads_to_new(new):
            with suppress(OSError):  # another session was faster
                new.unlink()
        with suppress(FileExistsError):
            old.symlink_to(FOLDER)
    if _leads_to_new(old):  # also when an earlier run was stopped before the marker
        at = new
    elif _is_there(old):
        return old
    at.mkdir(exist_ok=True)
    (at / MARKER).touch()
    return at


def mkdir(path: Path) -> None:
    """path.mkdir(parents=True, exist_ok=True), but when the path is in our folder, that is made as make_folder() does."""
    if folder() in (path, *path.parents):
        make_folder()
    path.mkdir(parents=True, exist_ok=True)


def model_calls() -> Path:
    """The folder `claude -p` is started in to ask the model (memory/llm.py). dashboard/live.py knows these calls by it,
    and does not take them for sessions."""
    return folder() / "model-calls"


def autoworker() -> Path:
    """The folder for what `ww run --loop` and `ww find-issues run` write in the current folder (autoworker DSGN-C).

    Its name is the whole path of the current folder, so two projects called `api` do not share it.
    """
    return folder() / "autoworker" / re.sub(r"[^\w.]+", "-", str(Path.cwd())).strip("-")


def leads_into(link: Path, sub: str) -> bool:
    """Whether `link` is a link to something in <our folder>/<sub>, whichever of the two names it says.

    It looks at where the link points, not at what is there: ~/.local/bin/ww leads into bin/, which itself holds a
    link into tools/. A link that says ~/.coworker is ours also when that folder is gone.
    """
    try:
        said = Path(os.path.realpath(link.parent), os.readlink(link))
    except OSError:
        return False
    at = Path(os.path.realpath(said.parent))
    ours = (Path(os.path.realpath(folder() / sub)), Path(os.path.realpath(Path.home()), OLD_FOLDER, sub))
    return any(one in (at, *at.parents) for one in ours)


# ── the folder in a project ─────────────────────────────────────────────────


def project_files(name: str, start: str | os.PathLike | None = None,
                  stop: str | os.PathLike | None = None) -> Iterator[Path]:
    """Every <folder>/.ww/<name> and <folder>/.coworker/<name> that exists, the nearest first.

    The search goes up from `start` (default: the current folder). It looks neither in `stop` nor above it, and never
    in the root. In the home folder only the folder that counts is ours.
    """
    at, home = Path(start or os.getcwd()).resolve(), Path.home().resolve()
    end = Path(stop).resolve() if stop else None
    while at != at.parent and at != end:
        for sub in (folder().name,) if at == home else FOLDERS:
            if (at / sub / name).is_file():
                yield at / sub / name
        at = at.parent


def _line(file: Path) -> str:
    """The text of a short file, or "" when it is none: a pipe would keep us waiting, and a device has no end."""
    try:
        if not stat.S_ISREG(file.stat().st_mode):
            return ""
        with open(file, "rb") as held:
            return os.fsdecode(held.read(5000)).strip()
    except OSError:
        return ""


def named_by_git_file(top: Path) -> Path | None:
    """The folder that the file `.git` in `top` names, or None. Anybody can write such a file."""
    said = _line(top / ".git")
    if not said.startswith("gitdir:") or "\0" in said:
        return None
    return Path(top, said.removeprefix("gitdir:").strip()).resolve()


def worktree_of(folder: Path) -> Path | None:
    """The checkout whose worktree this folder is in, or None. The repository must name the worktree too."""
    top = next((at for at in (folder, *folder.parents) if os.path.lexists(at / ".git")), folder)
    entry = named_by_git_file(top)
    if not entry or entry.parent.name != "worktrees" or entry.parent.parent.name != ".git":
        return None
    back = _line(entry / "gitdir")
    return entry.parent.parent.parent if back and Path(entry, back).resolve() == (top / ".git").resolve() else None


# ── the variables ───────────────────────────────────────────────────────────


def names(name: str) -> tuple[str, str]:
    """WW_<NAME> and its old name."""
    return name, _old_name(name)


def env_name(name: str) -> str:
    """The variable that holds the value of WW_<NAME>: itself, its old name, or "" when neither has a value.

    An empty variable is no value, so an empty WW_<NAME> does not hide the old one.
    A name that is not one of ours, such as MEM0_TELEMETRY, is looked up as it is.
    """
    return next((n for n in names(name) if os.environ.get(n)), "")


def env(name: str, default: str = "") -> str:
    """The value of WW_<NAME>, else that of COWORKER_<NAME>, else the default."""
    return os.environ.get(env_name(name), default)


def both_names(values: Mapping[str, str]) -> dict[str, str]:
    """`values` with each of our variables under both names, for a program we start: its hooks can be older.

    env=both_names({**os.environ, "WW_FEATURE_GATE": "off"}). A WW_<NAME> with a value wins, as in env().
    """
    out = dict(values)
    for name in values:
        new = "WW_" + name[len("COWORKER_"):] if name.startswith("COWORKER_") else name
        if new.startswith("WW_"):
            out[new] = out[_old_name(new)] = values.get(new) or values.get(_old_name(new)) or ""
    return out


def old_variables() -> list[str]:
    """The old names that are set, for `ww check`."""
    return sorted(name for name in os.environ if name.startswith("COWORKER_"))


def _old_name(name: str) -> str:
    return "COWORKER_" + name[len("WW_"):] if name.startswith("WW_") else name
