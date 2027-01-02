"""`ww check` — is the walter-worker installation on this machine working.

Meant for a timer (`ww service install`). The quick checks run every half
hour. The test run, twice a day, exists only on a machine that names a source
checkout in the setting check.tests_checkout: an installed package has no test
suite of its own. Each writes a small result file under ~/.ww/status/,
and the SessionStart hook reads those files, so a failure is seen at the start
of the next session instead of in a log nobody opens.

The two scripts this replaces asked the dashboard on a port it had left and
reported it down 3124 times; the one true thing they reported, a failing test,
was read by nobody.

Everything here must work in cron's environment: PATH is /usr/bin:/bin, and
there is no session bus, so tools are run as `python -m ...` and the dashboard
is asked over HTTP, not through `systemctl --user`.
"""

from __future__ import annotations

import importlib.util
import json
import os
import plistlib
import re
import shlex
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import click

from . import places, project_files, settings
from .migrate import OLD_HOOK_PATH as HOOKS_MARK
from .migrate import claude_dir

#: A finished reply is stored within seconds; one still missing after this long will not come.
MAX_LAG_HOURS = 2
TEST_TIMEOUT = 600
#: tmux saves once a minute; a session that is still in no save after this long is not being saved.
MAX_UNSAVED_SECONDS = 600

Result = tuple[bool, str] | None  # None: the check does not apply here


def status_dir(home: Path) -> Path:
    return places.folder() / "status"


def _shown(path: Path, home: Path) -> str:
    return f"~/{path.relative_to(home)}" if path.is_relative_to(home) else str(path)


def dashboard_port(home: Path) -> int | None:
    """The port in the dashboard service, or None when there is none.

    The service of `ww service install` comes first, then the old hand-made unit.
    """
    from . import service
    plist = service.launchd_dir(home) / f"{service.LD_DASHBOARD}.plist"
    if plist.is_file():
        args = plistlib.loads(plist.read_bytes()).get("ProgramArguments", [])
        return int(args[args.index("--port") + 1]) if "--port" in args[:-1] else 8099
    units = service.systemd_dir(home)
    unit = next((u for u in (units / service.SD_DASHBOARD, units / service.HANDMADE_UNIT)
                 if u.is_file()), None)
    if unit is None:
        return None
    port = 8099
    files = [unit, *sorted(Path(str(unit) + ".d").glob("*.conf"))]
    for f in files:  # a drop-in overrides the unit, so the last match wins
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*ExecStart=.*--port[ =](\d+)", line)
            if m:
                port = int(m.group(1))
    return port


def check_dashboard(home: Path) -> Result:
    port = dashboard_port(home)
    if port is None:
        return None
    try:
        # Past the proxy of the environment: its error page for a dashboard that is down is a reply too.
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        direct.open(f"http://127.0.0.1:{port}/", timeout=15).close()
    except urllib.error.HTTPError as e:
        if e.code == 503:  # our dashboard says why it is closed (dashboard/app.py)
            why = e.read(500).decode("utf-8", "replace").split("\n")[0]
            return False, f"port {port}: {why or 'the answer is 503'}"
        # 401 with a password set: it answered, so it is up
    except (urllib.error.URLError, OSError) as e:
        return False, f"no answer on port {port} ({getattr(e, 'reason', e)})"
    return True, f"answers on port {port}"


def plugin_hooks(home: Path) -> tuple[int, list[str]] | None:
    """The walter-worker plugin's hooks: how many its hooks/hooks.json lists, and the files they name that are missing.

    The plugin is found through installed_plugins.json; None when it is not installed.
    """
    from . import migrate
    roots = migrate.installed_paths(home, "walter-worker")
    if not roots:
        return None
    root = roots[0]
    try:
        data = json.loads((root / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0, ["hooks/hooks.json"]
    commands = [h.get("command") or "" for _, _, h in migrate.hook_entries(data)]
    missing = [tok.strip('"\'') for c in commands for tok in c.split()
               if "${CLAUDE_PLUGIN_ROOT}/" in tok
               and not Path(tok.strip('"\'').replace("${CLAUDE_PLUGIN_ROOT}", str(root))).is_file()]
    return len(commands), missing


def _hooks_off(doc: dict, plugin: bool) -> str | None:
    """The setting in settings.json that keeps Claude Code from running our hooks, or None."""
    if doc.get("disableAllHooks") is True:
        return "disableAllHooks is true"
    enabled = doc.get("enabledPlugins")
    states = [on for name, on in enabled.items() if name.split("@")[0] == "walter-worker"] if isinstance(enabled, dict) else []
    if plugin and states and not any(states):
        return "the walter-worker plugin is turned off (enabledPlugins)"
    return None


def check_hooks(home: Path) -> Result:
    """The plugin's hooks (installed_plugins.json) and the old install's hooks in settings.json."""
    settings = claude_dir(home) / "settings.json"
    installed = (places.folder() / "install-manifest.json").is_file()
    plugin = plugin_hooks(home)
    ours: list[str] = []
    missing: list[str] = []
    off = None
    if settings.is_file():
        try:
            doc = json.loads(settings.read_text(encoding="utf-8"))
            off = _hooks_off(doc, plugin is not None)
            hooks = doc.get("hooks") or {}
            commands = [h.get("command") or "" for groups in hooks.values()
                        for g in groups for h in (g.get("hooks") or [])]
        except (ValueError, AttributeError, TypeError):
            return False, f"{_shown(settings, home)} could not be read"
        ours = [c for c in commands if HOOKS_MARK in c]
        missing = [tok for c in ours for tok in c.split()
                   if HOOKS_MARK in tok and not Path(os.path.expanduser(tok)).is_file()]
    elif installed and plugin is None:
        return False, f"{_shown(settings, home)} is missing"
    if plugin is not None:
        missing += plugin[1]
    if not ours and not (plugin and plugin[0]):
        # An empty list is what a wiped settings.json looks like.
        if installed or plugin is not None:
            return False, "no coworker hook is listed in settings.json or the plugin"
        return None
    if off:
        return False, f"no walter-worker hook runs: in {_shown(settings, home)}, {off}"
    if missing:
        return False, "hook file missing: " + ", ".join(Path(m).name for m in missing)
    found = ([f"{plugin[0]} plugin hooks"] if plugin and plugin[0] else []) + \
        ([f"{len(ours)} hooks in settings.json"] if ours else [])
    return True, ", ".join(found) + " listed, every file is there"


_CODEX_PLUGIN = "walter-worker@walter-worker"


def _codex_hook_metadata(executable: str, codex_home: Path, home: Path) -> list[dict]:
    """Ask the local client for its computed hook state without opening a thread."""
    client, server = socket.socketpair()
    with client, server, subprocess.Popen(
        [executable, "app-server", "--listen", "stdio://"],
        stdin=server, stdout=server, stderr=subprocess.DEVNULL,
        cwd=home, env={**os.environ, "HOME": str(home), "CODEX_HOME": str(codex_home)},
    ) as process, client.makefile("rb") as replies:
        server.close()
        deadline = time.monotonic() + 10

        def request(message: dict) -> dict:
            client.settimeout(max(0.001, deadline - time.monotonic()))
            client.sendall(json.dumps(message).encode() + b"\n")
            while time.monotonic() < deadline:
                client.settimeout(max(0.001, deadline - time.monotonic()))
                line = replies.readline()
                if not line:
                    break
                reply = json.loads(line)
                if reply.get("id") == message["id"]:
                    return reply["result"]
            raise TimeoutError("Codex app server did not answer")

        try:
            request({"id": 1, "method": "initialize", "params": {
                "clientInfo": {"name": "walter-worker-check", "version": "1"},
                "capabilities": {"experimentalApi": True},
            }})
            client.sendall(b'{"method":"initialized"}\n')
            result = request({"id": 2, "method": "hooks/list", "params": {"cwds": [str(home)]}})
            return [hook for entry in result["data"] for hook in entry["hooks"]
                    if hook.get("pluginId") == _CODEX_PLUGIN]
        finally:
            process.kill()


def check_codex_hooks(home: Path) -> Result:
    """Report Codex separately because its hook trust is independent of Claude Code."""
    codex_home = Path(os.environ.get("CODEX_HOME") or home / ".codex").absolute()
    executable = shutil.which("codex")
    config = codex_home / "config.toml"
    if executable is None and not config.is_file():
        return None
    try:
        doc = tomllib.loads(config.read_text(encoding="utf-8")) if config.is_file() else {}
        plugin = doc.get("plugins", {}).get(_CODEX_PLUGIN)
        features = doc.get("features", {})
    except (OSError, ValueError, AttributeError):
        return False, f"{_shown(config, home)} could not be read"
    review = "open /hooks in Codex to review Walter Worker hooks"
    if plugin is None:
        return False, "Walter Worker plugin is missing from Codex config"
    if isinstance(plugin, dict) and plugin.get("enabled") is False:
        return False, "Walter Worker plugin is disabled in Codex config"
    if isinstance(features, dict) and any(features.get(key) is False for key in ("hooks", "codex_hooks")):
        return False, f"Codex hooks are disabled in config; {review}"
    if executable is None:
        return False, f"could not verify trust (codex is not on PATH); {review}"
    try:
        hooks = _codex_hook_metadata(executable, codex_home, home)
        states = [h["trustStatus"] for h in hooks]
        enabled = [h["enabled"] for h in hooks]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False, f"could not verify trust (Codex hook metadata unavailable); {review}"
    if not hooks:
        return False, f"Codex lists no Walter Worker hooks (plugin missing or hooks disabled); {review}"
    problems = [f"{enabled.count(False)} disabled"] if False in enabled else []
    for state in ("untrusted", "modified"):
        if state in states:
            problems.append(f"{states.count(state)} {state}")
    if set(states) - {"trusted", "managed", "untrusted", "modified"}:
        problems.append("unknown trust status")
    if problems:
        return False, f"{', '.join(problems)}; {review}"
    return True, f"{len(hooks)} Walter Worker hooks enabled and trusted"


def _finished_replies(transcript: Path):
    """When the last text of each finished reply was written. Opening a session writes to the file too, but ends no reply.

    A session a script started is left out: it can have its hooks off.
    """
    said = None
    with transcript.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if '"turn_duration"' not in line and '"text"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("entrypoint") != "cli" or not entry.get("timestamp"):
                continue
            if entry.get("subtype") == "turn_duration" and said:
                yield said
                said = None
            elif entry.get("type") == "assistant" and any(b.get("type") == "text" for b in entry["message"]["content"]):
                said = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00"))


def check_session_data(home: Path) -> Result:
    """Do finished replies still reach analytics.db."""
    transcripts = list((claude_dir(home) / "projects").glob("*/*.jsonl"))
    if not transcripts:
        return None
    db = settings.chosen_path("session.storage.path") or places.folder() / "analytics" / "analytics.db"
    if not db.is_file():
        return False, "analytics.db is missing"
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            # Claude Code's replies only: a newer message of another tool, or a prompt, says nothing about them.
            row = con.execute("select max(m.ts) from messages m join sessions s on s.id = m.session_id "
                              "where s.ide = 'claude-code' and m.type = 'assistant'").fetchone()
        finally:
            con.close()
        stored = datetime.fromisoformat(row[0].replace("Z", "+00:00"))
        if stored.tzinfo is None:
            stored = stored.replace(tzinfo=timezone.utc)
    except (sqlite3.Error, AttributeError, TypeError, ValueError):
        return False, "analytics.db holds no reply of Claude Code with a readable time"
    missing = [at for t in transcripts if t.stat().st_mtime > stored.timestamp() for at in _finished_replies(t) if at > stored]
    lag = (time.time() - min(missing).timestamp()) / 3600 if missing else 0
    if lag > MAX_LAG_HOURS:
        return False, f"no reply was stored since one that ended {lag:.0f} hours ago"
    return True, "session messages are reaching analytics.db"


def _epoch_ms(iso: str) -> int:
    """closed_at in epoch milliseconds, reading a time without an offset as local time, as the importer wrote it."""
    from .analytics.normalize import utc_iso

    at = datetime.fromisoformat(utc_iso(iso).replace("Z", "+00:00"))
    return round(at.timestamp() * 1000)


def check_opencode_data(home: Path) -> Result:
    """Do the sessions of OpenCode still reach analytics.db.

    The plugin starts an import when a turn ends (after-turn.ts), as the Stop hook does for Claude Code.
    OpenCode keeps no transcript, so the importer reads opencode.db and stores each session with the time
    it last changed (closed_at). A session of the user's that changed after what is stored of it, or is not
    stored at all, and has not changed for MAX_LAG_HOURS since, is a turn nothing imported. Each session is
    compared with its own row: one imported later does not cover another that was left out. A session that
    changes still is in a turn. Only where the support is on, as the import is.
    """
    from . import config
    try:
        if not config.opencode_enabled():
            return None
    except Exception:  # noqa: BLE001 - a damaged coworker.yaml does not say whether the support is on
        return None
    from .analytics.auto_import import OPCODE_DB
    if not OPCODE_DB.exists():
        return None
    db = settings.chosen_path("session.storage.path") or places.folder() / "analytics" / "analytics.db"
    if not db.is_file():
        return False, "analytics.db is missing"
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            rows = con.execute("SELECT id, closed_at FROM sessions WHERE ide = 'opencode'").fetchall()
        finally:
            con.close()
        stored = {sid: _epoch_ms(closed) for sid, closed in rows if closed}
        oc = sqlite3.connect(f"file:{OPCODE_DB}?mode=ro", uri=True)
        try:
            # A sub-agent's changes count in the session that started it, so the sessions of the user are asked.
            changed = oc.execute("SELECT id, time_updated FROM session WHERE parent_id IS NULL").fetchall()
        finally:
            oc.close()
    except (sqlite3.Error, AttributeError, TypeError, ValueError):
        return False, f"{_shown(db, home)} or opencode.db could not be read"
    quiet = (time.time() - MAX_LAG_HOURS * 3600) * 1000
    missed = sorted(at for sid, at in changed if at and stored.get(sid, 0) < at < quiet)
    if not missed:
        return True, "OpenCode sessions are reaching analytics.db"
    n = len(missed)
    since = time.strftime("%Y-%m-%d %H:%M", time.localtime(missed[0] / 1000))
    update = f"sh {_shown(places.folder() / 'src' / 'walter-worker' / OPENCODE_SCRIPT, home)} update"
    return False, (f"{n} session{'s' if n > 1 else ''} of OpenCode changed since {since} and {'are' if n > 1 else 'is'} "
                   f"not in analytics.db; run ww analytics once to import {'them' if n > 1 else 'it'} now. The plugin "
                   f"imports after each turn, so when this comes back it is not the one of this ww: update it with "
                   f"{update}, and then quit OpenCode and start it again")


def check_claude_state(home: Path) -> Result:
    """~/.claude.json still holds Claude Code's own state, not only MCP servers.

    With CLAUDE_CONFIG_DIR set, Claude Code keeps that file inside the folder it names.
    """
    path = (claude_dir(home) if os.environ.get("CLAUDE_CONFIG_DIR") else home) / ".claude.json"
    if not path.is_file():
        return None
    doc = None
    for attempt in range(2):  # Claude Code rewrites the file about once a minute
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            break
        except (OSError, ValueError):
            if attempt == 0:
                time.sleep(0.5)
    if not isinstance(doc, dict):
        return False, f"{_shown(path, home)} does not hold a JSON object"
    if set(doc) <= {"mcpServers"}:
        return False, f"{_shown(path, home)} holds only MCP servers; the rest of Claude Code's state is gone"
    return True, f"{_shown(path, home)} holds {len(doc)} keys"


def _unsaved_sessions(home: Path) -> list[str]:
    """Sessions open for more than ten minutes that the last save, itself older than that, does not hold.

    A save that changes nothing is deleted by tmux-resurrect, so the age of the last one alone says
    nothing. And tmux saves only while it draws a status bar: without a terminal attached none is due.
    """
    from . import tmux_block
    before = time.time() - MAX_UNSAVED_SECONDS
    clients = tmux_block._tmux("list-clients", "-F", "#{client_created}").stdout.split()
    if not any(int(created) < before for created in clients):
        return []
    # The server's environment, because the plugin looks up the folder of the saves there, not in cron's.
    environ = dict(line.partition("=")[::2] for line in
                   tmux_block._tmux("show-environment", "-g").stdout.splitlines())
    last = tmux_block.saves(home, environ) / "last"
    saved = set()
    if last.is_file():
        if last.stat().st_mtime > before:
            return []
        saved = {line.split("\t")[1] for line in last.read_text(encoding="utf-8", errors="replace").splitlines()
                 if line.startswith(("pane\t", "grouped_session\t"))}
    listed = tmux_block._tmux("-u", "list-sessions", "-F", "#{session_created} #{session_name}").stdout
    sessions = [line.split(" ", 1) for line in listed.splitlines()]
    # A save can hold "_" for each letter that is not ASCII, so such a name cannot be compared.
    return [name for created, name in sessions if int(created) < before and name.isascii() and name not in saved]


def check_tmux(home: Path) -> Result:
    """tmux, its two plugins and the block are there, and the running server saves its sessions."""
    from . import setup_steps, tmux_block
    if not tmux_block.setup_ran(home):
        return None
    wrong = []
    version = setup_steps.tmux_version()
    if not setup_steps.new_enough(version):
        wrong.append(f"tmux {version} is older than {'.'.join(map(str, setup_steps.TMUX_NEEDED))}" if version
                     else "tmux is missing")
    wrong += [f"{name} is missing or at another commit" for name in setup_steps.missing_plugins(home)]
    beyond = []     # what `ww setup` does not put right
    try:
        conf = tmux_block.conf_file(home)
        if not tmux_block.block_there(home):
            wrong.append(f"walter-worker's block is not in {conf}")
        if tmux_block.server_runs():
            if "continuum_save.sh" not in tmux_block._tmux("show-options", "-gv", "status-right").stdout:
                beyond.append("tmux saves nothing, because its status-right does not call continuum_save.sh. A status-right "
                              f"below walter-worker's block in {conf} replaces the one that saves. "
                              "To keep it and save all the same: ww setup, which offers the line to put below it")
            elif unsaved := _unsaved_sessions(home):
                beyond.append(f"not in the last save of tmux: {', '.join(unsaved)}")
    except (OSError, subprocess.TimeoutExpired) as e:
        beyond.append(str(e))
    if wrong:
        wrong[-1] += ". To put it right: ww setup"
    if wrong or beyond:
        return False, "; ".join(wrong + beyond)
    return True, f"tmux {version}, its plugins and the block are in place"


#: safe.bareRepository came with git 2.38 (Documentation/RelNotes/2.38.0.adoc); an older git ignores it.
GIT_NEEDED = (2, 38)


def git_version() -> str | None:
    """The number `git --version` says, such as 2.39.5; None when there is no git."""
    try:
        said = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=10, check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    number = re.search(r"\d+\.\d+(?:\.\d+)?", said)
    return number[0] if number else None


def check_git(home: Path) -> Result:
    """git is 2.38 or later, so it does not use a bare repository found in a cloned folder."""
    version = git_version()
    if not version:
        return None
    needed = ".".join(map(str, GIT_NEEDED))
    if tuple(map(int, version.split(".")[:2])) < GIT_NEEDED:
        return False, (f"git {version} is older than {needed}: it ignores safe.bareRepository, so a bare repository "
                       f"inside a cloned folder can name a program that git runs. Install git {needed} or later")
    return True, f"git {version}"


#: The plugin in OpenCode renews its mark once a minute at most; the rest is for a slow start.
MAX_UNMARKED_SECONDS = 600
#: A session of OpenCode can be this old and still run the plugin of its start, which may leave no mark yet.
OLD_SESSION_SECONDS = 7 * 86400
OPENCODE_SCRIPT = "setup/opencode-cursor.sh"


def _changed_at(path: Path) -> float:
    """When the file was last written; 0 when it is not there."""
    return path.stat().st_mtime if path.is_file() else 0


def _registered_plugins(home: Path) -> list[Path]:
    """The folders of walter-worker's plugin that OpenCode's settings name. Those files can hold keys: nothing else is kept."""
    settings = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "opencode"
    files = [f for f in (settings / name for name in ("config.json", "opencode.json", "opencode.jsonc")) if f.is_file()]
    return [Path(found) for f in files for found in re.findall(
        r'"(?:file://)?(/[^"\n]*/\.opencode/coworker-analytics)(?:/|/index\.ts)?"', f.read_text(encoding="utf-8", errors="replace"))]


def _opencode_version(mark: Path) -> str:
    try:
        said = re.match(r"[\w.+-]{1,40}$", mark.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        said = None
    return f" in OpenCode {said[0]}" if said else ""


#: What OpenCode takes from the clone; the scripts call the `ww` that is built.
OPENCODE_PARTS = (".opencode/coworker-analytics", "skills", "src/ww/analytics/hooks")


def _files(source: Path) -> dict[str, bytes]:
    """The files under OPENCODE_PARTS, without what running them leaves."""
    return {str(f.relative_to(source)): f.read_bytes() for part in OPENCODE_PARTS for f in (source / part).rglob("*")
            if f.is_file() and not {"__pycache__", "node_modules"} & set(f.parts)}


def _is_another_version(clone: Path, home: Path, used: float) -> bool:
    """OpenCode was used after `ww` was built, and it loads another version of walter-worker from the clone."""
    from . import installer
    build = installer.read_build(home)
    try:
        source, built = Path(build["source"]), datetime.fromisoformat(build["built_at"]).timestamp()
        if used < built or build.get("editable") or installer.build_key(clone) == build["build_key"]:
            return False
        if source.resolve() == clone.resolve():  # the clone was changed after the build
            return True
        return source.is_dir() and not (source / ".git").exists() and _files(source) != _files(clone)
    except (OSError, KeyError, TypeError, ValueError):  # no build by the installer, or a file that cannot be read
        return False


def check_opencode_plugin(home: Path) -> Result:
    """walter-worker's plugin was loaded when OpenCode was last used on its screen, and is of the version of `ww`.

    Two times of files are compared: OpenCode's list of prompts, which is not read, and the plugin's mark (mark.ts).
    """
    from . import config
    try:
        if not shutil.which("opencode") or not config.opencode_enabled():
            return None
    except Exception:  # noqa: BLE001 - a damaged coworker.yaml does not say whether the support is on
        return None
    used = _changed_at(Path(os.environ.get("XDG_STATE_HOME") or home / ".local" / "state") / "opencode" / "prompt-history.jsonl")
    mark = home / places.OLD_FOLDER / "status" / "opencode-plugin"  # the plugin knows our folder by this name
    seen = _changed_at(mark)
    if not used or max(used, seen) > time.time() + MAX_UNMARKED_SECONDS:  # never used, or the clock was ahead
        return None
    version = _opencode_version(mark) if seen else ""
    plugins = [p for p in _registered_plugins(home) if p.is_dir()]
    clone = places.folder() / "src" / "walter-worker"
    update = f"sh {_shown(clone / OPENCODE_SCRIPT, home)} update"
    another = ""
    if any(p.parents[1].resolve() == clone.resolve() for p in plugins) and _is_another_version(clone, home, used):
        another = (f"OpenCode loads walter-worker from {_shown(clone, home)}, which is another version than ww; "
                   f"update both with {update}, and then quit OpenCode and start it again")
    if used <= seen + MAX_UNMARKED_SECONDS:
        return (False, another) if another else \
            (True, f"walter-worker's plugin was loaded{version} when OpenCode was last used")
    if used < _changed_at(config.GLOBAL_CONFIG) or \
            any(not 0 < _changed_at(p / "mark.ts") < used - OLD_SESSION_SECONDS for p in plugins):
        return (False, another) if another else None
    if mark.is_dir():
        return False, f"{_shown(mark, home)} is a folder, so walter-worker's plugin in OpenCode cannot leave its mark; delete it"
    last, at = (time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "never" for t in (seen, used))
    said = (f"OpenCode was used at {at} without walter-worker's plugin (last loaded: {last}{version}), "
            "so the edit gate and the PR mode are off there; ")
    if not plugins:
        return False, (f"{said}it is not installed: curl -fsSL https://raw.githubusercontent.com/cicidi/walter-worker/master/"
                       f"{OPENCODE_SCRIPT} | sh -s -- install, and then quit OpenCode and start it again")
    checkout = plugins[0].parents[1]
    todo = f"update it with {update}" if checkout.resolve() == clone.resolve() else f"update {_shown(checkout, home)}"
    todo = another or f"quit OpenCode and start it again; if this line stays, {todo}"
    log = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "opencode" / "log"
    return False, (f"{said}{todo}; if that does not help, OpenCode's log in {_shown(log, home)} may say why: search it for \"plugin\"")


# ── the names from before (walter-worker DSGN-L) ─────────────────────────────

#: The folder, a variable, the program or the Python package under its older name.
_OLD_NAME = re.compile(rf"{re.escape(places.OLD_FOLDER)}\b|\bCOWORKER_[A-Z]\w*|\bcoworker-(?:qdrant|dashboard)\b"
                       r"|(?<![\w.-])coworker(?=\.[a-z]|\s|\"|'|<|$)")


def _old_names(text: str) -> str:
    """The older names in a text, without the text around them: that can hold a password."""
    return ", ".join(dict.fromkeys(_OLD_NAME.findall(text)))


def _in_lines(what: str, lines: list[str]) -> list[str]:
    """One line for what holds these lines, or none."""
    found = {number: names for number, line in enumerate(lines, 1)
             if not line.lstrip().startswith(("#", ";")) and (names := _old_names(line))}
    return [f"{what}, line {', '.join(map(str, found))}: {_old_names(' '.join(found.values()))}"] if found else []


def _in_services(home: Path) -> list[str]:
    """Units, their drop-ins and LaunchAgents. One that `ww service install` wrote counts when `ww migrate names` would change it."""
    from . import migrate, service
    units, agents = service.systemd_dir(home), service.launchd_dir(home)
    own = {folder / name for folder in (units, agents) for name in
           (service.SD_DASHBOARD, service.SD_CHECK, service.SD_TIMER, service.SD_TESTS, service.SD_TESTS_TIMER,
            *(f"{label}.plist" for label in (service.LD_DASHBOARD, service.LD_CHECK, service.LD_TESTS)))}
    found = []
    for file in sorted([*units.glob("*.service"), *units.glob("*.timer"), *units.glob("*.d/*.conf"), *agents.glob("*.plist")]):
        if not file.is_file():
            continue
        text = file.read_bytes()
        if file not in own:
            found += _in_lines(_shown(file, home), text.decode("utf-8", "replace").splitlines())
        elif migrate.in_the_new_name(text) != text:
            found.append(f"{_shown(file, home)}, which this renews: ww migrate names")
    return found


def _in_tmux(home: Path) -> list[str]:
    """The user's own lines. The block and the shipped file are walter-worker's, and change with it."""
    from . import tmux_block
    found = []
    for file in (home / ".tmux.conf", home / ".config" / "tmux" / "tmux.conf"):
        if file.is_file():
            text = tmux_block._BLOCK.sub(lambda block: "\n" * block[0].count("\n"), tmux_block._read(file))
            found += _in_lines(_shown(file, home), text.splitlines())
    return found


def _in_memory_servers(home: Path) -> list[str]:
    path = (claude_dir(home) if os.environ.get("CLAUDE_CONFIG_DIR") else home) / ".claude.json"
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # the check "claude state" says so
        return []
    projects = state.get("projects") if isinstance(state, dict) else None
    held = [state, *(projects.values() if isinstance(projects, dict) else [])]
    servers = [(name, entry) for one in held if isinstance(one, dict) and isinstance(one.get("mcpServers"), dict)
               for name, entry in one["mcpServers"].items()]
    return list(dict.fromkeys(f"{_shown(path, home)}, MCP server {name}: {found}" for name, entry in servers
                              if (found := _old_names(json.dumps(entry)))))


def check_old_names(home: Path) -> Result:
    """What still uses a name from before, so the owner sees when the old names can go. It changes nothing.

    Only two folders with data fail: one of them is not read.
    """
    from . import service
    new, old = home / places.FOLDER, home / places.OLD_FOLDER
    if places.folder() == new and old.is_dir() and new.is_dir() and not old.samefile(new):
        return False, (f"{_shown(new, home)} is used, and {_shown(old, home)} is a second folder that is not read. "
                       "To put them together: ww migrate names --folder")
    said = [places.why_old() or f"the folder {_shown(old, home)}; ww migrate names --folder moves it to {_shown(new, home)}"
            ] if places.folder() == old and old.exists() else []
    qdrant = service.qdrant_units(home)
    if len(qdrant) == 2:
        said.append("the Qdrant service is there under both names, on one port and one store. Disable and delete "
                    f"the older one: systemctl --user disable --now {qdrant[1].stem} && rm {qdrant[1]}")
    elif qdrant and qdrant[0].stem == service.QDRANT_NAMES[1]:
        said.append(f"{_shown(qdrant[0], home)} has the older name; setup/qdrant/README.md says how to replace it")
    said += [f"the variable {name} is set" for name in places.old_variables()]
    said += _in_services(home) + _in_tmux(home) + _in_lines("crontab", service.crontab()) + _in_memory_servers(home)
    if not said:
        return None
    return True, "these are still in use, and a later version ends them:" + "".join(f"\n    {line}" for line in said)


# ── the data of an older install (DSGN-Y) ────────────────────────────────────


def check_old_data(home: Path) -> Result:
    """Projects and features in the older form, which nothing reads. Without them this check does not apply."""
    from . import old_layout
    found = old_layout.found()
    if not found:
        return None
    return False, (f"{' and '.join(found)} in {_shown(places.folder(), home)} came from an older install and are not read. "
                   "To convert them: ww migrate; to see first what it does: ww migrate --dry-run")


# ── the project's two files (walter-worker DSGN-W) ───────────────────────────

#: The first Claude Code that reads AGENTS.md.
READS_AGENTS = (2, 1, 281)


def _old_claude(home: Path) -> str:
    """The oldest Claude Code on this machine when it does not read AGENTS.md yet, with its path, or "". Cron's PATH is short."""
    folders = [*os.environ.get("PATH", "").split(os.pathsep), str(home / ".local" / "bin"), str(claude_dir(home) / "local")]
    found = []
    for program in {os.path.realpath(p) for at in folders if at and (p := shutil.which("claude", path=at))}:
        code, said = _run([program, "--version"], home, 20)
        number = re.match(r"\s*(\d+)\.(\d+)\.(\d+)", said) if code == 0 else None
        if number:
            found.append((tuple(map(int, number.groups())), program))
    if not found or min(found)[0] >= READS_AGENTS:
        return ""
    version, program = min(found)
    return (f"{_shown(Path(program), home)} is Claude Code {'.'.join(map(str, version))}, which does not read AGENTS.md: "
            f"update it to {'.'.join(map(str, READS_AGENTS))} or later")


def _no_hand_over(home: Path) -> str:
    """Why Claude Code gets no private file under its new name, or ""."""
    from . import migrate
    try:
        doc = json.loads((claude_dir(home) / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    root = next(iter(migrate.installed_paths(home, "walter-worker")), None)
    off = _hooks_off(doc if isinstance(doc, dict) else {}, root is not None)
    if off or not root:
        return off or "the walter-worker plugin is not installed"
    try:
        entries = (root / "hooks" / "hooks.json").read_text(encoding="utf-8")
    except OSError:
        entries = ""
    return "" if "on-private-context.sh" in entries else "the installed walter-worker plugin is older than that: update it"


def _of_checkout(checkout: Path, home: Path, hiding: dict[str, set[str]]) -> list[str]:
    """What is wrong with the private files of one checkout. What hides an AGENTS.md there goes into `hiding`."""
    said, git = [], (checkout / ".git").exists()
    listed = []
    # The ignored ones too: a private file is one. What lies in an ignored folder, such as node_modules, is nobody's work.
    for which in (["--cached", "--others", "--exclude-standard"], ["--others", "--ignored", "--exclude-standard", "--directory"]):
        listed += subprocess.run(["git", *project_files.SAFE, "-C", str(checkout), "ls-files", "-z", *which], capture_output=True, text=True,
                                 errors="surrogateescape", timeout=30, env=project_files.safe_env()).stdout.split("\0") if git else []
    listed += [f"{name}{project_files.OLD_SHARED}" for name in listed if name.endswith(".claude/")]
    # A file in a subfolder hides it too, in a session that starts there.
    folders = {checkout, *(at for name in listed if (at := project_files.claude_folder(checkout / name)) and (checkout / name).is_file())}
    for folder in sorted(folders):
        shared, causes = project_files.hidden_by(folder)
        for cause in causes:
            hiding.setdefault(cause, set()).add(_shown(shared, home))
    private = project_files.private_files(checkout)
    for file in private:
        if project_files.tracked(file):
            said.append(f"{_shown(file, home)} is tracked by git, so it is not handed to a session: git rm --cached {file.name}")
        elif git and subprocess.run(["git", *project_files.SAFE, "-C", str(checkout), "check-ignore", "-q", file.name], timeout=30,
                                          env=project_files.safe_env()).returncode == 1:
            said.append(f"git does not ignore {_shown(file, home)}: add {file.name} to the file .git/info/exclude of the repository")
    if len(private) == 2 and private[0].read_bytes() != private[1].read_bytes():
        said.append(f"{_shown(private[0], home)} and {private[1].name} beside it have different texts, and both count: "
                    f"diff {' '.join(map(shlex.quote, map(str, private)))}")
    shared = checkout / project_files.SHARED
    if private and private[0].name == project_files.PRIVATE and shared.is_file() \
            and project_files.PRIVATE not in shared.read_text(encoding="utf-8", errors="replace"):
        said.append(f"{_shown(shared, home)} does not name {project_files.PRIVATE}: an agent without walter-worker's hooks does not find it")
    return said


def check_project_files(home: Path) -> Result:
    """Whether each agent gets the two files of each catalog project. Changes nothing.

    Some of these states last, and rightly. So they are listed, and only a hand-over that cannot take place fails:
    a failed check is told at the start of every session.
    """
    from .config import read_project_catalog
    from .features.worktree import checkouts
    projects = read_project_catalog(places.folder() / "project.yaml").projects
    folders = list(dict.fromkeys(c for p in projects for c in checkouts(Path(p.local_path).expanduser())))
    if not folders:
        return None
    hiding: dict[str, set[str]] = {}
    said = [line for folder in folders for line in _of_checkout(folder, home, hiding)]
    said += [f"{_shown(Path(cause), home) if os.path.isabs(cause) else cause} keeps Claude Code from reading {', '.join(sorted(shared))}"
             for cause, shared in hiding.items()]
    if hiding:
        said.append(project_files.WAY_OUT)
    if any((folder / project_files.SHARED).is_file() for folder in folders) and (old := _old_claude(home)):
        said.append(old)
    new = [f for folder in folders for f in project_files.private_files(folder) if f.name == project_files.PRIVATE]
    missed = _no_hand_over(home) if new else ""
    if missed:
        said.insert(0, f"Claude Code does not get {_shown(new[0], home)}" + (f" and {len(new) - 1} more" if len(new) > 1 else "") + f": {missed}")
    if not said:
        return True, f"{len(folders)} checkout{'s' * (len(folders) != 1)}, nothing hides or misses a file"
    return not missed, "to look at:" + "".join(f"\n    {line}" for line in said)


def check_codex_parity(home: Path) -> Result:
    from .adapters.codex import parity_gaps

    try:
        gaps = parity_gaps(home)
    except (OSError, ValueError, AttributeError):
        return False, "could not read local Codex or Claude configuration"
    if gaps is None:
        return None
    return (False, "\n    ".join(gaps)) if gaps else (True, "local MCP and Claude skill sync are in step")


# ── the rule for Codex (walter-worker-swarm DSGN-AB) ─────────────────────────


def check_codex_rule(home: Path) -> Result:
    """The rule that lets sessions of Codex run `ww ask --from-codex` outside their sandbox. Without one this does not apply."""
    from . import codex_rule
    standing = codex_rule.standing()
    if not standing:
        return None
    file = _shown(next(iter(standing)), home)
    if why := codex_rule.wrong():
        return False, f"{file}: {why}. ww setup puts it right or takes it out"
    return True, f"{file} lets sessions of Codex ask your seats; ww setup --remove takes it out"


QUICK = {
    "dashboard": check_dashboard,
    "hooks": check_hooks,
    "codex hooks": check_codex_hooks,
    "session data": check_session_data,
    "opencode data": check_opencode_data,
    "claude state": check_claude_state,
    "codex parity": check_codex_parity,
    "tmux": check_tmux,
    "git": check_git,
    "opencode plugin": check_opencode_plugin,
    "old names": check_old_names,
    "old data": check_old_data,
    "project files": check_project_files,
    "codex rule": check_codex_rule,
}


def _stamp() -> dict:
    """When the result was written. `awake` is the machine's time awake since it
    started (this clock stands still during sleep): the SessionStart hook tells a
    check that stopped from a machine that slept by it."""
    return {"ts": int(time.time()), "time": time.strftime("%Y-%m-%d %H:%M"),
            "awake": int(time.monotonic())}


def run_quick(home: Path) -> dict:
    """The verdict `ok` is None when every check was skipped: nothing was looked at, so nothing passed."""
    checks, skipped = [], []
    for name, fn in QUICK.items():
        try:
            result = fn(home)
        except Exception as e:  # the kind of error and the file, never its text: that can quote what was read
            file = getattr(e, "filename", None)
            result = False, f"the check itself broke: {type(e).__name__}" + (f" ({file})" if file else "")
        if result is None:
            skipped.append(name)
        else:
            checks.append({"name": name, "ok": result[0], "detail": result[1]})
    return {**_stamp(), "ok": all(c["ok"] for c in checks) if checks else None, "checks": checks, "skipped": skipped}


def _run(cmd: list[str], repo: Path, timeout: int) -> tuple[int, str]:
    """Exit status and output; -1 when it ran out of time, 127 (as in a shell) when it could not be started.

    A command that is given up is stopped with all it started: `uv run` is only the parent of
    the pytest that does the work, which would go on for ever.
    """
    try:
        p = subprocess.Popen(cmd, cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    except OSError:
        return 127, ""
    with p:
        try:
            out, err = p.communicate(timeout=timeout)
            return p.returncode, out + err
        except BaseException as e:  # Ctrl-C too: it does not reach a process group of its own
            os.killpg(p.pid, signal.SIGKILL)
            if isinstance(e, subprocess.TimeoutExpired):
                return -1, ""
            raise


def _trouble(tool: str, rc: int, timeout: int) -> str:
    if rc == -1:
        return f"{tool} timed out after {timeout} s"
    return f"{tool} could not be started" if rc == 127 else f"{tool} ended with exit status {rc}"


def tests_checkout() -> Path | None:
    """The source checkout whose tests are run: the one this package runs from,
    else the one the setting check.tests_checkout names. None when there is neither."""
    own = Path(__file__).resolve().parents[2]
    if (own / "tests").is_dir():
        return own
    named = settings.chosen_path("check.tests_checkout")
    return named if named and (named / "tests").is_dir() else None


def _python_for(repo: Path) -> tuple[list[str], list[str]] | None:
    """How Python is started for ruff and for pytest in `repo`; None when it cannot be.

    This Python when it has both, as in a developer's install. An installed
    package has neither: there uv makes an environment from the checkout's own
    [test] extra, kept outside the checkout, with ruff as CI pins it (a newer
    ruff reports findings that CI does not).
    """
    if importlib.util.find_spec("pytest") and importlib.util.find_spec("ruff"):
        return [sys.executable], [sys.executable]
    uv = shutil.which("uv")
    if not uv:
        return None
    try:
        pin = re.search(r"ruff==[\w.]+", (repo / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    except OSError:
        pin = None
    return ([uv, "run", "--no-project", "--with", pin.group(0) if pin else "ruff", "python"],
            [uv, "run", "--no-project", "--with-editable", ".[test]", "python"])


def run_tests(repo: Path) -> dict:
    """ruff and pytest in `repo`. Counts and a verdict only; never the output."""
    git_rc, commit = _run(["git", "-c", "safe.bareRepository=explicit", "rev-parse", "--short", "HEAD"], repo, 30)
    commit = commit.strip() if git_rc == 0 else "unknown"
    pythons = _python_for(repo)
    if pythons is None:
        return {**_stamp(), "ok": False, "repo": str(repo), "commit": commit,
                "detail": "this Python has no pytest and ruff, and uv is not on PATH"}
    ruff_rc, _ = _run([*pythons[0], "-m", "ruff", "check", "src", "tests"], repo, TEST_TIMEOUT)
    rc, out = _run([*pythons[1], "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
                   repo, TEST_TIMEOUT)
    # pytest's summary line ("3 failed, 9 passed in 3.2s"). Not simply the last line:
    # the errors stream follows the output, and uv writes a line of its own there.
    summaries = [ln for ln in out.splitlines() if re.search(r"\d+ \w+.* in [\d.]+s", ln)]
    last = summaries[-1] if summaries else ""
    counts = {word: int(n) for n, word in re.findall(r"(\d+) (passed|failed|skipped|error)", last)}
    if rc in (-1, 127):
        detail = _trouble("pytest", rc, TEST_TIMEOUT)
    else:
        detail = ", ".join(f"{n} {word}" for word, n in counts.items()) or "pytest printed no summary"
    if ruff_rc != 0:
        detail += "; " + ("ruff reports findings" if ruff_rc == 1 else _trouble("ruff", ruff_rc, TEST_TIMEOUT))
    if git_rc != 0:
        detail += "; " + _trouble("git", git_rc, 30)
    return {**_stamp(), "ok": rc == 0 and ruff_rc == 0, "repo": str(repo),
            "commit": commit, "ruff_ok": ruff_rc == 0, **counts, "detail": detail}


def write_result(path: Path, data: dict) -> None:
    places.mkdir(path.parent)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def register_check(main_group: click.Group) -> None:
    @main_group.command("check")
    @click.option("--tests", is_flag=True,
                  help="Run ruff and the test suite of a source checkout instead of the quick checks: "
                       "the one this package runs from, else the one check.tests_checkout names.")
    def check(tests: bool):
        """Check that this machine's walter-worker installation works.

        Writes the result under ~/.ww/status/ for the SessionStart hook.
        Exit status 1 when a check failed.
        """
        home = Path.home()
        if tests:
            repo = tests_checkout()
            if repo is None:
                raise click.ClickException(
                    "no source checkout to test: this package is installed, and the setting "
                    "check.tests_checkout names no folder with tests. "
                    "Name one: ww config set check.tests_checkout <folder>")
            result = run_tests(repo)
            write_result(status_dir(home) / "harness-tests.json", result)
            click.echo(f"[{result['time']}] tests at {result['commit']}: "
                       f"{'ok' if result['ok'] else 'FAILED'} ({result['detail']})")
        else:
            result = run_quick(home)
            write_result(status_dir(home) / "harness-check.json", result)
            for c in result["checks"]:
                click.echo(f"[{result['time']}] {'ok    ' if c['ok'] else 'FAILED'} {c['name']}: {c['detail']}")
            if result["skipped"]:
                click.echo(f"[{result['time']}] skipped: {', '.join(result['skipped'])}")
        sys.exit(1 if result["ok"] is False else 0)
