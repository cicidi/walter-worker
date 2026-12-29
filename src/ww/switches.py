"""The switches that are not in flags.json, for the Flags page (web-dashboard DSGN-EE).

Each one is read from, and written to, the place its own command uses, through
the function that command calls. Nothing is stored a second time.

A row says what holds for this machine. `overrides` names the checkouts of the
catalog where something else holds. `locked` says why a switch here would change
nothing, and then none is offered. The PR mode is only shown: the user alone
changes it, with /pr-mode (feature-system DSGN-R).
"""
from __future__ import annotations

import time
from pathlib import Path

import click
from pydantic import ValidationError

from . import config, flags, migrate, places, settings

#: Settings that are on or off, in the order of the page. What each does is its help in settings.py.
ON_OFF = ("hooks.feature_gate", "memory.feature_notes", "memory.capture", "hooks.auto_handoff", "hooks.peers", "hooks.notify")
CLOUD, KEPT = "llm.fallback", "skills.auto_apply"
KEEP = "keep:"
CLAUDE_FILES = (".claude/settings.local.json", ".claude/settings.json")  # the first that names a value wins


def _claude(path: Path) -> dict:
    """A settings file of Claude Code; {} when it is missing or holds no object."""
    found = migrate._read_json(path)
    return found if isinstance(found, dict) else {}


def _variable(files: dict[Path, dict], name: str) -> tuple[Path, str, str] | None:
    """The file whose `env` gives Claude Code's sessions, and so the hooks, this variable; its value; the name it has there.

    The new name counts before the old one, whichever file holds it, as in places.env().
    """
    for given in places.both_names({name: ""}) if name else ():
        for path, held in files.items():
            said = held["env"].get(given) if isinstance(held.get("env"), dict) else None
            if said not in (None, ""):
                return path, str(said), given
    return None


def _checkouts() -> list[Path]:
    from .features.worktree import checkouts

    return list(dict.fromkeys(folder for project in config.load_project_catalog().projects
                              for folder in checkouts(Path(project.local_path).expanduser())))


def _elsewhere(problems: list[str]) -> list[tuple[Path, dict[Path, dict], dict[str, settings.Value]]]:
    """Of each checkout: its files for Claude Code, and what its walter-worker.json sets. What is wrong in that joins `problems`."""
    found = []
    for folder in _checkouts():
        files = {path: held for path in (folder / name for name in CLAUDE_FILES) if (held := _claude(path))}
        own = {}
        if file := settings.project_file(folder):
            values, wrong = settings.explain(folder)
            own = {v.key: v for v in values if v.layer == "project"}
            problems += [p for p in wrong if str(getattr(p, "file", "")) == str(file) and p not in problems]
        found.append((folder, files, own))
    return found


def _why(error: Exception) -> str:
    """What is wrong in a YAML file of the user's, without a word of what stands in it: that can be a key."""
    if isinstance(error, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())[:200]
    if mark := getattr(error, "problem_mark", None):
        return f"line {mark.line + 1} is no YAML"
    return error.message if isinstance(error, click.ClickException) else type(error).__name__


def _word(value) -> str:
    return "on" if value is True else "off" if value is False else ", ".join(value) or "none" if isinstance(value, list) else str(value)


def _setting(value: settings.Value, users: dict[Path, dict], elsewhere: list, problems: list[str]) -> dict:
    """The row of one setting. A variable in a settings.json of Claude Code reaches the hooks before any file is read."""
    key = settings.BY_NAME[value.key]
    now, source = value.value, value.source
    locked = f"The {source} decides this, so a switch here would change nothing." if value.layer == "environment" else ""

    def taken(given) -> tuple | None:
        """The variable with its value, or None when the setting cannot take that: then the next place counts."""
        try:
            return given and (*given, settings._checked(key, given[1], env=True))
        except settings.Refused as wrong:
            problems.append(f"{given[0]}: {given[2]}: {wrong}")

    given = taken(_variable(users, key.env))
    if given:
        now, source = given[3], str(given[0])
        locked = f"{given[2]} in {given[0]} decides this, so a switch here would change nothing."
    overrides = []
    for _, files, own in elsewhere:
        here = taken(_variable(files, key.env))
        if here and not (given and given[2] == key.env != here[2]):  # a new name of the user's counts before an old one here
            overrides.append({"where": str(here[0]), "says": _word(here[3])})
        elif key.name in own and not locked:
            overrides.append({"where": own[key.name].source, "says": _word(own[key.name].value)})
    return {"name": key.name, "kind": "setting", "on": now, "default": key.default, "what": key.help,
            "where": str(settings.user_file()), "source": source, "locked": locked, "overrides": overrides}


def _status_line(user: dict, elsewhere: list) -> dict:
    path = migrate.settings_path(Path.home())
    on = migrate.draws_status_line(user)
    own = bool(user.get("statusLine")) and not on
    locked = "You have a status line of your own, and it is kept. To replace it: ww statusline on --replace" if own else ""
    if path.exists() and not isinstance(migrate._read_json(path), dict):
        locked = f"{path} cannot be read as JSON, so nothing can be changed in it."
    overrides = []
    for _, files, _ in elsewhere:
        at = next((p for p, held in files.items() if held.get("statusLine")), None)
        if at:
            overrides.append({"where": str(at), "says": "on" if migrate.draws_status_line(files[at]) else "a status line of its own"})
    return {"name": "statusline", "kind": "setting", "on": on, "default": False, "where": str(path), "source": str(path) if on or own else "default",
            "what": "walter-worker's status line under the prompt of Claude Code. The file is backed up before each change.",
            "locked": locked, "overrides": overrides}


def _opencode() -> dict:
    on, locked = False, ""
    try:
        on = config.opencode_enabled()
    except Exception as error:  # noqa: BLE001 - the user's own file: say what is wrong with it
        locked = f"{config.GLOBAL_CONFIG} cannot be read: {_why(error)}"
    return {"name": "opencode", "kind": "setting", "on": on, "default": False, "where": str(config.GLOBAL_CONFIG),
            "source": str(config.GLOBAL_CONFIG) if on else "default", "locked": locked, "overrides": [],
            "what": "OpenCode support: its sessions are recorded and follow the edit gate and the PR mode, approved skills "
                    "are written for it, and `ww sync` writes its settings. The plugin inside OpenCode comes with "
                    "setup/opencode-cursor.sh."}


def _pr_mode() -> dict:
    from .analytics.hooks import pr_mode
    from .dashboard import live

    sessions = []
    for path in sorted(Path(pr_mode.sessions()).glob("*/pr-mode")):
        try:
            record = live._read(live.live_dir() / path.parent.name)
        except OSError:
            continue  # no longer on the board
        mode = pr_mode.session_mode(path.parent.name)
        if mode and record.get("state") != "ended" and time.time() - live._int(record.get("last")) <= live.RECENT_S:
            sessions.append({"id": path.parent.name, "cwd": record.get("cwd", ""), "mode": mode})
    repos = [{"repo": repo, "mode": mode} for repo, mode in sorted(pr_mode.repo_modes().items()) if mode in pr_mode.MODES]
    return {"default": pr_mode.DEFAULT, "repos": repos, "sessions": sessions}


def listing() -> dict:
    """Every switch besides the flags, what is wrong in the files, and the PR mode."""
    home = Path.home()
    values, problems = settings.explain(home)  # seen from the home folder, no project's file counts
    found = {v.key: v for v in values}
    if wrong := flags.problem():
        problems.append(wrong)
    user_path = migrate.settings_path(home)
    user = _claude(user_path)
    try:
        elsewhere = _elsewhere(problems)
    except Exception as error:  # noqa: BLE001 - the catalog is the user's own file
        elsewhere = []
        problems.append(f"What the projects change is not known: {_why(error)}")

    def row(name: str) -> dict:
        return _setting(found[name], {user_path: user}, elsewhere, problems)

    cloud = row(CLOUD) | {"choices": list(settings.BY_NAME[CLOUD].choices)}
    if found["llm.provider"].value == "off" and cloud["on"] != "off":
        cloud["note"] = "llm.provider is off, so no cloud model is asked whatever is chosen here."
    kept = row(KEPT)
    installed = [name.split(":", 1)[1] for name in flags.skills()]
    return {"switches": [*(row(name) for name in ON_OFF), _opencode(), _status_line(user, elsewhere)],
            "cloud": cloud,
            "kept": kept | {"installed": [name for name in installed if name not in kept["on"]]},
            "problems": problems, "pr_mode": _pr_mode()}


def _keep(skill: str, on: bool) -> None:
    held = settings.get(KEPT, Path.home())
    if on and skill not in held:
        if f"skill:{skill}" not in flags.skills():
            raise KeyError(skill)
        _set(KEPT, [*held, skill], was=held)
    elif not on:
        _set(KEPT, [name for name in held if name != skill], was=held)


def _set(name: str, value, **how) -> None:
    settings.set_user(name, value, patience=settings.PAGE_PATIENCE, **how)


def put(name: str, value: str) -> str:
    """Change one switch where its command changes it. Returns what to tell the user, "" when there is nothing to add.

    Raises KeyError for a name that is no switch, and settings.Refused with the reason when nothing was changed.
    """
    if name == CLOUD:
        _set(CLOUD, value)
        return ""
    if value not in ("true", "false"):
        raise settings.Refused(f"{value!r} is neither true nor false")
    on = value == "true"
    if name.startswith(KEEP):
        _keep(name.removeprefix(KEEP), on)
        return ""
    row = next((r for r in listing()["switches"] if r["name"] == name), None)
    if row is None:
        raise KeyError(name)
    if row["locked"]:
        raise settings.Refused(row["locked"])
    if name in ON_OFF:
        _set(name, on)
    elif name == "opencode":
        from .options import set_opencode_enabled

        try:
            set_opencode_enabled(on)
        except OSError as exc:
            raise settings.Refused(f"coworker.yaml is not changed: {exc}") from exc
    else:
        from .cli_migrate import switch_status_line

        try:
            return switch_status_line(Path.home(), on, replace=False)
        except click.ClickException as error:
            raise settings.Refused(error.message) from None
    return ""
