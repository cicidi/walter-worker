"""What the Settings page shows, in the browser and in the terminal (core-cli DSGN-W).

Both draw the answer of `listing` and change through `change`, so they cannot
differ. The value of a secret is never in the answer, nor the variable or the
command that leads to it: somebody may have written the secret itself there.
Of any other value only what can be no key is shown (`_safe`). No command runs
to draw the page: everybody who can open it would start one.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import click

from . import flags, migrate, project_files, settings, switches, tracker
from .redact import looks_like_key

#: The title of each behaviour of flags.py.
BEHAVIOURS = {
    "handoff-skeleton": "A handoff built from git when the model fails",
    "gold-eval-repair": "A model may repair what the checkers found",
    "judge-strict": "Strict judge for the rules that must hold",
}
SESSION = "a new session"
#: What stands for a value that can be a key.
HIDDEN = "set, not shown"
ADDRESSES = ("llm.base_url", "memory.qdrant_url")
_PLACE = re.compile(r"https?://(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::\d{1,5})?(?=[/?#]|\Z)")
SKILL = "Whether Claude may run this skill. Off: the call is refused, in every session."


def _address(url: str) -> str:
    """The scheme, the host and the port, when all of it is an address without a doubt. An … stands for a path."""
    found = _PLACE.match(url)
    if not found or "@" in url:
        return url and HIDDEN
    return url if url[found.end():] in ("", "/") else f"{found[0]}/…"


def _not_one(name: str, one: str, held) -> str:
    """Why an entry of ask.seats or ask.teams is none, or ""."""
    try:
        settings.BY_NAME[name].inside({one: held})
    except settings.Refused as wrong:
        return str(wrong)
    return ""


def _safe(name: str, value):
    """The value of the setting `name` without what can be a key: somebody may have written one into the wrong field."""
    if name in ("ask.seats", "ask.teams") and isinstance(value, dict):  # an entry that is none can be anything
        some = next(iter(settings.BY_NAME[name].default.values()))
        value = {HIDDEN if _not_one(name, one, some) else one: HIDDEN if _not_one(name, one, held) else held for one, held in value.items()}
    return _no_key(name, value)


def _no_key(name: str, value):
    if isinstance(value, dict):
        return {_no_key(name, one): _no_key(name, held) for one, held in value.items()}
    if isinstance(value, list):
        return [_no_key(name, one) for one in value]
    if not isinstance(value, str):
        return value
    if name in ADDRESSES:
        value = _address(value)
    if name == "tracker.project" and value and not tracker.REPO.match(value) or looks_like_key(value):
        return HIDDEN
    return value


def _texts(value) -> list:
    """Every name and value in it."""
    if isinstance(value, dict):
        return [text for pair in value.items() for one in pair for text in _texts(one)]
    return [text for one in value for text in _texts(one)] if isinstance(value, list) else [value]


def _says(value, empty: str = "none") -> str:
    if isinstance(value, dict):
        return ", ".join(f"{role} {' and '.join(map(str, seat)) if isinstance(seat, list) else seat}" for role, seat in value.items()) or empty
    return switches._word(value) if value not in ("", None, []) else empty


def _kind(key: settings.Key) -> str:
    return ("secret" if key.secret else "names" if key.merged else "choice" if key.choices else
            {bool: "switch", int: "number", list: "list"}.get(type(key.default), "text"))


def _command(key: settings.Key, kind: str) -> str:
    if key.who == settings.SHOWN:
        return ""
    value = {"switch": "<on|off>", "number": "<{} to {}>".format(*key.between or ("", "")), "choice": f"<{'|'.join(key.choices)}>",
             "list": "<name,name>", "names": "'<JSON>'", "secret": """'{"env": "<NAME OF A VARIABLE>"}'"""}.get(kind, "<text>")
    return f"ww config set {key.name} {value}"


#: What is still open about a key as text or in a file (core-cli ARD-AC).
NOT_COVERED = ("Every session on this machine can read this key if it opens the file. walter-worker's record of tool "
               "calls leaves it out, but a session's model still sees what a tool read, and Claude Code, Codex and "
               "OpenCode keep that in their own session files, from which the analytics are imported.")


def _secret(key: settings.Key, row: dict) -> dict:
    """How a secret is kept and whether it leads to a value; in place of the value. No command runs for it."""
    held = settings.layers((key.name,), Path.home())[0][key.name]
    usable = settings.find(key.name, Path.home())
    if usable.layer == "environment":
        kept = "variable"
    elif usable.value:
        kept = next(form for form in ("command", "text", "path", "env") if form in usable.value)
        kept = "variable" if kept == "env" else kept
    else:  # a bare text, or a form this secret may not have; `problems` says so
        kept = "text" if any(isinstance(raw, str) and raw for raw, _ in held) else "none"
    value, why = ("", "") if kept == "command" else settings.secret_or_why(key.name) if kept != "none" else ("", "")
    there = None if kept == "command" else bool(value)
    ways = {"variable": "set, in a variable", "command": "set, a command prints it",
            "text": "set, as text in the file" if usable.value else "not set: it stands in the file as text, which is not used",
            "path": "set, in a file of its own",  # not its path: one that leads nowhere may be the key
            "none": ("not set: it stands in the file in a form that is not used, and nothing stands in for it"
                     if held else f"not set: {key.empty}" if key.empty != "none" else "not set")}
    says = ways[kept] + (", but it leads to no value" if kept == "variable" and not there else "")
    if kept in ("text", "path") and usable.value and not there:
        says += f", but {why.removeprefix('its key is not used: ')}" if why else ", but it leads to no value"
    note = NOT_COVERED if kept in ("text", "path") and usable.value else row["note"]
    return {k: v for k, v in row.items() if k != "value"} | {
        "kept": kept, "there": there, "says": says, "default": None, "default_says": "not set", "differs": kept != "none", "note": note}


def _tracker(rows: dict[str, dict], values: dict[str, settings.Value], elsewhere: list) -> None:
    """The `tracker:` line of a CLAUDE.md counts between the settings files and the option (install-and-uninstall DSGN-E)."""
    kind, repo = rows["tracker.type"], rows["tracker.project"]
    for name, (value, source) in settings.tracker_at_home(*(values[name] for name in settings.TRACKER)).items():
        rows[name] |= {"value": value, "source": source}
    for folder, _, own in elsewhere:
        # The new name counts, the old one for what the new one does not say (walter-worker DSGN-S).
        file, line = next(((file, line) for file in project_files.private_files(folder) if (line := tracker.line_in(file))), (None, ""))
        if not {"tracker.type", "tracker.project"} & own.keys() and line:
            for row, value in zip((kind, repo), tracker.named_in(line)):
                row["overrides"].append({"where": str(file), "says": value or "none"})


def _setting(value: settings.Value, users: dict, elsewhere: list, problems: list[str]) -> dict:
    key = settings.BY_NAME[value.key]
    if key.secret:  # what another program's file gives its sessions does not reach the dashboard
        users, elsewhere = {}, []
    found = switches._setting(value, users, elsewhere, problems)
    kind = _kind(key)
    row = {"name": key.name, "title": key.title, "what": key.help, "group": key.group, "kind": kind, "choices": list(key.choices),
           "value": found["on"], "default": key.default_now(), "source": found["source"], "locked": found["locked"],
           "who": key.who, "counts_from": key.counts_from, "asks": key.asks, "overrides": found["overrides"], "command": _command(key, kind),
           "resets": value.layer == "user", "between": key.between, "note": "", "offers": []}
    return _secret(key, row) if key.secret else row


def _finish(row: dict) -> dict:
    """What follows from the value: whether it is off or differs, and the words for it."""
    if row["kind"] == "secret":
        return row | {"off": False}
    key = settings.BY_NAME.get(row["name"])
    empty = key.empty if key else "none"
    differs = row["value"] != row["default"]
    shown = _safe(row["name"], row["value"])
    row |= {"value": shown, "hidden": shown != row["value"]}
    row["overrides"] = [o | {"says": o["says"] if o["says"] == "none" else _safe(row["name"], o["says"])} for o in row["overrides"]]
    row |= {"off": row["value"] is False or row["value"] == "off", "differs": differs,
            "says": _says(row["value"], empty), "default_says": _says(row["default"], empty)}
    if row["kind"] == "names":
        row["own"] = own = _safe(row["name"], settings._held(row["name"]))
        row["names"] = [{"name": name, "says": _says(held), "own": name in own} for name, held in row["value"].items()]
        row["says"], row["default_says"] = f"{len(row['value'])} names, {len(own)} of them yours", f"{len(row['default'])} names"
    return row


def _other(name: str, title: str, what: str, group: str, command: str, on: bool, default: bool, source: str, **more) -> dict:
    return {"name": name, "title": title, "what": what, "group": group, "kind": "switch", "choices": [], "value": on, "default": default,
            "source": source, "locked": "", "who": settings.MACHINE, "counts_from": "", "asks": "", "overrides": [], "command": command,
            "resets": on is not default, "between": None, "note": "", "offers": []} | more


def _flags() -> list[dict]:
    set_there, file = flags.load(), str(flags.flags_path())
    return [_other(f["name"], BEHAVIOURS[f["name"]] if f["kind"] == "feature" else f["name"].partition(":")[2],
                   f["what"] if f["kind"] == "feature" else " ".join(filter(None, (SKILL, f["what"]))),
                   "General" if f["kind"] == "feature" else "Skills", f"ww flag <on|off> {f['name']}",
                   f["on"], f["default"], file if f["name"] in set_there else "default") for f in flags.listing()]


def _whole(value):
    """Without halves of characters: JSON can name one, and no answer can carry it."""
    if isinstance(value, dict):
        return {_whole(name): _whole(held) for name, held in value.items()}
    return [_whole(held) for held in value] if isinstance(value, list) else value.encode("utf-8", "replace").decode() if isinstance(value, str) else value


def listing(can_change: bool) -> dict:
    """Every setting, behaviour and skill with its value, its default and where it comes from; and what is wrong in the files."""
    home = Path.home()
    values, problems = settings.explain(home)  # seen from the home folder, no project's file counts
    if wrong := flags.problem():
        problems.append(wrong)
    users = migrate.settings_path(home)
    held = switches._claude(users)
    try:
        elsewhere = switches._elsewhere(problems)
    except Exception as error:  # noqa: BLE001 - the catalog is the user's own file
        elsewhere = []
        problems.append(f"What the projects change is not known: {switches._why(error)}")

    rows = {v.key: _setting(v, {users: held}, elsewhere, problems) for v in values}
    _tracker(rows, {v.key: v for v in values}, elsewhere)
    if rows["llm.provider"]["value"] == "off" != rows["llm.fallback"]["value"]:
        rows["llm.fallback"]["note"] = "llm.provider is off, so no cloud model is asked whatever is chosen here."
    rows["ask.team"] |= {"kind": "choice", "choices": _safe("ask.team", list(dict.fromkeys([*rows["ask.teams"]["value"], rows["ask.team"]["value"]])))}
    # One team that is wrong does not harm the others, so the settings go on without a word.
    problems += [f"{settings.user_file()}: ask.teams: {wrong}" for one, held in settings._held("ask.teams").items() if (wrong := _not_one("ask.teams", one, held))]
    kept = rows["skills.auto_apply"]
    kept["offers"] = [name for name in (skill.partition(":")[2] for skill in flags.skills()) if name not in kept["value"]]
    code, line = switches._opencode(), switches._status_line(held, elsewhere)
    others = [
        _other("opencode.enabled", "walter-worker in OpenCode", code["what"], "Sessions", "", code["on"], False,
               code["source"], locked=code["locked"]),
        _other("statusline", "Status line in Claude Code", line["what"], "Sessions", "ww statusline <on|off>", line["on"], False,
               line["source"], locked=line["locked"], overrides=line["overrides"], counts_from=SESSION),
    ]
    every = [_finish(row) for row in [*rows.values(), *others, *_flags()]]
    return _whole({"file": str(settings.user_file()), "problems": [str(p) for p in problems], "can_change": can_change, "groups": list(settings.GROUPS),
            "settings": sorted(every, key=lambda row: settings.GROUPS.index(row["group"])), "pr_mode": switches._pr_mode()})


class Level(settings.Refused):
    """The setting may not be changed from where the request comes."""

    code = "level"


class Locked(settings.Refused):
    """A variable or another program decides, so a change here would change nothing."""

    code = "locked"


def team(text: str) -> dict:
    """A team from the words that `_says` gives for one: "main opus, critic fable and astra"."""
    roles = {}
    for part in text.split(","):
        found = re.fullmatch(r"(.+?)\s+(\S+(?:\s+and\s+\S+)*)", part.strip())
        if not found:
            raise settings.Refused("This is no list of roles and their seats. A team is written like this: main opus, critic fable and astra")
        names = re.split(r"\s+and\s+", found[2])
        roles[found[1]] = names if len(names) > 1 else names[0]
    return roles


def _change_setting(key: settings.Key, given: dict, confirmed: bool) -> None:
    if key.who == settings.SHOWN:
        raise Level(f"{key.name} has one value only.")
    if key.secret:
        raise Level(f"Only in the terminal: {_command(key, 'secret')}")
    users = migrate.settings_path(Path.home())
    locked = switches._setting(settings.find(key.name, Path.home()), {users: switches._claude(users)}, [], [])["locked"]
    if locked:
        raise Locked(locked)
    was, held = given["was"], settings._held(key.name)
    if (shown := _safe(key.name, held)) != held:
        if any(isinstance(text, str) and (text == HIDDEN or text.endswith("/…")) for text in _texts(given.get("value"))):
            raise settings.Refused(f"Part of this value is not shown here, because it can be a key. Write it whole, or change it in {settings.user_file()}.")
        was = held if was == shown else was
    how = {"was": was, "patience": settings.PAGE_PATIENCE, "confirmed": confirmed}
    if "value" not in given:
        settings.to_default(key.name, **how)
        return
    value = given["value"]
    if key.name == "ask.teams" and isinstance(value, dict):
        value = {name: team(held) if isinstance(held, str) else held for name, held in value.items()}
    settings.set_user(key.name, value, **how)


def _change_switch(name: str, given: dict) -> str:
    """OpenCode, the status line, a behaviour or a skill: each in the place its own command changes."""
    row = {"opencode.enabled": switches._opencode, "statusline": lambda: switches._status_line(switches._claude(migrate.settings_path(Path.home())), []),
           }.get(name, lambda: {"on": flags.is_on(name), "default": flags.default(name), "locked": ""})()
    if row["locked"]:
        raise Locked(row["locked"])
    on = given.get("value", row["default"])
    if not isinstance(on, bool):
        raise settings.Refused("The value is neither true nor false.")
    if row["on"] is not given["was"]:
        raise settings.Changed(f"{name} was changed meanwhile. Look at the value that it has now.")
    if name == "opencode.enabled":
        from .options import set_opencode_enabled

        try:
            set_opencode_enabled(on)
        except OSError as exc:
            raise settings.Damaged(f"coworker.yaml is not changed: {exc}") from exc
    elif name == "statusline":
        from .cli_migrate import switch_status_line

        try:
            return switch_status_line(Path.home(), on, replace=False)
        except click.ClickException as error:
            raise settings.Refused(error.message) from None
    else:
        flags.set_flag(name, on, was=given["was"], patience=settings.PAGE_PATIENCE)
    return ""


def change(name: str, given: Any, in_browser: bool) -> str:
    """Change one setting, behaviour or skill, and say what came of it.

    `given` holds `was`, the value that the user saw; `value`, or none of it to go back to the default; and
    `confirmed` once the user has answered the question. Raises KeyError for a name that nobody knows, and
    settings.Refused with its reason when nothing was changed.
    """
    key = settings.BY_NAME.get(name)
    if not key and name not in ("opencode.enabled", "statusline") and not flags.known(name):
        raise KeyError(name)
    if in_browser and key and key.who == settings.TERMINAL:
        raise Level(f"Only in the terminal: {_command(key, _kind(key))}")
    if not isinstance(given, dict) or "was" not in given or not {"was", "value", "confirmed"} >= given.keys() or not isinstance(given.get("confirmed", False), bool):
        raise settings.Refused("The request does not say which value it saw. Load the page again.")
    said = ""
    if key:
        _change_setting(key, given, given.get("confirmed", False))
    else:
        said = _change_switch(name, given)
    counts = key.counts_from if key else SESSION if name == "statusline" else ""
    return " ".join(filter(None, ("Saved.", said, counts and f"It counts from {counts}.",
                                  "Until then the running dashboard keeps the value from before." if counts.startswith("a restart") else "")))
