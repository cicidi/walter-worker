"""The names of a project's two files, and who may read, hide and write them (walter-worker DSGN-S).

AGENTS.md holds the shared rules and AGENTS.local.md the user's private context. The names from before, CLAUDE.md and
CLAUDE.local.md, are read after them. No other code writes the old names; tests/python/test_project_files.py looks for it.

Standard library only, and it runs on Python 3.9: the hooks load this file by its path, as they do places.py.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from contextlib import suppress
from pathlib import Path

SHARED = "AGENTS.md"
OLD_SHARED = "CLAUDE.md"
PRIVATE = "AGENTS.local.md"
OLD_PRIVATE = "CLAUDE.local.md"
#: In the order they count.
PRIVATE_NAMES = (PRIVATE, OLD_PRIVATE)
#: A file of one of these names keeps Claude Code from reading AGENTS.md, in its folder and in every one above and below.
HIDING = (OLD_SHARED, os.path.join(".claude", OLD_SHARED), OLD_PRIVATE)

#: Claude Code's own plugin that reads AGENTS.md, by both names it has in the settings, and the company's settings.
_READERS = ("agents-md@builtin", "cc-plugin-agents-md@builtin")
_MANAGED = (Path("/etc/claude-code/managed-settings.json"), Path("/Library/Application Support/ClaudeCode/managed-settings.json"))
#: The value of its setting that reads it beside the Claude files.
BOTH = "claude-md-and-agents-md"
#: What the user can do about a hidden AGENTS.md.
WAY_OUT = (f"To have it read, set \"Project instructions\" to {BOTH} in /config, or move the shared rules into {SHARED} "
           f"and your own notes into {PRIVATE}.")

FEATURE = re.compile(r"<!--\s*(?:WW-FEATURE|FEATURE|INITIATIVE):(\S+)\s+START\s*-->")
#: A line that takes in another file, as Claude Code reads it: `@` and a path, not inside a word.
_TAKES_IN = re.compile(r"(?m)(?:^|(?<=\s))@((?:~/|\.{0,2}/)?[\w.][\w./-]*)")


# ── reading ─────────────────────────────────────────────────────────────────


def private_files(folder) -> list[Path]:
    """The private files that are in the folder, the new name first."""
    return [Path(folder, name) for name in PRIVATE_NAMES if Path(folder, name).is_file()]


def private_texts(folder) -> list[tuple[Path, str]]:
    """The private files of the folder with their texts, the new one first. One that cannot be read is left out."""
    found = []
    for path in private_files(folder):
        try:
            found.append((path, path.read_text(encoding="utf-8-sig", errors="replace")))
        except OSError:
            continue
    return found


def feature_texts(folder) -> list[tuple[Path, str]]:
    """The private files that name the feature of the folder, the one that counts first; [] when none names one.

    The new file counts, and the old one for what the new one does not say. The old one is among them only when it names
    the same feature: its tracker issue is of no other one.
    """
    texts = [(path, text) for path, text in private_texts(folder) if FEATURE.search(text)]
    names = [set(FEATURE.findall(text)) for _, text in texts]
    return texts[:1] + [texts[i] for i in range(1, len(texts)) if names[i] == names[0]]


def feature_text(folder) -> str:
    """The text of the private file that names the feature of the folder, or ""."""
    return next((text for _, text in feature_texts(folder)), "")


def named(folder) -> str:
    """The path to name in a message: of the private file that is there, else of the one that would be made."""
    return str(next(iter(private_files(folder)), Path(folder, PRIVATE)))


# ── what hides AGENTS.md from Claude Code ───────────────────────────────────


def taken_in(path: Path, text: str) -> list[Path]:
    """The files that lines such as `@AGENTS.md` take in, as far as they are there."""
    found = (Path(os.path.normpath(os.path.expanduser(name) if name.startswith("~") else os.path.join(path.parent, name)))
             for name in _TAKES_IN.findall(text))
    return [file for file in dict.fromkeys(found) if file.is_file()]


def claude_folder(path) -> Path | None:
    """The folder whose AGENTS.md a file of this path would hide, or None: `x/.claude/CLAUDE.md` counts for x."""
    path = Path(path)
    if path.name not in (OLD_SHARED, OLD_PRIVATE):
        return None
    return path.parent.parent if path.parts[-2:] == Path(HIDING[1]).parts else path.parent


def _takes_in_shared(folder: Path) -> bool:
    """Whether a Claude file of the folder takes in its AGENTS.md, or is the same file."""
    shared = folder / SHARED
    for name in HIDING[:2]:
        path = folder / name
        try:
            if path.is_file() and (path.samefile(shared) or any(file.samefile(shared) for file in
                                   taken_in(path, path.read_text(encoding="utf-8", errors="replace")))):
                return True
        except OSError:
            continue
    return False


def way_up(folder) -> list[Path]:
    """The folder and each one above it, up to the home folder; outside that, up to the one below the root of the disk."""
    at, home, found = Path(os.path.realpath(folder)), Path(os.path.realpath(Path.home())), []
    while at != at.parent:
        found.append(at)
        if at == home:
            break
        at = at.parent
    return found


def claude_settings(folder) -> tuple[bool, str]:
    """(whether Claude Code reads AGENTS.md beside its own files, the setting that keeps it from reading it or "").

    Claude Code takes the value from the user's and the company's settings only, and the plugin's state from the project's too.
    """
    chosen, on = "", True
    user = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    top = next((at for at in way_up(folder) if (at / ".git").exists()), Path(folder))
    project = [top / ".claude" / name for name in ("settings.json", "settings.local.json")]
    for file in (user / "settings.json", *project, *_MANAGED):  # the last one counts
        try:
            said = json.loads(file.read_text(encoding="utf-8-sig"))
            for name in _READERS:
                on = (said.get("enabledPlugins") or {}).get(name, on)
                if file not in project:
                    chosen = ((said.get("pluginConfigs") or {}).get(name) or {}).get("options", {}).get("instructionFiles") or chosen
        except (OSError, ValueError, AttributeError):
            continue
    if on is False:
        return False, f"the plugin {_READERS[-1]}, which is switched off"
    if chosen in ("claude-md", "managed-only"):
        return False, f"the value {chosen} of the setting \"Project instructions\""
    return chosen == BOTH, ""


def hidden_by(folder) -> tuple[Path | None, list[str]]:
    """The nearest AGENTS.md that Claude Code does not read in a session in `folder`, and what hides it: files or a setting.

    (None, []) when nothing is hidden. ~/.claude/CLAUDE.md hides nothing.
    """
    up = way_up(folder)
    there = [at for at in up if (at / SHARED).is_file()]
    if not there:
        return None, []
    beside, setting = claude_settings(folder)
    if setting:
        return there[0] / SHARED, [setting]
    if beside:
        return None, []
    own = Path(os.path.realpath(Path.home()), HIDING[1])
    files = [at / name for at in up for name in HIDING if (at / name).is_file() and at / name != own]
    # A CLAUDE.md that takes AGENTS.md in brings it along, whatever lies beside the two.
    hidden = [at for at in there if not _takes_in_shared(at)] if files else []
    return (hidden[0] / SHARED, [str(file) for file in files]) if hidden else (None, [])


# ── git ─────────────────────────────────────────────────────────────────────


def _git(folder, *args) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, errors="surrogateescape", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None


def in_git(folder) -> bool:
    """Whether the folder is in a repository, also when git refuses to look at it."""
    at = Path(os.path.realpath(folder))
    return any(os.path.lexists(up / ".git") for up in (at, *at.parents))


def is_tracked(path) -> bool:
    """Whether git tracks the file. When git does not answer in a repository, it counts as tracked: nobody can say."""
    if not in_git(Path(path).parent):
        return False
    said = _git(Path(path).parent, "ls-files", "--error-unmatch", "--", Path(path).name)
    return said is None or said.returncode != 1


def is_ours(path) -> bool:
    """Whether it is the user's own file: it belongs to them, and git does not track it. Another may be somebody else's text."""
    try:
        return os.stat(path).st_uid == os.getuid() and not is_tracked(path)
    except OSError:
        return False


# ── writing ─────────────────────────────────────────────────────────────────


class NotWritten(OSError):
    """The private file was not written, because git could take it; the message says why."""

    def __str__(self):
        return str(self.args[0])


def private_file_for_writing(folder) -> Path:
    """Where to write the user's private text: the new file when it is there, else the old one, else the new one.

    Nothing is moved, and no file is made here. Before the new one is made git is told to ignore it. NotWritten when git
    tracks the new name or cannot be made to ignore it.
    """
    new, old = Path(folder, PRIVATE), Path(folder, OLD_PRIVATE)
    # A link counts as there, also one whose target is missing: the text goes to where it leads.
    there = next((path for path in (new, old) if path.is_file() or path.is_symlink()), None)
    if there == old:
        with suppress(OSError):  # it was written before without this
            _ignore(old, needed=not is_tracked(old))
        return old
    if in_git(folder):
        if is_tracked(new):
            raise NotWritten(f"{new} was not written: git tracks a file of that name, or cannot say. Your private text would "
                             f"become part of the repository. To see it: git -C {folder} ls-files {PRIVATE}")
        make_ignored(new)
    return new


def make_ignored(new: Path) -> None:
    """Make git ignore the new private file, and the old name beside it: an older ww does not see the new file and makes
    one under the old name. NotWritten when git does not do it."""
    _ignore(new)
    with suppress(OSError):
        ignore(new.parent, OLD_PRIVATE)


def _ignore(path: Path, needed: bool = True) -> None:
    """Make git ignore a private file, and the half of it that a stopped write leaves."""
    if not needed or not in_git(path.parent):
        return
    try:
        done = ignore(path.parent, path.name, f".{path.name}.*.tmp")
    except OSError as error:
        raise NotWritten(f"{path} was not written, because git would not ignore it: {error.filename or error}: {error.strerror}") from None
    if not done:
        raise NotWritten(f"{path} was not written: {_taken_out(path)}")


def _taken_out(path: Path) -> str:
    return ("git does not ignore it, because a rule of the project takes it out again. "
            f"To see the rule: git -C {path.parent} check-ignore -v --no-index {path.name}")


def ignore(folder, *names) -> bool:
    """Make git ignore these names in every checkout of the repository around the folder; whether it does now.

    By the repository's own list on this machine, so that no file of the project changes. A name with a slash in it
    counts from the folder.
    """
    def ignored(name):
        said = _git(folder, "check-ignore", "-q", "--", name.replace("*", "x"))
        return said is not None and said.returncode == 0
    missing = [name for name in names if not ignored(name)]
    if not missing:
        return True
    said = _git(folder, "rev-parse", "--git-path", "info/exclude", "--show-prefix")
    if said is None or said.returncode:
        return False
    listed, prefix = said.stdout.split("\n")[:2]
    lines = [f"/{prefix}{name}" if "/" in name else name for name in missing]
    exclude = Path(folder, listed)
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with open(exclude, "ab+") as file:  # at the end, whatever another program added in the meantime
        file.seek(max(0, file.seek(0, os.SEEK_END) - 1))
        file.write((b"" if file.read(1) in (b"", b"\n") else b"\n") + "".join(f"{line}\n" for line in lines).encode())
    return all(map(ignored, missing))


def stays_visible(path: Path) -> str:
    """Why git would go on showing the file, whatever its own list says; "" when it would not. Changes nothing.

    A rule with `!` in a .gitignore counts before that list; one in the user's file for all repositories comes after it.
    """
    said = _git(path.parent, "check-ignore", "-v", "--no-index", "--", path.name) if in_git(path.parent) else None
    where, _, rule = said.stdout.partition("\t")[0].partition(":") if said and said.returncode == 0 else ("", "", "")
    return _taken_out(path) if rule.partition(":")[2].startswith("!") and os.path.basename(where) == ".gitignore" else ""


# ── the move, which only `ww upgrade` makes (DSGN-T) ────────────────────────


def fate(old) -> tuple[str, str]:
    """What `ww upgrade` does with a private file under its old name, and why. Changes nothing.

    "move", "same" (the text is under the new name too, so the old one goes), "left" or "error".
    """
    old = Path(old)
    new = old.with_name(PRIVATE)
    for path in (old, new):
        if path.is_symlink():
            return "left", f"{path.name} is a link to {os.path.realpath(path)}"
    if os.path.lexists(new) and not new.is_file():
        return "left", f"{new} is there and is no file"
    try:
        if old.stat().st_uid != os.getuid():
            return "left", "it belongs to another user"
        if is_tracked(old):
            return "left", "git tracks it, or cannot say: then it is not private"
        if is_tracked(new):
            return "error", f"git tracks a file named {PRIVATE} there, or cannot say. Your private text would become part of the repository"
        text = old.read_bytes()
        if new.is_file() and new.read_bytes() != text:
            return "left", f"{PRIVATE} beside it has another text, and both are read: diff {shlex.quote(str(old))} {shlex.quote(str(new))}"
    except OSError as error:
        return "left", f"it cannot be read: {error.strerror}"
    if not os.access(old.parent, os.W_OK | os.X_OK):
        return "left", "its folder cannot be written"
    if visible := stays_visible(new):
        return "left", visible
    return ("same" if new.is_file() else "move"), ""


def move_private(old) -> bool:
    """Give a private file its new name; False when another file has that name by now. The caller has made a copy.

    The new name is a second name for the same file, so it never holds half a text and never takes the place of another
    file. The old name goes last: a run stopped before that leaves the same text twice, and the next one goes on.
    """
    old = Path(old)
    new = old.with_name(PRIVATE)
    try:
        os.link(old, new)
    except FileExistsError:
        if new.is_symlink() or new.read_bytes() != old.read_bytes():
            return False
    except OSError:  # a disk without hard links
        if os.path.lexists(new):
            return False
        os.rename(old, new)
        return True
    os.unlink(old)
    return True
