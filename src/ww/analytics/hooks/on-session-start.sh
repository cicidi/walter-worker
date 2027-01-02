#!/usr/bin/env bash
# SessionStart hook: register the session and make sure its folder has a
# feature.
#
# Every session gets its own record under analytics/sessions/<session_id>.
# The feature is read from the private file in the session's project folder
# (the git root, or the folder itself when it is not a repo). A folder under
# $HOME that has no private file of its own inherits the one of $HOME,
# whose feature belongs to some other project; the agent then loads the
# wrong context and the status bar shows the wrong name. So when the project
# folder has no feature marker of its own, tell the agent to ask the user
# to create one before doing anything else.
#
# Deprecated, remove after 0.2.0: the marker pattern also matches the
# pre-rename INITIATIVE marker, so a private file that `ww upgrade`
# has not migrated yet still reports its feature.
#
# It also reports where the last session stopped, so a new session can pick the
# work up without the old conversation: the wayfinder map (phase and last
# action), the local tickets that are not done, and the unticked lines of
# docs/state/todo.md. In a git checkout it asks the agent to keep todo.md current.
#
# It does not tell the session to search the memory notes. It did until
# 2026-12-25; the owner removed that, because the search gives its nearest
# notes even when none fits the question (tracker ticket 99).
#
# It names the search of what earlier sessions said, ww search, for when
# the private file and the tracker do not answer (analytics-dashboard DSGN-DV).
#
# Codex reads AGENTS.md and no private file. A session there gets the texts of the
# private files from this hook, first of all (private_context.py, walter-worker DSGN-R). For
# Claude Code on-private-context.sh hands them over, in entries of its own.
# So does one of OpenCode, whose plugin starts this script (DSGN-N) and records nothing.
#
# When notes were picked for the feature (ww memory feature-notes
# --write), it gives up to five of them to the session.
#
# A session started in a folder of checkouts is told what the folder holds and how a lead
# is started in one of them, and nothing of a feature (walter-worker-swarm DSGN-D).
#
# With a feature, it gives the latest handoff and the command that writes one, and tells the user when
# the tracker_repo option was refused (ww tracker resolve). In the background it
# writes the handoffs of sessions that were killed before they could, and redoes
# the model jobs waiting in ~/.ww/llm-queue/ (ww llm-queue retry). It also
# has the model that finds notes by meaning downloaded when it is missing (ww memory fetch-model).
#
# It also reports the scheduled harness check (ww check, run from cron).
# A pass is one line for the user and costs the model nothing. A failure, a check
# that stopped running and a result that cannot be read are told to the user in
# every folder, and to the model too; of a failure it is reminded that it
# concerns this machine, not the project the session is in.
#
# First of all it copies the plugin options (tracker_repo, cloud_llm) into
# ~/.ww/coworker.yaml with ww options sync, which also gives the
# first-session message once per machine. Messages for the user go in
# systemMessage, one per line; additionalContext goes to the model.
#
# At a fresh start it brings the two tmux files in ~/.ww/tmux/ up to date, and
# says once a day when tmux or ww setup is missing (DSGN-U).
#
# Everything for the model, and the tracker and handoff lookups, are only for
# projects in the project catalog and their worktrees, or a folder that holds a
# checkout of one (feature_gate.catalogued, install-and-uninstall DSGN-L). In any
# other folder the session is recorded and the user messages are shown, and the
# model is told nothing: walter-worker must not change how Claude works there.
source "${0%/*}/common.sh"
raw=$(cat)
ensure_session "$raw"
# A session compacted in the middle of a turn starts again while it is still
# working; every other start leaves it at the prompt.
compact='"source"[[:space:]]*:[[:space:]]*"compact"'
[[ "$raw" =~ $compact || "$AGENT" == opencode ]] || record_state start

# Keeps the process id and start time of Claude: the first process above this
# hook that is not a shell. When it is gone and the session has left no
# handoff, the session was killed (ww.handoff.owed). A resumed session
# runs in a new process and overwrites the record.
record_process() {
  local pid=$PPID parent name
  while [[ "$pid" =~ ^[0-9]+$ ]] && (( pid > 1 )); do
    read -r parent name < <(ps -o ppid=,comm= -p "$pid" 2>/dev/null) || return 0
    name="${name##*/}"
    case "${name#-}" in
      sh | bash | zsh | dash | ksh | fish) pid=$parent ;;
      *)
        printf '%s %s\n' "$pid" "$(LC_ALL=C ps -o lstart= -p "$pid")" > "$SESSIONS/$SESSION_ID/process"
        return 0 ;;
    esac
  done
}
[[ "$SESSION_ID" == "_unattributed" || "$AGENT" == opencode ]] || record_process

if [[ -n "$CW" ]]; then
  mkdir -p "$OURS/logs"
  startup='"source"[[:space:]]*:[[:space:]]*"startup"'
  if [[ "$AGENT" == codex && "$raw" =~ $startup ]]; then
    nohup "$PY" -c '
from pathlib import Path

from ww.adapters.codex import bootstrap_dependencies

for action in bootstrap_dependencies(Path.home(), Path.cwd()):
    print(action)
' </dev/null >> "$OURS/logs/codex-companions.log" 2>&1 &
  fi
  nohup "$CW" handoff sweep </dev/null >> "$OURS/logs/handoff.log" 2>&1 &
  # Model jobs that wait because Haiku failed and cloud_llm is off (DSGN-D).
  if ls "$OURS"/llm-queue/*.json >/dev/null 2>&1; then
    nohup "$CW" llm-queue retry </dev/null >> "$OURS/logs/llm-queue.log" 2>&1 &
  fi
  # The model that finds notes by meaning, 66 MB, once (memory-platform DSGN-A). It has a session of its
  # own, so that closing this one does not break the download off. By its path: an older build has no package ww.
  "$OURS/bin/python" -I "${0%/*}/../../detach.py" -- sh -c '"$CW" memory fetch-model >> "$1/logs/search-model.log" 2>&1' sh "$OURS" \
    </dev/null >/dev/null 2>&1 &
fi

ww_env WW_CONFIG "$OURS/walter-worker.json"
# shellcheck disable=SC2154  # places.sh sets ww_value
settings=$ww_value
ww_env WW_AWAKE
awake=$ww_value
ww_env WW_UPTIME_FILE /proc/uptime
uptime=$ww_value
# One interpreter reads the payload and builds the reply (see test_hooks.py).
# The script is a single-quoted shell string: no single quote may appear in it.
RAW="$raw" SID="$SESSION_ID" HOOKS="${0%/*}" OURS="$OURS" SETTINGS="$settings" AWAKE="$awake" UPTIME_FILE="$uptime" "$PY" -c '
import glob, json, os, re, shutil, subprocess, sys, time
cw = os.environ.get("CW") or "ww"
ours = os.environ["OURS"]  # our folder, as common.sh found it
out = {"hookSpecificOutput": {"hookEventName": "SessionStart"}}
# systemMessage is shown to the user, not to the model; each message is one line of it.
def tell_user(text):
    if text:
        out["systemMessage"] = out["systemMessage"] + "\n" + text if out.get("systemMessage") else text
# Copy the plugin options into ~/.ww/coworker.yaml, and on the first
# plugin session of this machine say what they are (DSGN-C).
try:
    synced = subprocess.run([cw, "options", "sync"], capture_output=True, text=True, timeout=8)
    tell_user(json.loads(synced.stdout or "{}").get("systemMessage"))
except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
    pass
# The terminal (DSGN-U). Fresh starts only: an older session that is compacted after an
# update still runs the old hook, and would copy the old files back.
def terminal():
    from pathlib import Path
    # The built package comes first; a python3 without it reads the one of this plugin.
    sys.path.append(os.path.abspath(os.path.join(os.environ["HOOKS"], "..", "..", "..")))
    from ww import tmux_block
    home = Path.home()
    ran = tmux_block.setup_ran(home)
    if ran:
        try:
            tmux_block.copy_shipped(home)
        except OSError:
            pass
    told, today = Path(ours, "status", "setup-told"), time.strftime("%Y-%m-%d")
    if told.is_file() and told.read_text() == today:
        return
    wrong = "" if ran else "ww setup has not run on this machine"
    if not shutil.which("tmux"):
        wrong = "tmux is missing"
    else:
        version = tmux_block.tmux_version()
        if version and not tmux_block.new_enough(version):
            wrong = "tmux {} is older than {}.{}".format(version, *tmux_block.TMUX_NEEDED)
    if wrong:
        told.parent.mkdir(parents=True, exist_ok=True)
        told.write_text(today)
        tell_user(f"walter-worker: {wrong}. To set up tmux and the status bar, run this in a terminal: ww setup")
try:
    if json.loads(os.environ["RAW"]).get("source") == "startup":
        terminal()
except Exception:  # the session start never fails because of this
    pass
try:
    payload = json.loads(os.environ["RAW"])
except ValueError:
    payload = {}
cwd = payload.get("cwd") or os.getcwd()
r = subprocess.run(["git", "-c", "safe.bareRepository=explicit", "-C", cwd, "rev-parse", "--show-toplevel"],
                   capture_output=True, text=True)
in_repo = r.returncode == 0 and bool(r.stdout.strip())
project = r.stdout.strip() if in_repo else cwd
sys.path.insert(0, os.environ["HOOKS"])
import private_context
from feature_gate import project_files, registered
private_names = " or ".join(project_files.PRIVATE_NAMES)
local_md, name = project_files.named(project), None
for path, local_text in project_files.feature_texts(project)[:1]:
    local_md = str(path)
    # WW-FEATURE is not written any more (feature-system ARD-K); a block that has it still counts first.
    m = (re.search(r"<!--\s*WW-FEATURE:(\S+)\s+START\s*-->", local_text)
         or re.search(r"<!--\s*(?:FEATURE|INITIATIVE):(\S+)\s+START\s*-->", local_text))
    name = m.group(1) if m else None
sid = os.environ["SID"]
parent, base = os.path.split(project.rstrip("/"))
if os.path.basename(parent) == base + "-worktrees":
    wt_at = f"{parent}/{base}-<name>"
else:
    wt_at = project.rstrip("/") + "-worktrees/<name>"
# A folder outside any repo that holds checkouts, such as app-worktrees with
# the original and its feature worktrees, is a container, not a project. Asking
# for a feature there made the agent offer one for the container itself, with a
# worktree path of app-worktrees-worktrees.
held = []
if not in_repo:
    try:
        entries = sorted(os.scandir(cwd), key=lambda e: e.name)
    except OSError:
        entries = []
    held = [e.path for e in entries
            if e.is_dir() and os.path.exists(os.path.join(e.path, ".git"))]
# A non-Git project may contain one vendored checkout. Require both an exact
# catalog entry and an active feature, and keep the established worktrees folders.
root = os.path.realpath(project)
nested_checkout = (len(held) == 1 and name is not None and not root.endswith("-worktrees")
                   and registered(root) == root)
of_checkouts = bool(held) and not nested_checkout
if of_checkouts:
    name = None
if name:
    msg = (f"Session {sid}. Feature: {name} (from {local_md}). A feature named in a file "
           "of a parent folder belongs to other work.")
elif of_checkouts:
    shown = ", ".join(held[:12]) + (", and more" if len(held) > 12 else "")
    msg = (
        f"Session {sid}. {cwd} is not a project: it is a folder that holds "
        f"the checkouts {shown}. Do not ask to create a feature for it. "
        "Each checkout has its own rules, private file and feature: "
        "read them before working in it. Editing a file in a checkout of a "
        "catalog project that has no feature is refused, and the refusal says what to do."
    )
    msg += (" This session leads no feature. A lead manages one feature and is started in its checkout: "
            f"ww lead start --checkout <folder>. A feature named in {private_names} of this folder "
            "does not belong to this session.")
else:
    msg = (
        f"Session {sid}. The project folder {project} has no feature: "
        f"no FEATURE marker in {local_md}. Any feature that "
        f"appears in {private_names} of a parent folder belongs to another "
        "project; do not treat it as this session feature. Before any other "
        "work, ask the user whether to create a feature for this folder: "
        "list the existing ones with ww feature list and suggest a name "
        "based on the folder. On a new name run "
        f"ww feature start <name> -p {project}; in a git checkout this "
        f"makes a worktree at {wt_at} with its own "
        "private file, and the next session belongs in that folder. On an "
        f"existing one run ww feature activate <name> -p {project}, "
        f"which writes {local_md}. A new name for this same folder takes "
        "--create as well. Until the folder has a feature, editing its files is "
        "refused. The session does not need a restart: read the file once it is written."
    )
agent = ""
try:
    from feature_gate import capture_session_feature, catalogued, other_agent, own_settings
    agent = other_agent(payload)
    if agent == "Codex" and payload.get("source") == "startup" and re.fullmatch(r"[\w-]{1,100}", sid) and sid != "_unattributed":
        try:
            capture_session_feature(os.path.join(ours, "analytics", "sessions", sid), None if of_checkouts else project)
        except OSError:
            pass
    opted = catalogued(project) or any(catalogued(h) for h in held)
    own_file = own_settings(project) if in_repo else ""
except Exception:  # an error tells the model nothing, as outside the catalog
    opted, own_file = False, ""
# A session has the private files of the folders above too. A folder with none of its own
# still gets one that way, and it reads as this folder file. The file is named; the feature in it is not.
at = os.path.realpath(project)
above = [] if project_files.private_files(at) else [
    str(f) for up in project_files.way_up(at) if up != project_files.Path(at) for f in project_files.private_files(up)]
if above:
    msg += (" {} has no private file of its own. The private context of this session "
            "comes from a parent folder: {}. It belongs to that folder, not to this one. "
            "Tell the user so in one line and name the file.").format(project, ", ".join(above))
differing = private_context.differ(at)
if differing:
    msg += " " + differing
# Nothing is hidden in silence (DSGN-W): the model is told in each session, the user once for each change.
if opted and not agent and sid != "_unattributed":
    try:
        shared, causes = project_files.hidden_by(cwd)
        given = private_context.shared_file(cwd)  # in a company project the third text hands it over (DSGN-U)
        hidden = [str(shared), *causes] if shared and not (given and project_files.same_file(shared, given)) else []
        private_context.keep_hidden(sid, cwd, hidden)
        if hidden:
            msg += " " + private_context.hidden_line(hidden)
            if not private_context.said_before(cwd, "hidden", hidden):
                tell_user("walter-worker: Claude Code does not read {} here, because of {}. {}".format(
                    shared, ", ".join(causes), project_files.WAY_OUT))
    except OSError:  # the session start never fails because of this
        pass
# A git pull can put an AGENTS.md of the team in the place of the one of the user without a word (DSGN-U).
if opted:
    try:
        tell_user(private_context.keep_own_agents(cwd))
    except OSError:  # the session start never fails because of this
        pass
# Only ww upgrade moves a file (DSGN-T), so the user is told at each start until it was run.
if opted and payload.get("source") != "compact":
    try:
        old = len(private_context.waiting())
        if old:
            tell_user(f"walter-worker: {old} private file{chr(115) * (old != 1)} still named {project_files.OLD_PRIVATE}. ww upgrade "
                      f"names them {project_files.PRIVATE}, which every agent gets; ww upgrade --dry-run shows what it would do.")
    except OSError:  # the session start never fails because of this
        pass
rules, old_rules = (os.path.join(project, n) for n in (project_files.SHARED, project_files.OLD_SHARED))
# OpenCode reads the old name when there is no AGENTS.md.
if agent == "Codex" and not of_checkouts and os.path.isfile(old_rules) and not os.path.isfile(rules):
    msg += f" Codex does not load {old_rules}, the rules of this project: read that file before you change anything."
# One value of walter-worker.json (ww/settings.py), None when it is not there.
user_file = os.environ["SETTINGS"]
def setting(path, section, key):
    try:
        from feature_gate import section_of
        return section_of(path, section).get(key)
    except Exception:
        return None

# The fixed facts of the feature: places, people, documents, decisions (SDD
# PIPE-H-M). Then the handoff in the diary or the tracker (PIPE-H-L), which waits five
# seconds for the network at most, and falls back to the copy saved last time.
if name and opted:
    # Where tracker items go (DSGN-E). A refused tracker_repo (public, or gh logged out) is told to the user.
    try:
        where = subprocess.run([cw, "tracker", "resolve", "--project", project],
                               capture_output=True, text=True, timeout=8)
        tell_user(json.loads(where.stdout or "{}").get("message"))
    except (OSError, ValueError, AttributeError, subprocess.TimeoutExpired):
        pass
    if agent == "OpenCode":  # the folder keeps that the handoff was shown, so the edit gate does not give it again
        os.makedirs(os.path.join(ours, "analytics", "sessions", sid), exist_ok=True)
    for command, limit in ((["feature", "facts", name, "-p", project, "--session", sid], 3100),
                           (["handoff", "show", name, "-p", project, "--session", sid], 5500)):
        again = "ww " + " ".join(command)
        try:
            run = subprocess.run([cw, *command], capture_output=True, text=True, timeout=8)
            shown, failed = run.stdout.strip(), run.returncode != 0
        except (OSError, subprocess.TimeoutExpired):
            shown, failed = "", True
        if failed and not shown:
            # Silence here reads as "there is nothing", which is wrong (PIPE-H-L).
            msg += f"\nNOT LOADED: `{again}` failed or took too long. Run it yourself before relying on memory.\n"
        elif len(shown) > limit:
            msg += f"\n{shown[:limit]}\n[cut at {limit} characters; the rest: `{again}`]\n"
        elif shown:
            msg += f"\n{shown}\n"
    msg += (f" Before you stop, and after a pull request is merged, write a handoff with `ww handoff write {name} "
            f"-p {project}`, its text on stdin, instead of a comment of your own: it goes to the diary and the tracker. "
            "Its first line is `## Handoff — <date> — <branch> @ <checkout>`, with ` — IMPL-<x>` added when it is about "
            f"one task. End it with <!-- session:{sid} -->"
            + ("." if agent == "OpenCode" or str(setting(user_file, "hooks", "auto_handoff")).lower() in ("0", "false", "off", "no") else
               "; a session that changed files and wrote none gets an automatic one when it closes."))

# Where the last session stopped. Three records, each optional: the wayfinder
# map (spec work), the local tickets (implementation), and todo.md (the rest).
def read(path, limit=6000):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(limit)
    except OSError:
        return ""

notes = []
maps = glob.glob(os.path.join(project, "docs/state/wayfinder-*/map.md"))
maps += glob.glob(os.path.join(project, "docs/features/*/raw/state/wayfinder/map.md"))
modified = {}
for path in maps:
    try:
        modified[path] = os.path.getmtime(path)
    except OSError:
        continue
for path in sorted(modified, key=modified.get, reverse=True)[:3]:
    head = {}
    for line in read(path).splitlines():
        key, sep, value = line.partition(":")
        if sep and key in ("phase", "feature", "last_action") and key not in head:
            head[key] = value.strip()[:300]
    notes.append(
        "Progress map {}: feature {}, phase {}; last action: {}.".format(
            path, head.get("feature") or "not named", head.get("phase") or "not recorded",
            head.get("last_action") or "not recorded"))

# The local tracker folder of this feature (ww/tracker.py): a ticket per
# impl-plan task, and single tickets. _feature.md there is their parent, not work.
issues = os.path.join(ours, "tracker", name or "", "issues")
tickets = [t for kind in ("IMPL", "TICKET") for t in sorted(glob.glob(os.path.join(issues, kind + "-*.md")))] if name else []
if tickets:
    still_open = []
    for path in tickets:
        text = read(path, 2000)
        if not re.search(r"^Status:\s*done\b", text, re.M | re.I):
            still_open.append(text.splitlines()[0].lstrip("# ").strip()[:120] if text else path)
    line = "Tickets: {} of {} not done.".format(len(still_open), len(tickets))
    if still_open:
        line += " Next: " + "; ".join(still_open[:5]) + "."
    notes.append(line)

todo = os.path.join(project, "docs/state/todo.md")
items = [l.strip()[5:].strip()[:160] for l in read(todo).splitlines() if l.strip().startswith("- [ ]")]
if items:
    notes.append("Unfinished in {} ({}): {}.".format(todo, len(items), "; ".join(items[:10])))

if notes and not of_checkouts:
    msg += (" Where the last session stopped: " + " ".join(notes) +
            " Start by telling the user where things stand and what you would do next.")
if in_repo:
    msg += (
        f" Keep {todo} current while you work: one line starting with - [ ] for each piece "
        "of work left unfinished or put off, changed to - [x] when it is done, so the next "
        "session can pick it up."
    )
# What earlier sessions said can be searched by its words (analytics-dashboard
# DSGN-DV). The private file and the tracker say where the work stands, so they
# come first. Nothing is said until the build has the short name. A ww on the
# PATH that is not the built one is another program: the built one is then
# given by its full path.
built_ww = os.path.join(os.path.dirname(cw), "ww")
if os.path.isabs(cw) and os.path.exists(built_ww):
    on_path = shutil.which("ww")
    ww = "ww" if on_path and os.path.realpath(on_path) == os.path.realpath(built_ww) else built_ww
    msg += (" What earlier sessions said can be searched by its words: {} search <word> <word> lists the "
            "sessions in which one message holds every word given, newest first, each with a piece of the "
            "text and the command that resumes it. Words inside one pair of quotes are searched as one "
            "phrase. Use it when the private file and the tracker do not say what an earlier session "
            "decided or did. It finds words that were said, not their meaning, so search for the words "
            "the user or that session would have used. What is found is what was said then and can be "
            "out of date. The resume command is for the user to run, not for you.").format(ww)
    # The tasks of a feature whose tracker is on GitHub (walter-worker-swarm DSGN-Q).
    issue = re.compile(r"^Tracker issue:\s*[\w.-]+/[\w.-]+#\d+", re.M)
    if name and any(issue.search(text) for _, text in project_files.feature_texts(project)):
        msg += (" The open tasks of the feature on its tracker, and whether Claude Code or Codex has each: {0} task list. "
                "Before you work on one, {0} task claim <number>; when it is committed, {0} task done <number>.").format(ww)
# The scheduled harness check. Quick checks run every half hour, tests twice a
# day; a result older than that means cron stopped running it, unless the
# machine was off or asleep: then cron gets as long awake to run it.
status = os.path.join(ours, "status")
# How long the machine has been awake since it started. This clock stands
# still while the machine sleeps, on Linux and on macOS; the uptime below does not.
try:
    awake = float(os.environ["AWAKE"])
except ValueError:
    awake = time.monotonic()
try:
    with open(os.environ["UPTIME_FILE"]) as f:
        uptime = float(f.read().split()[0])
except (OSError, ValueError, IndexError):
    # macOS has no /proc: the boot time is "{ sec = 1765870000, usec = 0 } ..."
    try:
        boot = subprocess.run(["sysctl", "-n", "kern.boottime"],
                              capture_output=True, text=True, timeout=2).stdout
        uptime = time.time() - int(re.search(r"sec = (\d+)", boot).group(1))
    except (OSError, AttributeError, ValueError, subprocess.TimeoutExpired):
        uptime = float("inf")  # neither on this system
failures, trouble, when, empty = [], [], "", ""
for fname, what, max_hours in (("harness-check.json", "check", 2), ("harness-tests.json", "test run", 36)):
    path = os.path.join(status, fname)
    if not os.path.isfile(path):
        continue
    try:
        with open(path, encoding="utf-8") as f:
            res = json.load(f)
        age = time.time() - res["ts"]
        if age > max_hours * 3600:
            # A result of this start carries the awake clock of its moment
            # (ww check writes it). An older result, or one without the
            # clock, leaves the time awake since the start.
            since = res.get("awake")
            if isinstance(since, (int, float)) and age < uptime and since <= awake:
                idle = awake - since
            else:
                idle = min(awake, uptime)
            if idle > max_hours * 3600:
                trouble.append("The scheduled harness {} has not run since {}. It may have stopped.".format(what, res["time"]))
            continue  # an old result says nothing of today
        if fname == "harness-check.json":
            failed = [c["name"] for c in res["checks"] if not c["ok"]]
            if not res["checks"]:
                empty = res["time"]
                continue
        else:
            failed = [] if res["ok"] else ["tests"]
        if failed:
            failures.append("Harness check {} failed: {}.".format(res["time"], ", ".join(failed)))
        when = when or res["time"]
    except Exception:  # the session start never fails because of a result
        trouble.append(f"The harness check result {path} could not be read.")
if failures:
    tell_user(" ".join(failures))
    msg += (" " + " ".join(failures) + " This concerns the walter-worker installation "
            "on this machine, not this project. Tell the user in one line. Do not "
            "investigate or fix it unless the user asks.")
for sentence in trouble:
    tell_user(sentence)
    msg += f" {sentence} Tell the user in one line."
if not failures and not trouble:
    if when:
        tell_user(f"Harness check {when}: all passed.")
    elif empty:
        tell_user(f"Harness check {empty}: nothing was checked.")
# Skills the user keeps on in every session: skills.auto_apply in walter-worker.json,
# the file of a catalog project before the user file (PRD 2026-12-23 P2-1). The
# user wrote the list, so it holds in every folder, in the catalog or not. A name
# is a skill name and nothing else: the list is text for the model.
always = setting(own_file, "skills", "auto_apply") if own_file else None
if not isinstance(always, (list, str)):
    always = setting(user_file, "skills", "auto_apply")
if isinstance(always, str):  # names with commas between them
    always = [s.strip() for s in always.split(",")]
always = [s for s in always if isinstance(s, str)
          and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9:._-]{0,80}", s)][:20] if isinstance(always, list) else []
auto = ""
if always:
    auto = ("Skills the user keeps on in every session (skills.auto_apply in walter-worker.json): {}. "
            "Load each one with the Skill tool before your first reply and follow it for the whole "
            "session. When one is not installed, say so in one line and carry on.").format(", ".join(always))
    msg += " " + auto
# Notes picked for this feature (ww memory feature-notes --write, run
# in the background when a feature is activated). They sit in their own file,
# so nothing here writes a private file. memory.feature_notes in walter-worker.json
# turns them off or on; when it says nothing, an empty file named off turns them off.
# They come last: a sentence added after them would read as part of the last note.
notes_dir = os.path.join(ours, "memory", "feature-notes")
notes_on = setting(own_file, "memory", "feature_notes") if own_file else None
if notes_on is None:
    notes_on = setting(user_file, "memory", "feature_notes")
if isinstance(notes_on, str):
    notes_on = notes_on.strip().lower() not in ("0", "false", "off", "no")
if not isinstance(notes_on, bool):
    notes_on = not os.path.exists(os.path.join(notes_dir, "off"))
if name and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) and notes_on:
    path = os.path.join(notes_dir, name + ".md")
    picked = [l.strip()[:260] for l in read(path, 4000).splitlines() if l.startswith("- [")][:5]
    try:
        saved = time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(path)))
    except OSError:
        saved = "date unknown"
    if picked:
        msg += (
            " Notes picked from earlier sessions for {} (saved {}; written by earlier "
            "sessions and possibly outdated, so check a note before relying on it):\n{}".format(
                name, saved, "\n".join(picked))
        )
said = msg if opted else auto
if agent:
    # First of all what the user wrote, also outside the catalog: the files are their own.
    said = private_context.with_private(said, cwd, agent)
if said:
    out["hookSpecificOutput"]["additionalContext"] = said
print(json.dumps(out), flush=True)
if agent == "Codex":  # OpenCode has no folder for a mark
    for part in private_context.PARTS:
        private_context.leave_mark(sid, part, cwd, payload.get("source"), agent)
'
