"""What the Settings page shows, in the browser and in the terminal (core-cli DSGN-W).

Both draw this one answer, so they cannot differ. It changes nothing: every row
names the command that does. The value of a secret is never in it, nor the
variable or the command that leads to it: somebody may have written the secret
itself there.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from . import flags, migrate, settings, switches, tracker

#: The title of each behaviour of flags.py.
BEHAVIOURS = {
    "handoff-skeleton": "A handoff built from git when the model fails",
    "gold-eval-repair": "A model may repair what the checkers found",
    "judge-strict": "Strict judge for the rules that must hold",
}
SESSION = "a new session"
SKILL = "Whether Claude may run this skill. Off: the call is refused, in every session."


def _address(url: str) -> str:
    """Without what can be a key: a name and password before the host, and what follows a question mark."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return "an address that cannot be read"
    return urlunsplit(parts._replace(netloc=parts.netloc.rpartition("@")[2], query="…" if parts.query else "", fragment=""))


def _says(value, empty: str = "none") -> str:
    if isinstance(value, dict):
        return ", ".join(f"{role} {' and '.join(seat) if isinstance(seat, list) else seat}" for role, seat in value.items()) or empty
    return switches._word(value) if value not in ("", None, []) else empty


def _command(key: settings.Key, kind: str) -> str:
    if key.who == settings.SHOWN:
        return ""
    value = {"switch": "<on|off>", "number": "<{} to {}>".format(*key.between or ("", "")), "choice": f"<{'|'.join(key.choices)}>",
             "list": "<name,name>", "names": "'<JSON>'", "secret": """'{"env": "<NAME OF A VARIABLE>"}'"""}.get(kind, "<text>")
    return f"ww config set {key.name} {value}"


def _secret(key: settings.Key, row: dict) -> dict:
    """How a secret is kept and whether it leads to a value, in place of the value."""
    held = settings.layers((key.name,), Path.home())[0][key.name]
    usable = settings.find(key.name, Path.home())
    if usable.layer == "environment":
        kept = "variable"
    elif usable.value:
        kept = "command" if "command" in usable.value else "variable"
    else:  # text is refused; `problems` says so
        kept = "text" if any(isinstance(raw, str) and raw for raw, _ in held) else "none"
    there = bool(settings.secret(key.name))
    ways = {"variable": "set, in a variable", "command": "set, a command prints it", "text": "not set: it stands in the file as text, which is not used",
            "none": f"not set: {key.empty}" if key.empty != "none" else "not set"}
    says = ways[kept] + (", but it leads to no value" if kept in ("variable", "command") and not there else "")
    return {k: v for k, v in row.items() if k != "value"} | {
        "kept": kept, "there": there, "says": says, "default": None, "default_says": "not set", "differs": kept != "none"}


def _tracker(rows: dict[str, dict], layers: dict[str, str], elsewhere: list) -> None:
    """The `tracker:` line of a CLAUDE.md counts between the settings files and the option (install-and-uninstall DSGN-E)."""
    kind, repo = rows["tracker.type"], rows["tracker.project"]

    def read(line: str) -> tuple[str, str]:
        name, _, project = line.partition(":")
        return (name if name in settings.BY_NAME["tracker.type"].choices else "local"), project

    machine = Path.home() / ".claude" / "CLAUDE.md"
    if "user" not in layers.values():
        if line := tracker.line_in(machine):
            for row, value in zip((kind, repo), read(line)):
                row |= {"value": value, "source": f"the line `tracker:` in {machine}"}
    elif layers["tracker.type"] != "user" and repo["value"]:  # a repository without a type means GitHub
        kind |= {"value": "github", "source": repo["source"]}
    for folder, _, own in elsewhere:
        file = folder / "CLAUDE.local.md"
        if not {"tracker.type", "tracker.project"} & own.keys() and (line := tracker.line_in(file)):
            for row, value in zip((kind, repo), read(line)):
                row["overrides"].append({"where": str(file), "says": value or "none"})


def _setting(value: settings.Value, users: dict, elsewhere: list, problems: list[str]) -> dict:
    key = settings.BY_NAME[value.key]
    if key.secret:  # what another program's file gives its sessions does not reach the dashboard
        users, elsewhere = {}, []
    found = switches._setting(value, users, elsewhere, problems)
    kind = ("secret" if key.secret else "names" if key.merged else "choice" if key.choices else
            {bool: "switch", int: "number", list: "list"}.get(type(key.default), "text"))
    row = {"name": key.name, "title": key.title, "what": key.help, "group": key.group, "kind": kind, "choices": list(key.choices),
           "value": found["on"], "default": key.default_now(), "source": found["source"], "locked": found["locked"].replace(", so a switch here would change nothing.", ". Take it out there to change it here."),
           "who": key.who, "counts_from": key.counts_from, "asks": key.asks, "overrides": found["overrides"], "command": _command(key, kind)}
    return _secret(key, row) if key.secret else row


def _finish(row: dict) -> dict:
    """What follows from the value: whether it is off or differs, and the words for it."""
    if row["kind"] == "secret":
        return row | {"off": False}
    key = settings.BY_NAME.get(row["name"])
    empty = key.empty if key else "none"
    if row["name"] in ("llm.base_url", "memory.qdrant_url"):
        row["value"] = _address(row["value"])
        row["overrides"] = [o | {"says": _address(o["says"])} for o in row["overrides"]]
    row |= {"off": row["value"] is False or row["value"] == "off", "differs": row["value"] != row["default"],
            "says": _says(row["value"], empty), "default_says": _says(row["default"], empty)}
    if row["kind"] == "names":
        own = settings._held(row["name"])
        row["names"] = [{"name": name, "says": _says(held), "own": name in own} for name, held in row["value"].items()]
        row["says"], row["default_says"] = f"{len(row['value'])} names, {len(own)} of them yours", f"{len(row['default'])} names"
    return row


def _other(name: str, title: str, what: str, group: str, command: str, on: bool, default: bool, source: str, **more) -> dict:
    return {"name": name, "title": title, "what": what, "group": group, "kind": "switch", "choices": [], "value": on, "default": default,
            "source": source, "locked": "", "who": settings.MACHINE, "counts_from": "", "asks": "", "overrides": [], "command": command} | more


def _flags() -> list[dict]:
    set_there, file = flags.load(), str(flags.flags_path())
    return [_other(f["name"], BEHAVIOURS[f["name"]] if f["kind"] == "feature" else f["name"].partition(":")[2],
                   f["what"] if f["kind"] == "feature" else " ".join(filter(None, (SKILL, f["what"]))),
                   "General" if f["kind"] == "feature" else "Skills", f"ww flag <on|off> {f['name']}",
                   f["on"], f["default"], file if f["name"] in set_there else "default") for f in flags.listing()]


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
    _tracker(rows, {v.key: v.layer for v in values}, elsewhere)
    code, line = switches._opencode(), switches._status_line(held, elsewhere)
    others = [
        _other("opencode.enabled", "walter-worker in OpenCode", code["what"], "Sessions", "setup/opencode-cursor.sh", code["on"], False,
               code["source"], locked=code["locked"]),
        _other("statusline", "Status line in Claude Code", line["what"], "Sessions", "ww statusline <on|off>", line["on"], False,
               line["source"], locked=line["locked"], overrides=line["overrides"], counts_from=SESSION),
    ]
    every = [_finish(row) for row in [*rows.values(), *others, *_flags()]]
    return {"file": str(settings.user_file()), "problems": [str(p) for p in problems], "can_change": can_change, "groups": list(settings.GROUPS),
            "settings": sorted(every, key=lambda row: settings.GROUPS.index(row["group"])), "pr_mode": switches._pr_mode()}
