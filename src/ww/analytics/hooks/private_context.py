"""The user's private files as a text for an agent that does not read them by itself (walter-worker DSGN-R).

Two texts. "own" is the private file at the top of the session's checkout. "above" is every other one on the way from
the folder the session started in up to the home folder. on-private-context.sh prints one of them for Claude Code and
for the helpers of Codex; on-session-start.sh takes both into its message for Codex and OpenCode.

Each text that was handed over, also an empty one, leaves a mark in the session's folder. The edit gate and the status
line look at the marks. What was told about a checkout is kept in our status folder, so nobody is told the same twice.

Standard library only, like the edit gate, and it runs on Python 3.9.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

try:  # the status line loads it from the package, the hooks from this folder
    from .feature_gate import checkout_of, other_agent, our_path, places, project_files, project_folders, repo_of
except ImportError:
    from feature_gate import checkout_of, other_agent, our_path, places, project_files, project_folders, repo_of

PARTS = ("own", "above")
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


def files(part, folder):
    """The private files of one part, the nearest first. Only the user's own, never one that git tracks."""
    top = Path(top_of(folder))
    at = [top] if part == "own" else [up for up in project_files.way_up(folder) if up != top]
    return [file for up in at for file in project_files.private_files(up) if project_files.is_ours(file)]


def new_files(part, folder):
    """Those that Claude Code does not read by itself: it reads the old name."""
    return [file for file in files(part, folder) if file.name == project_files.PRIVATE]


def _body(file, text, room):
    """The text of a file in at most `room` characters, with what is missing from it named."""
    takes_in = project_files.taken_in(file, text)
    after = f"\n[{file} takes in {', '.join(map(str, takes_in))}. That text is not here; read it there.]" if takes_in else ""
    after += f"\n[end of {file}]"
    text = text.strip()
    if len(text) + len(after) > room:
        cut = "\n[cut here: {} characters are missing; read the rest in the file]"
        kept = max(0, room - len(after) - len(cut) - 6)
        text = text[:kept].rstrip() + cut.format(len(text) - kept)
    return text + after


def text_of(part, folder, agent="", limit=LIMIT):
    """What the agent is told of one part, or "" when there is nothing to tell. It is the same each time."""
    found = []
    for file in (files if agent else new_files)(part, folder):
        try:
            text = file.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        # Two names for the same text, as a move that was stopped leaves them, are one file.
        if text.strip() and not any(file.parent == other.parent and text == said for other, said in found):
            found.append((file, text))
    if not found:
        return ""
    like = "AGENTS.md" if agent else "your own private file"
    follow = f"These are the user's own rules. They expect you to follow them in this project as you follow {like}."
    if part == "own":
        heads = [f"What the user wrote for this project in {file}. {follow} Where another private file says something else, "
                 "this one counts." for file, _ in found]
    else:
        top = top_of(folder)
        heads = [f"What the user wrote in {file}" + (", which counts for this subfolder." if str(file).startswith(top + os.sep) else ".")
                 for file, _ in found]
        heads[0] = (f"Private files of the folders around this project. {follow} The private file of the checkout counts before "
                    f"them, and a feature named here belongs to other work, not to this session.\n{heads[0]}")
    room = limit - sum(len(head) + 3 for head in heads)
    out = []
    for i, ((file, text), head) in enumerate(zip(found, heads)):
        # The nearest is taken first, and the ones after it share what it leaves.
        body = _body(file, text, room if i == 0 else room // (len(found) - i))
        room -= len(body)
        out.append(f"{head}\n{body}")
    return "\n\n".join(out)


def with_private(said, folder, agent):
    """`said` with both texts before it, for an agent that gets them in the message of the session's start.

    Codex keeps what fits into its limit and drops the middle of the rest without a word. So the texts are cut here, the
    ones of the folders above first.
    """
    room = CODEX_BYTES - len(said.encode("utf-8", "replace")) if agent == "Codex" else float("inf")
    out = []
    for part, limit in (("own", 12000), ("above", LIMIT)):
        text = text_of(part, folder, agent, limit)
        while text and (size := len(text.encode("utf-8", "replace")) + 2) > room:
            limit = int(limit * max(room, 0) / size * 0.95)
            text = text_of(part, folder, agent, limit) if limit > 800 else ""
        room -= len(text.encode("utf-8", "replace")) + 2
        out += [text] if text else []
    return "\n\n".join([*out, said] if said else out)


def differ(folder):
    """One line when the folder has a private file under each name and they say different things, else ""."""
    texts = project_files.private_texts(folder)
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


def left_behind():
    """What to know when walter-worker is removed: nothing hands these files over any more. A line each, or []."""
    at = dict.fromkeys(up for top in known_tops() for up in project_files.way_up(top))
    files = [up / project_files.PRIVATE for up in at if (up / project_files.PRIVATE).is_file()]
    if not files:
        return []
    return ["Your private files stay where they are, and no agent reads them by itself:", *(f"  {file}" for file in files),
            f"Claude Code reads such notes by itself under the name {project_files.OLD_PRIVATE}, and a file of that name hides "
            f"{project_files.SHARED} from it. Nothing was renamed."]


# ── what was handed over ────────────────────────────────────────────────────


def _mark(sid, part):
    return Path(our_path("analytics", "sessions", sid, f"private-{part}"))


def leave_mark(sid, part, folder):
    if sid and sid != "_unattributed":
        _mark(sid, part).parent.mkdir(parents=True, exist_ok=True)
        _mark(sid, part).touch()
        if all(_mark(sid, one).exists() for one in PARTS):
            said_before(folder, "private-refused", [])


def handed_over(sid):
    """Whether the session has hooks that know the new name."""
    return _mark(sid, "own").exists()


def not_handed_over(sid, folder):
    """The private files the session was not given: those of each part that left no mark."""
    return [str(file) for part in PARTS if not _mark(sid, part).exists() for file in new_files(part, folder)]


def keep_hidden(sid, folder, hidden):
    """Write down for the edit gate what the session was not given. `hidden`: the AGENTS.md, then what hides it; or []."""
    record = Path(our_path("analytics", "sessions", sid, "agents-hidden"))
    if hidden:
        record.write_text("\n".join(hidden), encoding="utf-8", errors="surrogateescape")
        return
    if record.exists():
        record.unlink()
    said_before(folder, "hidden", [])
    said_before(folder, "hidden-refused", [])


def hidden_at_start(sid):
    try:
        return Path(our_path("analytics", "sessions", sid, "agents-hidden")).read_text(encoding="utf-8", errors="surrogateescape").splitlines()
    except OSError:
        return []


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
    event, agent = payload.get("hook_event_name") or "SessionStart", other_agent(payload)
    folder = payload.get("cwd") or os.getcwd()
    if event == "SessionStart" and agent or payload.get("agent_type") in WITHOUT_RULES:
        return  # on-session-start.sh gives Codex its text, because it skips an entry the user has not approved
    text = text_of(part, folder, agent)
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}, ensure_ascii=False), flush=True)
    if event == "SessionStart":
        leave_mark(payload.get("session_id") or "", part, folder)


if __name__ == "__main__":
    main()
