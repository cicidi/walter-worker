"""Live session states for the Sessions page (analytics-dashboard DSGN-J).

The hook scripts replace one small record per session at every Claude Code
event (analytics/hooks/common.sh, record_state). This module reads those
records and adds the database's totals, so the page can show which sessions
are working right now and how far they have got.

No hook fires when a session's process is killed, so the records are checked
against Claude Code's own list of running sessions (`claude agents --json`).
A session the list no longer holds is closed, and the list's state replaces
the one the events led to.

The list leaves out the teammates of an agent team that run in panes of their
own. They are found by their command line, which names the member and its team,
and by the transcript that was begun under these names since (`_teammates`).

Codex has no such list. A session of it is open while the process runs that its start hook
wrote down, and its state is the one the events led to. Its pane is the one with its id as the title,
and what its screen shows puts a waiting state right, because Codex tells nothing of an answer.

OpenCode has none either. Its plugin writes down the process and every change of the state, an answer too (DSGN-EH).
What a session of it asks comes from the plugin itself, through a socket that the record names (opencode_asks.py).

Two things the list does not say are added. A session whose reply ended with a
question is waiting for the user, though Claude Code calls it idle; so is one
that put a choice before the user, and both give the question. A session whose
reply said the work is finished, or asked to merge, commit or review it, is
ready: what is left is the user's word (analytics/hooks/question.py). And a
session left open with no event for two days is taken as closed: it is a
window that was forgotten, and it is no longer listed.
"""

from __future__ import annotations

import fcntl
import importlib.util
import json
import os
import re
import shutil
import subprocess
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

from .. import asks as asked_models
from .. import codex_title, config, places
from ..analytics import codex, roster, status_line
from ..analytics.normalize import project_from_cwd
from ..analytics.scripted import by_script
from ..handoff import _running as process_runs
from ..lead import CONTAINER, led_project
from ..migrate import claude_dir
from . import answers, opencode_asks, queries_v2, spec_progress, tabs

RECENT_S = 48 * 3600  # a session with no event for this long is no longer listed, running or not
STALE_S = 30 * 60  # the list cannot be asked, and a working or waiting record is silent for this long: unknown
LIST_S = 2  # the list is asked at most this often, however many pages are open
WATCHED_S = 10  # the list was asked this recently: a session that left it closed just now
NEW_S = 5  # a record with an event this recent is believed: the list may not hold a new session yet

PROMPT_CHARS = 200  # of the user's last prompt
FRONT_CHARS = 2000  # of a document, read from its start to find the `state` line of the block at its top
TAIL_BYTES = 512 * 1024  # of a transcript, read from its end to find its last reply's size; more when it is not there
# Tokens a model's context holds. Measured: the percentage Claude Code's status line shows is of this.
WINDOWS = {"claude-opus-5": 1_000_000, "claude-fable-5": 1_000_000}
OPEN = ("working", "waiting", "idle")  # the states a hook records
STATUS = {"busy": "working", "waiting": "waiting", "idle": "idle"}  # the list's word, and ours

# How Claude Code starts a teammate in a pane. Its program and that argument come first: elsewhere the same words are
# somebody's text. An end that ps cut off names a team that does not exist, and so nobody.
MEMBER = re.compile(r"(?:\S*/)?claude(?:/versions/[^\s/]+)? --agent-id ([^\s@]+)@(\S+)(?: |$)")
CODEX = re.compile(r"(?:\S*/)?codex(?: (?!app-server|exec)|$)")  # a window of Codex, not its background server or a run of a script
HEAD_LINES = 200  # of a transcript, read from its start to find the team it was begun in

_begun: dict[str, tuple | None] = {}  # session → its team, its name there and when it began; None for one in no team
_sizes: dict[Path, tuple] = {}  # transcript → (its size when read, what was found)
checkouts: dict[str, Path] = {}  # the checkouts the board has named: their name in /checkouts/<name>/, and where they are
_list = {"at": 0.0, "before": 0.0, "sessions": None}
# Session id → its project, the prompt Claude Code suggests in it and its agent, as the page last got them.
_lines: dict[str, tuple[str, str | None, str]] = {}


def live_dir() -> Path:
    return places.folder() / "analytics" / "live"


def _read(path: Path) -> dict[str, str]:
    record = {}
    # Only "\n" ends a line: splitlines also cuts at signs a value can hold ("\r", "\u2028", "\x85"), and the
    # text mode of Python would turn "\r" into "\n" on the way in.
    with path.open("r", encoding="utf-8", errors="replace", newline="") as file:
        lines = file.read().split("\n")
    for line in lines:
        key, sep, value = line.partition("=")
        if sep:
            record[key] = value
    return record


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _claude() -> str | None:
    """The claude command. The dashboard service's PATH leaves out the folders it is installed to."""
    found = shutil.which("claude")
    if found:
        return found
    for folder in (".local/bin", ".npm-global/bin"):
        path = Path.home() / folder / "claude"
        if path.is_file():
            return str(path)
    return None


def _run(*command: str) -> str:
    """What a command prints. Nothing when it cannot be run."""
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=5,
                              stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


class TmuxPane(NamedTuple):
    target: str | None
    id: str | None
    terminal: str | None
    position: tuple[int, int, bool] | None = None


def _panes() -> dict[int, TmuxPane]:
    """Where each tmux pane is, its id and its terminal, by the id of the process tmux started in it.

    The place is the tmux session's name. When the session has several panes
    the window and pane follow, as tmux itself writes a target: `name:0.1`.
    The id, `%7`, is what tmux takes to read that pane or press a key in it.
    """
    rows = [line.split("\t") for line in _run(
        "tmux", "list-panes", "-a", "-F",
        "#{pane_pid}\t#{session_name}\t#{window_index}.#{pane_index}\t#{pane_id}\t#{pane_tty}"
        "\t#{base-index}\t#{pane-base-index}\t#{window_start_flag}").splitlines()]
    rows = [row for row in rows if len(row) in (5, 8) and row[0].isdigit()]
    panes = Counter(row[1] for row in rows)
    found = {}
    for pid, name, at, pane, terminal, *options in rows:
        target, position = name, None
        if panes[name] > 1:
            target = f"{name}:{at}"
            window, _, screen = at.partition(".")
            if options and all(part.isdecimal() for part in (window, screen, *options)):
                window_base, pane_base, first = options
                position = (int(window) + (window_base == "0"), int(screen) + (pane_base == "0"), first == "1")
        found[int(pid)] = TmuxPane(target, pane, terminal.removeprefix("/dev/"), position)
    return found


def _shown_in() -> dict[str, list[str]]:
    """The terminals in which each tmux session is open, by its name. One that is open nowhere is missing."""
    shown: dict[str, list[str]] = {}
    for line in _run("tmux", "list-clients", "-F", "#{client_tty}\t#{session_name}").splitlines():
        terminal, _, name = line.partition("\t")
        shown.setdefault(name, []).append(terminal.removeprefix("/dev/"))
    return shown


def _place(pid, panes: dict[int, TmuxPane], parents: dict[int, int]) -> TmuxPane:
    """The tmux pane a process runs in, its id and its terminal: the one tmux started it in, or started a process above it in."""
    for _ in range(20):  # a shell or two lie between the pane and the session
        if pid in panes:
            return panes[pid]
        pid = parents.get(pid)
        if not pid:
            break
    return TmuxPane(None, None, None)


def _only_a_program_runs(entry: dict) -> bool:
    """The turn has ended, and a program the session started still runs.

    The list calls that busy, like a turn that runs. The file Claude Code keeps
    of each of its processes calls it "shell".
    """
    try:
        own = json.loads((Path.home() / ".claude" / "sessions" / f"{entry['pid']}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(own, dict) and own.get("status") == "shell" and own.get("sessionId") == entry["sessionId"]


def _member(sid: str) -> tuple[str, str, float] | None:
    """The team a session was begun in, its name there and when, from its transcript. None when it names none."""
    if sid in _begun:
        return _begun[sid]
    path = next((claude_dir(Path.home()) / "projects").glob(f"*/{sid}.jsonl"), None)
    if not path:
        return None
    count = 0
    try:
        with path.open(encoding="utf-8", errors="replace") as file:
            for count, line in zip(range(1, HEAD_LINES + 1), file):
                if '"teamName"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                    at = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00")).timestamp()
                    _begun[sid] = (entry["teamName"], entry["agentName"], at)
                    return _begun[sid]
                except (ValueError, LookupError, TypeError, AttributeError):
                    continue  # half written, or the words stand in somebody's text
    except OSError:
        return None
    if count == HEAD_LINES:  # else it may still come
        _begun[sid] = None
    return None


def _elapsed(text: str) -> int | None:
    """Seconds in what ps gives as the time since a process started: [[days-]hours:]minutes:seconds."""
    match = re.fullmatch(r"(?:(?:(\d+)-)?(\d+):)?(\d+):(\d+)", text)
    if not match:
        return None
    days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def _teammates(processes: list[list[str]], known: dict[str, dict]) -> dict[str, dict]:
    """The teammates that run in processes of their own, by session. Claude Code's list leaves them out.

    The command line has the member and its team, but not its session: that is the one begun under
    these names since the process started. The transcript is asked and not the roster, which has a
    teammate only after its first turn. When two sessions or two processes fit, or ps says nothing,
    each session that may run is `unsure`: it gets no pane, and is not taken for ended.
    """
    found = [((match[1], match[2]), int(row[0]), time.time() - since) for row in processes if len(row) == 5
             and (match := MEMBER.match(row[4])) and (since := _elapsed(row[3])) is not None]
    if processes and not found:
        return {}  # the usual case: no transcript is read
    oldest, begun = min((started for _, _, started in found), default=time.time() - RECENT_S) - NEW_S, {}
    try:
        for path in live_dir().iterdir():
            if not path.name.startswith(".") and path.name not in known and path.stat().st_mtime >= oldest \
                    and (member := _member(path.name)):
                begun[path.name] = member
    except OSError:
        pass  # a record was replaced while it was looked at: the next reading has it
    names = Counter(member for member, _, _ in found)
    mates = {}
    for sid, (team, name, at) in begun.items():
        fits = [(pid, started) for member, pid, started in found if member == (name, team) and at >= started - NEW_S]
        if fits or not processes:
            mates[sid] = {"sessionId": sid, "name": name, "team": team, "unsure": True}
        if len(fits) == 1 and names[(name, team)] == 1:
            mates[sid].update(pid=fits[0][0], startedAt=fits[0][1] * 1000)
    held = Counter(mate.get("pid") for mate in mates.values())
    for mate in mates.values():
        if mate.get("pid") and held[mate["pid"]] == 1:
            mate["unsure"] = False
        else:
            mate.pop("pid", None)
    return mates


def _own_call(entry: dict) -> bool:
    """A `claude -p` that walter-worker started to ask the model. It is nobody's session."""
    return os.path.realpath(entry.get("cwd") or "/") == os.path.realpath(places.model_calls())


def _from_files() -> dict[str, dict] | None:
    """The running sessions by id, from the file Claude Code keeps of each of its processes. None when it keeps none.

    `claude agents --json` gives the same entries and takes most of a second on a Mac.
    """
    folder, alive = claude_dir(Path.home()) / "sessions", {}
    if not folder.is_dir():
        return None
    for path in folder.glob("*.json"):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            os.kill(int(entry["pid"]), 0)
            alive[entry["sessionId"]] = entry
        except PermissionError:
            alive[entry["sessionId"]] = entry  # it runs, as another user
        except (OSError, ValueError, LookupError, TypeError):
            continue  # it has ended, or the file is being written
    return {sid: entry for sid, entry in alive.items() if not _own_call(entry)}


def _quick() -> dict[str, dict] | None:
    """What a hook needs of the running sessions: no pane and no tab. ps is asked only when a teammate may run."""
    alive = _from_files()
    if alive is None:
        return _ask_claude()
    return {**alive, **_teammates(_processes(), alive)} if _teammates([], alive) else alive


def _processes() -> list[list[str]]:
    rows = [line.split(None, 4) for line in _run("ps", "-ww", "-eo", "pid=,ppid=,tty=,etime=,args=").splitlines()]
    return [p for p in rows if len(p) > 2 and p[0].isdigit() and p[1].isdigit()]


def _ask_claude() -> dict[str, dict] | None:
    """The sessions whose process is alive, by id, each with its tmux pane. None when Claude Code cannot be asked."""
    command = _claude()
    if not command:
        return None
    try:
        entries = json.loads(_run(command, "agents", "--json"))
    except ValueError:
        return None
    if not isinstance(entries, list):
        return None
    # A background session that has stopped is listed too; only a live one has a process id.
    alive = {e["sessionId"]: e for e in entries
             if isinstance(e, dict) and e.get("sessionId") and e.get("pid") and not _own_call(e)}
    for entry in alive.values():
        entry["background"] = entry.get("status") == "busy" and _only_a_program_runs(entry)
    processes = _processes()
    alive.update(_teammates(processes, alive))
    panes = _panes() if alive else {}
    parents, terminals = {int(p[0]): int(p[1]) for p in processes}, {int(p[0]): p[2] for p in processes}
    if panes:
        for entry in alive.values():
            entry["tmux"], pane, terminal, entry["tmux_position"] = _place(entry.get("pid"), panes, parents)
            # A `claude -p` that another session started is below that session's pane, but its keys are not its own.
            entry["pane"] = pane if terminal and terminals.get(entry.get("pid")) == terminal else None
    if named := tabs.names(_run) if alive else {}:
        shown = _shown_in() if panes else {}
        for entry in alive.values():
            # tmux stands between the session and the tab; a session outside tmux runs in the tab itself.
            at = shown.get(entry["tmux"].split(":")[0], []) if entry.get("tmux") else [terminals.get(entry.get("pid"))]
            entry["tab"] = next((named[terminal] for terminal in at if named.get(terminal)), None)
    return alive


def _codex_panes(sids: list[str]) -> dict[str, dict]:
    """The tmux pane that shows each of these sessions of Codex: the one with the session's id as its title.

    The process the start hook wrote down does not tell it: since 0.180.0 that is one server for all windows, and a
    window can change to another session. Any program can set a title, so a pane counts only while Codex runs in its
    foreground, and a title that two panes have, or that fits two sessions, counts for neither.
    """
    of = {}
    for sid in sids:
        for title in codex_title.titles(sid):
            of.setdefault(title, []).append(sid)
    shown: dict[str, list[str]] = {}
    for line in _run("tmux", "list-panes", "-a", "-F", "#{pane_id}\t#{pane_title}").splitlines():
        pane, _, title = line.partition("\t")
        if len(of.get(title, [])) == 1:
            shown.setdefault(of[title][0], []).append(pane)
    if not shown:
        return {}
    places_of = {pane.id: pane for pane in _panes().values()}
    rows = [line.split(None, 2) for line in _run("ps", "-ww", "-eo", "tty=,stat=,args=").splitlines()]
    codex_in = {row[0] for row in rows if len(row) == 3 and "+" in row[1] and CODEX.match(row[2])}
    found: dict[str, dict] = {}
    for sid, panes in shown.items():
        place = places_of.get(panes[0])
        if len(panes) > 1:
            found[sid] = {"twice": True}
        elif place and place.terminal in codex_in:
            found[sid] = {"tmux": place.target, "pane": place.id, "tmux_position": place.position}
    return found


def _opencode_panes(records: dict[str, dict]) -> dict[str, dict]:
    """The process of each of these sessions of OpenCode, the tmux pane it runs in, and what its record says of its door.

    The plugin knows whether the process stands in a pane itself, and only then a name is in the record.
    """
    panes, parents = _panes(), {int(row[0]): int(row[1]) for row in _processes()}
    found = {}
    for sid, record in records.items():
        try:
            pid = int((places.folder() / "analytics" / "sessions" / sid / "process").read_text(encoding="utf-8").split()[0])
        except (OSError, ValueError, IndexError):
            continue
        place = _place(pid, panes, parents) if record.get("tmux") else TmuxPane(None, None, None)
        found[sid] = {"pid": pid, "tmux": place.target, "pane": place.id, "tmux_position": place.position,
                      "door": record.get("door")}
    return found


def _ask(sid: str, agent: str | None, entry: dict, state: str, question: str | None) -> dict | None:
    """What a session waits on as its screen shows it, with the answers to send."""
    pane, waiting = entry.get("pane"), state == "waiting"
    question = question if waiting else None
    if agent == "opencode":
        return opencode_asks.read(sid, entry, question) if waiting else None
    if agent != "codex":
        return answers.read(pane, question) if pane else None
    if pane:
        return answers.read_codex(pane, question, waiting, sid)
    if "twice" not in entry and not codex_title.is_set():
        return answers.codex_flagged(answers.UNTITLED, question, waiting=waiting)
    return answers.codex_flagged(answers.TWO_PANES if "twice" in entry else answers.NO_PANE, question) if waiting else None


def running(now: float) -> tuple[dict[str, dict] | None, bool]:
    """The running sessions, and whether the list had been asked a moment before this time."""
    if now - _list["at"] >= LIST_S:
        _list.update(before=_list["at"], at=now, sessions=_ask_claude())
    return _list["sessions"], now - _list["before"] <= WATCHED_S


def _close(path: Path, record: dict[str, str], since: int) -> None:
    """Rewrites a record whose session has gone, so the time it closed is kept.

    Not when a hook has written it since it was read: that event is newer.
    """
    try:
        if _read(path) != record:
            return
    except OSError:
        return
    record.update(state="ended", since=str(since), tool="", detail="")
    text = "".join(f"{key}={value}\n" for key, value in record.items())
    try:
        mid = path.with_name(f".{path.name}.{os.getpid()}")
        mid.write_text(text, encoding="utf-8")
        mid.replace(path)
    except OSError:
        pass  # shown as closed all the same; the next request tries again


def _reader():
    """The Stop hook's script that reads how a reply ends. None when the package came without its hooks."""
    path = Path(__file__).parent.parent / "analytics" / "hooks" / "question.py"
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("coworker_hook_question", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_question = _reader()


def _ending(reply: str | None) -> dict[str, str]:
    """What the Stop hook would have recorded of a reply from the database."""
    if not reply or not _question:
        return {}
    asked, said = _question.ending(reply)
    return {"question": asked, "reply": said, "ready": _question.ready(reply)}


def _last_size(tail: str) -> dict | None:
    """The size the last reply in a piece of transcript gives, or the one before a compaction that came after it."""
    for line in reversed(tail.splitlines()):
        if '"usage"' not in line and '"compactMetadata"' not in line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue  # the first line of the tail is cut, the last one may be half written
        if entry.get("compactMetadata"):
            return {"tokens": None, "percent": None, "compacted": _int(entry["compactMetadata"].get("preTokens"))}
        if entry.get("type") != "assistant" or entry.get("isSidechain"):
            continue
        message = entry.get("message") or {}
        usage = message.get("usage") or {}
        tokens = sum(_int(usage.get(key)) for key in
                     ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        if tokens:
            window = next((w for model, w in WINDOWS.items() if str(message.get("model")).startswith(model)), None)
            return {"tokens": tokens, "percent": min(100, tokens * 100 // window) if window else None}
    return None


def _last_codex_size(tail: str) -> dict | None:
    """The same from a piece of a Codex session's file, which names the model's window itself."""
    for line in reversed(tail.splitlines()):
        if '"token_count"' not in line:
            continue
        try:
            info = json.loads(line)["payload"]["info"]
            used, window = info["last_token_usage"], _int(info.get("model_context_window"))
            tokens, cached = _int(used["input_tokens"]), _int(used.get("cached_input_tokens"))
        except (ValueError, LookupError, TypeError):
            continue  # cut, half written, or a count that came before the first reply
        tokens += cached if tokens < cached else 0  # some makers behind a proxy leave the cache out
        if tokens:
            return {"tokens": tokens, "percent": min(100, tokens * 100 // window) if window else None}
    return None


def _context(sid: str, agent: str = "claude-code") -> dict | None:
    """How full a session's context is: the tokens of its last reply's request, as a share of the model's window.

    The share is left out for a model whose window is not known. After a
    compaction the new size is not known until the next reply, so only the
    size before it is given.
    """
    of_codex = agent == "codex"
    path = codex.file_of(sid) if of_codex else next((claude_dir(Path.home()) / "projects").glob(f"*/{sid}.jsonl"), None)
    read = _last_codex_size if of_codex else _last_size
    try:
        size = path.stat().st_size if path else 0
        if not size:
            return None
        if _sizes.get(path, (None,))[0] == size:
            return _sizes[path][1]
        found, length = None, TAIL_BYTES
        with path.open("rb") as file:
            while not found:
                file.seek(max(0, size - length))
                found = read(file.read().decode("utf-8", errors="replace"))
                if length >= size:
                    break
                length *= 4
    except OSError:
        return None
    _sizes[path] = (size, found)
    return found


def _shown(sid: str, context: dict | None) -> tuple[dict | None, dict | None]:
    """The figures of the status line, and the context with the share it gives.

    The status line knows the window of every model. The tokens come from the
    transcript, which also tells of a compaction; where it has none, the status
    line's stand in.
    """
    status = status_line.read(sid)
    tokens, window = (_int(status.get(key)) for key in ("tokens", "window")) if status else (0, 0)
    if not context and tokens:
        context = {"tokens": tokens, "percent": None}
    if context and context["tokens"] and window:
        context = {**context, "percent": min(100, context["tokens"] * 100 // window)}
    return status and {key: status.get(key) for key in ("at", "model", "effort", "cost", "added", "removed", "elapsed", "api")}, context


def _branch(cwd: str | None) -> str | None:
    """The branch checked out where the session runs, read from .git/HEAD: no git process each poll.

    A worktree's .git is a file that names its folder in the main checkout. A detached HEAD gives its short hash.
    """
    if not cwd:
        return None
    for folder in (Path(cwd), *Path(cwd).parents):
        dot = folder / ".git"
        try:
            if dot.is_file():
                line = dot.read_text(encoding="utf-8").strip()
                dot = (folder / line.removeprefix("gitdir:").strip()) if line.startswith("gitdir:") else None
            if dot and dot.is_dir():
                head = (dot / "HEAD").read_text(encoding="utf-8").strip()
                return head.removeprefix("ref: refs/heads/") if head.startswith("ref:") else head[:8]
        except OSError:
            return None
    return None


def _checkout_name(checkout: Path) -> str:
    """The name a checkout has in the address of its spec pages: its folder's, with the one above it when two share it."""
    for name in (checkout.name, f"{checkout.parent.name}-{checkout.name}"):
        if checkouts.setdefault(name, checkout) == checkout:
            return name
    return ""


def _worked(sid: str) -> tuple[str, str] | None:
    """The feature and the checkout of the last file the session changed, from the feature gate's log.

    The gate (analytics/hooks/feature_gate.py) sees commits made in a shell too. The folder the
    session is in says less: it follows every `cd`.
    """
    log = places.folder() / "analytics" / "sessions" / sid / "edits.jsonl"
    try:
        row = json.loads(log.read_text(encoding="utf-8", errors="replace").splitlines()[-1])
        return row["feature"], row["checkout"]
    except (OSError, ValueError, LookupError, TypeError):
        return None  # nothing changed yet, or the line is being written


def _state(path: Path) -> str | None:
    """What the `state` line in the block at the top of a document says: draft, final. None when it has none."""
    try:
        with path.open(encoding="utf-8", errors="replace") as file:
            lines = file.read(FRONT_CHARS).splitlines()
    except OSError:
        return None
    if not lines or lines[0].strip() != "---":
        return None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        key, _, value = line.partition(":")
        if key.strip() == "state":
            return value.strip().strip("\"'") or None
    return None


def document_states(spec: Path) -> dict[str, str | None]:
    """The state of each document a feature's folder holds, by its type (walter-worker-swarm DSGN-L).

    A type with no document has no entry; a document with no `state` line has None. The document
    of a type is the file named after the feature, or the first one where no file has that name.
    """
    found = {}
    for kind in spec_progress.SOFTWARE:
        files = sorted((spec / kind).glob("*.md"), key=lambda path: (path.name != f"{spec.name}-{kind}.md", path.name))
        if files:
            found[kind] = _state(files[0])
    return found


def _work(edited: str | None, cwd: str | None, worked: tuple[str, str] | None = None,
          captured: str | None = None) -> dict:
    """The feature a session works on, with the addresses of its pages, the state of its documents, and the length of its rule files."""
    try:
        spec, rules, checkout = spec_progress.of_session(edited, cwd, worked, captured)
    except OSError:
        return {"spec": None, "rules": {}, "documents": None}  # a document was removed while it was being read
    name = _checkout_name(checkout) if checkout else ""
    # A tile leads to the file on the disk, and the feature's name to its built pages, when there are any.
    local = f"/local/{quote(name)}/" if name else None
    if spec and spec.get("documents"):
        documents = [{"type": d["type"], "lines": d["lines"], "stale": d["stale"], "path": str(checkout / d["file"]),
                      "url": local + quote(d["file"]) if local else None} for d in spec["documents"]]
        built = next((d["page"] for d in spec["documents"] if d["page"]), None)
        spec = {**spec, "documents": documents,
                "url": f"/checkouts/{quote(name)}/{quote(built)}" if name and built else documents[0]["url"]}
    return {"spec": spec, "rules": {**rules, "folder": str(checkout) if checkout else None, "url": local},
            "documents": document_states(Path(spec["path"])) if spec and spec.get("path") else None}


def _tasks(team: str) -> dict[str, str]:
    """The task each member of a team works on now, by the member's name there.

    Claude Code keeps a team's tasks as ~/.claude/tasks/<team>/<N>.json. A member's task is the
    one it owns that is in progress, the lowest number first. A file that cannot be read, or
    holds something else, is passed over.
    """
    doing: dict[str, str] = {}
    if Path(team).name != team:
        return doing  # a name with a folder in it is no team's
    folder = Path.home() / ".claude" / "tasks" / team
    for path in sorted(folder.glob("*.json"), key=lambda path: (len(path.name), path.name)):
        try:
            task = json.loads(path.read_text(encoding="utf-8"))
            owner = task.get("owner") or task["metadata"]["owner"]
            if task["status"] == "in_progress" and isinstance(owner, str) and isinstance(task["subject"], str):
                doing.setdefault(owner, task["subject"])
        except (OSError, ValueError, LookupError, TypeError, AttributeError):
            continue
    return doing


def _teams(sids: list[str], seen: dict[str, tuple] | None = None) -> dict[str, dict]:
    """Each session's team, its name there, its lead's session and its task, and whether it leads a team (walter-worker-swarm DSGN-L).

    The database has the first three for a teammate. A session leads a team when a member there names it as its
    lead, or when the team its id names has a member whose lead is not known. A lead whose row is not stored yet is looked for among the sessions given. `seen`
    has the team and the name of the teammates that run, which stand in for a row not stored yet. A session that used a
    skill of a lead is one too, before it has a teammate.
    """
    if not sids:
        return {}
    marks = ",".join("?" * len(sids))
    conn = queries_v2.get_db()
    try:
        stored = {row[0]: tuple(row)[1:] for row in conn.execute(
            f"SELECT id, team, agent_name, lead_session FROM sessions WHERE id IN ({marks})", sids)}
        led = {row[0] for row in conn.execute(
            f"SELECT DISTINCT team FROM sessions WHERE lead_session IS NULL AND team IN ({marks})", [roster.PREFIX + sid[:8] for sid in sids])}
        led |= {row[0] for row in conn.execute(f"SELECT DISTINCT lead_session FROM sessions WHERE lead_session IN ({marks})", sids)}
    finally:
        conn.close()
    seen = {sid: member for sid, member in (seen or {}).items() if not stored.get(sid, (None,))[0]}
    led |= {team for team, _ in seen.values()}
    found, doing = {}, {}
    for sid in sids:
        team, name, lead = (*seen[sid], None) if sid in seen else stored.get(sid, (None, None, None))
        prefix = roster.lead_prefix(team)
        if prefix and not lead:
            lead = next((other for other in sids if other != sid and other.startswith(prefix)), None)
        if team and name and team not in doing:
            doing[team] = _tasks(team)
        found[sid] = {"team": team, "agent_name": name, "lead": sid in led or roster.PREFIX + sid[:8] in led or not team and roster.marked(sid), "lead_session": lead,
                      "task": doing[team].get(name) if team and name else None}
    return found


def _led(folders: set[str]) -> dict[str, str]:
    """The project each of these folders holds the checkouts of (walter-worker-swarm DSGN-L); the others are left out."""
    folders = {f for f in folders if f.rstrip("/").endswith(CONTAINER)}
    if not folders:
        return {}  # the usual case: the catalog is not read
    try:
        catalog = [{"name": p.name, "local_path": p.local_path} for p in config.load_project_catalog().projects]
    except Exception:  # noqa: BLE001 - a catalog that cannot be read costs the mark, not the page
        return {}
    return {f: name for f in folders if (name := led_project(f, catalog))}


def live_sessions(now: float | None = None, quick: bool = False) -> dict:
    """Every session that had an event in the last two days: its state and its totals so far.

    A record counts the prompts and tool calls since the last Stop, and the
    database holds everything up to that Stop, so the two are added. Active
    time grows with the turn that is running. A running session no hook has
    written a record for is listed with the state Claude Code gives it, and
    the time it started stands for its last event.

    `quick` is for the hook that runs at every message: who runs, where and in which state. The pane, the tab,
    the context and the documents are left out, because finding them took over two seconds on a Mac.
    """
    now = time.time() if now is None else now
    try:
        paths = [p for p in live_dir().iterdir() if not p.name.startswith(".")]
    except OSError:
        paths = []  # no hook has written a record yet
    records, files, silent = {}, {}, set()
    for path in paths:
        try:
            record = _read(path)
        except OSError:
            continue  # replaced or removed while it was being read
        if not record.get("state"):
            continue
        if now - _int(record.get("last")) <= RECENT_S:
            records[path.name], files[path.name] = record, path
        else:
            silent.add(path.name)
    alive, watched = (_quick(), False) if quick else running(now)
    for sid, entry in (alive or {}).items():
        if sid in records or sid in silent:
            continue
        started = _int(entry.get("startedAt")) / 1000  # Claude Code gives it in milliseconds
        if not started or now - started <= RECENT_S:
            records[sid] = {"state": STATUS.get(entry.get("status"), "unknown"), "cwd": entry.get("cwd") or ""}
    totals = queries_v2.session_totals(list(records))
    # The record has the spec written to since the hooks that keep it were installed; the database, the one before.
    edited = queries_v2.edited_specs([sid for sid, r in records.items() if not r.get("spec")])
    teams = _teams(list(records), {sid: (e["team"], e["name"]) for sid, e in (alive or {}).items() if e.get("team")})
    folders = {sid: r.get("cwd") or (alive or {}).get(sid, {}).get("cwd") or "" for sid, r in records.items()}
    led = _led(set(folders.values()))
    of_codex = [] if quick else [sid for sid, r in records.items() if r.get("agent") == "codex" and r["state"] in OPEN]
    codex_panes = _codex_panes(of_codex) if of_codex else {}
    of_opencode = {} if quick else {sid: r for sid, r in records.items() if r.get("agent") == "opencode" and r["state"] in OPEN}
    opencode_panes = _opencode_panes(of_opencode) if of_opencode else {}
    asked = {} if quick else asked_models.on_cards(now)
    sessions = []
    for sid, record in records.items():
        state, last = record["state"], _int(record.get("last"))
        since = _int(record.get("since")) or last or None
        entry = (alive or {}).get(sid) or codex_panes.get(sid) or opencode_panes.get(sid, {})
        background, agent = bool(entry.get("background")), record.get("agent") or "claude-code"
        if agent in ("codex", "opencode"):  # None: its process is not known
            runs = process_runs(places.folder() / "analytics" / "sessions" / sid) if state in OPEN else None
            gone = runs is False
        else:
            runs, gone = entry and not entry.get("unsure"), alive is not None and not entry
        if runs:
            says = "idle" if background else STATUS.get(entry.get("status"), state)
            if says == "ended" and now - last > NEW_S:
                says = "unknown"  # it runs, and its record was closed while it was not seen
            if says != state:
                state, since = says, last or None
        elif state not in OPEN or (now - last <= NEW_S and not (gone and agent == "opencode")):  # its process is written first
            pass
        elif not gone:
            if state != "idle" and now - last > STALE_S:
                # No event fires when a process is killed, so a silent record is not trusted.
                state, since = "unknown", last
        else:
            # Closed with no SessionEnd. Seen running a moment ago: it closed now.
            # Otherwise the last event is the latest it is known to have run.
            state, since = "ended", int(now) if watched else last
            _close(files[sid], record, since)
        db = totals.get(sid, {})
        if "ready" not in record:
            # No Stop since the hooks that record it were installed: the database has the last reply.
            known = _ending(db.get("last_reply"))
            record = {**record, **known} if state == "idle" else {**record, "reply": record.get("reply") or known.get("reply")}
        question, ready = record.get("question") or None, None
        if state == "idle" and record.get("ready"):
            state, ready = "ready", record["ready"]
        elif state == "idle" and question:
            state = "waiting"  # the reply ended with a question; since is when it was asked
        elif record.get("tool") == ("question" if agent == "opencode" else "AskUserQuestion"):
            question = record.get("detail") or None  # a choice the session has put before the user
        if state == "idle" and background:
            state = "working"  # it asks nothing, and its program works on
        ask = _ask(sid, agent, entry, state, question) if not quick and state in ("waiting", "idle", "ready") else None
        if agent in ("codex", "opencode") and not quick and state == "waiting" and not ask:
            state = "working"  # the approval was given in the terminal or here, and the turn runs
        elif agent == "codex" and state == "working" and entry.get("pane"):
            # No event tells of the question of this tool, nor of the second approval that one reply needs.
            asks = record.get("tool") == "request_user_input"
            ask = _ask(sid, agent, entry, "waiting" if asks else state, None)
            ask = ask if asks or ask and ask["kind"] == "permission" else None
            state = "waiting" if ask else state
        active = db.get("duration_min")
        counted = bool(db) or sid in files  # else no hook and no import has seen it, and nothing was counted
        turn = _int(record.get("turn"))
        if state == "working" and turn and not background:
            active = (active or 0) + (now - turn) / 60
        status, context = (None, None) if quick else _shown(sid, _context(sid, agent) if state != "ended" else None)
        cwd = folders[sid] or None
        project = led.get(folders[sid]) or db.get("project") or project_from_cwd(record.get("cwd") or "") or None
        checkout = str(spec_progress.checkout_of(Path(cwd))) if cwd else None
        captured = (db.get("feature") or codex.captured_feature(sid) or "") if agent == "codex" and not quick else None
        sessions.append({
            "id": sid,
            "agent": agent,
            "state": state,
            "since": since,
            "last": last,
            # The pane the process is in now; for a closed session, the name its last event recorded. The hooks of Codex
            # can run in a server of all windows, so what they record can be the name of another window.
            "tmux": entry.get("tmux") or agent != "codex" and record.get("tmux") or None,
            "tmux_position": entry.get("tmux_position"),
            "tab": entry.get("tab"),  # the name of the terminal program's tab it is open in
            "place": place(project, checkout, folders[sid] in led),
            "name": entry.get("name") or None,
            "waiting_for": entry.get("waitingFor") if state == "waiting" else None,
            "question": question if state in ("waiting", "ready") else None,
            # What it waits on as its screen shows it, with the answers to send (DSGN-DF); a session at
            # its empty prompt takes a new prompt, and the one Claude Code suggests (DSGN-DK).
            "ask": ask,
            "ready_for": ready,  # merge, pr, commit, review or done
            "context": context if state != "ended" else None,
            "status": status,
            # What Claude said last: what it asks now, else how its last reply ended.
            "reply": (question if state == "waiting" else None) or record.get("reply") or None,
            # The record has the prompt of the turn that runs; the database, the one before the last Stop.
            "prompt": record.get("prompt") or " ".join((db.get("last_prompt") or "").split())[:PROMPT_CHARS] or None,
            "tool": (ask or {}).get("tool") or record.get("tool") or None,
            "detail": (ask or {}).get("detail") or record.get("detail") or None,
            "background": background,  # the turn has ended, and a program it started still runs
            "project": project,
            # The folder it runs in, and the branch there: what the status line shows.
            "cwd": cwd,
            "branch": _branch(cwd),
            # The top of the repository that folder is in: the page groups a project's sessions by it.
            "checkout": checkout,
            "above_checkouts": folders[sid] in led,  # it runs in its project's folder of checkouts
            **teams[sid],  # team, agent_name, lead, lead_session and task
            "prompts": (db.get("prompts") or 0) + _int(record.get("prompts")) if counted else None,
            "tool_count": (db.get("tool_count") or 0) + _int(record.get("tools")) if counted else None,
            "active_min": active,
            **({} if quick else {"asks": asked_models.card(asked.get(sid, []), state, now)}),  # the models it asked with `ww ask` (swarm DSGN-AG)
            **({} if quick else _work(record.get("spec") or edited.get(sid), cwd, _worked(sid), captured)),
        })
    if quick:
        return {"now": now, "sessions": sessions}
    ran = by_script([{"id": s["id"], "cwd": records[s["id"]].get("cwd"), "prompts": s["prompts"]} for s in sessions])
    for session in sessions:
        session["by_script"] = session["id"] in ran
    global _lines
    _lines = {s["id"]: (s["project"] or "", (s["ask"] or {}).get("suggestion"), s["agent"]) for s in sessions}
    return {"now": now, "sessions": sessions}


def place(project: str | None, checkout: str | None, above: bool = False) -> str | None:
    """The first name of a card: its project, or the folder of the worktree when that names the project too."""
    folder = Path(checkout).name if checkout and not above else ""
    return folder if not project or project.casefold() in folder.casefold() else project


def line(sid: str) -> tuple[str, str | None, str] | None:
    """What the line to type in on a session's card is completed for: the session's project, the prompt suggested in it, its agent.

    From the last live states, because reading every pane again at each pause in typing would take too long.
    """
    if sid not in _lines:
        live_sessions()
    return _lines.get(sid)


def answer(sid: str, seen: str, key: str | None, text: str | None) -> tuple[int, str]:
    """Gives one answer to what a session waits on. Returns an HTTP status and what stopped it, if anything.

    Claude Code is asked again (for Codex, the titles of the panes) and the pane read again first (for OpenCode, its door
    is asked), so that a key goes only to the question the owner saw (`seen` is its mark). From that last reading until
    the question is gone from the screen no other answer goes to the pane, from the page or from a terminal dashboard.
    """
    _list["at"] = 0.0  # ask again: a key must not go to a session that has moved on
    now = time.time()
    sessions = live_sessions(now)["sessions"]
    session = next((s for s in sessions if s["id"] == sid), None)
    agent = session and session.get("agent")
    if agent == "opencode":
        places_now = _opencode_panes({sid: _read(live_dir() / sid)})
    else:
        places_now = _codex_panes([s["id"] for s in sessions if s.get("agent") == "codex"]) if agent == "codex" else running(now)[0]
    entry = (places_now or {}).get(sid) or {}
    pane = entry.get("pane")
    ask = session and session.get("ask")
    if not session or not pane:
        return 409, "The session is no longer in its tmux pane."
    if not ask:
        return 409, "The session no longer waits on a question it can be answered on from here."
    # The other sessions were read since: the pane is looked at once more, as the last thing before the key.
    def look() -> dict:
        return _ask(sid, agent, entry, session["state"], session["question"]) or {}

    file = places.folder() / "analytics" / "answers" / f"{pane}.lock"
    stopped = None
    try:
        places.mkdir(file.parent)
        with file.open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            lock.seek(0)
            try:
                last = float(lock.read() or 0)  # when the last answer was given
            except ValueError:
                last = 0
            if now < last <= time.time():  # after this one was asked for
                return 409, "Another answer was just given to this session. Nothing was sent."
            now_asked = ask["mark"] == seen and look()
            if not now_asked or now_asked["mark"] != seen:
                return 409, "The session has moved on to another question."
            if now_asked.get("held"):
                return 409, f"Nothing was sent: {now_asked['held']}."
            stopped = opencode_asks.send(sid, entry, ask, key, text) if agent == "opencode" else answers.send(pane, ask, key, text)
            for _ in range(40 if ask["kind"] in ("permission", "choice") and not stopped else 0):
                if look().get("mark") != seen:  # the next answer must not meet the old screen
                    break
                time.sleep(0.05)
            lock.truncate(0)
            lock.write(str(time.time()))
    except BlockingIOError:
        return 409, "Another answer is just being given to this session. Nothing was sent."
    except OSError as error:
        if stopped is None:  # else only the time of the answer could not be written down
            return 409, f"Nothing was sent: {file} cannot be locked ({error})."
    return (409 if stopped else 200), stopped
