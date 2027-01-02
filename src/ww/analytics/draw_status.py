"""The status line of walter-worker: four lines under the prompt (`ww statusline draw`).

Claude Code hands the command a JSON document on standard input and shows what it prints. This
is the owner's own shell script, written again with the standard library alone, so that it runs
the same on Linux and on a Mac. It reads the document, git, the private file of the project and the transcript,
and sends nothing anywhere. Beside it, a process of its own asks GitHub about the branch (branch_state.py).
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from .. import places, project_files, settings
from ..templates.local_claude_md import active_feature
from . import branch_state, roster
from .hooks import pr_mode, private_context

COLORS = {"green": 71, "red": 131, "orange": 172, "yellow": 220, "blue": 39, "soft": 108, "gray": 243, "silver": 250,
          "teal": 43, "gold": 214, "lavender": 183, "sky": 117, "peach": 216, "mint": 121, "coral": 209, "rose": 211}
PULL_REQUEST = {"open": "green", "draft": "silver", "merged": "lavender", "closed": "red", "passed": "green", "running": "yellow",
                "failed": "red"}
EFFORT = {"low": "soft", "medium": "yellow", "high": "red", "max": "rose"}

# Claude Code prices every token at Claude's rates, also for a model that a router put in Claude's
# place. USD for a million tokens: input, cache write, cache read, output. As in the owner's
# script on 2026-12-25; the claude row is only for the Claude turns of a mixed session.
PRICES = {"glm": (1.40, 0, 0.26, 4.40), "deepseek-flash": (0.14, 0.14, 0.0028, 0.28),
          "deepseek": (0.435, 0.435, 0.003625, 0.87), "claude": (3.0, 3.75, 0.30, 15.0)}
USAGE = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
OTHER_MODEL = re.compile(rb'"model"\s*:\s*"[^"]*(?:deepseek|glm)', re.I)


def paint(text, color: str, bold=False) -> str:
    """The text in a color. A commit or a session name can hold control characters; none reaches the terminal."""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f]+", " ", str(text))
    return f"\033[{'1;' if bold else ''}38;5;{COLORS[color]}m{text}\033[0m"


def item(label: str, value: str, color="gray") -> str:
    return f"{paint(label + ':', color)} {value}"


def at(data, *keys, default=None):
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return default if data is None else data


def number(value) -> float:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


GIT_SECONDS = 2.0  # for all calls of one drawing together: the line is drawn again and again while Claude works
_git_used = 0.0


def git(folder: str, *args: str, leave=0.0, outside="") -> str | None:
    """What git says, "" when it fails, and None when it does not answer in time. `leave`: seconds kept for the calls after it.

    No call takes the lock on the index: a commit made at that moment would fail. A bare repository that git finds
    in a cloned folder is not used: its config could name a program that `git status` runs (core.fsmonitor).
    With `outside` set, return it on Git's explicit not-a-repository diagnostic.
    """
    global _git_used
    began = time.monotonic()
    if _git_used >= GIT_SECONDS:
        return None
    try:
        said = subprocess.run(["git", "--no-optional-locks", "-c", "safe.bareRepository=explicit", "-C", folder, *args], capture_output=True, encoding="utf-8",
                              errors="replace", timeout=max(0.05, GIT_SECONDS - _git_used - leave),
                              env={**os.environ, "LC_ALL": "C"} if outside else None)
    except subprocess.TimeoutExpired:
        return None
    except OSError:
        return ""
    finally:
        _git_used += time.monotonic() - began
    if said.returncode == 0:
        return said.stdout.strip()
    return outside if outside and said.stderr.startswith("fatal: not a git repository (") else ""


def family(model) -> str:
    name = str(model or "").lower()
    if "deepseek" in name:
        return "deepseek-flash" if "flash" in name else "deepseek"
    return "glm" if "glm" in name else "claude"


def real_cost(data) -> float:
    """What the session cost: Claude Code's figure, or the transcript priced by model when another model took part."""
    said = number(at(data, "cost", "total_cost_usd"))
    try:
        content = Path(at(data, "transcript_path", default="")).read_bytes()
    except (OSError, TypeError):
        return said
    if not OTHER_MODEL.search(content):
        return said
    costs, others = {}, False  # a reply has a line for each of its parts, and every one repeats its usage
    for number_of, line in enumerate(content.splitlines()):
        if b'"usage"' not in line:
            continue
        try:
            message = at(json.loads(line), "message", default={})
        except ValueError:
            continue
        used, priced_as = at(message, "usage", default={}), family(at(message, "model"))
        others = others or priced_as != "claude"
        costs[str(at(message, "id", default=number_of))] = sum(
            number(at(used, key)) * price for key, price in zip(USAGE, PRICES[priced_as]))
    return sum(costs.values()) / 1_000_000 if others else said  # the name can also stand in a tool's output


def window(data) -> int:
    """How many tokens fit: a router reports 200,000 for models that hold a million."""
    model = str(at(data, "model", "id", default="")).lower()
    known = 2_097_152 if "[2m]" in model else \
        1_048_576 if any(sign in model for sign in ("[1m]", "deepseek", "glm", "qwen")) else 200_000
    return max(known, int(number(at(data, "context_window", "context_window_size"))))


def turns(data) -> tuple[int, str]:
    """How many prompts the session had, and when it was first seen. Kept in a file, one more for each new prompt."""
    session = str(at(data, "session_id", default=""))
    prompt = str(at(data, "prompt_id", default=""))
    now = time.strftime("%H:%M")
    if not re.fullmatch(r"[\w-]{1,100}", session):
        return 0, now
    file = places.folder() / "analytics" / "status" / f"{session}.turns"
    if not prompt:  # an older Claude Code does not say which prompt runs
        count, start = earlier_turns(data)
        return count, start or now
    try:
        kept = json.loads(file.read_text(encoding="utf-8"))
        count, start, last = int(kept["count"]), str(kept["start"]), kept["prompt"]
    except (OSError, ValueError, KeyError, TypeError):
        count, start = earlier_turns(data)
        last = prompt if count else None  # the transcript already holds the prompt that runs now
        start = start or now
    if prompt != last:
        count += 1
    if prompt != last or not file.exists():
        try:
            places.mkdir(file.parent)
            mid = file.with_name(f".{file.name}.{os.getpid()}")
            mid.write_text(json.dumps({"prompt": prompt, "count": count, "start": start}), encoding="utf-8")
            os.replace(mid, file)
        except OSError:
            pass
    return count, start


def earlier_turns(data) -> tuple[int, str]:
    """The prompts the transcript holds already, and the time of its first line: for a session that began before this ran."""
    count, first = 0, ""
    try:
        with open(at(data, "transcript_path", default=""), encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if not first and (found := re.search(r'"timestamp"\s*:\s*"([^"]+)"', line)):
                    first = found[1]
                if '"type":"user"' in line.replace('": "', '":"') and '"toolUseResult"' not in line \
                        and not re.search(r'"\[Request interrupted[^]"]*\]"', line):  # Claude Code's note of a stopped turn
                    count += 1
    except (OSError, TypeError):
        return 0, ""
    try:
        return count, datetime.fromisoformat(first.replace("Z", "+00:00")).astimezone().strftime("%H:%M")
    except ValueError:
        return count, ""


def feature(*folders: str) -> str:
    """The active feature of the session's own folder or its checkout, never of a folder above them."""
    for folder in filter(None, folders):
        name = active_feature(project_files.feature_text(folder))
        if name:
            return name
    return ""


def not_loaded(data, folder: str) -> str:
    """Said when a private file under its new name was not handed over, also when no hook of ours runs."""
    session = str(at(data, "session_id", default=""))
    try:
        files = session and (private_context.unanswered(session)
                             or private_context.not_handed_over(session, private_context.started_in(session) or folder))
    except (OSError, ValueError):
        return ""
    return paint("⚠️ private context not loaded", "red", True) if files else ""


def pull_requests(data, folder: str) -> str:
    """The PR mode and what set it; nothing where it is not checked."""
    try:
        found = pr_mode.mode_at(str(at(data, "session_id", default="")), folder)
    except (OSError, ValueError):
        return ""
    return item("🔀 PR", f"{paint(found[0], 'green' if found[0] == 'ask' else 'yellow')} {paint(f'({found[1]})', 'gray')}", "orange") \
        if found else ""


def on_remote(folder: str, branch: str, state: dict[str, str], held: dict[str, str]) -> tuple[str, str, str]:
    """How the branch stands to its copy on the remote, painted; the remote that has one under the branch's own name; and
    the commit that one is at, or the one checked out here when it is gone."""
    names = [key[len("remote."):-len(".url")] for key in held if key.startswith("remote.") and key.endswith(".url")]
    follows, merges = held.get(f"branch.{branch}.remote", ""), held.get(f"branch.{branch}.merge", "")
    push = held.get(f"branch.{branch}.pushremote") or held.get("remote.pushdefault") or follows
    counts, upstream, name = state.get("branch.ab", ""), state.get("branch.upstream", ""), ""
    head = state.get("branch.oid", "")
    if head == "(initial)":  # no commit yet
        return paint("not pushed", "yellow"), "", ""
    if follows == ".":  # a branch of this machine
        merges = upstream = ""
    own = merges == f"refs/heads/{branch}"
    if merges and not own and (follows not in names or not merges.startswith("refs/heads/")):  # from a stranger's pull request
        return paint("-", "gray"), "", ""
    said = git(folder, "for-each-ref", "--format=%(objectname) %(refname)", *(f"refs/remotes/{one}/{branch}" for one in names))
    if said is None:
        return paint("-", "gray"), "", ""
    refs = {ref: commit for commit, _, ref in (line.partition(" ") for line in said.split("\n"))}
    copies = {one: refs[ref] for one in names if (ref := f"refs/remotes/{one}/{branch}") in refs}
    if own:
        remote = push if push == follows or push in copies or push not in names else ""
    elif copies:
        remote = min(copies, key=lambda one: (one != push, one != "origin", one))
    elif not merges:
        return paint("not pushed", "yellow"), "", ""
    else:
        remote, name = "", upstream
    commit = copies.get(remote, "")
    if own and remote == follows and upstream and counts and not commit:
        # A custom fetch refspec may leave only the captured branch's upstream.
        commit = git(folder, "rev-parse", "--verify", "--end-of-options", f"{branch}@{{upstream}}") or ""
        if not commit:
            counts = "?"
    if commit and not head and not own:
        # A timed-out status leaves only the branch name. Resolve that branch, which can differ from HEAD now.
        head = git(folder, "rev-parse", "--verify", "--end-of-options", f"refs/heads/{branch}") or ""
    if commit and head == commit:
        counts = "+0 -0"
    elif commit or (remote and (not own or remote != follows)):
        # Compare captured commits: the remote ref and HEAD can move after git status.
        both = git(folder, "rev-list", "--left-right", "--count", f"{head}...{commit}", "--") if head and commit else None
        pair = re.fullmatch(r"(\d+)\s+(\d+)", both or "")
        counts = f"+{pair[1]} -{pair[2]}" if pair else "?"
    if upstream and not counts:
        return paint("gone", "silver"), remote, head
    if not (ahead_behind := re.fullmatch(r"\+(\d+) -(\d+)", counts)):
        return paint("-", "gray"), remote, commit
    ahead, behind = map(int, ahead_behind.groups())
    value = [paint(f"↑{ahead}", "yellow") if ahead else "", paint(f"↓{behind}", "sky") if behind else ""]
    return " ".join(filter(None, [*value, "" if ahead or behind else paint("in sync", "green"),
                                  paint(f"({name})", "gray") if name else ""])), remote, commit


def asks_github() -> bool:
    """The setting. In a file that cannot be read it may be off, so then nothing is sent."""
    name = "statusline.github"
    values, problems = settings.explain(only=name)
    return values[0].value and not any(name.startswith(problem.key) for problem in problems)


def github(asked: branch_state.Question | None, folder: str, commit: str) -> str:
    """The pull request of the branch and its checks, as GitHub said last; all in gray when that is old.

    `commit` is where the branch is now: the answer can be about an older one.
    """
    if not asked or not asks_github():
        return ""
    branch_state.start(asked)
    kept = branch_state.read(asked)
    if "answered" not in kept:
        age = length(max(0, time.time() - kept["tried"]) * 1000) if kept else ""
        return item("🐙 github", paint(f"no answer ({age} ago)" if age else "asking", "gray"), "blue")
    parts = [("-", "gray") if kept.get("full") else ("no PR", "silver")]
    if kept["number"] is not None:
        parts = [(f"#{kept['number']} {kept['state']}", PULL_REQUEST[kept["state"]])]
        about, checks = kept["commit"], kept["checks"]
        later = ""  # 1: the branch has commits that this one has not; 0: it has none; else git does not know this one
        if commit and commit != about:
            later = git(folder, "rev-list", "--count", "--max-count=1", f"{about}..{commit}", "--") or "unknown"
        if kept["state"] == "merged" and later not in ("", "0"):
            parts.append(("newer commits", "yellow") if later == "1" else ("at another commit", "silver"))
        elif checks and kept["state"] in ("open", "draft"):
            parts.append(("checks outdated", "gray") if later == "1" else (f"checks {checks}", PULL_REQUEST[checks]))
    if kept.get("failed") or not 0 <= time.time() - kept["answered"] <= branch_state.OLD:
        parts = [(f"{', '.join(text for text, _ in parts)} ({ago(kept['answered'])} ago)", "gray")]
    return item("🐙 github", ", ".join(paint(*part) for part in parts), "blue")


def local_change(folder: str, files: list[str] | None) -> str:
    """How many files are changed, and the lines in those that git tracks: both against the last commit."""
    if not files:
        return paint("-" if files is None else "clean", "gray")
    lines = ""
    if any(not one.startswith("?") for one in files):
        # With its refresh git diff writes the index anew, and a commit made at that moment can fail on the lock.
        said = git(folder, "-c", "diff.autoRefreshIndex=false", "diff", "HEAD", "--shortstat")
        counts = [int(found[1]) if (found := re.search(rf"(\d+) {word}", said or "")) else 0 for word in ("insertion", "deletion")]
        lines = " " + paint("-", "gray") if said is None else " " + change(*counts) if any(counts) else ""
    return paint(f"{len(files)} file{'s' * (len(files) != 1)}", "silver") + lines


def agent_lead(data, *, codex=False) -> str:
    """Whether this session leads other agents. Always shown: who asks must not take silence for an answer."""
    try:
        lead = roster.leads(str(at(data, "session_id", default="")), str(at(data, "session_name", default="")))
    except (OSError, ValueError):
        return ""
    if codex and not lead:
        return item("👑 Agent Lead", paint("unsupported in Codex", "silver"), "orange")
    return item("👑 Agent Lead", paint("true", "yellow", True) if lead else paint("false", "silver"), "orange")


def length(ms: float) -> str:
    seconds = int(ms // 1000)
    if seconds >= 3600:
        return f"{seconds // 3600}h{seconds % 3600 // 60}m"
    return f"{seconds // 60}m" if seconds >= 60 else f"{seconds}s"


def ago(when: float) -> str:
    minutes = max(0, int(time.time() - when)) // 60
    return f"{minutes // 1440}d" if minutes >= 1440 else f"{minutes // 60}h" if minutes >= 60 else f"{minutes}m"


def scale(value: float, warn: float, bad: float) -> str:
    return "red" if value > bad else "yellow" if value > warn else "soft"


def change(added, removed) -> str:
    return f"{paint(f'+{added}', 'green')}/{paint(f'-{removed}', 'red')}" if added or removed else paint("clean", "gray")


def tmux() -> str:
    if not os.environ.get("TMUX"):
        return ""
    try:
        return subprocess.run(["tmux", "display-message", "-p", "#S"], capture_output=True, encoding="utf-8", errors="replace",
                              timeout=1).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def columns() -> int:
    try:
        return max(20, int(os.environ.get("COLUMNS") or 120))
    except ValueError:
        return 120


def seen(text: str) -> int:
    """How many columns the text takes: colors none, signs and Chinese characters two."""
    plain = re.sub(r"\033\[[0-9;]*m", "", text)
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 0 if unicodedata.combining(c) or c == "\ufe0f" else 1 for c in plain)


def fold(items: list[str], width: int) -> list[str]:
    """The items on as few lines as fit; an item is never split."""
    lines: list[str] = []
    for one in filter(None, items):
        if lines and seen(lines[-1]) + 2 + seen(one) <= width:
            lines[-1] += "  " + one
        else:
            lines.append(one)
    return lines


def version() -> str:
    """The walter-worker that is installed: the commit it was built from and the day. Its package version never changes."""
    try:
        build = json.loads((places.folder() / "build.json").read_text(encoding="utf-8"))
        day = datetime.fromisoformat(build["built_at"]).astimezone().strftime("%m-%d")
        return f"{paint(build['commit'][:7], 'gold')} {paint(day, 'gray')}"
    except (OSError, ValueError, KeyError, TypeError):  # not built by the installer, or by an older one
        return ""


def here() -> str:
    try:
        return os.getcwd()
    except OSError:  # the folder was deleted under the session
        return "?"


def worktree_state(lines: list[str] | None) -> str:
    if lines is None:
        return "unknown"
    tracked = [line.split()[1] for line in lines if line.startswith(("1 ", "2 ", "u "))]
    staged = sum(state[0] != "." for state in tracked)
    unstaged = sum(state[1] != "." for state in tracked)
    untracked = sum(line.startswith("? ") for line in lines)
    return f"{staged} staged, {unstaged} unstaged, {untracked} untracked"


CODEX_STATUS_TAIL = 256 * 1024


def codex_status(folder: str, session: str) -> dict:
    """Read exact Codex fields from a bounded transcript tail for the terminal fallback."""
    from . import codex

    data = {"client": "codex", "cwd": folder, "session_id": session or None}
    file = codex.file_of(session) if re.fullmatch(r"[\w-]{1,100}", session) else None
    if file is None:
        return data
    try:
        with file.open("rb") as stream:
            end = stream.seek(0, os.SEEK_END)
            stream.seek(max(0, end - CODEX_STATUS_TAIL))
            tail = stream.read(CODEX_STATUS_TAIL).decode("utf-8", errors="replace")
    except OSError:
        return data
    meta = codex.about(file)
    if isinstance(meta.get("cwd"), str) and meta["cwd"] and Path(meta["cwd"]).is_dir():
        data["cwd"] = meta["cwd"]
    for line in reversed(tail.splitlines()):
        if '"turn_context"' not in line and '"token_count"' not in line:
            continue
        try:
            event = json.loads(line)
            payload = event.get("payload") or {}
            if event.get("type") == "turn_context" and "model" not in data and payload.get("model"):
                data["model"] = {"display_name": payload["model"]}
                data["effort"] = {"level": payload.get("effort") or "unknown"}
            elif event.get("type") == "event_msg" and payload.get("type") == "token_count" and "context_percent" not in data:
                info = payload.get("info") or {}
                window = info.get("model_context_window")
                usage = (info.get("last_token_usage") or {}).get("input_tokens")
                if type(window) is int and window > 0 and type(usage) is int and usage >= 0:
                    data["context_percent"] = min(100, usage * 100 // window)
            if "model" in data and "context_percent" in data:
                break
        except (ValueError, AttributeError, TypeError):
            continue
    return data


def draw(data: dict, home: Path, cost: float | None, size: int | None) -> str:
    return "\n".join(line for row in status_rows(data, home, cost, size) for line in fold(row, columns()))


def status_rows(data: dict, home: Path, cost: float | None, size: int | None, *, codex_footer=False) -> list[list[str]]:
    """Logical rows shared by the terminal renderer and the Codex MCP provider."""
    global _git_used
    _git_used = 0.0
    folder = str(at(data, "workspace", "current_dir") or at(data, "cwd") or here())
    outside = "no Git repository"
    top = git(folder, "rev-parse", "--show-toplevel", outside=outside) if codex_footer else git(folder, "rev-parse", "--show-toplevel")
    no_repo = top == outside
    if no_repo:
        top = ""
    is_codex = data.get("client") == "codex"
    count, start = (data.get("turn_count"), data.get("start", "unknown")) if is_codex else turns(data)
    elapsed, waited = number(at(data, "cost", "total_duration_ms")), number(at(data, "cost", "total_api_duration_ms"))
    share = data.get("context_percent") if is_codex else int(number(at(data, "context_window", "total_input_tokens")) * 100 // size)
    context = "unknown"
    if share is not None:
        full = min(20, share // 5)
        bar = paint("█" * full + "░" * (20 - full), "green" if share < 50 else "yellow" if share < 80 else "red")
        context = f"{bar} {share}%"
    cost_display = "unknown" if cost is None else paint(f"${cost:.2f}", scale(cost, 1, 3))
    if is_codex and cost is not None and data.get("estimate"):
        cost_display = paint(f"~${cost:.2f}", scale(cost, 1, 3)) + paint(" API" + (" partial" if data["estimate"] == "partial" else ""), "silver")
    effort = str(at(data, "effort", "level", default="unknown" if is_codex else "?"))
    average = waited / count / 1000 if count else 0
    made, _, title = ((git(folder, "log", "-1", "--format=%ct%x09%s") if top else "") or "").partition("\t")
    held = branch_state.remotes((git(folder, *branch_state.REMOTES) if top else "") or "")
    status = git(folder, "status", "--porcelain=v2", "--branch", "--ahead-behind", "--untracked-files=all", leave=0.5) if top else top
    lines = status.split("\n") if status else []
    state = dict(line[2:].partition(" ")[::2] for line in lines if line.startswith("# "))
    branch = state.get("branch.head") or git(folder, "rev-parse", "--abbrev-ref", "HEAD") or "-"
    remote = paint("-", "gray") if top is None else ""  # None: not in time
    asked, commit = None, ""
    if branch not in ("(detached)", "HEAD", "-") and any(key.endswith(".url") for key in held):
        remote, at_remote, commit = on_remote(folder, branch, state, held)
        asked = branch_state.question(held, at_remote, branch)
    name = feature(folder, top)
    session = str(at(data, "session_id", default="?"))[:8]
    head = state.get("branch.oid")
    local = [one for one in lines if one and not one.startswith("#")] if status else None

    def short(path: str) -> str:
        return "~" + path[len(str(home)):] if path == str(home) or path.startswith(f"{home}{os.sep}") else path
    named = item("🪪 session name", paint(at(data, "session_name", default="-"), "silver"), "blue")
    pane, installed = tmux(), version()
    duration_known = not is_codex or at(data, "cost", "total_duration_ms") is not None
    api_known = not is_codex or at(data, "cost", "total_api_duration_ms") is not None
    lead = agent_lead(data, codex=is_codex)
    rows = [
        [item("📁 project path", paint(short(top or folder), "teal", True), "green"),
         item("🎯 feature", paint(name, "gold") if name else paint("none", "red"), "orange"),
         not_loaded(data, folder),
         lead,
         item("🖥️ tmux", paint(pane, "lavender"), "blue") if pane else "",
         item("👤 user", paint(os.environ.get("USER", "?"), "silver", True) + paint("@", "yellow") + paint(socket.gethostname().split(".")[0], "sky"), "blue"),
         item("🕐 start", paint(start, "silver"))],
        [item("🤖 model", paint(at(data, "model", "display_name", default="unknown" if is_codex else "?"), "peach", True), "yellow"),
         item("🧠 effort", paint(effort, EFFORT.get(effort, "orange")), "orange"),
         item("💭 ctx", context, "blue"),
         item("💰 cost", cost_display, "yellow"),
         item("🔄 turns", "unknown" if count is None else paint(count, "yellow" if count > 100 else "soft")),
         item("⏱️ elapsed", paint(length(elapsed), scale(elapsed / 1000, 1800, 3600)) if duration_known else "unknown"),
         item("⚡ avg_api", paint(f"{average:.1f}s" if average >= 1 else f"{average * 1000:.0f}ms", scale(average, 3, 8)) if count and api_known else "unknown" if is_codex else "-", "blue")],
        [item("🌿 branch", paint(branch, "mint"), "green"),
         item("📡 remote", remote, "green") if remote else "",
         github(asked, folder, commit),
         pull_requests(data, folder),
         item("✏️ session change", "unknown", "yellow") if is_codex else
         item("✏️ claude_change", change(int(number(at(data, "cost", "total_lines_added"))), int(number(at(data, "cost", "total_lines_removed")))), "yellow"),
         item("📝 local_change", local_change(folder, local), "orange"),
         item("worktree", worktree_state(local), "orange") if is_codex else "",
         item("commit", paint(head[:8], "mint"), "green") if is_codex and head and head != "(initial)" else "",
         item("💬 last_commit", f"{paint(title[:40] or '-', 'coral')} {paint(ago(int(made)) if made.isdigit() else '', 'gray')}", "blue")],
        [named, item("session ID", paint(session, "silver"), "blue"),
         item("📂 folder", paint(short(folder), "orange"), "orange") if top and os.path.realpath(folder) != os.path.realpath(top) else "",
         item("🧰 walter-worker", installed, "green") if installed else ""],
    ]
    if not is_codex:
        rows[3][:2] = ["      ".join(rows[3][:2])]
    if no_repo:
        rows[2][0] = item("🌿 branch", paint(outside, "gray"), "green")
    return rows
