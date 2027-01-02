"""Sync Walter Worker MCP servers to a Codex profile."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import tomllib
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import tomlkit
from tomlkit.exceptions import ParseError

from .. import backup, migrate, places, project_files
from ..models import CoworkerConfig
from ..tmux_block import write_atomic
from .claude import _load_managed_mcp, _save_managed_mcp


def config_path(home: Path) -> Path:
    return Path(os.environ.get("CODEX_HOME") or home / ".codex").absolute() / "config.toml"


def available(home: Path) -> bool:
    return config_path(home).is_file() or shutil.which("codex") is not None


def claude_servers(home: Path) -> dict:
    path = migrate.claude_dir(home) / ".claude.json" if os.environ.get("CLAUDE_CONFIG_DIR") else home / ".claude.json"
    if not path.exists():
        return {}
    try:
        servers = json.loads(path.read_text(encoding="utf-8")).get("mcpServers", {})
        if isinstance(servers, dict):
            return servers
    except (OSError, ValueError, AttributeError):
        pass
    raise ValueError(f"Could not read MCP servers from {path}")


def _string_map(value: object) -> bool:
    return isinstance(value, dict) and all(isinstance(item, str) for item in value.values())


def _from_claude(server: object) -> dict | None:
    if not isinstance(server, dict):
        return None
    kind = server.get("type", "stdio")
    if kind == "stdio" and isinstance(command := server.get("command"), str) and command:
        args, env = server.get("args", []), server.get("env", {})
        if isinstance(args, list) and all(isinstance(arg, str) for arg in args) and _string_map(env):
            return {"command": command, "args": args, **({"env": env} if env else {})}
    if kind == "http" and isinstance(url := server.get("url"), str):
        try:
            parsed = urlsplit(url)
            # Accessing port validates its digits and range. An empty port parses as absent.
            if parsed.port is None and parsed.netloc.endswith(":"):
                return None
            headers = server.get("headers", {})
            if parsed.scheme in {"http", "https"} and parsed.hostname and _string_map(headers):
                return {"url": url, **({"http_headers": headers} if headers else {})}
        except ValueError:
            pass
    return None


def _read(path: Path) -> tuple[str, dict]:
    try:
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        return text, tomllib.loads(text)
    except (OSError, ValueError):
        raise ValueError(f"Could not read Codex configuration at {path}") from None


def _dependencies() -> list[str]:
    from ..migrate import IMPORTED

    return ["the-super-lab", *IMPORTED]


def _plugin_tables(settings: dict) -> dict:
    plugins = settings.get("plugins", {})
    if not isinstance(plugins, dict):
        raise ValueError("Codex configuration: plugins must be a TOML table")
    for name in ["walter-worker", *_dependencies()]:
        key = f"{name}@walter-worker"
        if key in plugins and not isinstance(plugins[key], dict):
            raise ValueError(f'Codex configuration: plugins."{key}" must be a TOML table')
    return plugins


def sync_dependencies(home: Path) -> list[str]:
    """Use Codex's installer for Walter Worker's Claude marketplace dependencies."""
    path = config_path(home)
    _, settings = _read(path)
    plugins = _plugin_tables(settings)
    if plugins.get("walter-worker@walter-worker", {}).get("enabled") is not True:
        return []
    executable = shutil.which("codex")
    if executable is None:
        return ["Codex plugin dependencies could not be checked: codex is not on PATH"]
    actions = []
    for name in _dependencies():
        plugin = f"{name}@walter-worker"
        if plugin in plugins:
            if not plugins[plugin].get("enabled"):
                actions.append(f"Codex plugin kept disabled: {plugin}")
            continue
        try:
            result = subprocess.run(
                [executable, "plugin", "add", plugin, "--json"], cwd=home,
                env={**os.environ, "HOME": str(home), "CODEX_HOME": str(path.parent)},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=False,
            )
            if result.returncode == 0:
                actions.append(f"Codex plugin installed: {plugin}")
                continue
        except (OSError, subprocess.TimeoutExpired):
            pass
        actions.append(f"Codex could not install {plugin}; run codex plugin add {plugin}")
    return actions


def bootstrap_dependencies(home: Path, checkout: Path) -> list[str]:
    """Install missing companions after a trusted startup, once per profile at a time."""
    profile = config_path(home)
    _, settings = _read(profile)
    plugins = _plugin_tables(settings)
    if plugins.get("walter-worker@walter-worker", {}).get("enabled") is not True:
        return []
    if all(f"{name}@walter-worker" in plugins for name in _dependencies()):
        return []

    from ..analytics.hooks.feature_gate import checkout_of

    try:
        root = Path(checkout_of(str(checkout)) or checkout)
    except OSError:
        return []
    for context in (*project_files.private_files(root), migrate.claude_dir(home) / "CLAUDE.md"):
        try:
            offline = re.search(r"^offline:[ \t]*([^\r\n]*)", context.read_text(encoding="utf-8"), re.M | re.I)
        except FileNotFoundError:
            continue
        except (OSError, UnicodeError):
            return []
        if offline and offline[1].strip().lower() != "false":
            return []

    identity = hashlib.sha256(os.fsencode(profile.resolve())).hexdigest()[:16]
    lock = places.folder() / "status" / f"codex-companions-{identity}.lock"
    places.mkdir(lock.parent)
    with lock.open("a+", encoding="utf-8") as stamp:
        try:
            fcntl.flock(stamp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return []
        stamp.seek(0)
        now = time.time()
        try:
            last = float(stamp.read())
        except ValueError:
            last = 0
        # A service outage should not retry four downloads on each new session.
        if 0 <= now - last < 600:
            return []
        stamp.seek(0)
        stamp.truncate()
        stamp.write(str(now))
        stamp.flush()
        return sync_dependencies(home)


def parity_gaps(home: Path) -> list[str] | None:
    path = config_path(home)
    if not path.is_file():
        return None
    _, settings = _read(path)
    from ..codex_skills import skill_gaps

    messages = []
    servers = settings.get("mcp_servers", {})
    if not isinstance(servers, dict):
        messages.append(f"mcp_servers in {path} must be a table")
    else:
        claude = {name for name, server in claude_servers(home).items() if _from_claude(server) is not None}
        codex = {name for name, server in servers.items() if isinstance(server, dict) and server.get("enabled", True)}
        if missing := claude - codex:
            messages.append(f"MCP missing in Codex: {', '.join(sorted(missing))} (ww sync --tool codex --from claude)")
        if missing := codex - claude:
            messages.append(f"MCP missing in Claude Code: {', '.join(sorted(missing))} (configure with claude mcp add)")
    needs_codex, needs_claude = skill_gaps(home)
    if needs_codex:
        messages.append(f"Claude skills missing in Codex: {', '.join(sorted(needs_codex))} (ww sync --tool codex)")
    if needs_claude:
        messages.append(f"Codex skills missing in Claude Code: {', '.join(needs_claude)} (install in the Claude skills folder)")
    plugins = _plugin_tables(settings)
    if plugins.get("walter-worker@walter-worker", {}).get("enabled") is True:
        missing = [name for name in _dependencies() if not plugins.get(f"{name}@walter-worker", {}).get("enabled")]
        if missing:
            messages.append(f"Codex plugin dependencies missing or disabled: {', '.join(missing)} (ww sync --tool codex --install-dependencies)")
    return messages


def sync(
    config: CoworkerConfig, project_dir: Path | None = None, *,
    import_claude: bool = False, install_dependencies: bool = False, confirm: Callable[[list[str]], bool] | None = None,
) -> list[str]:
    home = Path.home()
    path = project_dir / ".codex" / "config.toml" if project_dir else config_path(home)
    if not project_dir and not import_claude and not available(home):
        return []
    path = path.resolve()
    text, current = _read(path)
    existing = current.get("mcp_servers", {})
    if not isinstance(existing, dict):
        raise ValueError(f"mcp_servers in {path} must be a table")
    managed = _load_managed_mcp(path)
    imported = {
        name: entry["value"] for name, entry in managed.items()
        if isinstance(entry, dict) and entry.get("source") == "claude" and isinstance(entry.get("value"), dict)
    }
    skipped = []
    if import_claude:
        imported = {}
        for name, server in claude_servers(home).items():
            entry = _from_claude(server)
            if entry is None:
                skipped.append(name)
            else:
                imported[name] = entry
    configured = {
        server.name: {"command": server.command, "args": server.args,
                      **({"env": server.env} if server.env else {})}
        for server in config.mcp if server.enabled
    }
    desired = {**imported, **configured}
    after = dict(existing)
    record = {}
    kept = []
    for name, old in managed.items():
        if name not in desired and isinstance(old, dict) and after.get(name) == old.get("value"):
            after.pop(name, None)
    for name, entry in desired.items():
        previous = managed.get(name, {})
        if name in existing and (not isinstance(previous, dict) or existing[name] != previous.get("value")):
            if existing[name] != entry:
                kept.append(name)
            continue
        after[name] = entry
        record[name] = {"value": entry, "source": "config" if name in configured else "claude"}
    actions = []
    for label, names in (
        ("add", after.keys() - existing.keys()),
        ("update", {name for name in after.keys() & existing.keys() if after[name] != existing[name]}),
        ("remove", existing.keys() - after.keys()),
        ("keep user settings for", kept),
        ("skip unsupported Claude transport for", skipped),
    ):
        if names:
            actions.append(f"MCP {label}: {', '.join(sorted(names))}")
    if import_claude and (confirm is None or not confirm(actions)):
        return []
    if after != existing:
        try:
            doc = tomlkit.parse(text)
            if "mcp_servers" not in doc:
                doc["mcp_servers"] = tomlkit.table()
            table = doc["mcp_servers"]
            for name in existing.keys() - after.keys():
                del table[name]
            for name, entry in after.items():
                if entry != existing.get(name):
                    table[name] = entry
            output = doc.as_string()
            if tomllib.loads(output) != {**current, "mcp_servers": after}:
                raise ValueError
        except (TypeError, ValueError, ParseError):
            raise ValueError(f"Could not safely update MCP servers in {path}") from None
        if _read(path)[0] != text:
            raise ValueError(f"{path} changed during sync; run the command again")
        if path.exists():
            backup.snapshot([path], "codex-sync")
        write_atomic(path, output.encode(), 0o600)
    if managed != record:
        _save_managed_mcp(path, record)
    if project_dir is None:
        from ..codex_skills import sync_skills

        actions.extend(sync_skills(home))
        if install_dependencies:
            actions.extend(sync_dependencies(home))
    return actions
