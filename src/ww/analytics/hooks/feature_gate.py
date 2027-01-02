"""Refuse an edit in a checkout that has no feature (SDD ARD-DB, PIPE-H-I to PIPE-H-K).

Reads a PreToolUse payload on stdin. Prints nothing when the call may go on, or
the JSON that refuses it or gives Claude a note. on-pre-tool.sh calls it for the
editing tools and for shell commands that commit.

What counts is the checkout of the file, not the folder the session started in:
sessions start in folders that hold many checkouts, and move between worktrees.

Only projects the user put in the project catalog (~/.ww/project.yaml) are
checked, and the worktrees of their repos (install-and-uninstall DSGN-L). In any
other folder the hook does nothing: installing walter-worker must not change how
Claude Code works in a project the user never gave it.

Each call let through is logged in the session's edits.jsonl. The log says which
features the session worked on and when it last changed something; the automatic
handoff (ww/handoff.py) and the choice of a feature for a new worktree
read it.

The user's settings can leave an edit alone (ww/settings.py, read here
without the package): hooks.feature_gate false in ~/.ww/walter-worker.json
or in a catalog project's own .ww/walter-worker.json, a folder listed in
hooks.feature_gate_skip, or WW_FEATURE_GATE=off.

Only the standard library: until the old install is gone, a copy of it runs under
whatever python3 is on the PATH. Any error lets the call through, because a broken script must not stop
all work.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def _beside(name):
    """A module of the package, by its path, because the package that runs can be an older build without it."""
    spec = spec_from_file_location(name, Path(__file__).resolve().parents[2] / f"{name}.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Where our files are, and the names of a project's two files. The other hooks take both from here.
places = _beside("places")
project_files = _beside("project_files")


def our_path(*parts):
    """The path of something in our folder."""
    return os.path.join(places.folder(), *parts)


HOME = os.path.realpath(os.path.expanduser("~"))
SETTINGS = places.env("WW_CONFIG") or our_path("walter-worker.json")
OFF_WORDS = ("0", "false", "off", "no")
# The coworker the hook found (common.sh), else the one on the PATH.
COWORKER = os.environ.get("CW") or "ww"
EDITORS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# Codex changes files with one tool, which OpenCode has too, or a shell command of the same name, whose text names each file.
PATCH = "apply_patch"
PATCHED = re.compile(r"(?m)^\*\*\* (?:(?:Add|Update|Delete) File|Move to):[^\S\n]*(.+?)\s*$")
# WW-FEATURE is not written any more (feature-system ARD-K); a block that has it still counts first.
OWN_MARK = re.compile(r"<!--\s*WW-FEATURE:(\S+)\s+START\s*-->")
MARK = re.compile(r"<!--\s*(?:FEATURE|INITIATIVE):(\S+)\s+START\s*-->")
# The gitdir of a submodule, which belongs to the checkout around it.
SUBMODULE = re.compile(r"\.git/(?:worktrees/[^/]+/)?modules/")
PROJECT = re.compile(r"""(?m)^\s*-?\s*local_path:\s*(?:"([^"\n]*)"|'([^'\n]*)'|(.+?))\s*(?:\s#.*)?$""")
# The options of git that stand before its command and take the next word as their value.
GIT_VALUES = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env")


def inside(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def checkout_of(path):
    """The top folder of the git checkout that holds `path`, or "".

    A folder .git without HEAD is none, as for git: a sandbox leaves empty ones as mount points, also in /tmp.
    """
    folder = path
    while True:
        mark = os.path.join(folder, ".git")
        if os.path.lexists(os.path.join(mark, "HEAD")):  # lexists: an old HEAD is a link, and dangles on a new branch
            return folder
        if os.path.isfile(mark):
            with open(mark, encoding="utf-8", errors="replace") as f:
                if not SUBMODULE.search(f.read()):
                    return folder
        parent = os.path.dirname(folder)
        if parent == folder:
            return ""
        folder = parent


def repo_of(checkout):
    """The original checkout of a worktree; the checkout itself when it is the original."""
    mark = os.path.join(checkout, ".git")
    if os.path.isfile(mark):
        with open(mark, encoding="utf-8", errors="replace") as f:
            target = f.read().partition("gitdir:")[2].strip()
        target = os.path.realpath(os.path.join(checkout, target))
        head, found, _ = target.partition("/.git/worktrees/")
        if found:
            return head
    return checkout


def registered(path):
    """The folder of a catalog project that holds `path` and is no git checkout, or ""."""
    try:
        with open(our_path("project.yaml"), encoding="utf-8") as f:
            paths = ["".join(found) for found in PROJECT.findall(f.read())]
    except OSError:
        return ""
    tops = [os.path.realpath(os.path.expanduser(p)) for p in paths]
    return max((t for t in tops if t != HOME and inside(path, t)), key=len, default="")


def section_of(path, name):
    """One section of a walter-worker.json; {} when there is none.

    A setting may stand in its section or under its dotted name, {"hooks.notify": false}; the
    last one counts, as in ww/settings.py.
    """
    section = {}
    try:
        with open(path, encoding="utf-8") as f:
            for key, value in json.load(f).items():
                if key == name and isinstance(value, dict):
                    section.update(value)
                elif key.startswith(name + "."):
                    section[key[len(name) + 1:]] = value
    except (OSError, ValueError, AttributeError):
        return {}
    return section


def hooks_of(path):
    return section_of(path, "hooks")


def names_in(value):
    """A list setting: a JSON list, or text with commas between the names."""
    items = value.split(",") if isinstance(value, str) else value if isinstance(value, list) else []
    return [item.strip() for item in items if isinstance(item, str) and item.strip()]


def everywhere():
    """Whether SDD steering is asked for in every git checkout: hooks.sdd_scope in walter-worker.json,
    else `sdd_scope: all` in ~/.ww/coworker.yaml."""
    scope = str(hooks_of(SETTINGS).get("sdd_scope")).strip().lower()
    if scope in ("all", "catalog"):
        return scope == "all"
    try:
        with open(our_path("coworker.yaml"), encoding="utf-8") as f:
            return bool(re.search(r"(?m)^sdd_scope:\s*[\"']?all[\"']?\s*(?:#.*)?$", f.read()))
    except OSError:
        return False


def listed(path):
    """Whether `path` is in a catalog project, or in a worktree whose original repo is in one."""
    path = os.path.realpath(path)
    root = checkout_of(path)
    return bool(registered(path) or (root and registered(repo_of(root))))


def catalogued(path):
    """Whether walter-worker steers the model at `path`: in a catalog project or a worktree of one.

    With `sdd_scope: all` every git checkout counts, as before DSGN-L.
    """
    return bool(checkout_of(os.path.realpath(path)) and everywhere()) or listed(path)


def own_settings(root):
    """The walter-worker.json of the catalog project at `root`, "" when there is none."""
    top = os.path.dirname(os.path.realpath(root))
    return str(next(places.project_files("walter-worker.json", root, stop=top), "")) if listed(root) else ""


def left_alone(target, root):
    """Whether the user's settings say an edit of `target`, in the folder `root`, needs no feature."""
    ours = hooks_of(SETTINGS)
    theirs = hooks_of(own_settings(root))
    for said in (places.env("WW_FEATURE_GATE"), theirs.get("feature_gate"), ours.get("feature_gate")):
        if said not in (None, ""):  # the first place that says anything decides whether the gate is on
            if str(said).strip().lower() in OFF_WORDS:
                return True
            break
    # With the gate on, the folders of the skip list still need no feature.
    return any(inside(target, os.path.realpath(os.path.expanduser(folder)))
               for folder in names_in(ours.get("feature_gate_skip")))


def exempt(path):
    if os.path.basename(path) in project_files.PRIVATE_NAMES:
        return True
    if any(inside(path, os.path.join(HOME, d)) for d in (".claude", *places.FOLDERS)):
        return True
    temps = {os.path.realpath(t) for t in ("/tmp", "/var/tmp", tempfile.gettempdir())}
    return not inside(path, HOME) and any(inside(path, t) for t in temps)


def feature_of(root):
    text = project_files.feature_text(root)
    names = OWN_MARK.findall(text) or MARK.findall(text)
    return names[0] if len(names) == 1 else ""


def capture_session_feature(directory, project):
    """Keep the feature (or its absence) at the first known start of this session."""
    recorded = os.path.join(directory, "feature-at-start")
    if os.path.exists(recorded):
        return
    fd, temporary = tempfile.mkstemp(dir=directory, prefix=".feature-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(feature_of(project) if project else "")
        try:
            os.link(temporary, recorded)
        except FileExistsError:
            pass  # Another start for the same session won.
    finally:
        os.unlink(temporary)


def commit_folder(words, folder):
    """The folder in which `git <words>` commits, or "" when it does something else."""
    i = 0
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C" and i + 1 < len(words):
            step = os.path.join(folder, os.path.expanduser(os.path.expandvars(words[i + 1])))
            folder = step if os.path.isdir(step) else folder
        i += 2 if words[i] in GIT_VALUES else 1
    return folder if words[i:i + 1] == ["commit"] else ""


def other_agent(payload):
    """The name of the agent that sent the payload, "" for Claude Code. The plugin of OpenCode says it. The calls
    and prompts of Codex name their turn. The start of a session has no turn yet; there the name of the session's
    file tells."""
    if payload.get("agent") == "opencode":
        return "OpenCode"
    named = os.path.basename(str(payload.get("transcript_path"))).startswith("rollout-")
    return "Codex" if "turn_id" in payload or named else ""


def patched(text, folder):
    """The files a patch of Codex changes; a private file needs no feature, also when it is a link."""
    return [os.path.realpath(os.path.join(folder, path)) for path in PATCHED.findall(text)
            if os.path.basename(path) not in project_files.PRIVATE_NAMES]


def targets_of(payload):
    """The paths the call changes, as far as we can tell: the files of an edit, the folder of each commit."""
    args = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or os.getcwd()
    tool = payload.get("tool_name")
    if tool in EDITORS:
        path = args.get("file_path") or args.get("notebook_path") or ""
        if not path or os.path.basename(path) in project_files.PRIVATE_NAMES:  # also when it is a link
            return []
        return [os.path.realpath(os.path.join(cwd, os.path.expanduser(path)))]
    command = args.get("command") or ""
    if tool == PATCH:
        return list(dict.fromkeys(patched(command, cwd)))
    if tool != "Bash":
        return []
    import pr_mode  # here, because it imports this file
    # A script that was there before is not read: a test script commits in folders of its own.
    targets = []
    for run in pr_mode.runs(command, cwd, disk=False):
        if run.name == "git":
            folder = commit_folder(run.words[1:], run.folder)
            targets += [os.path.realpath(folder)] if folder else []
        elif run.name == PATCH and other_agent(payload) == "Codex":
            targets += patched(command, run.folder)
    return list(dict.fromkeys(targets))


def read_log(path):
    rows = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return rows


def said_by(*command, timeout):
    """What a program prints, or None when it fails, is not there or takes too long."""
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def branch_of(root):
    return said_by("git", "-c", "safe.bareRepository=explicit", "-C", root, "branch", "--show-current", timeout=5) or ""


def reply(**fields):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **fields}}))


def refusal(root, subagent):
    ask = ("You are a subagent and cannot ask the user: stop, and report this to the session that started you."
           if subagent else
           "1. Ask the user what this work is, unless they already said. "
           "2. Look for a feature that fits: ww feature list, and the feature: labels in the tracker. "
           "Propose a name when none fits, and let the user confirm it. "
           f"3. Run: ww feature activate <name> -p {shlex.quote(root)} "
           "(add --create for a new name). "
           "4. Collect the background with the research skill: the feature's spec, its latest handoff, earlier notes. "
           "5. Repeat this edit. No restart is needed.")
    return (f"{root} has no feature: {os.path.basename(project_files.named(root))} there must hold exactly one FEATURE block. "
            f"Files there cannot be changed until it does (SDD ARD-DB). {ask} "
            "Do not get around this with shell commands.")


def made_by(payload):
    """The files the call would make, each with its text, as far as it can be told."""
    args, cwd, tool = payload.get("tool_input") or {}, payload.get("cwd") or os.getcwd(), payload.get("tool_name")
    if tool in EDITORS:
        edits = args.get("edits") if isinstance(args.get("edits"), list) else [args]
        text = args.get("content") or "\n".join(str(e.get("new_string") or "") for e in edits if isinstance(e, dict))
        found = [(os.path.join(cwd, os.path.expanduser(args.get("file_path") or "")), text)]
    else:  # in a patch each file is followed by its lines; a shell command holds the patch as it stands
        command = str(args.get("command") or "")
        parts = PATCHED.split(command) if tool == PATCH or PATCH in command else [""]
        found = [(os.path.join(cwd, path), re.sub(r"(?m)^\+", "", text)) for path, text in zip(parts[1::2], parts[2::2])]
    return [(os.path.normpath(path), text) for path, text in found if not os.path.lexists(path)]


def hides_rules(payload):
    """Why the call may not make its file: a Claude file would hide the AGENTS.md of a catalog project. "" when it may."""
    for path, text in made_by(payload):
        folder = project_files.claude_folder(path)
        if not folder or inside(path, os.path.join(HOME, ".claude")):
            continue
        real = os.path.realpath(path)
        root = checkout_of(real) or registered(real)
        if not root or not catalogued(real) or left_alone(real, root):
            continue
        shared = Path(root, project_files.SHARED)
        if not shared.is_file() or any(Path(root, n).is_file() for n in project_files.HIDING) or project_files.claude_settings(root)[0]:
            continue
        if any(taken.samefile(shared) for taken in project_files.taken_in(Path(path), text)):
            continue
        private = os.path.basename(path) == project_files.OLD_PRIVATE
        if private and project_files.FOR_NEW == project_files.OLD_PRIVATE:
            continue
        return (f"{path} would hide {shared}, the rules of this project, from Claude Code (walter-worker DSGN-W). "
                f"Write the text into {folder / (project_files.PRIVATE if private else project_files.SHARED)} instead"
                + (", which git must ignore." if private else "."))
    return ""


def not_read(payload):
    """What the session was not given at its start and has to read before its first edit; "" when there is nothing, or it was told."""
    import private_context  # here, because it imports this file
    sid = payload.get("session_id") or ""
    if not sid or other_agent(payload) == "OpenCode":  # OpenCode has no folder for a mark
        return ""
    folder = private_context.started_in(sid) or payload.get("cwd") or os.getcwd()
    private = private_context.not_handed_over(sid, folder)
    if private and not private_context.said_before(folder, "private-refused", private):
        return ("The private files of the user were not handed over at the start of this session: "
                f"{', '.join(private)}. Read them, follow them, and then repeat this edit. It is refused only once.")
    unanswered = private_context.unanswered(sid)
    if unanswered and not private_context.said_before(folder, "private-unanswered", unanswered):
        return private_context.no_answer(unanswered) + ". Then repeat this edit. It is refused only once."
    hidden = private_context.hidden_from(sid, payload.get("transcript_path") or "")
    if hidden and not private_context.said_before(folder, "hidden-refused", hidden):
        return private_context.hidden_line(hidden) + " Then repeat this edit. It is refused only once."
    return ""


def main():
    payload = json.load(sys.stdin)
    why = hides_rules(payload)
    if why:
        reply(permissionDecision="deny", permissionDecisionReason=why)
        return
    sid = payload.get("session_id") or ""
    folder = our_path("analytics", "sessions", sid) if sid else ""
    log = os.path.join(folder, "edits.jsonl")
    rows = read_log(log) if folder else []

    changes = []  # looked at first: a call that is refused changes nothing, so none of it is logged
    for target in targets_of(payload):
        root = "" if exempt(target) else checkout_of(target) or registered(target)
        if not root or not catalogued(target) or left_alone(target, root):
            continue
        feature, filled, repo = feature_of(root), False, repo_of(root)
        if not feature and repo != root:
            known = [r["feature"] for r in rows if r.get("repo") == repo]
            if known:
                said_by(COWORKER, "feature", "activate", known[-1], "-p", root, timeout=20)
                feature = feature_of(root)
                filled = bool(feature)
        if not feature:
            reply(permissionDecision="deny",
                  permissionDecisionReason=refusal(root, bool(payload.get("agent_id"))))
            return
        changes.append((target, root, repo, feature, filled))
    why = not_read(payload) if changes else ""
    if why:
        reply(permissionDecision="deny", permissionDecisionReason=why)
        return

    notes = []
    for target, root, repo, feature, filled in changes:
        if folder:
            row = {"ts": time.time(), "checkout": root, "repo": repo, "feature": feature,
                   "branch": branch_of(root) if checkout_of(root) else "",
                   "path": target, "transcript": payload.get("transcript_path") or ""}
            places.mkdir(Path(folder))
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        if not any(r.get("checkout") == root and r.get("feature") == feature for r in rows):
            notes.append(note_of(root, feature, filled, rows, folder, sid))
        rows.append({"checkout": root, "repo": repo, "feature": feature})
    if notes:
        reply(additionalContext="\n".join(notes)[:9000])


def note_of(root, feature, filled, rows, folder, sid):
    """What Claude is told at the session's first change of a checkout."""
    note = f"{root} belongs to the feature {feature}."
    if filled:
        note += " It had none; the hook filled in the one this session used last in the same repo."
    note += (" If this work is for another feature, stop and run ww feature activate <name> -p "
             f"{shlex.quote(root)} first.")
    if any(r.get("feature") == feature for r in rows):
        return note
    # The start hook gives the handoff only when the start folder has a feature.
    shown = os.path.join(folder, "handoff-shown") if folder else ""
    seen = open(shown, encoding="utf-8").read().split() if shown and os.path.isfile(shown) else []
    if feature in seen:
        return note
    handoff = said_by(COWORKER, "handoff", "show", feature, "-p", root, "--session", sid, timeout=8)
    if handoff is None:
        return note + f" Its handoff could not be read; to read it: ww handoff show {feature} -p {shlex.quote(root)}"
    return note + "\n" + handoff if handoff else note


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - see the module docstring: errors let the call through
        pass
