"""The user's private files as a text for an agent that does not read them by itself (walter-worker DSGN-R).

Two texts. "own" is the private file at the top of the session's checkout. "above" is every other one on the way from
the folder the session started in up to the home folder. on-private-context.sh prints one of them for Claude Code and
for the helpers of Codex; on-session-start.sh takes both into its message for Codex and OpenCode.

A company project has a third, "shared": the one of its two shared files that the agent does not read by itself
(DSGN-U). Claude Code gets AGENTS.md by the third entry, Codex gets CLAUDE.md at the end of the start message and in a
helper by that entry, and OpenCode's plugin asks here which file to add to its setting `instructions`.

A private file below that folder is handed over when a file beside it is touched (on-pre-tool.sh).

The user's own AGENTS.md, which git does not track, is a private file too (ARD-AL). It is handed over only where the agent
does not read it itself, and not beside the third text that brings it already.

Each text that was handed over, also an empty one, leaves a mark in the session's folder. The edit gate and the status
line look at the marks. What was told about a checkout is kept in our status folder, so nobody is told the same twice.

Standard library only, like the edit gate, and it runs on Python 3.9.
"""
import fcntl
import hashlib
import json
import os
import re
import shlex
import sys
from contextlib import suppress
from pathlib import Path

try:  # the status line loads it from the package, the hooks from this folder
    from .feature_gate import PROJECT, checkout_of, other_agent, our_path, places, project_files, project_folders, registered, repo_of
except ImportError:
    from feature_gate import PROJECT, checkout_of, other_agent, our_path, places, project_files, project_folders, registered, repo_of

PARTS = ("own", "above", "shared")
_KIND = re.compile(r"""(?m)^\s*-?\s*kind:\s*["']?([\w-]*)""")
#: Claude Code takes at most 10,000 characters from one hook.
LIMIT = 9500
#: What Codex keeps of a hook with the additionalContextLimit of 12,000 in hooks.json, tried with 0.180.0, less some room.
CODEX_BYTES = 47000
#: Helpers that Claude Code starts without the rules of the project.
WITHOUT_RULES = ("Explore", "Plan", "web-fetch")


def top_of(folder):
    """The top of the checkout that holds the folder; the folder itself outside git."""
    at = os.path.realpath(folder)
    return checkout_of(at) or at


# ── the texts ───────────────────────────────────────────────────────────────


def _candidates(part, folder):
    """The private files of one part, the nearest first, each with what is_ours says of it. One that two names lead to counts once."""
    top, found = Path(top_of(folder)), []
    for at in (top, *(up for up in project_files.way_up(folder) if up != top)):
        for file in project_files.private_files(at):
            if not any(project_files.same_file(file, other) for _, other in found):
                found.append((at, file))
    return [(file, project_files.is_ours(file)) for at, file in found if (at == top) == (part == "own")]


def files(part, folder):
    """The user's own private files of one part, never one that git tracks."""
    return [file for file, ours in _candidates(part, folder) if ours]


def _within(file, top):
    return str(file.parent) == top or str(file.parent).startswith(top.rstrip(os.sep) + os.sep)


def given(part, folder, agent=""):
    """The private files of one part that the agent does not read by itself. Codex and OpenCode read every AGENTS.md from
    the top of the checkout down to the folder of the session."""
    if not agent:
        return new_files(part, folder)
    top = top_of(folder)
    return [file for file in files(part, folder) if file.name != project_files.SHARED or not _within(file, top)]


def not_loaded(found, loaded):
    """Those that Claude Code did not load: neither the file, by whatever name, nor another one with the same text."""
    def text(file):
        with suppress(OSError):
            return file.read_text(encoding="utf-8-sig", errors="replace").strip()
    known = [text(other) for other in loaded]
    return [file for file in found if not any(project_files.same_file(file, other) for other in loaded) and text(file) not in known]


def new_files(part, folder):
    """Those that Claude Code does not read by itself: it reads the old name, an AGENTS.md that nothing hides, and what a
    file takes in. The AGENTS.md that the third text brings is not among them."""
    found = [file for file in files(part, folder) if file.name in (project_files.PRIVATE, project_files.SHARED)]
    third = shared_file(folder) if any(file.name == project_files.SHARED for file in found) else None
    found = [file for file in found if not (third and project_files.same_file(file, third))]
    return not_loaded(found, project_files.at_start(folder)[0]) if found else []


def _size(text):
    """How long Claude Code counts it: two for an emoji."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _first(text, size):
    return text.encode("utf-16-le", "surrogatepass")[:2 * max(0, size)].decode("utf-16-le", "ignore")


def _body(file, text, room, known):
    """The text of a file in at most `room` characters, with what is missing from it named. `known`: files the agent has already."""
    takes_in = [other for other in project_files.taken_in(file, text) if not any(project_files.same_file(other, one) for one in known)]
    more = f" and {len(takes_in) - 5} more" if len(takes_in) > 5 else ""
    after = f"\n[{file} takes in {', '.join(map(str, takes_in[:5]))}{more}. That text is not here; read it there.]" if takes_in else ""
    after += f"\n[end of {file}]"
    text = text.strip()
    if _size(text) + _size(after) > room:
        cut = "\n[cut here: {} characters are missing; read the rest in the file]"
        kept = _first(text, room - _size(after) - len(cut) - 6).rstrip()
        text = kept + cut.format(len(text) - len(kept))
    return text + after


#: The least a file gets when several share the room. Where it is less, the file is only named.
_LEAST = 300


def _told(found, heads, limit, known=()):
    """The texts under their headings, in at most `limit` characters. The nearest is taken first; the others share what it leaves."""
    room, out = limit, []
    after = [sum(_size(head) + 3 + _LEAST for head in heads[i + 1:]) for i in range(len(heads))]
    for i, ((file, text), head) in enumerate(zip(found, heads)):
        room -= _size(head) + 3
        mine = room - min(after[i], limit // 3) if i == 0 else (room - after[i] + _LEAST * (len(found) - i - 1)) // (len(found) - i)
        if i and mine < _LEAST:
            names = [str(file) for file, _ in found[i:]]
            line = "[There was no room for the private files {}. Read them there.]"
            while _size(line.format(", ".join(names))) > room + _size(head) and len(names) > 1:
                names = [*names[:-2], "and more in the folders above"] if names[-1].startswith("and ") else [*names[:-1], "and more in the folders above"]
            out.append(line.format(", ".join(names)))
            break
        body = _body(file, text, mine, known)
        room -= _size(body)
        out.append(f"{head}\n{body}")
    said = "\n\n".join(out)
    return said if _size(said) <= limit else _first(said, limit - 60) + "\n[cut here; read the rest in the files]"


def _texts(found):
    texts = []
    for file in found:
        try:
            text = file.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        # Two names for the same text, as a move that was stopped leaves them, are one file.
        if text.strip() and not any(file.parent == other.parent and text == said for other, said in texts):
            texts.append((file, text))
    return texts


def _follow(like):
    return f"These are the user's own rules. They expect you to follow them in this project as you follow {like}."


def kind_of(folder):
    """The kind of the catalog project that holds the folder, also of the one whose worktree it is; "" without one."""
    real = os.path.realpath(folder)
    root = checkout_of(real)
    at = registered(real) or (registered(repo_of(root)) if root else "")
    try:
        with open(our_path("project.yaml"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return ""
    indent = re.search(r"(?m)^( *)- ", text)
    for entry in re.split(rf"(?m)^{indent.group(1) if indent else ''}- ", text)[1:] if at else []:
        path, kind = PROJECT.search(entry), _KIND.search(entry)
        if path and os.path.realpath(os.path.expanduser("".join(path.groups("")))) == at:
            return kind.group(1) if kind else ""
    return ""


def shared_file(folder, agent=""):
    """The shared file of a company project that the agent does not read by itself, or None (DSGN-U).

    Codex and OpenCode read AGENTS.md and then no longer the CLAUDE.md beside it. Claude Code reads CLAUDE.md, and the
    AGENTS.md that it takes in only at the top: from a subfolder it did not follow the line in a trial.
    """
    if kind_of(folder) != "company":
        return None
    top = Path(top_of(folder))
    claude, agents = top / project_files.OLD_SHARED, top / project_files.SHARED
    if not claude.is_file() or not agents.is_file() or project_files.same_file(claude, agents):
        return None
    if agent:
        return claude
    if project_files.claude_settings(folder)[0]:  # claude-md-and-agents-md: it reads both
        return None
    if os.path.realpath(folder) != str(top):
        return agents
    loaded, causes = project_files.at_start(folder)
    return agents if causes and not any(project_files.same_file(agents, file) for file in loaded) else None


def shared_text(folder, agent="", limit=LIMIT):
    """The third text: what the shared file says that the agent does not read by itself, or ""."""
    file = shared_file(folder, agent)
    found = _texts([file]) if file else []
    if not found:
        return ""
    other = project_files.SHARED if file.name == project_files.OLD_SHARED else project_files.OLD_SHARED
    head = (f"The shared rules of this project in {file}, which {agent or 'Claude Code'} does not load here by itself. "
            f"They count as the rules in {other} do.")
    if file.name == project_files.SHARED and project_files.is_ours(file):  # it holds the private text too (ARD-AL)
        head = (f"What the user wrote in {file}, their own file beside the project's {other}, which Claude Code does not load here by "
                f"itself. {_follow('your own private file')}")
    return _told(found, [head], limit, [file, file.with_name(other)])


def text_of(part, folder, agent="", limit=LIMIT):
    """What the agent is told of one part, or "" when there is nothing to tell. It is the same each time."""
    if part == "shared":
        return shared_text(folder, agent, limit)
    # A package's AGENTS.md is its shared file and not worth a word; Claude Code reads the old name by itself.
    packed = [file for file, ours in _candidates(part, folder) if ours is False and file.name in project_files.PRIVATE_NAMES
              and (agent or file.name == project_files.PRIVATE) and project_files.in_ignored_folder(file)]
    if not packed:
        return _text_of(part, folder, agent, limit)
    return "\n\n".join(text for text in (_text_of(part, folder, agent, limit - 600), left_out(packed[:2])) if text)


def _text_of(part, folder, agent, limit):
    found = _texts(given(part, folder, agent))
    if not found:
        return ""
    follow = _follow("AGENTS.md" if agent else "your own private file")
    if part == "own":
        heads = [f"What the user wrote for this project in {file}. {follow} Where another private file says something else, "
                 "this one counts." for file, _ in found]
    else:
        top = top_of(folder)
        heads = [f"What the user wrote in {file}" + (", which counts for this subfolder." if str(file).startswith(top + os.sep) else ".")
                 for file, _ in found]
        heads[0] = (f"Private files of the folders around this project. {follow} The private file of the checkout counts before "
                    f"them, and a feature named here belongs to other work, not to this session.\n{heads[0]}")
    return _told(found, heads, limit, [file for file, _ in found] if agent else project_files.at_start(folder)[0])


def with_private(said, folder, agent):
    """`said` with both texts before it, for an agent that gets them in the message of the session's start.

    Codex keeps what fits into its limit and drops the middle of the rest without a word. So the texts are cut here, the
    ones of the folders above first. In a company project Codex gets CLAUDE.md last, in what the rest leaves.
    """
    room = CODEX_BYTES - len(said.encode("utf-8", "replace")) if agent == "Codex" else float("inf")
    first, last = [], []
    for part, limit in (("own", 12000), ("above", LIMIT), ("shared", CODEX_BYTES)):
        if part == "shared" and agent != "Codex":  # OpenCode's plugin adds the file to its setting instructions
            continue
        text = text_of(part, folder, agent, limit)
        while text and (size := len(text.encode("utf-8", "replace")) + 2) > room:
            limit = int(limit * max(room, 0) / size * 0.95)
            text = text_of(part, folder, agent, limit) if limit > 800 else ""
        if part == "shared" and not text and (file := shared_file(folder, agent)):
            text = f"There was no room here for {file}, the shared rules of this project: read that file before you change anything."
        room -= len(text.encode("utf-8", "replace")) + 2
        (last if part == "shared" else first).extend([text] if text else [])
    return "\n\n".join([*first, *([said] if said else []), *last])


def differ(folder):
    """One line when the folder has a private file under each name and they say different things, else ""."""
    texts = [(file, text) for file, text in project_files.private_texts(folder) if file.name in project_files.PRIVATE_NAMES]
    if len(texts) < 2 or texts[0][1] == texts[1][1]:
        return ""
    last = max((file for file, _ in texts), key=lambda file: file.stat().st_mtime)
    return (f"{texts[0][0]} and {texts[1][0]} hold different texts, and both count; where they differ the first does. "
            f"The one changed last is {last.name}.")


def known_tops():
    """The top of every checkout of every catalog project. The worktrees are read from git's folder: a hook has no time to ask."""
    found = []
    for folder in project_folders():
        root = repo_of(checkout_of(folder)) if checkout_of(folder) == folder else ""
        trees = [Path(file.read_text(encoding="utf-8", errors="replace").strip()).parent
                 for file in Path(root, ".git", "worktrees").glob("*/gitdir")] if root else []
        found += [os.path.realpath(at) for at in (folder, root or folder, *trees) if os.path.isdir(at)]
    return list(dict.fromkeys(found))


def waiting():
    """The private files under their old name that `ww upgrade` would move, but for those in subfolders."""
    at = dict.fromkeys(up for top in known_tops() for up in project_files.way_up(top))
    old = [up / project_files.OLD_PRIVATE for up in at]
    return [file for file in old if file.is_file() and project_files.fate(file)[0] in ("move", "same")]


def own_agents(top):
    """The user's own AGENTS.md at the top of a checkout in git, of any kind of project, or None: one that git does not
    track. A `git pull` that brings the team's puts that in its place without a word (ARD-AM)."""
    file = Path(top, project_files.SHARED)
    if file.is_symlink() or not file.is_file() or not project_files.in_git(top):
        return None
    return file if project_files.is_ours(file) else None


def left_behind():
    """What to know when walter-worker is removed: nothing hands these files over any more. A line each, or []."""
    at = dict.fromkeys(up for top in known_tops() for up in project_files.way_up(top))
    files = [up / project_files.PRIVATE for up in at if (up / project_files.PRIVATE).is_file()]
    own = [file for top in known_tops() for file in own_agents_in(top)]
    out = []
    if files:
        out += ["Your private files stay where they are, and no agent reads them by itself:", *(f"  {file}" for file in files),
                f"Claude Code reads such notes by itself under the name {project_files.OLD_PRIVATE}, and a file of that name hides "
                f"{project_files.SHARED} from it. Nothing was renamed."]
    if own:
        out += [f"Your own {project_files.SHARED} files stay too, and git still ignores them. Where a {project_files.OLD_SHARED} is "
                f"beside one, Codex and OpenCode find only the sentence that leads to it there, and not its text:", *(f"  {file}" for file in own)]
    return out


def own_agents_in(top):
    """Every own AGENTS.md of a checkout that git ignores at its place: the one at the top, and those that an entry of
    the repository's `info/exclude` names in a subfolder, as walter-worker writes them (`/sub/AGENTS.md`). A `git pull`
    puts a file of the team in the place of each without a word (ARD-AM). One that git does not ignore stays visible,
    and git refuses a pull that would take it."""
    places_of = [Path(top, project_files.SHARED)]
    said = project_files._git(top, "rev-parse", "--git-path", "info/exclude")
    try:
        lines = Path(top, said.stdout.strip()).read_text(encoding="utf-8", errors="surrogateescape").splitlines() if said and not said.returncode else []
    except OSError:
        lines = []
    tail = "/" + project_files.SHARED
    places_of += [Path(top, line[1:]) for line in lines if line.startswith("/") and line.endswith(tail) and line != tail
                  and not any(c in line for c in "*?[\\!")]
    return [file for file in dict.fromkeys(places_of) if (own := own_agents(str(file.parent))) is not None and own == file]


def _copy_of(folder):
    return Path(places.folder(), "backups", "own-agents-md", str(folder).lstrip(os.sep), project_files.SHARED)


def keep_own_agents(folder):
    """Copy each own AGENTS.md of a checkout in git when it changed (DSGN-U, ARD-AM): a `git pull` that brings the team's
    puts that in its place without a word. When git tracks one where the user's own was, a line for the user, once; else ""."""
    top = top_of(folder)
    for own in own_agents_in(top):
        data, copy = own.read_bytes(), _copy_of(own.parent)
        if not copy.is_file() or copy.read_bytes() != data:
            before = os.umask(0o077)  # only the user can read the copies
            try:
                places.mkdir(copy.parent)
                fresh = copy.with_name(f".{copy.name}.{os.getpid()}")
                fresh.write_bytes(data)
                os.replace(fresh, copy)
            finally:
                os.umask(before)
    # A copy whose file git tracks now: the team's came in its place. The copies of this checkout are in its folder.
    kept = _copy_of(top).parent
    taken = []
    if kept.is_dir():
        for copy in sorted(kept.rglob(project_files.SHARED)):
            file = Path(os.sep, copy.relative_to(Path(places.folder(), "backups", "own-agents-md")))
            if file.is_file() and not file.is_symlink() and project_files.tracked(file):
                taken.append((file, copy))
    if said_before(top, "own-agents-tracked", [str(file) for file, _ in taken]) or not taken:
        return ""
    return " ".join(f"walter-worker: git now tracks {file}, in the place of your own {project_files.SHARED}. Your text of before is in "
                    f"{copy}." for file, copy in taken) + f" Rules that must not be lost are safer in {project_files.PRIVATE}."


# ── what was handed over ────────────────────────────────────────────────────


def _mark(sid, part):
    return Path(our_path("analytics", "sessions", sid, f"private-{part}"))


def _read_mark(sid, part):
    """The lines of a mark, or None when it was not left."""
    try:
        return _mark(sid, part).read_text(encoding="utf-8", errors="surrogateescape").splitlines()
    except OSError:
        return None


def leave_mark(sid, part, folder, source="", agent=""):
    """The mark holds the files of the part. A `?` stands before one that was not handed over, because git gave no answer."""
    if not sid or sid == "_unattributed":
        return
    places.mkdir(_mark(sid, part).parent)
    if part == "shared":
        lines = [str(file) for file in [shared_file(folder, agent)] if file]
    else:
        lines = [("" if ours else "?") + str(file) for file, ours in _candidates(part, folder)
                 if ours or ours is None and (agent or file.name == project_files.PRIVATE)]
    _mark(sid, part).write_text("".join(f"{line}\n" for line in lines), encoding="utf-8", errors="surrogateescape")
    if part == "own" and source != "resume":  # the conversation does not hold them any more
        for file in _mark(sid, part).parent.glob("private-below*"):
            file.unlink()
    if all(_mark(sid, one).exists() for one in PARTS):
        said_before(folder, "private-refused", [])
        if not unanswered(sid):
            said_before(folder, "private-unanswered", [])


def handed_over(sid):
    """Whether the session has hooks that know the new names."""
    return _mark(sid, "own").exists()


def not_handed_over(sid, folder, agent=""):
    """The private files the session was not given: those of each part that left no mark. A shared file of a company
    project that did not arrive counts like one of them."""
    missing = [str(file) for part in PARTS[:2] if not _mark(sid, part).exists() for file in new_files(part, folder)]
    shared = None if _mark(sid, "shared").exists() else shared_file(folder, agent)
    return missing + ([str(shared)] if shared else [])


def unanswered(sid):
    """The private files that were not handed over because git did not say whose they are."""
    return [line[1:] for part in PARTS for line in _read_mark(sid, part) or [] if line.startswith("?")]


def below(payload):
    """The private files between the folder where the session started and the file it touches, each once for each agent.

    Claude Code loads the old name itself at that moment, also in a helper that has no other rules.
    """
    sid, given = payload.get("session_id") or "", payload.get("tool_input") or {}
    path = next((given[key] for key in ("file_path", "notebook_path", "path") if isinstance(given.get(key), str)), "")
    if not sid or not path:
        return ""
    start = os.path.realpath(started_in(sid) or payload.get("cwd") or os.getcwd())
    known = [line.lstrip("?") for part in PARTS for line in _read_mark(sid, part) or []]
    places.mkdir(_mark(sid, "own").parent)
    with open(_mark(sid, "below" + (f"-{payload['agent_id']}" if payload.get("agent_id") else "")), "a+", encoding="utf-8",
              errors="surrogateescape") as mark:
        fcntl.flock(mark, fcntl.LOCK_EX)  # calls run side by side
        mark.seek(0)
        known += mark.read().splitlines()
        at = project_files.way_up(os.path.join(payload.get("cwd") or start, path))
        fresh = [file for up in at for name in (project_files.PRIVATE, project_files.SHARED)
                 if (file := up / name).is_file() and str(file) not in known]
        mark.write("".join(f"{file}\n" for file in fresh))  # also one from elsewhere, so that no program is started for it again
    found, unsure, packed, hidden = [], [], [], None
    for file in fresh:
        if not str(file.parent).startswith(start.rstrip(os.sep) + os.sep):
            continue
        if (ours := project_files.is_ours(file)) is False:
            if file.name != project_files.SHARED and project_files.in_ignored_folder(file):
                packed.append(file)
            continue
        if file.name == project_files.SHARED:  # the user's own: Claude Code is taken to read it where nothing hides it (ARD-AL)
            hidden = bool(project_files.at_start(start)[1]) if hidden is None else hidden
            if not ours or not (hidden or any((file.parent / name).is_file() for name in project_files.HIDING)):
                continue
        (found if ours else unsure).append(file)
    beside = project_files.with_imports([file.parent / name for file in found for name in project_files.HIDING if (file.parent / name).is_file()], start)
    found = _texts(not_loaded(found, beside))
    heads = [f"What the user wrote in {file}. {_follow('your own private file') if i == 0 else ''} It counts for the files in and below "
             f"{file.parent}." for i, (file, _) in enumerate(found)]
    return "\n\n".join([*([_told(found, heads, LIMIT - 400, beside)] if found else []), *([no_answer(unsure[:2])] if unsure else []),
                        *([left_out(packed[:2])] if packed else [])])


def left_out(found):
    """The sentence about files that lie in a folder that git ignores, as a package's folder, and were not handed over."""
    return (f"{', '.join(map(str, found))} lies in a folder that git ignores, as the folder of a package, so it was taken for the "
            f"package's and not handed over. Tell the user; the rule: git -C {shlex.quote(os.path.dirname(str(found[0])))} "
            "check-ignore -v --no-index ./")


def no_answer(found):
    """The sentence about files that git gives no answer for."""
    return (f"git does not say whether {', '.join(map(str, found))} belongs to the project or to the user, so it was not handed over. "
            f"Tell the user; what git says: git -C {shlex.quote(os.path.dirname(str(found[0])))} status")


def keep_hidden(sid, folder, hidden):
    """Write down for the edit gate what the session was not given. `hidden`: the AGENTS.md, then what hides it; or []."""
    record = Path(our_path("analytics", "sessions", sid, "agents-hidden"))
    given = shared_file(folder)  # the third text hands it over, so the transcript does not name it
    there = [str(at / project_files.SHARED) for at in project_files.way_up(folder) if (at / project_files.SHARED).is_file()
             and not (given and project_files.same_file(at / project_files.SHARED, given))]
    record.with_name("agents-there").write_text("\n".join(there), encoding="utf-8", errors="surrogateescape")
    if hidden:
        record.write_text("\n".join(hidden), encoding="utf-8", errors="surrogateescape")
        return
    if record.exists():
        record.unlink()
    said_before(folder, "hidden", [])
    said_before(folder, "hidden-refused", [])


def _loaded(transcript):
    """The files that Claude Code says in the transcript it loaded, or None when it says nothing."""
    found = None
    with suppress(OSError), open(transcript, encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if '"attachment":{"type":"instructions"' in line:
                with suppress(ValueError, KeyError, TypeError):
                    found = [*(found or []), *(str(file["path"]) for file in json.loads(line)["attachment"]["files"])]
    return found


def hidden_from(sid, transcript):
    """The AGENTS.md the session was not given, then what hides it; or [].

    The start could only say what the names and settings make likely. The first time this is asked the transcript is
    there, and what it says counts.
    """
    record = Path(our_path("analytics", "sessions", sid, "agents-hidden"))
    try:
        hidden = record.read_text(encoding="utf-8", errors="surrogateescape").splitlines()
    except OSError:
        hidden = []
    there = record.with_name("agents-there")
    loaded = _loaded(transcript) if there.exists() else None
    if loaded is None:
        return hidden
    missing = [file for file in there.read_text(encoding="utf-8", errors="surrogateescape").splitlines()
               if os.path.isfile(file) and not any(project_files.same_file(file, other) for other in loaded)]
    causes = hidden[1:] or [file for file in loaded if os.path.basename(file) in (project_files.OLD_SHARED, project_files.OLD_PRIVATE)]
    hidden = [missing[0], *(causes or ["a setting of Claude Code"])] if missing else []
    record.write_text("\n".join(hidden), encoding="utf-8", errors="surrogateescape")
    there.unlink()
    return hidden


def hidden_line(hidden):
    """The sentence for the model."""
    return (f"Claude Code did not load {hidden[0]}, the shared rules of this project, because of {', '.join(hidden[1:])}. "
            "Read that file before you change anything.")


def started_in(sid):
    """The folder the session was started in, as its record says, or ""."""
    try:
        text = Path(our_path("analytics", "sessions", sid, "session.yaml")).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    found = re.search(r'(?m)^cwd: (".*")$', text)
    try:
        return json.loads(found.group(1)) if found else ""
    except ValueError:
        return ""


def said_before(folder, what, state):
    """Whether this was told about the checkout already, in any session; if not, it is written down as told.

    `state` is a list of what is wrong. An empty one takes the record away, so the next time is a first time again.
    """
    top = top_of(folder)
    record = Path(our_path("status", "project-files", f"{hashlib.sha1(top.encode()).hexdigest()[:16]}-{what}"))
    text = "\n".join([top, *state]) + "\n"
    try:
        if not state:
            if record.exists():
                record.unlink()
            return True
        if record.is_file() and record.read_text(encoding="utf-8", errors="surrogateescape") == text:
            return True
        places.mkdir(record.parent)
        fresh = record.with_name(f".{record.name}.{os.getpid()}")
        fresh.write_text(text, encoding="utf-8", errors="surrogateescape")
        os.replace(fresh, record)
    except OSError:  # it cannot be kept: rather say nothing than the same in every session
        return True
    return False


def main():
    if sys.argv[1] == "left":  # setup/uninstall.sh
        print("\n".join(left_behind()))
        return
    part, payload = sys.argv[1], json.load(sys.stdin)
    if part == "below":
        text = below(payload)
        if text:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}, ensure_ascii=False))
        return
    event, agent = payload.get("hook_event_name") or "SessionStart", other_agent(payload)
    folder = payload.get("cwd") or os.getcwd()
    if event == "Config":  # OpenCode's plugin, when it is loaded: it adds the file to its setting instructions
        print(json.dumps({"instructions": [str(file) for file in [shared_file(folder, agent)] if file]}))
        return
    if event == "SessionStart" and agent or payload.get("agent_type") in WITHOUT_RULES:
        return  # on-session-start.sh gives Codex its text, because it skips an entry the user has not approved
    text = text_of(part, folder, agent)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}, ensure_ascii=False), flush=True)
    if event == "SessionStart":
        leave_mark(payload.get("session_id") or "", part, folder, payload.get("source"))


if __name__ == "__main__":
    main()
