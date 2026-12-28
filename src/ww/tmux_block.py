"""walter-worker's block in the user's ~/.tmux.conf (install-and-uninstall DSGN-T, tmux DSGN-A).

The block is one line that reads ~/.coworker/tmux/tmux.conf. It goes to the top,
so that whatever the user writes below it is read later and wins. This module
puts it there, takes it out, finds the user's lines that do the same as the
shipped file, and keeps those the user gave up in setup.json of our folder.

Which options the shipped file sets is read from that file; there is no second list.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from . import backup, places

SHIPPED = Path(__file__).parent / "tmux"
FILES = ("tmux.conf", "restore_on_start.sh")
TMUX_NEEDED = (3, 2)

START = "# >>> walter-worker tmux >>>"
END = "# <<< walter-worker tmux <<<"
BLOCK = f"{START}\nsource-file -q ~/.coworker/tmux/tmux.conf\n{END}\n"
_BLOCK = re.compile(rf"^{re.escape(START)}\n.*?^{re.escape(END)}(?:\n|\Z)", re.MULTILINE | re.DOTALL)

#: Options the two plugins read only when they are loaded: below the block they come too late.
READ_AT_LOAD = {"@resurrect-save", "@resurrect-restore", "@continuum-boot", "@continuum-boot-options",
                "@continuum-systemd-start-cmd"}


class BlockError(OSError):
    """The user's file is not changed; the text says why."""


# ── the version ─────────────────────────────────────────────────────────────

def tmux_version() -> str | None:
    """What `tmux -V` says after the word tmux, such as 3.4 or 3.2a; None when there is no tmux."""
    try:
        said = subprocess.run(["tmux", "-V"], capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    return said.strip().removeprefix("tmux ") or None


def new_enough(version: str | None) -> bool:
    """3.2 or later. A build without a number, such as `master`, counts as new."""
    if not version:
        return False
    number = re.search(r"(\d+)\.(\d+)", version)
    return not number or (int(number[1]), int(number[2])) >= TMUX_NEEDED


# ── files ───────────────────────────────────────────────────────────────────

def folder(home: Path) -> Path:
    """In the folder in use. The shipped file and the block in the user's file reach it as ~/.coworker/tmux."""
    return home / places.folder().name / "tmux"


def write_atomic(path: Path, data: bytes, mode: int) -> None:
    """Write in one step, to the file a link points at. A file that is there keeps its mode."""
    places.mkdir(path.parent)
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        mode = stat.S_IMODE(path.stat().st_mode)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def shipped_differ(home: Path) -> list[str]:
    """Which of the two shipped files are missing in our folder or are of another version."""
    def same(name: str) -> bool:
        try:
            return (folder(home) / name).read_bytes() == (SHIPPED / name).read_bytes()
        except FileNotFoundError:
            return False
    return [name for name in FILES if not same(name)]


def copy_shipped(home: Path) -> list[str]:
    """Bring the two shipped files up to date. Returns the names of those that were written."""
    names = shipped_differ(home)
    for name in names:
        write_atomic(folder(home) / name, (SHIPPED / name).read_bytes(), 0o755 if name.endswith(".sh") else 0o644)
    return names


def kept_path(home: Path) -> Path:
    return home / places.folder().name / "setup.json"


def setup_ran(home: Path) -> bool:
    """Whether `ww setup` ever did its work here, and was not taken back."""
    return kept_path(home).is_file()


def _is_kept(kept) -> bool:
    """Whether this has the shape save_kept writes; a file changed by hand may not."""
    if not isinstance(kept, dict):
        return False
    lines = kept.get("lines", [])
    return (isinstance(kept.get("conf", ""), str) and isinstance(lines, list)
            and all(isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) for x in lines))


def load_kept(home: Path) -> dict:
    """What setup keeps for --remove: conf, created, lines, status_line. Each is there only when it is needed."""
    try:
        kept = json.loads(kept_path(home).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        kept = None
    if not _is_kept(kept):
        raise BlockError(f"{kept_path(home)} cannot be read. It holds what setup took out; repair it or move it away.")
    return kept


def save_kept(home: Path, kept: dict) -> None:
    write_atomic(kept_path(home), (json.dumps(kept, indent=1) + "\n").encode(), 0o600)


# ── the user's file ─────────────────────────────────────────────────────────

def _read(path: Path) -> str:
    # surrogateescape: bytes that are no UTF-8 come out of _write as they went in
    try:
        return path.read_bytes().decode("utf-8", "surrogateescape") if path.exists() else ""
    except OSError as error:
        raise BlockError(f"{path} cannot be read: {error.strerror}. Put that right and run it again.") from None


def _write(path: Path, text: str) -> None:
    write_atomic(path, text.encode("utf-8", "surrogateescape"), 0o644)


def _lines(text: str) -> list[str]:
    return re.findall(r"[^\n]*\n|[^\n]+", text)


def _join(lines: list[str]) -> str:
    return "".join(line if line.endswith("\n") or i == len(lines) - 1 else line + "\n" for i, line in enumerate(lines))


def has_block(path: Path) -> bool:
    return bool(_BLOCK.search(_read(path)))


def _places(home: Path, environ=os.environ) -> list[Path]:
    """The user's files in the order a starting tmux reads them. It reads every one that is there."""
    xdg = environ.get("XDG_CONFIG_HOME")
    return list(dict.fromkeys([home / ".tmux.conf", *([Path(xdg) / "tmux" / "tmux.conf"] if xdg else []),
                               home / ".config" / "tmux" / "tmux.conf"]))


def conf_files(home: Path, environ=os.environ) -> list[Path]:
    return [path for path in _places(home, environ) if path.is_file()]


def conf_file(home: Path) -> Path:
    """The file for the block: the one that has it, else the first one the user has, else ~/.tmux.conf."""
    places = _places(home)
    for path in places:
        if has_block(path):
            return path
    try:        # a program that cron starts does not have the user's XDG_CONFIG_HOME
        noted = Path(load_kept(home).get("conf", places[0]))
    except BlockError:
        noted = places[0]
    if has_block(noted):
        return noted
    return next((path for path in places if path.exists() or path.is_symlink()), places[0])


def block_there(home: Path) -> bool:
    return has_block(conf_file(home))


def block_current(home: Path) -> bool:
    return BLOCK in _read(conf_file(home))


def _split(path: Path) -> tuple[list[str], int, bool]:
    """The user's lines without the block, the place of the block among them, and whether it is there."""
    text = _read(path)
    found = list(_BLOCK.finditer(text))
    rest = _BLOCK.sub("", text)
    if len(found) > 1 or START in rest or END in rest:
        raise BlockError(f"{path} holds only a part of walter-worker's block, or more than one. "
                         f"Delete the lines from '{START}' to '{END}' and run setup again.")
    if not found:
        return _lines(text), 0, False
    before = _lines(text[:found[0].start()])
    return before + _lines(text[found[0].end():]), len(before), True


# ── reading tmux commands ───────────────────────────────────────────────────

_TOKEN = re.compile(r"""
    (?P<skip>[ \t\r]+ | \\\r?\n | \#(?!\{)[^\n]*)
  | (?P<end>\n | ;)
  | (?P<open>\{)
  | (?P<close>\})
  | (?P<word>(?: "(?:\\.|[^"\\])*" | '[^']*' | \\. | [^\s;"'\\] )+)
""", re.VERBOSE | re.DOTALL)
_PART = re.compile(r""""((?:\\.|[^"\\])*)"|'([^']*)'|\\(.)|([^"'\\]+)""", re.DOTALL)
_ESCAPE = re.compile(r"\\(.)", re.DOTALL)


@dataclass
class Command:
    words: list[str]
    first: int          # its first and last line, counted from 0
    last: int
    inside: bool        # in braces or between %if and %endif: it does not always run


def _word(raw: str) -> str:
    return "".join(_ESCAPE.sub(r"\1", m[1]) if m[1] is not None else m[2] if m[2] is not None else m[3] or m[4]
                   for m in _PART.finditer(raw))


def commands(text: str) -> list[Command]:
    """The commands of a tmux configuration. ValueError when a quote or a brace is not closed."""
    done: list[Command] = []
    stack: list[Command | None] = [None]
    line = at = conditions = 0

    def finish() -> None:
        nonlocal conditions
        if (command := stack[-1]) is None:
            return
        stack[-1] = None
        if command.words[0] == "%if":
            conditions += 1
        elif command.words[0] == "%endif":
            conditions -= 1
        done.append(command)

    while at < len(text):
        token = _TOKEN.match(text, at)
        if not token:
            raise ValueError(f"line {line + 1}: a quote is not closed")
        kind, here = token.lastgroup, line
        at, line = token.end(), line + token[0].count("\n")
        if kind == "end":
            finish()
        elif kind == "close":
            finish()
            stack.pop()
            if not stack:
                raise ValueError(f"line {line + 1}: a brace too many")
            if stack[-1]:
                stack[-1].last = line
        elif kind in ("word", "open"):
            if stack[-1] is None:
                stack[-1] = Command([], here, line, len(stack) > 1 or conditions > 0)
            stack[-1].words.append(_word(token[0]))
            stack[-1].last = line
            if kind == "open":
                stack.append(None)
    finish()
    if len(stack) > 1:
        raise ValueError("a brace is not closed")
    return done


@dataclass(frozen=True)
class Setting:
    option: str
    value: str
    append: bool


def setting(words: list[str]) -> Setting | None:
    """The global option a command sets, or None when it is another command."""
    if words[0] not in ("set", "set-option", "setw", "set-window-option"):
        return None
    flags, rest = "", words[1:]
    while rest and re.fullmatch(r"-[a-zA-Z]+", rest[0]):
        flags += rest.pop(0)[1:]
    if len(rest) != 2 or not set(flags) <= set("gswaqo") or not set(flags) & set("gs"):
        return None
    if rest[0].endswith("-style"):  # a color is the same in capitals, and the shipped file needs one in small letters
        rest[1] = re.sub(r"#[0-9a-fA-F]{6}\b", lambda color: color[0].lower(), rest[1])
    append = "a" in flags
    return Setting(rest[0], rest[1].strip(", ") if append else rest[1], append)


def shipped_settings() -> list[Setting]:
    """Every option the shipped file sets. Of an if-shell it takes the first command, not the one for "else"."""
    found: list[Setting] = []

    def read(text: str) -> None:
        for command in commands(text):
            if one := setting(command.words):
                found.append(one)
            elif command.words[0] in ("if", "if-shell"):
                for word in [w for w in command.words[1:] if not re.fullmatch(r"-[a-zA-Z]+", w)][1:2]:
                    read(word)

    read((SHIPPED / "tmux.conf").read_text(encoding="utf-8"))
    return found


# ── the user's lines that do the same ───────────────────────────────────────

@dataclass
class Found:
    """Lines of the user's that the shipped file makes needless."""
    first: int
    last: int
    text: str
    replaced_by: str | None = None      # shown when the value differs


_LOADS = re.compile(r"/(?:tmux-resurrect/resurrect\.tmux|tmux-continuum/continuum\.tmux|restore_on_start\.sh)\b")
_PLUGIN = re.compile(r"(?:.*/)?tmux-(?:resurrect|continuum)(?:\.git)?")


def same_lines(lines: list[str]) -> list[Found]:
    """What of these lines the shipped file does too, with the comments that stand directly above."""
    try:
        said = commands("".join(lines))
    except ValueError:
        return []       # not understood: then nothing in it is called needless
    shipped = shipped_settings()
    right = next((s.value for s in shipped if s.option == "status-right" and not s.append), "")
    alone = [c for c in said if not c.inside
             and not any(o is not c and o.first <= c.last and c.first <= o.last for o in said)]

    found: dict[int, Found] = {}
    values: dict[str, list[tuple[int, bool]]] = {}
    for number, command in enumerate(said):
        one = setting(command.words)
        replaced_by, same = None, False
        if one is None:
            same = command.words[0] in ("run", "run-shell") and any(_LOADS.search(w) for w in command.words[1:])
        elif one in shipped or (one.option == "@plugin" and _PLUGIN.fullmatch(one.value)):
            same = True
        elif one.option == "status-right" and not one.append and "continuum_save.sh" in one.value:
            same, replaced_by = True, f"status-right '{right}'"
        elif one == Setting("@continuum-restore", "on", False):
            same, replaced_by = True, "restore_on_start.sh, which restores once"
        same = same and command in alone
        if one and not one.append and one.option != "@plugin":
            values.setdefault(one.option, []).append((number, same))
        if same:
            found[number] = Found(command.first, command.last,
                                  "".join(lines[command.first:command.last + 1]).rstrip("\n"), replaced_by)
    # Where the user also sets the option to something else, taking out one line would let the other one win.
    for spots in values.values():
        if not all(same for _, same in spots):
            for number, _ in spots:
                found.pop(number, None)

    return sorted([*found.values(), *_comments(lines, said, list(found.values()))], key=lambda f: f.first)


def _comments(lines: list[str], said: list[Command], found: list[Found]) -> list[Found]:
    """The comments directly above lines that all go."""
    in_command = {n for c in said for n in range(c.first, c.last + 1)}
    goes = {n for f in found for n in range(f.first, f.last + 1)}
    comment = [n not in in_command and line.lstrip().startswith("#") for n, line in enumerate(lines)]
    out, n = [], 0
    while n < len(lines):
        start = n
        while n < len(lines) and comment[n]:
            n += 1
        below = n
        while n < len(lines) and n in in_command:
            n += 1
        if start < below < n and all(i in goes for i in range(below, n)):
            out.append(Found(start, below - 1, "".join(lines[start:below]).rstrip("\n")))
        n = max(n, start + 1)
    return out


def found_in(home: Path) -> list[Found]:
    return same_lines(_split(conf_file(home))[0])


# ── a status-right of the user's own ────────────────────────────────────────

_SAVE_CALL = re.compile(r"#\{\?[^#]*#\{==[^,]*,default\},#\([^()]*continuum_save\.sh\),\}")
ADDED = "# walter-worker: this saves the tmux sessions"


def save_line() -> str:
    """The line that adds the saving call of the shipped status-right to another one. The call shows nothing."""
    right = next(s.value for s in shipped_settings() if s.option == "status-right" and not s.append)
    return f'set -ga status-right "{_SAVE_CALL.search(right)[0]}"  {ADDED}\n'


def stops_saving(home: Path) -> Command | None:
    """The user's command below the block that sets status-right without the call that saves, so that nothing is saved."""
    lines, at, _ = _split(conf_file(home))
    try:
        said = [(c, one) for c in commands("".join(lines[at:])) if (one := setting(c.words)) and one.option == "status-right"]
    except ValueError:
        return None
    last = max((n for n, (_, one) in enumerate(said) if not one.append), default=None)
    if last is None or any("continuum_save.sh" in one.value for _, one in said[last:]):
        return None
    found = said[last][0]
    return Command(found.words, found.first + at, found.last + at, found.inside)


def add_save_line(home: Path) -> None:
    """Put the saving call below the user's status-right, once the block is in. take_block_out() takes it out again."""
    path, found = conf_file(home), stops_saving(home)
    if not found:
        return
    backup.snapshot([path], "setup")
    lines, at, _ = _split(path)
    _write(path, _join(lines[:at]) + BLOCK + _join([*_own(lines[at:found.last + 1]), save_line(), *_own(lines[found.last + 1:])]))


def _is_added(line: str) -> bool:
    return line.rstrip("\n").endswith(ADDED)


def _own(lines: list[str]) -> list[str]:
    return [line for line in lines if not _is_added(line)]


def too_late(home: Path) -> list[str]:
    """Options in the user's file that a plugin reads only when it is loaded, and that stand below the block."""
    lines, at, _ = _split(conf_file(home))
    try:
        said = commands("".join(lines[at:]))
    except ValueError:
        return []
    return [one.option for c in said if (one := setting(c.words)) and one.option in READ_AT_LOAD]


def boot_is_on(home: Path) -> bool:
    """Whether tmux-continuum will find `@continuum-boot on` when the block loads it: the user sets it above."""
    lines, at, _ = _split(conf_file(home))
    try:
        said = [setting(c.words) for c in commands("".join(lines[:at]))]
    except ValueError:
        return False
    return [one.value for one in said if one and one.option == "@continuum-boot"][-1:] == ["on"]


# ── putting the block in and taking it out ──────────────────────────────────

def _merge(current: list[str], marked: list[list]) -> list[list]:
    """The file as it is now, as [line, taken out?], with the lines taken out at the place where they stood.

    `marked` is the same list from the time they were taken. The user may have
    changed the file since: a line whose neighbors are both gone goes to the end,
    and a line that is back, as after `ww restore setup`, is not put in again.
    """
    left = [line for line, taken in marked if not taken]
    now = {m.a + i: m.b + i for m in SequenceMatcher(None, left, current, autojunk=False).get_matching_blocks()
           for i in range(m.size)}
    back = [line.rstrip("\n") for i, line in enumerate(current) if i not in now.values()]
    put: dict[int, list[str]] = {}
    before = 0
    for line, taken in marked:
        if not taken:
            before += 1
            continue
        if line.rstrip("\n") in back:
            back.remove(line.rstrip("\n"))
            continue
        if before - 1 in now:
            place = now[before - 1] + 1
        else:
            place = now.get(before, len(current))
        put.setdefault(place, []).append(line)
    out: list[list] = []
    for i in range(len(current) + 1):
        out += [[line, True] for line in put.get(i, [])]
        out += [[line, False] for line in current[i:i + 1]]
    return out


def put_block(home: Path, take_out: list[Found] | None = None) -> bool:
    """Put the block in or bring it up to date, and take these lines out. False when nothing had to change."""
    path = conf_file(home)
    lines, at, _ = _split(path)
    goes = {n for f in take_out or [] for n in range(f.first, f.last + 1)}
    text = (_join([line for n, line in enumerate(lines[:at]) if n not in goes]) + BLOCK
            + _join([line for n, line in enumerate(lines[at:], at) if n not in goes]))
    kept = load_kept(home)
    if text == _read(path) and setup_ran(home):
        return False
    if not path.exists():
        kept["created"] = True
    kept["conf"] = str(path)
    if goes:
        marked = _merge(lines, kept.get("lines", []))
        numbers = iter(range(len(lines)))
        kept["lines"] = [[line, taken or next(numbers) in goes] for line, taken in marked]
    if path.exists() and text != _read(path):
        backup.snapshot([path], "setup")
    save_kept(home, kept)       # first, so that no line is out of the file and not kept
    if text != _read(path):
        _write(path, text)
    return True


def take_block_out(home: Path) -> Path:
    """Take the block out and put the kept lines back. Returns the file, which is gone when setup had made it."""
    kept = load_kept(home)
    path = conf_file(home)
    if not has_block(path) and kept.get("conf"):
        path = Path(kept["conf"])
    lines, _, there = _split(path)
    if not there and not kept.get("lines"):
        return path
    text = _join([line for line, _ in _merge(_own(lines), kept.get("lines", []))])
    if path.exists():
        backup.snapshot([path], "setup-remove")
    if not text and kept.get("created"):
        path.resolve().unlink(missing_ok=True)
    else:
        _write(path, text)
    # A second try after a later step failed must not put the lines in twice.
    save_kept(home, {key: value for key, value in kept.items() if key not in ("lines", "created")})
    return path


# ── the saves ───────────────────────────────────────────────────────────────

def saves(home: Path, environ=os.environ) -> Path:
    """Where tmux-resurrect saves, by its own rule (scripts/helpers.sh at cff343c)."""
    try:
        said = [one.value for path in conf_files(home, environ) for c in commands(_read(path))
                if (one := setting(c.words)) and one.option == "@resurrect-dir"]
    except ValueError:
        said = []
    if said:
        return Path(said[-1].replace("$HOME", str(home)).replace("$HOSTNAME", socket.gethostname())
                    .replace("~", str(home)))
    old = home / ".tmux" / "resurrect"
    return old if old.is_dir() else Path(environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "tmux" / "resurrect"


def _private_folders(home: Path) -> tuple[Path, Path]:
    return saves(home), folder(home) / "claude"


def are_private(home: Path) -> bool:
    return all(p.is_dir() and stat.S_IMODE(p.stat().st_mode) == 0o700 for p in _private_folders(home))


def make_private(home: Path) -> None:
    for path in _private_folders(home):
        places.mkdir(path)
        path.chmod(0o700)


# ── the running server ──────────────────────────────────────────────────────

def _tmux(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["tmux", "-L", "default", *args], capture_output=True, text=True, timeout=30, check=False)


def server_runs() -> bool:
    """Whether a tmux server named `default` runs. The question itself starts none."""
    return bool(shutil.which("tmux")) and _tmux("list-sessions").returncode == 0


def reload(home: Path) -> str:
    """Let the running server read all of the user's files, so that the user's values win there too."""
    paths = conf_files(home)
    if not paths:
        return ""
    done = _tmux("source-file", *map(str, paths))
    return (done.stderr or done.stdout).strip() if done.returncode else ""


def leave_server(home: Path) -> str:
    """Make the running server forget what is in our tmux folder, before that folder is deleted."""
    for option in {s.option for s in shipped_settings() if s.option.startswith("@resurrect-hook-")}:
        _tmux("set-option", "-gu", option)
    shown = [str(home / name / "tmux") for name in places.FOLDERS]     # the shipped file always writes the old name
    if any(at in _tmux("show-options", "-gqv", "status-right").stdout for at in shown):
        _tmux("set-option", "-gu", "status-right")
    for key in ("C-s", "C-r"):      # tmux-resurrect's; a plugin the user's file loads binds them again below
        if any(f"{at}/" in _tmux("list-keys", "-T", "prefix", key).stdout for at in shown):
            _tmux("unbind-key", "-T", "prefix", key)
    if "/.coworker/bin/ww lead inbox" in _tmux("list-keys", "-T", "prefix", "a").stdout:
        _tmux("unbind-key", "-T", "prefix", "a")
    return reload(home)


def delete_files(home: Path) -> None:
    """Delete our tmux folder except the notes, and setup.json last: with it setup never ran."""
    if folder(home).is_dir():
        for entry in folder(home).iterdir():
            if entry.is_dir() and not entry.is_symlink():
                if entry.name != "claude" or not any(entry.iterdir()):
                    shutil.rmtree(entry)
            else:
                entry.unlink()
        if not any(folder(home).iterdir()):
            folder(home).rmdir()
    kept_path(home).unlink(missing_ok=True)
