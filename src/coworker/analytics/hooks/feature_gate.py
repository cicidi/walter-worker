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
handoff (coworker/handoff.py) and the choice of a feature for a new worktree
read it.

The user's settings can leave an edit alone (coworker/settings.py, read here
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

# Where our files are: the module beside this file, by its path, because the package that runs can be an older
# build without it. The other hooks take it from here.
_spec = spec_from_file_location("places", Path(__file__).resolve().parents[2] / "places.py")
places = module_from_spec(_spec)
_spec.loader.exec_module(places)


def our_path(*parts):
    """The path of something in our folder."""
    return os.path.join(places.folder(), *parts)


HOME = os.path.realpath(os.path.expanduser("~"))
SETTINGS = places.env("WW_CONFIG") or our_path("walter-worker.json")
OFF_WORDS = ("0", "false", "off", "no")
# The coworker the hook found (common.sh), else the one on the PATH.
COWORKER = os.environ.get("CW") or "ww"
EDITORS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
# WW-FEATURE is not written any more (feature-system ARD-K); a block that has it still counts first.
OWN_MARK = re.compile(r"<!--\s*WW-FEATURE:(\S+)\s+START\s*-->")
MARK = re.compile(r"<!--\s*(?:FEATURE|INITIATIVE):(\S+)\s+START\s*-->")
# git, its options, then commit. An option such as -C or -c takes a value.
COMMIT = re.compile(r"\bgit((?:\s+(?:-[cC]\s+(?:\"[^\"]*\"|'[^']*'|\S+)|--?[\w-]+(?:=\S+)?))*)\s+commit\b")
CD = re.compile(r"(?:^|[;&|\n(]\s*)cd\s+(\"[^\"]*\"|'[^']*'|[^\s;&|)]+)")


def inside(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def checkout_of(path):
    """The top folder of the git checkout that holds `path`, or ""."""
    folder = path
    while True:
        mark = os.path.join(folder, ".git")
        if os.path.isdir(mark):
            return folder
        if os.path.isfile(mark):
            with open(mark, encoding="utf-8", errors="replace") as f:
                # A submodule belongs to the checkout around it.
                if "/modules/" not in f.read():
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
            paths = re.findall(r"(?m)^\s*-?\s*local_path:\s*(.+?)\s*$", f.read())
    except OSError:
        return ""
    tops = [os.path.realpath(os.path.expanduser(p.strip("\"'"))) for p in paths]
    return max((t for t in tops if t != HOME and inside(path, t)), key=len, default="")


def hooks_of(path):
    """The hooks section of a walter-worker.json; {} when there is none."""
    try:
        with open(path, encoding="utf-8") as f:
            found = json.load(f).get("hooks")
    except (OSError, ValueError, AttributeError):
        return {}
    return found if isinstance(found, dict) else {}


def everywhere():
    """Whether SDD steering is asked for in every git checkout: hooks.sdd_scope in walter-worker.json,
    else `sdd_scope: all` in ~/.ww/coworker.yaml."""
    scope = hooks_of(SETTINGS).get("sdd_scope")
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
    skip = ours.get("feature_gate_skip")  # with the gate on, the folders of the skip list still need no feature
    return any(inside(target, os.path.realpath(os.path.expanduser(folder)))
               for folder in (skip if isinstance(skip, list) else []) if isinstance(folder, str) and folder)


def exempt(path):
    if os.path.basename(path) == "CLAUDE.local.md":
        return True
    if any(inside(path, os.path.join(HOME, d)) for d in (".claude", *places.FOLDERS)):
        return True
    temps = {os.path.realpath(t) for t in ("/tmp", "/var/tmp", tempfile.gettempdir())}
    return not inside(path, HOME) and any(inside(path, t) for t in temps)


def feature_of(root):
    try:
        with open(os.path.join(root, "CLAUDE.local.md"), encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    names = OWN_MARK.findall(text) or MARK.findall(text)
    return names[0] if len(names) == 1 else ""


def target_of(payload):
    """The path the call changes, or "" when it changes nothing we can tell."""
    args = payload.get("tool_input") or {}
    cwd = payload.get("cwd") or os.getcwd()
    tool = payload.get("tool_name")
    if tool in EDITORS:
        path = args.get("file_path") or args.get("notebook_path") or ""
        return os.path.realpath(os.path.join(cwd, os.path.expanduser(path))) if path else ""
    command = args.get("command") or ""
    found = COMMIT.search(command) if tool == "Bash" else None
    if not found:
        return ""
    options = shlex.split(found[1])
    folders = [m.strip("\"'") for m in CD.findall(command[:found.start()])]
    folders += [options[i + 1] for i, o in enumerate(options[:-1]) if o == "-C"]
    for folder in folders:
        step = os.path.join(cwd, os.path.expanduser(os.path.expandvars(folder)))
        cwd = step if os.path.isdir(step) else cwd
    return os.path.realpath(cwd)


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


def branch_of(root):
    r = subprocess.run(["git", "-C", root, "branch", "--show-current"],
                       capture_output=True, text=True, timeout=5)
    return r.stdout.strip()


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
    return (f"{root} has no feature: its CLAUDE.local.md must hold exactly one FEATURE block. "
            f"Files there cannot be changed until it does (SDD ARD-DB). {ask} "
            "Do not get around this with shell commands.")


def main():
    payload = json.load(sys.stdin)
    target = target_of(payload)
    if not target or exempt(target):
        return
    root = checkout_of(target) or registered(target)
    if not root or not catalogued(target) or left_alone(target, root):
        return
    sid = payload.get("session_id") or ""
    folder = our_path("analytics", "sessions", sid) if sid else ""
    log = os.path.join(folder, "edits.jsonl")
    rows = read_log(log) if folder else []
    repo = repo_of(root)

    feature, filled = feature_of(root), False
    if not feature and repo != root:
        known = [r["feature"] for r in rows if r.get("repo") == repo]
        if known:
            subprocess.run([COWORKER, "feature", "activate", known[-1], "-p", root],
                           capture_output=True, timeout=20)
            feature = feature_of(root)
            filled = bool(feature)
    if not feature:
        reply(permissionDecision="deny",
              permissionDecisionReason=refusal(root, bool(payload.get("agent_id"))))
        return

    if folder:
        row = {"ts": time.time(), "checkout": root, "repo": repo, "feature": feature,
               "branch": branch_of(root) if checkout_of(root) else "",
               "path": target, "transcript": payload.get("transcript_path") or ""}
        places.mkdir(Path(folder))
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    if any(r.get("checkout") == root and r.get("feature") == feature for r in rows):
        return
    note = f"{root} belongs to the feature {feature}."
    if filled:
        note += " It had none; the hook filled in the one this session used last in the same repo."
    note += (" If this work is for another feature, stop and run ww feature activate <name> -p "
             f"{shlex.quote(root)} first.")
    if not any(r.get("feature") == feature for r in rows):
        # The start hook gives the handoff only when the start folder has a feature.
        shown = os.path.join(folder, "handoff-shown") if folder else ""
        seen = open(shown, encoding="utf-8").read().split() if shown and os.path.isfile(shown) else []
        if feature not in seen:
            r = subprocess.run([COWORKER, "handoff", "show", feature, "-p", root, "--session", sid],
                               capture_output=True, text=True, timeout=8)
            note += "\n" + r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else ""
    reply(additionalContext=note[:9000])


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - see the module docstring: errors let the call through
        pass
