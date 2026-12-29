"""The status line of walter-worker: four lines under the prompt (`ww statusline draw`).

Claude Code hands the command a JSON document on standard input and shows what it prints. This
is the owner's own shell script, written again with the standard library alone, so that it runs
the same on Linux and on a Mac. It reads the document, git, the private file of the project and the transcript,
and sends nothing anywhere.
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

from .. import places, project_files
from ..templates.local_claude_md import active_feature
from . import roster
from .hooks import pr_mode, private_context

COLORS = {"green": 71, "red": 131, "orange": 172, "yellow": 220, "blue": 39, "soft": 108, "gray": 243, "silver": 250,
          "teal": 43, "gold": 214, "lavender": 183, "sky": 117, "peach": 216, "mint": 121, "coral": 209, "rose": 211}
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


def git(folder: str, *args: str) -> str:
    global _git_used
    began = time.monotonic()
    if _git_used >= GIT_SECONDS:
        return ""
    try:
        said = subprocess.run(["git", "-C", folder, *args], capture_output=True, encoding="utf-8", errors="replace",
                              timeout=GIT_SECONDS - _git_used)
    except (OSError, subprocess.SubprocessError):
        return ""
    finally:
        _git_used += time.monotonic() - began
    return said.stdout.strip() if said.returncode == 0 else ""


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
    """Said when the private files under their new name were not handed over, also when no hook of ours runs."""
    session = str(at(data, "session_id", default=""))
    try:
        files = session and private_context.not_handed_over(session, private_context.started_in(session) or folder)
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


def agent_lead(data) -> str:
    """Whether this session leads other agents. Always shown: who asks must not take silence for an answer."""
    try:
        lead = roster.leads(str(at(data, "session_id", default="")), str(at(data, "session_name", default="")))
    except (OSError, ValueError):
        return ""
    return item("👑 Agent Lead", paint("true", "yellow", True) if lead else paint("false", "silver"), "orange")


def length(ms: float) -> str:
    seconds = int(ms // 1000)
    if seconds >= 3600:
        return f"{seconds // 3600}h{seconds % 3600 // 60}m"
    return f"{seconds // 60}m" if seconds >= 60 else f"{seconds}s"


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


def draw(data: dict, home: Path, cost: float, size: int) -> str:
    global _git_used
    _git_used = 0.0
    folder = str(at(data, "workspace", "current_dir") or at(data, "cwd") or here())
    top = git(folder, "rev-parse", "--show-toplevel")
    count, start = turns(data)
    elapsed, waited = number(at(data, "cost", "total_duration_ms")), number(at(data, "cost", "total_api_duration_ms"))
    share = int(number(at(data, "context_window", "total_input_tokens")) * 100 // size)
    full = min(20, share // 5)
    bar = paint("█" * full + "░" * (20 - full), "green" if share < 50 else "yellow" if share < 80 else "red")
    effort = str(at(data, "effort", "level", default="?"))
    average = waited / count / 1000 if count else 0
    # With its refresh git diff writes the index anew, and a commit made at that moment can fail on the lock.
    local = git(folder, "-c", "diff.autoRefreshIndex=false", "diff", "--shortstat") if top else ""
    changed = [int(found[1]) if (found := re.search(rf"(\d+) {word}", local)) else 0 for word in ("insertion", "deletion")]
    commit = git(folder, "log", "-1", "--date=format:%m-%d %H:%M", "--format=%ad%x09%s").partition("\t") if top else ("", "", "")
    name = feature(folder, top)
    session = str(at(data, "session_id", default="?"))[:8]

    def short(path: str) -> str:
        return "~" + path[len(str(home)):] if path == str(home) or path.startswith(f"{home}{os.sep}") else path
    named = item("🪪 session name", paint(at(data, "session_name", default="-"), "silver"), "blue")
    pane, installed = tmux(), version()
    rows = [
        [item("📁 project path", paint(short(top or folder), "teal", True), "green"),
         item("🎯 feature", paint(name, "gold") if name else paint("none", "red"), "orange"),
         not_loaded(data, folder),
         agent_lead(data),
         item("🖥️ tmux", paint(pane, "lavender"), "blue") if pane else "",
         item("👤 user", paint(os.environ.get("USER", "?"), "silver", True) + paint("@", "yellow") + paint(socket.gethostname().split(".")[0], "sky"), "blue"),
         item("🕐 start", paint(start, "silver"))],
        [item("🤖 model", paint(at(data, "model", "display_name", default="?"), "peach", True), "yellow"),
         item("🧠 effort", paint(effort, EFFORT.get(effort, "orange")), "orange"),
         item("💭 ctx", f"{bar} {share}%", "blue"),
         item("💰 cost", paint(f"${cost:.2f}", scale(cost, 1, 3)), "yellow"),
         item("🔄 turns", paint(count, "yellow" if count > 100 else "soft")),
         item("⏱️ elapsed", paint(length(elapsed), scale(elapsed / 1000, 1800, 3600))),
         item("⚡ avg_api", paint(f"{average:.1f}s" if average >= 1 else f"{average * 1000:.0f}ms", scale(average, 3, 8)) if count else "-", "blue")],
        [item("🌿 branch", paint(git(folder, "rev-parse", "--abbrev-ref", "HEAD") or "-", "mint"), "green"),
         pull_requests(data, folder),
         item("✏️ claude_change", change(int(number(at(data, "cost", "total_lines_added"))), int(number(at(data, "cost", "total_lines_removed")))), "yellow"),
         item("📝 local_change", change(*changed), "orange"),
         item("💬 last_commit", f"{paint(commit[2][:40] or '-', 'coral')} {paint(commit[0], 'gray')}", "blue")],
        [named + " " * 6 + item("session ID", paint(session, "silver"), "blue"),
         item("📂 folder", paint(short(folder), "orange"), "orange") if top and os.path.realpath(folder) != os.path.realpath(top) else "",
         item("🧰 walter-worker", installed, "green") if installed else ""],
    ]
    return "\n".join(line for row in rows for line in fold(row, columns()))
