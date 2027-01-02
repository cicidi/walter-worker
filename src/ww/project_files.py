"""The names of a project's two files, and who may read, hide and write them (walter-worker DSGN-S).

AGENTS.md holds the shared rules and AGENTS.local.md the user's private context. Where git has no AGENTS.md, the user's
own AGENTS.md holds the private context (ARD-AL). The names from before, CLAUDE.md and CLAUDE.local.md, are read after
them. No other code names the old ones; tests/python/test_project_files.py looks for it.

Standard library only, and it runs on Python 3.9: the hooks load this file by its path, as they do places.py.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from contextlib import suppress
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

try:
    from . import places
except ImportError:  # loaded by its path
    _spec = spec_from_file_location("places", Path(__file__).resolve().with_name("places.py"))
    places = module_from_spec(_spec)
    _spec.loader.exec_module(places)

SHARED = "AGENTS.md"
OLD_SHARED = "CLAUDE.md"
PRIVATE = "AGENTS.local.md"
OLD_PRIVATE = "CLAUDE.local.md"
#: The names that are always private, in the order they count. The user's own AGENTS.md counts between them (private_files).
PRIVATE_NAMES = (PRIVATE, OLD_PRIVATE)
#: The local branch that `ww upgrade` makes for a change of the shared file (DSGN-U).
BRANCH = "chore/agents-md"
#: A file of one of these names keeps Claude Code from reading AGENTS.md, in its folder and in every one above and below.
HIDING = (OLD_SHARED, os.path.join(".claude", OLD_SHARED), OLD_PRIVATE)

#: Claude Code's own plugin that reads AGENTS.md, by both names it has in the settings, and the company's settings.
_READERS = ("agents-md@builtin", "cc-plugin-agents-md@builtin")
_MANAGED = (Path("/etc/claude-code/managed-settings.json"), Path("/Library/Application Support/ClaudeCode/managed-settings.json"))
#: The value of its setting that reads it beside the Claude files.
BOTH = "claude-md-and-agents-md"
#: What the user can do about a hidden AGENTS.md.
WAY_OUT = (f"To have it read beside the Claude files, set \"Project instructions\" to {BOTH} in /config. ww upgrade gives your "
           f"private files the name {PRIVATE}, which hides nothing.")

FEATURE = re.compile(r"<!--\s*(?:WW-FEATURE|FEATURE|INITIATIVE):(\S+)\s+START\s*-->")
#: `@` and a path, not inside a word.
_TAKES_IN = re.compile(r"(?m)(?:^|(?<=[\s*_>]))@((?:[^\s\\]|\\ )+)")
_COMMENT = re.compile(r"(?s)<!--.*?(?:-->|\Z)")
_FENCE = re.compile(r"[ \t>]*(?:(?:[-*+]|\d+[.)])\s+)?(`{3,}|~{3,})")
_HTML = re.compile(r"(?i) {0,3}</?(?:div|p|pre|table|details|summary|section|center|blockquote|ul|ol|li|dl|h[1-6]|script|style)\b")


# ── reading ─────────────────────────────────────────────────────────────────


def for_new() -> str:
    """What a new private file is called: the old name until `ww upgrade` has moved the files of this machine.

    Before that sessions may be open whose hooks do not know the new one: they would find no feature in it and refuse every edit.
    """
    return PRIVATE if switched().is_file() else OLD_PRIVATE


def new_name(folder) -> str:
    """The name of a new private file in the folder: after the switch AGENTS.local.md where git has an AGENTS.md, else the
    user's own AGENTS.md (ARD-AL)."""
    if for_new() == OLD_PRIVATE:
        return OLD_PRIVATE
    return PRIVATE if shared_in_git(folder) else SHARED


def switched() -> Path:
    """The file that says that this machine uses the new names."""
    return Path(places.folder(), "status", "new-names")


def private_files(folder) -> list[Path]:
    """The private files that are in the folder, in the order they count: AGENTS.local.md, the user's own AGENTS.md,
    CLAUDE.local.md. An AGENTS.md that git tracks, or about which it says nothing, is the project's (ARD-AL)."""
    found = [Path(folder, name) for name in PRIVATE_NAMES if Path(folder, name).is_file()]
    own = Path(folder, SHARED)
    if own.is_file() and is_ours(own):
        found.insert(int(bool(found) and found[0].name == PRIVATE), own)
    return found


def is_private(path) -> bool:
    """Whether the file is one of the user's private files: by its name, or the user's own AGENTS.md."""
    name = os.path.basename(path)
    return name in PRIVATE_NAMES or name == SHARED and is_ours(path) is True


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
    return str(next(iter(private_files(folder)), None) or Path(folder, new_name(folder)))


# ── what hides AGENTS.md from Claude Code ───────────────────────────────────


def _prose(text: str) -> str:
    """The text without the places where Claude Code 2.1.349 leaves an `@` alone: code, comments, HTML and the head of the file."""
    out, fence, code, html, blank = [], "", False, False, True
    for line in re.sub(r"\A\ufeff?---\n.*?\n---(?:\n|\Z)", "", text, flags=re.S).splitlines():
        mark = _FENCE.match(line)
        if fence:
            fence = "" if mark and mark[1].startswith(fence) else fence
            continue
        empty = not line.strip()
        code = line.startswith(("    ", "\t")) and (blank or code) or code and empty
        html = not empty and (html or bool(_HTML.match(line)))
        blank = empty
        if mark and not code:
            fence = mark[1]
        elif not code and not html:
            out.append(line)
    return _COMMENT.sub("", re.sub(r"(?s)(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)", "", "\n".join(out)))


def taken_in(path: Path, text: str) -> list[Path]:
    """The files that lines such as `@AGENTS.md` take in, as far as they are there. A link counts from where it leads."""
    found = []
    for name in _TAKES_IN.findall(_prose(text)):
        name = name.split("#")[0].replace("\\ ", " ").rstrip("*_").rstrip(".,:;!?)]}").rstrip("*_")
        file = Path(os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(path)), os.path.expanduser(name))))
        if name and file not in found and file.is_file():
            found.append(file)
    return found


def _says_something(path: Path) -> bool:
    try:
        return bool(_COMMENT.sub("", path.read_text(encoding="utf-8-sig", errors="replace")).strip())
    except OSError:
        return True


def claude_folder(path) -> Path | None:
    """The folder whose AGENTS.md a file of this path would hide, or None: `x/.claude/CLAUDE.md` counts for x."""
    path = Path(path)
    if path.name not in (OLD_SHARED, OLD_PRIVATE):
        return None
    return path.parent.parent if path.parts[-2:] == Path(HIDING[1]).parts else path.parent


def way_up(folder) -> list[Path]:
    """The folder and each one above it, up to the home folder; outside that, up to the one below the root of the disk."""
    at, home, found = Path(os.path.realpath(folder)), Path(os.path.realpath(Path.home())), []
    while at != at.parent:
        found.append(at)
        if at == home:
            break
        at = at.parent
    return found


def _user_folder() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path(os.path.realpath(Path.home()), ".claude"))


def claude_settings(folder) -> tuple[bool, str]:
    """(whether Claude Code reads AGENTS.md beside its own files, the setting that keeps it from reading it or "").

    Claude Code takes the value from the user's and the company's settings only, and the plugin's state from the project's too.
    """
    chosen, on = "", True
    top = next((at for at in way_up(folder) if (at / ".git").exists()), Path(folder))
    project = [top / ".claude" / name for name in ("settings.json", "settings.local.json")]
    for file in (_user_folder() / "settings.json", *project, *_MANAGED):  # the last one counts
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


def _taken_from_outside(folder) -> bool:
    """Whether the user said yes to Claude Code's question about files outside the folder. Print mode asks nothing."""
    user = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home()) / ".claude.json"
    said = _git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
    top = Path(said.stdout.strip()).parent if said and not said.returncode else Path(os.path.realpath(folder))
    try:
        return json.loads(user.read_text(encoding="utf-8-sig"))["projects"][str(top)]["hasClaudeMdExternalIncludesApproved"] is True
    except (OSError, ValueError, LookupError, TypeError):
        return False


def with_imports(roots, folder) -> list[Path]:
    """The files and what they take in, as Claude Code follows it in a session in `folder`: four files deep, and out of
    the folder only from the user's own CLAUDE.md or with their yes."""
    inside, own, asked = os.path.realpath(folder) + os.sep, os.path.realpath(_user_folder() / OLD_SHARED), None
    found, level = list(roots), [(path, os.path.realpath(path) == own) for path in roots]
    for _ in range(4):
        after = []
        for path, free in level:
            try:
                names = taken_in(path, path.read_text(encoding="utf-8-sig", errors="replace"))
            except OSError:
                continue
            for name in names:
                if not free and not os.path.realpath(name).startswith(inside):
                    asked = _taken_from_outside(folder) if asked is None else asked
                    if not asked:
                        continue
                if name not in found:
                    found.append(name)
                    after.append((name, free))
        level = after
    return found


def at_start(folder) -> tuple[list[Path], list[str]]:
    """(the files Claude Code loads by itself at the start of a session in `folder`, what keeps it from reading AGENTS.md).

    That is how the names and the settings make it; what a session did load stands in its transcript (private_context.py).
    ~/.claude/CLAUDE.md hides nothing, and neither does a file without text.
    """
    up, own = way_up(folder), _user_folder() / OLD_SHARED
    beside, setting = claude_settings(folder)
    files = [at / name for at in up for name in HIDING if (at / name).is_file() and not same_file(at / name, own) and _says_something(at / name)]
    shared = [] if setting or files and not beside else [at / SHARED for at in up if (at / SHARED).is_file()]
    return with_imports([*files, *shared, *([own] if own.is_file() else [])], folder), [setting] if setting else [] if beside else list(map(str, files))


def same_file(one, other) -> bool:
    try:
        return os.path.samefile(one, other)
    except OSError:
        return False


def hidden_by(folder) -> tuple[Path | None, list[str]]:
    """The nearest AGENTS.md that Claude Code does not read in a session in `folder`, and what hides it: files or a setting.

    (None, []) when nothing is hidden. An AGENTS.md that a Claude file takes in is read.
    """
    there = [at / SHARED for at in way_up(folder) if (at / SHARED).is_file()]
    if not there:
        return None, []
    loaded, causes = at_start(folder)
    hidden = [file for file in there if not any(same_file(file, other) for other in loaded)] if causes else []
    return (hidden[0], causes) if hidden else (None, [])


# ── git ─────────────────────────────────────────────────────────────────────


# The folder can be a repository somebody else made, cloned into the checkout. Its config must start no program:
# ls-files and check-ignore run core.fsmonitor (git 2.45.2), and a write of the index runs its hooks. A folder of it that
# looks like a git folder is not used (safe.bareRepository), and git fetches nothing it misses (GIT_NO_LAZY_FETCH): a
# promisor remote of such a folder ran a command in the review of c9656583.
SAFE = ("--no-optional-locks", "-c", "core.fsmonitor=false", "-c", f"core.hooksPath={os.devnull}", "-c", "safe.bareRepository=explicit",
        # protocol.allow only sets the default: a repository's own protocol.<name>.allow would come before it
        "-c", "protocol.allow=never", "-c", "protocol.ext.allow=never", "-c", "protocol.file.allow=never")


def safe_env() -> dict:
    """The environment for git in a folder of somebody else; its messages in English, because one of them is read."""
    return {**os.environ, "GIT_NO_LAZY_FETCH": "1", "LC_ALL": "C"}


def _git(folder, *args, input=None) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", *SAFE, "-C", str(folder), *args], capture_output=True, text=True, errors="surrogateescape",
                              timeout=10, env=safe_env(), input=input)
    except (OSError, subprocess.SubprocessError):
        return None


def in_git(folder) -> bool:
    """Whether the folder is in a repository, also when git refuses to look at it. A `.git` that git takes for none does not count."""
    at = Path(os.path.realpath(folder))
    if not any(os.path.lexists(up / ".git") for up in (at, *at.parents)):
        return False
    said = _git(at, "rev-parse", "--git-dir")
    return not (said and said.returncode and "not a git repository" in said.stderr)


def tracked(path) -> bool | None:
    """Whether git tracks the file, or the one a link leads to. None: git does not answer, as in a repository of another user."""
    for at in dict.fromkeys((Path(path), Path(os.path.realpath(path)))):
        if in_git(at.parent):
            said = _git(at.parent, "ls-files", "--error-unmatch", "--", at.name)
            if said is None or said.returncode != 1:
                return True if said and not said.returncode else None
    return False


def shared_in_git(folder) -> bool:
    """Whether git has an AGENTS.md for the folder (ARD-AL, ARD-AM): a checkout of the repository tracks one at that place,
    or one stands there in HEAD or on any branch, of this machine or of a remote as git last fetched it, the branch that
    `ww upgrade` makes among them. A merge would bring it over the user's own. When git says nothing, it has one: the
    private text then goes to the name that git must never take."""
    if not in_git(folder):
        return False
    if tracked(Path(folder, SHARED)) is not False:
        return True
    prefix = _git(folder, "rev-parse", "--show-prefix")
    trees = _git(folder, "worktree", "list", "--porcelain")
    refs = _git(folder, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes")
    if any(said is None or said.returncode for said in (prefix, trees, refs)):
        return True
    at = prefix.stdout.strip() + SHARED
    if "\n" in at:  # cat-file reads one name on each line: such a folder cannot be asked about, so git has one
        return True
    for block in trees.stdout.split("\n\n"):  # one added in another checkout and not committed yet
        lines = block.splitlines()
        if not lines or not lines[0].startswith("worktree ") or "bare" in lines or not os.path.isdir(lines[0][9:]):
            continue  # a bare repository has no index; a checkout that is gone has none either
        said = _git(lines[0][9:], "ls-files", "--error-unmatch", "--", at)
        if said is None or said.returncode != 1:
            return True
    asked = "".join(f"{ref}:{at}\n" for ref in ("HEAD", *refs.stdout.split()))
    said = _git(folder, "cat-file", "--batch-check", input=asked)
    if said is None or said.returncode:
        return True
    return any(not line.endswith(" missing") for line in said.stdout.splitlines())


def is_ours(path) -> bool | None:
    """Whether it is the user's own file: it belongs to them, and git does not track it. Another may be somebody else's text.

    A link is the user's only when it leads to a file under a private name, such as the other name beside it or one in the
    folder above, and that file is the user's too; one to /proc/self/environ is not. What lies in a folder that git ignores,
    such as node_modules, is a package's. None when it belongs to them and git does not answer.
    """
    path = Path(path)
    if path.is_symlink():
        real = Path(os.path.realpath(path))
        if real.name not in PRIVATE_NAMES or in_ignored_folder(real):
            return False
    try:
        if os.stat(path).st_uid != os.getuid():
            return False
    except OSError:
        return False
    said = tracked(path)
    if said is None or said:
        return None if said is None else False
    return not in_ignored_folder(path)


#: A folder name that no folder has, to tell a rule for everything from one for a folder.
_NO_FOLDER = "ww-no-such-folder-4f1c"


def in_ignored_folder(path) -> bool:
    """Whether the file lies in a folder below the top of its repository that git ignores by a rule for that folder, as
    `node_modules/` or `vendor/`: a package brought it there. The top never counts. Nor does a folder that a rule for
    everything ignores, as `*` in the .gitignore of a home folder that holds dotfiles: there a folder that is not there is
    ignored too, and the rule says nothing about whose the file is."""
    folder = Path(os.path.realpath(Path(path).parent))
    if not in_git(folder):
        return False
    said = _git(folder, "rev-parse", "--show-toplevel")
    if not said or said.returncode or not said.stdout.strip():
        return False
    top = Path(os.path.realpath(said.stdout.strip()))
    if folder == top or top not in folder.parents:
        return False
    levels = [folder, *[up for up in folder.parents if top in up.parents]][::-1]  # from the top down
    folders = [f"{level.relative_to(top)}/" for level in levels]
    probes = [f"{(level.parent / _NO_FOLDER).relative_to(top)}/" for level in levels]
    # Git quotes a name that is not ASCII, or that holds a quote, a backslash or a line end, in what it prints, and the
    # names would then not be found (note G of the review of 9095c5d8): NUL between names, in and out, and no quoting.
    said = _git(top, "-c", "core.quotePath=false", "check-ignore", "--no-index", "--stdin", "-z",
                input="".join(f"{name}\0" for name in (*folders, *probes)))
    if not said or said.returncode not in (0, 1):
        return False
    ignored = set(said.stdout.split("\0"))
    return next((probe not in ignored for level, probe in zip(folders, probes) if level in ignored), False)  # the highest one decides


# ── writing ─────────────────────────────────────────────────────────────────


class NotWritten(OSError):
    """The private file was not written; the message says why."""

    def __str__(self):
        return str(self.args[0])


def written_to(folder) -> Path:
    """The file that private_file_for_writing picks, without a change and without asking git to ignore it."""
    new, old, own = Path(folder, PRIVATE), Path(folder, OLD_PRIVATE), Path(folder, SHARED)
    name = new_name(folder)
    there = next((path for path in ((old,) if name == OLD_PRIVATE else (new, old)) if path.is_file() or path.is_symlink()), None)
    if (there is None or there == old and own.is_file()) and name == SHARED:
        return own
    return there or Path(folder, name)


def private_file_for_writing(folder) -> Path:
    """Where to write the user's private text. Before the switch it is the file under the old name, the name that every
    open session reads, also when a file under the new name is there (ARD-AK). After it, the file under the new name when it
    is there, else the one under the old name, else a new one (new_name); where git has no AGENTS.md, the user's own
    AGENTS.md comes before the old name (ARD-AL).

    A block written there is taken out of the other names by the writer (`others`), so that it stands once. Nothing is moved.
    Before a new file is made git is told to ignore it. NotWritten when git could take the text, or the file cannot be written.
    """
    target = written_to(folder)
    old = Path(folder, OLD_PRIVATE)
    if target.name == SHARED:
        may_be_written(target)
        make_ignored(target)
        return target
    # A link counts as there, also one whose target is missing: the text goes to where it leads.
    there = target if target.is_file() or target.is_symlink() else None
    may_be_written(target)
    known = tracked(target)
    if there == old and not old.is_symlink():  # it was written before without a look at git
        with suppress(OSError):
            _ignore(old, needed=known is False)
        return old
    if known is not False:
        real = Path(os.path.realpath(target))
        raise NotWritten(f"{target} was not written: git tracks {'a file of that name' if real == target else real}, or cannot say. Your "
                         f"private text would become part of the repository. To see it: git -C {real.parent} ls-files {real.name}")
    if there == old:
        with suppress(OSError):
            _ignore(old)
        return old
    make_ignored(target)
    return target


def others(target: Path) -> list[Path]:
    """The private files beside the one that is written, under the other names, that are the user's own and no link."""
    return [path for path in private_files(target.parent) if path.name != target.name and not path.is_symlink() and is_ours(path)]


def may_be_written(path) -> None:
    """NotWritten when the file is there and is no text in UTF-8, or when it or its folder cannot be written."""
    path = Path(os.path.realpath(path))
    if path.is_dir():
        raise NotWritten(f"{path} was not written: it is a folder")
    try:
        if path.exists():
            path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise NotWritten(f"{path} was not changed: it is not text in UTF-8. Save it as UTF-8 and try again.") from None
    except OSError as error:
        raise NotWritten(f"{path} cannot be read: {error.strerror}") from None
    for at in (path, path.parent):
        if at.exists() and not os.access(at, os.W_OK):
            raise NotWritten(f"{path} was not written: {'the file' if at == path else at} is read-only for you")


def make_ignored(new: Path) -> None:
    """Make git ignore a new private file, and the old name beside it: an older ww does not see the new file and makes
    one under the old name. NotWritten when git does not do it."""
    _ignore(new)
    with suppress(OSError):
        ignore(new.parent, OLD_PRIVATE)


def _ignore(path: Path, needed: bool = True) -> None:
    """Make git ignore a private file, and the half of it that a stopped write leaves. The user's own AGENTS.md at its
    place only, so that one the team puts elsewhere still shows (DSGN-U)."""
    if not needed or not in_git(path.parent):
        return
    try:
        done = ignore(path.parent, path.name, f".{path.name}.*.tmp", anchored=path.name == SHARED)
    except OSError as error:
        raise NotWritten(f"{path} was not written, because git would not ignore it: {error.filename or error}: {error.strerror}") from None
    if not done:
        raise NotWritten(f"{path} was not written: {_taken_out(path)}")


def _taken_out(path: Path) -> str:
    return ("git does not ignore it, because a rule of the project takes it out again. "
            f"To see the rule: git -C {path.parent} check-ignore -v --no-index {path.name}")


def ignored(folder, name) -> bool:
    """Whether git ignores the name in the folder; a `*` in it stands for any text."""
    said = _git(folder, "check-ignore", "-q", "--", name.replace("*", "x"))
    return said is not None and said.returncode == 0


def ignore(folder, *names, anchored: bool = False) -> bool:
    """Make git ignore these names in every checkout of the repository around the folder; whether it does now.

    By the repository's own list on this machine, so that no file of the project changes. A name with a slash in it
    counts from the folder, and so does every name when `anchored`; the others count in every folder.
    """
    missing = [name for name in names if not ignored(folder, name)]
    if not missing:
        return True
    said = _git(folder, "rev-parse", "--git-path", "info/exclude", "--show-prefix")
    if said is None or said.returncode:
        return False
    listed, prefix = said.stdout.split("\n")[:2]
    lines = [f"/{prefix}{name}" if anchored or "/" in name else name for name in missing]
    exclude = Path(folder, listed)
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with open(exclude, "ab+") as file:  # at the end, whatever another program added in the meantime
        file.seek(max(0, file.seek(0, os.SEEK_END) - 1))
        file.write((b"" if file.read(1) in (b"", b"\n") else b"\n") + "".join(f"{line}\n" for line in lines).encode())
    return all(ignored(folder, name) for name in missing)


def stays_visible(path: Path) -> str:
    """Why git would go on showing the file, whatever its own list says; "" when it would not. Changes nothing.

    A rule with `!` in a .gitignore counts before that list; one in the user's file for all repositories comes after it.
    """
    said = _git(path.parent, "check-ignore", "-v", "--no-index", "--", path.name) if in_git(path.parent) else None
    where, _, rule = said.stdout.partition("\t")[0].partition(":") if said and said.returncode == 0 else ("", "", "")
    return _taken_out(path) if rule.partition(":")[2].startswith("!") and os.path.basename(where) == ".gitignore" else ""


# ── the move, which only `ww upgrade` makes (DSGN-T) ────────────────────────


def ends_with(there: bytes, text: bytes) -> bool:
    """Whether `there` ends with `text` from the start of a line: the sign of an append that a stopped run made. "never use
    tabs" does not end with "use tabs" in this sense."""
    return there.endswith(text) and (len(there) == len(text) or there[-len(text) - 1:-len(text)] == b"\n")


def fate(old, into: str = PRIVATE) -> tuple[str, str]:
    """What `ww upgrade` does with a private file under its old name, and why. Changes nothing. `into`: AGENTS.local.md,
    or AGENTS.md where git has none for the folder (ARD-AL); the text is then appended to the user's own AGENTS.md.

    "move", "same" (the text is under the new name too, so the old one goes), "left" or "error".
    """
    old = Path(old)
    new = old.with_name(into)
    for path in (old, new):
        if path.is_symlink():
            return "left", f"{path.name} is a link to {os.path.realpath(path)}"
    if os.path.lexists(new) and not new.is_file():
        return "left", f"{new} is there and is no file"
    try:
        if old.stat().st_uid != os.getuid() or new.is_file() and new.stat().st_uid != os.getuid():
            return "left", "it belongs to another user" if old.stat().st_uid != os.getuid() else f"{new} belongs to another user"
        if tracked(old) is not False:
            return "left", "git tracks it, or cannot say: then it is not private"
        if in_ignored_folder(old):
            return "left", "it lies in a folder that git ignores, as the folder of a package, so it is the package's file"
        if tracked(new) is not False:
            return "error", f"git tracks a file named {into} there, or cannot say. Your private text would become part of the repository"
        text, same = old.read_bytes(), False
        if into == SHARED and new.is_file():
            there = new.read_bytes()
            same = ends_with(there, text)  # a run that stopped after the append; a line somewhere inside is no sign of it
            try:
                text.decode("utf-8"), there.decode("utf-8")
            except UnicodeDecodeError:
                if not same:
                    return "left", f"it or {new} is not text in UTF-8, so it is not appended there. Save both as UTF-8 and run ww upgrade again"
        elif new.is_file() and new.read_bytes() != text:
            return "left", f"{PRIVATE} beside it has another text, and both are read: diff {shlex.quote(str(old))} {shlex.quote(str(new))}"
    except OSError as error:
        return "left", f"it cannot be read: {error.strerror}"
    if not os.access(old.parent, os.W_OK | os.X_OK):
        return "left", "its folder cannot be written"
    if visible := stays_visible(new):
        return "left", visible
    return ("same" if new.is_file() and (into == PRIVATE or same) else "move"), ""


def move_private(old, into: str = PRIVATE) -> bool:
    """Give a private file its new name; False when another file has that name by now. The caller has made a copy.
    An AGENTS.md that is there already is appended to by move_files.py, which can write a file in one step.

    The new name is a second name for the same file, so it never holds half a text and never takes the place of another
    file. The old name goes last: a run stopped before that leaves the same text twice, and the next one goes on.
    """
    old = Path(old)
    new = old.with_name(into)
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
