"""Every setting in one file: ~/.ww/walter-worker.json (PRD 2026-12-23 P0-3).

A value is looked for in this order, and the first place that has it wins:

1. its environment variable, when it has one: WW_<NAME>, then the name it had before;
2. the project's own file, <project>/.ww/walter-worker.json. It is read
   only in a project of the catalog, and never for a key that decides
   where data goes or what a secret is: a cloned repository must not be able to
   switch a cloud model on;
3. ~/.ww/walter-worker.json;
4. the place the setting lived before this file (coworker.yaml, a marker file);
5. the default.

`ww config show` prints each value and which of these it came from.

A secret is a reference, {"env": "NAME"} or {"command": "..."}, read when it is
needed. Only the key of the stand-in, llm.auth, may also be {"text": "<key>"} or
{"path": "<file>"} in the user's file (core-cli ARD-AC, DSGN-Z); any other text is
refused.

Only the standard library is imported here, so a hook can ask for a value
quickly: python -m ww.settings <key>.
"""

from __future__ import annotations

import errno
import json
import os
import re
import shlex
import stat
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from . import places

FILE_NAME = "walter-worker.json"
#: Where the user's file is, when it is not in our folder.
FILE_ENV = "WW_CONFIG"
PLUGIN_OPTION = "coworker.yaml options.{} (plugin option)"
#: Variables that this program gave itself from the settings, for a library. They decide nothing.
SET_HERE: set[str] = set()
FALSE_WORDS = ("0", "false", "off", "no")
TRUE_WORDS = ("1", "true", "on", "yes")


def user_file() -> Path:
    return Path(places.env(FILE_ENV) or places.folder() / FILE_NAME)


# ── where a setting lived before this file ──────────────────────────────────


def _old_cloud_llm():
    from .options import DEFAULTS, read_options

    value = read_options().cloud_llm
    return (value, PLUGIN_OPTION.format("cloud_llm")) if value != DEFAULTS["cloud_llm"] else None


def _old_tracker_repo():
    from .options import read_options

    return read_options().tracker_repo


def _old_tracker_type():
    return ("github", PLUGIN_OPTION.format("tracker_repo")) if _old_tracker_repo() else None


def _old_tracker_project():
    repo = _old_tracker_repo()
    return (repo, PLUGIN_OPTION.format("tracker_repo")) if repo else None


def _old_scope():
    from . import config

    try:
        text = config.GLOBAL_CONFIG.read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        name, _, value = line.partition(":")
        if name == "sdd_scope" and value.split("#")[0].strip().strip("\"'") == "all":
            return "all", "coworker.yaml sdd_scope"
    return None


def _marker(*parts: str) -> Callable[[], tuple[Any, str] | None]:
    """A setting that was switched off by an empty file in our folder."""
    def old():
        path = places.folder().joinpath(*parts)
        return (False, f"marker file {path}") if path.exists() else None
    return old


# ── the settings ────────────────────────────────────────────────────────────

#: Who may change a setting (core-cli DSGN-X): a browser on this machine or the terminal; only the terminal; nobody.
MACHINE, TERMINAL, SHOWN = "machine", "terminal", "shown"
#: The groups of the Settings page, in its order.
GROUPS = ("Models", "Asking other models", "Sessions", "Memory", "Skills", "Tracker", "Dashboard", "General", "Files")


@dataclass(frozen=True)
class Key:
    name: str
    default: Any
    help: str
    env: str = ""
    choices: tuple[str, ...] = ()
    #: The smallest and the largest number the setting takes.
    between: tuple[int, int] | None = None
    secret: bool = False
    #: The forms a secret may have in the file (core-cli DSGN-Z): one line decides it.
    forms: tuple[str, ...] = ("env", "command")
    #: The project's file may not set it: it decides where data goes, or is this machine's alone.
    user_only: bool = False
    old: Callable[[], tuple[Any, str] | None] | None = None
    #: The default is a path in our folder, written from there.
    in_folder: bool = False
    #: An object put together from every place, name by name, the nearer place first.
    merged: bool = False
    #: Looks into a value that is about to be written; raises Refused.
    inside: Callable[[Any], None] | None = None
    # What the Settings page says of it, beside `help`. Without the first three there is no setting.
    title: str = ""
    group: str = ""
    who: str = ""
    #: When a change takes effect; "" is at the next use.
    counts_from: str = ""
    #: What follows from a change that opens something or sends something.
    asks: str = ""
    #: What an empty value means.
    empty: str = "none"

    def __post_init__(self):
        if not self.title or self.group not in GROUPS or self.who not in (MACHINE, TERMINAL, SHOWN):
            raise ValueError(f"the setting {self.name} needs a title, a group of the Settings page and who may change it")

    def default_now(self) -> Any:
        """The default; a path in our folder names the folder in use."""
        return f"~/{places.folder().name}/{self.default}" if self.in_folder else self.default


def _seats_inside(raw: dict) -> None:
    from . import seats

    seats.check_seats(raw)


def _models_inside(raw: str) -> None:
    """The models go to `claude --model`, where a name that begins with - would be an option, as for a seat."""
    if any(part.strip().startswith("-") for part in raw.split(",")):
        raise Refused("a model begins with -")


def _teams_inside(raw: dict) -> None:
    from . import teams

    teams.check_teams(raw)


#: The seats and teams that come with walter-worker (walter-worker-swarm PRD-AM, PRD-AW).
SEATS = {"opus": "claude:claude-opus-5-6@high", "fable": "claude:claude-fable-5-2@high",
         "astra": "codex:gpt-6.3-astra@high", "deepseek": "opencode:deepseek/deepseek-v4-pro@high",
         "glm": "opencode:zai-coding-plan/glm-5.4@high"}
TEAMS = {"claude": {"main": "opus", "critic": "fable", "test-plan": "fable"},
         "claude-codex": {"main": "opus", "critic": "astra", "test-plan": "astra"},
         "big-group": {"main": "opus", "critic": "astra", "test-plan": ["glm", "deepseek", "astra"]}}

KEYS: tuple[Key, ...] = (
    Key("profile", "work", "work or personal. Personal skills are deployed only on a personal machine.",
        choices=("work", "personal"), user_only=True,
        title="Work or personal machine", group="General", who=MACHINE, counts_from="the next update of walter-worker"),
    Key("llm.provider", "claude", "claude: Haiku through the `claude` command, then llm.fallback if one is set. "
        "off: never a cloud model through an API, whatever llm.fallback says; Haiku is still asked. "
        "`ww ask` then starts neither Codex nor OpenCode; a seat of Claude Code is still asked.",
        choices=("claude", "off"), user_only=True,
        title="Cloud models allowed", group="Models", who=MACHINE, asks="The stand-in in the cloud may be asked again, if one is set."),
    Key("llm.model", "", "The model asked instead of the default (haiku).", env="WW_LLM_MODELS", user_only=True, inside=_models_inside,
        title="Model for walter-worker's own work", group="Models", who=MACHINE, empty="haiku"),
    Key("llm.keep_claude_env", False, "Whether the `claude` that walter-worker starts gets ANTHROPIC_BASE_URL, ANTHROPIC_MODEL, "
        "ANTHROPIC_API_KEY and ANTHROPIC_AUTH_TOKEN of the shell. On where Claude is reached only through a company gateway.",
        user_only=True,
        title="Reach Claude the way the shell says", group="Models", who=TERMINAL,
        asks="Claude is then reached the way your shell says, also through another company; or no longer through your company's own address."),
    Key("llm.timeout", 120, "Seconds a model may take for one answer, 1 to 3600. Raise it on a slow network or behind a proxy.",
        between=(1, 3600), user_only=True,
        title="How long a model may take, in seconds", group="Models", who=MACHINE,
        asks="Below 30 seconds and with a stand-in set, Claude is given up early, and the text goes to the stand-in."),
    Key("llm.fallback", "off", "The one cloud model that may stand in when Haiku fails. Turning it on sends "
        "session content to that service.", choices=("off", "deepseek", "gemini"), user_only=True,
        old=_old_cloud_llm,
        title="Stand-in when Claude does not answer", group="Models", who=MACHINE,
        asks="What your sessions say is sent to this company when Claude does not answer."),
    Key("llm.base_url", "", "Another address for the fallback model, such as a company gateway.", user_only=True,
        title="Address of the stand-in", group="Models", who=TERMINAL, empty="the service's own",
        asks="Content is sent to this address, and the key too."),
    Key("llm.auth", None, "The fallback model's key. Default: DEEPSEEK_API_KEY or GEMINI_API_KEY.",
        secret=True, user_only=True, forms=("env", "command", "text", "path"),
        title="Key of the stand-in", group="Models", who=TERMINAL, empty="the service's own variable"),
    Key("ask.seats", SEATS, "The models `ww ask` can ask, by a short name: {\"astra\": \"codex:gpt-6.3-astra@high\"}. "
        "Those that come with walter-worker stay beside yours.", user_only=True, merged=True, inside=_seats_inside,
        title="Models by a short name", group="Asking other models", who=MACHINE, asks="`ww ask` sends texts to the companies of these models."),
    Key("ask.teams", TEAMS, "Which seats have which role, by the team's name: {\"mine\": {\"main\": \"opus\"}}.",
        merged=True, inside=_teams_inside,
        title="Teams", group="Asking other models", who=MACHINE, asks="`ww ask` sends texts to the companies of the models in a team."),
    Key("ask.team", "claude", "The team that `ww team show` prints when none is named.",
        title="The team that is used", group="Asking other models", who=MACHINE,
        asks="`ww ask` sends texts to the companies of the models in this team."),
    Key("ask.off", [], "Models and providers that `ww ask` never sends a text to, such as deepseek or "
        "openai/gpt-6.3-astra.", user_only=True,
        title="Never ask these", group="Asking other models", who=MACHINE, asks="A name that is taken out may be sent texts again."),
    Key("tracker.type", "local", "local (a folder on this machine), github or jira.",
        choices=("local", "github", "jira"), old=_old_tracker_type,
        title="Where tickets go", group="Tracker", who=MACHINE, asks="Handoffs and tickets go there."),
    Key("tracker.project", "", "owner/repo of a private GitHub repository.", old=_old_tracker_project,
        title="Repository of the tickets", group="Tracker", who=MACHINE,
        asks="Handoffs and tickets go to this repository. walter-worker checks that it is private, not whose it is."),
    Key("session.storage.type", "sqlite", "Where sessions are kept. Only sqlite exists.", choices=("sqlite",),
        user_only=True,
        title="Kind of storage", group="Files", who=SHOWN),
    Key("session.storage.path", "analytics/analytics.db", "The sqlite file.",
        env="WW_ANALYTICS_DB", user_only=True, in_folder=True,
        title="Database of the sessions", group="Files", who=TERMINAL),
    Key("memory.qdrant_url", "", "A Qdrant server. Empty: the store inside ~/.ww.",
        env="WW_QDRANT_URL", user_only=True,
        title="Memory server", group="Memory", who=TERMINAL, empty="none, a folder on this machine", asks="Content is sent to this address."),
    Key("memory.telemetry", False, "Whether mem0 may send its usage figures to its maker.",
        env="MEM0_TELEMETRY", user_only=True,
        title="Report use to mem0", group="Memory", who=MACHINE, counts_from="a restart of the dashboard",
        asks="The memory library reports its use to its maker."),
    Key("memory.skill_threshold", 10, "Tool calls a task needs before it can become a skill candidate, 1 to 1000.",
        env="WW_SKILL_THRESHOLD", between=(1, 1000),
        title="Steps before a task becomes a skill", group="Memory", who=MACHINE),
    Key("memory.feature_notes", True, "Whether earlier notes of a feature are looked up at session start.",
        old=_marker("memory", "feature-notes", "off"),
        title="Show old notes of a feature", group="Memory", who=MACHINE, counts_from="a new session"),
    Key("memory.capture", True, "Whether notes are taken from a session when it ends. The text of the session goes to "
        "the model for it, which costs tokens.", user_only=True,
        title="Take notes when a session ends", group="Memory", who=MACHINE, asks="What a session said is sent to the model when it ends."),
    Key("output.language", "", "The language of what the model writes for you: summaries, handoffs, notes and the "
        "descriptions of skill drafts, such as English or Simplified Chinese. Empty: that of your messages in the session.",
        env="WW_OUTPUT_LANGUAGE", user_only=True,
        title="Language of what a model writes", group="General", who=MACHINE, empty="that of your messages"),
    Key("skills.auto_apply", [], "Skills whose text is put before the model at every session start.",
        title="Skills put before the model each time", group="Skills", who=MACHINE, counts_from="a new session"),
    Key("skills.rules_file", "", "A file that says which skills must have run in a session before a skill may "
        "(the skill gate refuses the call otherwise).", user_only=True,
        title="Which skill needs which", group="Skills", who=TERMINAL),
    Key("skills.dir", "~/.claude/skills", "Where installed skills are looked for.", env="WW_SKILLS_DIR",
        user_only=True,
        title="Folder of the skills", group="Skills", who=TERMINAL),
    Key("skills.flags_file", "flags.json", "The file that says which behaviors and skills are on or off.",
        env="WW_FLAGS_FILE", user_only=True, in_folder=True,
        title="File of the behaviors and skills that are on or off", group="Files", who=TERMINAL),
    Key("hooks.sdd_scope", "catalog", "Where walter-worker steers the model: catalog (the projects of the "
        "project catalog) or all (every git checkout).", choices=("catalog", "all"), user_only=True, old=_old_scope,
        title="Where walter-worker steers sessions", group="Sessions", who=MACHINE, counts_from="a new session; for the rule about edits, at once"),
    Key("hooks.feature_gate", True, "Whether an edit in a project of the catalog needs an active feature. "
        "A project's own file can switch it off for that project.", env="WW_FEATURE_GATE",
        title="An edit needs an active feature", group="Sessions", who=MACHINE, asks="Sessions may then edit without an active feature."),
    Key("hooks.feature_gate_skip", [], "Folders in which an edit needs no feature, such as a notes folder.",
        user_only=True,
        title="Folders without that rule", group="Sessions", who=MACHINE, asks="Sessions may then edit there without an active feature."),
    Key("hooks.notify", True, "Desktop notice when Claude Code waits for the user.", env="WW_NOTIFY",
        user_only=True, old=_marker("notify-off"),
        title="Desktop notice when a session waits", group="Sessions", who=MACHINE),
    Key("hooks.auto_handoff", True, "Whether a session that changed files and left no handoff gets one written when it "
        "ends. The text of the session goes to the model for it, which costs tokens, and the handoff goes to the tracker.",
        user_only=True,
        title="Write a handoff at the end", group="Sessions", who=MACHINE,
        asks="What a session said is sent to the model when it ends, and a handoff goes to your tracker."),
    Key("hooks.peers", True, "Whether a session is told which other sessions run in its checkout: at its start, and "
        "at a message when they changed.", user_only=True,
        title="Tell a session about the others in its folder", group="Sessions", who=MACHINE),
    Key("hooks.rules_file", "rules.yaml", "The standing rules written into CLAUDE.local.md.",
        env="WW_RULES_FILE", user_only=True, in_folder=True,
        title="Standing rules", group="Files", who=TERMINAL),
    Key("statusline.github", True, "Whether the status bar shows the branch's pull request. `gh` then asks GitHub about the "
        "branch, at most once a minute.", user_only=True,
        title="Pull request of the branch in the status line", group="Sessions", who=MACHINE),
    Key("dashboard.user", "coworker", "The name the dashboard asks for.", env="WW_DASHBOARD_USER",
        user_only=True,
        title="Name for the login", group="Dashboard", who=TERMINAL),
    Key("dashboard.password", None, "Needed to open the dashboard from another machine.",
        env="WW_DASHBOARD_PASSWORD", secret=True, user_only=True,
        title="Password", group="Dashboard", who=TERMINAL),
    Key("dashboard.web_dir", "", "The folder of the spec website. Empty: web/ of the checkout, "
        "or ~/.ww/web for an installed package.", env="WW_WEB_DIR", user_only=True,
        title="Folder of the specs' website", group="Dashboard", who=TERMINAL, counts_from="a restart of the dashboard", empty="web/ of the checkout, or ~/.ww/web"),
    Key("dashboard.projects_root", "~/project", "The folder whose projects the spec website lists.",
        env="WW_PROJECTS_ROOT", user_only=True,
        title="Folder of your projects", group="Dashboard", who=TERMINAL),
    Key("check.tests_checkout", "", "A walter-worker source checkout. `ww service install` then schedules "
        "its lint and tests twice a day. Empty: no test run is scheduled.", user_only=True,
        title="Checkout that is tested twice a day", group="Files", who=TERMINAL, counts_from="the next `ww service install`"),
)
BY_NAME = {key.name: key for key in KEYS}


@dataclass(frozen=True)
class Value:
    key: str
    value: Any
    source: str
    #: environment, project, user, old or default
    layer: str = "default"


class Refused(ValueError):
    """A value that cannot be used; the message says which and why.

    `code` is its name in the answer of the dashboard. `phrase` says why in a few fixed words, where `ww ask` keeps them
    of a seat (walter-worker-swarm PRD-BH).
    """

    code = "refused"

    def __init__(self, why: str = "", phrase: str = "") -> None:
        super().__init__(why)
        self.phrase = phrase


class Busy(Refused):
    """Another program holds the lock of the file."""

    code = "busy"


class Changed(Refused):
    """The setting no longer has the value that the caller saw."""

    code = "changed"


class Damaged(Refused):
    """The file cannot be read or written."""

    code = "damaged"


class Unconfirmed(Refused):
    """The change opens or sends something, and nobody has said yes. `yes` is the name of the button that does."""

    code = "confirm"

    def __init__(self, sentence: str, yes: str):
        super().__init__(sentence)
        self.yes = yes


class Remark(str):
    """What was wrong in a file, as a sentence, with the setting and the file it is about ("" when it is about all of it)."""

    key: str
    file: str

    def __new__(cls, text: str, key: str = "", file: str | Path = ""):
        self = super().__new__(cls, text)
        self.key, self.file = key, str(file)
        return self


def _checked(key: Key, raw: Any, env: bool = False) -> Any:
    """`raw` as the type the key has. Raises Refused for a value the key cannot take.

    The reason says what can be taken and not what was given: that can be a key in the wrong place.
    """
    if key.secret:
        if env:  # the variable holds the secret itself: point at it
            return {"env": places.env_name(key.env)}
        kind, held = next(iter(raw.items())) if isinstance(raw, dict) and len(raw) == 1 else ("", None)
        # What cannot be the name of a variable may be the secret itself, and a name is printed.
        if kind in key.forms and isinstance(held, str) and (kind != "env" or re.fullmatch(r"\w+", held)) and (held or kind == "command"):
            return raw
        if "text" in key.forms:
            raise Refused('a secret is written as {"env": "NAME"}, {"command": "..."}, {"path": "<file>"} or {"text": "<key>"}')
        raise Refused('a secret is written as a reference, {"env": "NAME"} or {"command": "..."}, never as text')
    kind = type(key.default)
    if kind is bool:
        if isinstance(raw, bool):
            return raw
        word = str(raw).strip().lower()
        if env or word in FALSE_WORDS + TRUE_WORDS:  # any other word in a variable means on
            return word not in FALSE_WORDS
        raise Refused("the value is neither true nor false")
    elif kind is int:
        if isinstance(raw, (int, str)) and not isinstance(raw, bool):
            try:
                number = int(raw)
                if key.between is None or key.between[0] <= number <= key.between[1]:
                    return number
            except ValueError:
                pass
    elif kind is dict:
        if isinstance(raw, dict):
            return raw
        raise Refused("the value is not an object of names")
    elif kind is list:
        if isinstance(raw, str):
            return [item.strip() for item in raw.split(",") if item.strip()]
        if isinstance(raw, list) and all(isinstance(item, str) for item in raw):
            return raw
    elif isinstance(raw, str):
        text = raw.strip()
        if not key.choices:
            return text
        if text.lower() in key.choices:
            return text.lower()
        raise Refused(f"the value is not one of {', '.join(key.choices)}")
    if key.between:
        raise Refused(f"the value is not a whole number from {key.between[0]} to {key.between[1]}")
    raise Refused(f"the value is not {'a list of names' if kind is list else 'a text' if kind is str else 'a ' + kind.__name__}")


def _flat(data: dict, prefix: str = "") -> dict[str, Any]:
    """{"llm": {"fallback": "off"}} as {"llm.fallback": "off"}. A known key's own value is not opened."""
    out: dict[str, Any] = {}
    for name, value in data.items():
        full = prefix + str(name)
        if isinstance(value, dict) and full not in BY_NAME:
            out.update(_flat(value, full + "."))
        else:
            out[full] = value
    return out


DEEP = 20


def _deeper(value: Any, than: int) -> bool:
    held = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return than == 0 or any(_deeper(one, than - 1) for one in held)


def _load(path: Path) -> dict[str, Any]:
    """The JSON object in the file. Raises OSError or ValueError, which say what is wrong and nothing of what stands in it."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except RecursionError:
        raise ValueError("it holds objects in objects without end") from None
    if not isinstance(data, dict):
        raise ValueError("it does not hold a JSON object")
    if _deeper(data, DEEP):
        raise ValueError("it holds objects in objects without end")
    return data


def _named(name: str) -> str:
    """The name of a setting that there is not, for a message; not when it is written as no setting is, because it can be a key."""
    if re.fullmatch(r"[a-z_]{1,30}(\.[a-z_]{1,30}){0,3}", name):
        return name
    section = name.partition(".")[0]
    return f"a name in {section}" if any(key.name.startswith(section + ".") for key in KEYS) else "one of its names"


def _read(path: Path, problems: list[str]) -> dict[str, Any]:
    """The file's values by dotted name; {} when it is missing or cannot be read."""
    try:
        data = _load(path)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        problems.append(Remark(f"{path} is not read: {exc}", file=path))
        return {}
    flat = _flat(data)
    for name in [n for n in flat if n not in BY_NAME]:
        problems.append(Remark(f"{path}: {_named(name)} is not a setting", name, path))
        del flat[name]
    return flat


def target() -> Path:
    """The user's settings file behind all links; the link itself when it leads round in a circle."""
    try:
        return user_file().resolve()
    except (OSError, RuntimeError):
        return user_file()


def project_file(cwd: str | os.PathLike | None = None) -> Path | None:
    """The nearest project's own walter-worker.json at or above `cwd`, below the home folder; the user's is not one."""
    try:
        start = Path(cwd or os.getcwd()).resolve()
    except FileNotFoundError:  # the folder this runs in was deleted
        return None
    own = target()
    return next((f for f in places.project_files(FILE_NAME, start, stop=Path.home()) if f.resolve() != own), None)


def _in_catalog(folder: Path) -> bool:
    """Whether the folder is in a project of the catalog, or is a worktree of one's repository."""
    from . import config

    spots = [folder.resolve()]
    if original := places.worktree_of(spots[0]):
        spots.append(original)
    try:
        tops = [Path(os.path.expanduser(p.local_path)).resolve() for p in config.load_project_catalog().projects]
    except Exception:  # noqa: BLE001 - a catalog that cannot be read lists nothing
        return False
    home = Path.home().resolve()
    return any(top != home and (spot == top or top in spot.parents) for spot in spots for top in tops)


def _layers(keys: list[Key], cwd: str | os.PathLike | None,
            problems: list[str]) -> list[tuple[Key, list[tuple[Any, str, str]]]]:
    """For each key what each place holds for it, the nearest place first: the raw value, where it stands, and the layer."""
    ours = _read(user_file(), problems)
    theirs: dict[str, Any] = {}
    found = None if all(key.user_only for key in keys) else project_file(cwd)
    if found:
        if _in_catalog(found.parent.parent):
            theirs = _read(found, problems)
        else:
            problems.append(Remark(f"{found} is not read: its folder is not a project of the catalog", file=found))
    out = []
    for key in keys:
        layers: list[tuple[Any, str, str]] = []
        held = key.env and places.env_name(key.env)
        if held and held not in SET_HERE:  # an empty variable is no value
            layers.append((os.environ[held], f"environment variable {held}", "environment"))
        if key.name in theirs:
            if key.user_only:
                problems.append(Remark(f"{found}: {key.name} is not read from a project's file; set it in {user_file()}",
                                       key.name, found))
            else:
                layers.append((theirs[key.name], str(found), "project"))
        if key.name in ours:
            layers.append((ours[key.name], str(user_file()), "user"))
        out.append((key, layers))
    return out


def layers(names: tuple[str, ...], cwd: str | os.PathLike | None = None) -> tuple[dict[str, list[tuple[Any, str]]], list[str]]:
    """What each place holds for each of `names`, unchecked and with the place, the nearest first; and what was wrong."""
    problems: list[str] = []
    found = _layers([BY_NAME[name] for name in names], cwd, problems)
    return {key.name: [(raw, source) for raw, source, _ in held] for key, held in found}, problems


def explain(cwd: str | os.PathLike | None = None, only: str | None = None) -> tuple[list[Value], list[str]]:
    """Every setting with where its value came from, and what was wrong in the files.

    `only` names one key, and then only what that key needs is read.
    """
    problems: list[str] = []
    keys = [BY_NAME[only]] if only else list(KEYS)
    values = []
    for key, layers in _layers(keys, cwd, problems):
        chosen = None
        usable = []
        for raw, source, layer in layers:
            try:
                value = _checked(key, raw, layer == "environment")
                if key.inside and key.user_only:  # one team that is wrong does not harm the others; one seat does
                    key.inside(value)
                usable.append(Value(key.name, value, source, layer))
            except Refused as exc:
                problems.append(Remark(f"{source}: {key.name}: {exc}", key.name, source))
            else:
                if not key.merged:
                    break
        if key.merged:
            usable = [part for part in usable if part.value]
        if usable and key.merged:
            whole = dict(key.default)
            for part in reversed(usable):
                whole.update(part.value)
            chosen = Value(key.name, whole, usable[0].source, usable[0].layer)
        elif usable:
            chosen = usable[0]
        if chosen is None and key.old:
            before = key.old()
            chosen = Value(key.name, *before, "old") if before else None
        values.append(chosen or Value(key.name, key.default_now(), "default"))
    return values, problems


def find(name: str, cwd: str | os.PathLike | None = None) -> Value:
    return explain(cwd, only=name)[0][0]


def get(name: str, cwd: str | os.PathLike | None = None) -> Any:
    return find(name, cwd).value


def path(name: str, cwd: str | os.PathLike | None = None) -> Path:
    """A setting that names a file or folder, with ~ opened."""
    return Path(os.path.expanduser(get(name, cwd)))


def chosen_path(name: str) -> Path | None:
    """The file or folder a setting names, or None when nothing set it and the caller's own default holds."""
    found = find(name)
    return Path(os.path.expanduser(found.value)) if found.source != "default" and found.value else None


#: How long the command of a secret may take.
SECRET_SECONDS = 10


def secret(name: str) -> str:
    """The secret the setting points at, or "" when there is none. It is read now and kept nowhere."""
    return secret_or_why(name)[0]


def secret_or_why(name: str) -> tuple[str, str]:
    """The secret, and when one is set that cannot be read, the reason. Both are "" when none is set.

    The reason never holds the command or what it printed: either can be secret.
    """
    values, problems = explain(only=name)
    ref = values[0].value
    if not ref:
        return "", _why_unusable(name, problems)
    if "env" in ref:
        found = os.environ.get(ref["env"], "")
        return found, "" if found else f"the environment variable {ref['env']} is not set"
    if "text" in ref:
        why = _exposed(target())
        return ("", f"its key is not used: {why}") if why else _a_key(ref["text"].strip(), "its text")
    if "path" in ref:
        return _key_file(_key_place(ref["path"]))
    try:
        done = subprocess.run(shlex.split(ref["command"]), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=SECRET_SECONDS)
    except subprocess.TimeoutExpired:
        return "", f"its command took longer than {SECRET_SECONDS} seconds"
    except (OSError, ValueError, IndexError):  # IndexError: the command is empty
        return "", "its command could not be started, or printed something that is no text"
    if done.returncode:
        return "", f"its command ended with exit code {done.returncode}"
    found = done.stdout.strip()
    return found, "" if found else "its command printed nothing"


def _exposed(path: Path) -> str:
    """Why a key in this file can get to others, or "": a mode other than 600, or a git checkout around it."""
    try:
        mode = path.stat().st_mode
    except OSError as exc:
        return f"{path} cannot be read: {os.strerror(exc.errno) if exc.errno else exc}"
    if mode & 0o077:
        return f"{path} can be read by others; chmod 600 {path}"
    found = next((above for above in path.parents if _is_checkout(above)), None)
    return f"{path} is in the git checkout {found}, where a key can be committed" if found else ""


def _is_checkout(folder: Path) -> bool:
    """Whether git takes the folder for the top of a checkout: a .git folder with HEAD, or a .git file that names one."""
    marker = folder / ".git"
    try:
        return (marker / "HEAD").is_file() or marker.is_file() and marker.read_text(errors="replace").startswith("gitdir:")
    except OSError:
        return False


#: Of a key as text or in a file: the fewest characters, fewer can be a word that the cleaning would replace
#: everywhere (DSGN-Z); and the most bytes of a key file.
KEY_LEAST, KEY_FILE_MOST = 16, 4096


def _a_key(found: str, where: str) -> tuple[str, str]:
    """`found` when it can be a key; else why not, without it."""
    if found == REMOVED:
        return "", f"{where} is {REMOVED}, which a copy of the settings holds in place of a key; write the key again"
    if len(found) < KEY_LEAST or any(c.isspace() for c in found):
        return "", f"{where} is no key: that is one word of at least {KEY_LEAST} characters" if found else f"{where} is empty"
    return found, ""


def _key_place(named: str) -> Path:
    """The file that a key's {"path": ...} names. A relative path counts from the settings file's folder."""
    path = Path(os.path.expanduser(named))
    return path if path.is_absolute() else user_file().parent / path


def key_files() -> list[Path]:
    """The files that the settings name as keys' own: they are never sent to a model (PRD-BQ)."""
    refs = [explain(only=key.name)[0][0].value for key in KEYS if key.secret and "path" in key.forms]
    return [_key_place(ref["path"]) for ref in refs if isinstance(ref, dict) and isinstance(ref.get("path"), str)]


def _key_file(path: Path) -> tuple[str, str]:
    """The key alone in a plain file of its own, spaces and line ends around it left out.
    The path is named only once a file is there: a path that leads nowhere may be the key."""
    try:
        path = path.resolve(strict=True)
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)  # a pipe would wait for a writer
    except (OSError, RuntimeError):
        return "", "the file that it names is not there, or cannot be opened"
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return "", f"its file {path} is no plain file"
        if why := _exposed(path):
            return "", f"its key is not used: {why}"
        data = os.read(fd, KEY_FILE_MOST + 1)
    except OSError:
        return "", f"its file {path} cannot be read"
    finally:
        os.close(fd)
    if len(data) > KEY_FILE_MOST:
        return "", f"its file {path} holds more than {KEY_FILE_MOST} bytes, more than a key"
    try:
        return _a_key(data.decode("utf-8").strip(), f"what its file {path} holds")
    except ValueError:
        return "", f"its file {path} cannot be read as text"


def _why_unusable(name: str, problems: list[str]) -> str:
    """What is wrong with the setting in the user's file. Of a damaged file, only when it can hold this setting."""
    file = user_file()
    for problem in problems:
        if problem.startswith(f"{file}: {name}: "):
            return problem
        if problem.startswith(f"{file} is not read: "):
            try:
                text = file.read_text(encoding="utf-8")
            except (OSError, ValueError):
                return problem
            return problem if name.rsplit(".", 1)[-1] in text else ""
    return ""


def _drop(data: dict, name: str) -> None:
    """Take the setting out of `data`, however its dotted name is spread over the sections."""
    for part in [p for p in data if name == p or name.startswith(p + ".")]:
        if part == name:
            del data[part]
        elif isinstance(data[part], dict):
            _drop(data[part], name[len(part) + 1:])


def _spots(data: dict, name: str) -> list[tuple[dict, str]]:
    """Where the setting stands in `data`: each section that holds it, with the name there."""
    found = []
    for part in [p for p in data if name == p or name.startswith(p + ".")]:
        if part == name:
            found.append((data, part))
        elif isinstance(data[part], dict):
            found += _spots(data[part], name[len(part) + 1:])
    return found


#: What a copy of the file holds in place of a key written as text (core-cli DSGN-AB).
REMOVED = "[secret removed]"


def _a_reference(raw: Any) -> bool:
    """Whether a secret's value only points at the secret: a variable's name or a command. Any other can hold it."""
    kind, held = next(iter(raw.items())) if isinstance(raw, dict) and len(raw) == 1 else ("", None)
    return isinstance(held, str) and (kind == "command" or kind == "env" and bool(re.fullmatch(r"\w+", held)))


def without_keys(data: dict) -> dict:
    """The file's data for a copy: a secret in any form but a reference, allowed or not, is replaced."""
    data = json.loads(json.dumps(data))
    for key in (k for k in KEYS if k.secret):
        for at, name in _spots(data, key.name):
            if not _a_reference(at[name]):
                at[name] = REMOVED
    return data


def keeping_keys(copy: dict, now: dict) -> tuple[dict, list[str]]:
    """What going back to `copy` writes, and the secrets whose value is the one there now in place of the copy's.

    A secret that the copy had removed is the one the file holds now, or none. One that the file holds now and that
    is no reference stays too, in place of the copy's: it is in no copy, and going back would lose it. It stands
    where the copy had the secret, under the flat name or in sections.
    """
    copy, kept = json.loads(json.dumps(copy)), []
    for key in (k for k in KEYS if k.secret):
        spots = _spots(copy, key.name)
        held = [at[name] for at, name in _spots(now, key.name)]
        removed = any(at[name] == REMOVED for at, name in spots)
        keep = bool(held) and (removed or not _a_reference(held[0]))
        gone = [(at, name) for at, name in spots if keep or at[name] == REMOVED]
        for at, name in gone:
            del at[name]
        if keep:
            at, name = gone[0] if gone else _place(copy, key.name)
            at[name] = held[0]
            kept.append(key.name)
    return copy, kept


def _place(data: dict, name: str) -> tuple[dict, str]:
    """Where a new value of the setting goes in `data`: in its sections, or under the flat name when one is no section."""
    at = data
    *sections, last = name.split(".")
    for section in sections:
        if not isinstance(at.setdefault(section, {}), dict):
            return data, name
        at = at[section]
    return at, last


#: Seconds a page waits for another program that holds the file. A command waits config.LOCK_PATIENCE and says so.
PAGE_PATIENCE = 2
#: The label of the copy that is made before each change; `ww restore config` brings the last one back.
COPIES = "config"
#: An older ww asks the older places of these when the file does not name them, so their default is written.
WRITTEN_DEFAULT = ("llm.fallback", "hooks.sdd_scope", "hooks.notify", "memory.feature_notes")
_NOT_SAID = object()


@contextmanager
def alone(patience: float | None = None):
    """Hold the user's file from reading it to writing it, so that of two programs none drops what the other wrote.

    The lock lies beside the file that all links lead to: two names of one file have one lock.
    """
    from . import config

    held = target()
    try:
        lock = config.take_lock(held.with_name(f".{held.name}.lock"),
                                config.LOCK_PATIENCE if patience is None else patience, tell=patience is None)
    except config.NotTaken as exc:
        raise (Busy if exc.busy else Damaged)(str(exc)) from None
    with lock:
        yield


TRACKER = ("tracker.type", "tracker.project")


def tracker_at_home(kind: Value, repo: Value) -> dict[str, tuple[Any, str]]:
    """What the tracker settings are in the home folder where the files alone do not say it, with the place that says it.

    The `tracker:` line of ~/.claude/CLAUDE.md counts when the user's file names no tracker setting; a repository
    there without a type means GitHub (install-and-uninstall DSGN-E, tracker._named).
    """
    from . import tracker

    if "user" not in (kind.layer, repo.layer):
        line = tracker.of_machine()
        where = f"the line `tracker:` in {Path.home() / '.claude' / 'CLAUDE.md'}"
        return {name: (value, where) for name, value in zip(TRACKER, line)} if line else {}
    if kind.layer != "user" and repo.value:
        return {"tracker.type": ("github", repo.source)}
    return {}


def _held(name: str) -> Any:
    """What a page shows as the value and a change replaces: of a setting put together by name, the user's own names."""
    if BY_NAME[name].merged:
        own = _read(user_file(), []).get(name)
        return own if isinstance(own, dict) else {}
    if name in TRACKER:
        kind, repo = (find(one, Path.home()) for one in TRACKER)
        own = kind if name == TRACKER[0] else repo
        return tracker_at_home(kind, repo).get(name, (own.value,))[0]
    return get(name, Path.home())  # in the home folder no project's file counts


def in_force(data: dict) -> dict[str, Any]:
    """What each setting of this machine is when the user's file holds `data`. Variables and projects are left out:
    they can be gone tomorrow, and the file still says the same."""
    from . import tracker

    flat, held = _flat(data), {}
    for key in KEYS:
        value = None
        try:
            value = _checked(key, flat[key.name]) if key.name in flat else None
        except Refused:
            pass
        if key.merged:
            value = {**key.default, **(value or {})}
        elif value is None:
            value = (key.old and key.old() or (key.default_now(),))[0]
        held[key.name] = value
    named = [name for name in ("tracker.type", "tracker.project") if name in flat]
    if not named and (line := tracker.of_machine()):
        held["tracker.type"], held["tracker.project"] = line
    elif named == ["tracker.project"] and held["tracker.project"]:  # a repository without a type means GitHub
        held["tracker.type"] = "github"
    return held


def _can_be_written(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def _change(name: str, edit: Callable[[dict], None], was: Any, patience: float | None, confirmed: bool) -> None:
    """Hand the whole file to `edit` and write what it made of it. Nothing is written when that is the same."""
    from . import backup, config, settings_ask

    file = user_file()
    if file.is_symlink() and not file.exists():
        raise Damaged(f"{file} is not changed: it is a link that leads nowhere")
    with alone(patience):
        try:
            data = _load(file)
        except FileNotFoundError:
            data = {}
        except (OSError, ValueError) as exc:
            raise Damaged(f"{file} is not changed: {exc}") from exc
        if was is not _NOT_SAID and _held(name) != was:
            raise Changed(f"{name} was changed meanwhile, so {file} is not changed. Look at the value that it has now.")
        before = json.dumps(data, sort_keys=True)
        edit(data)
        if json.dumps(data, sort_keys=True) == before:
            return
        if not confirmed and (asked := settings_ask.question(name, in_force(json.loads(before)), in_force(data))):
            raise Unconfirmed(*asked)
        whole, held = json.dumps(data, indent=2, ensure_ascii=False) + "\n", target()
        if not _can_be_written(whole):
            raise Damaged(f"{file} is not changed: a value in it holds half a character")
        for at in (held, held.parent):  # before the copy: a change that cannot be made leaves none
            if at.exists() and not os.access(at, os.W_OK):
                raise Damaged(f"{file} is not changed: {at}: {os.strerror(errno.EACCES)}")
        try:
            if held.exists():
                backup.snapshot([held], COPIES, quiet=True)
            config.write_whole(held, whole, new_mode=0o600)
        except OSError as exc:
            raise Damaged(f"{file} is not changed: {exc}") from exc


def set_user(name: str, raw: Any, *, was: Any = _NOT_SAID, patience: float | None = None, confirmed: bool = False) -> Any:
    """Write one setting into the user's file and keep the rest of it. Returns the value as it was kept.

    `was` is the value that the caller saw: when the setting has another one by now, it is not written over.
    `patience` is how many seconds to wait, without a word, for another program that writes the file.

    Raises Refused for a value the key cannot take, and for a file that is not a JSON object:
    a file the user can still repair is never replaced. Raises Unconfirmed when the change opens or sends
    something, until the caller has the user's yes and says `confirmed`.
    """
    value = _checked(BY_NAME[name], raw)
    if BY_NAME[name].secret and isinstance(value, dict) and "text" in value:
        raise Refused(f"a key as text is written into {user_file()} by hand: on the command line it would stand in "
                      "the shell's history")
    if BY_NAME[name].secret and isinstance(value, dict) and "path" in value:
        raise Refused(f"a key file is named in {user_file()} by hand for now: a form is written only one release "
                      "after the first one that reads it, since an older dashboard may still run")
    if _deeper(value, DEEP) or not _can_be_written(json.dumps(value, ensure_ascii=False)):
        raise Refused("the value holds half a character, or objects in objects without end")
    if BY_NAME[name].inside:
        BY_NAME[name].inside(value)

    def put(data: dict) -> None:
        _drop(data, name)
        at = data
        *sections, last = name.split(".")
        for section in sections:
            at = at.setdefault(section, {})
            if not isinstance(at, dict):
                raise Damaged(f"{user_file()} is not changed: {section} is not a section in it")
        at[last] = value

    _change(name, put, was, patience, confirmed)
    return value


def to_default(name: str, *, was: Any = _NOT_SAID, patience: float | None = None, confirmed: bool = False) -> Any:
    """Take one setting out of the user's file. Returns the value it has then: of the tracker, that of the older place."""
    if name in WRITTEN_DEFAULT:
        return set_user(name, BY_NAME[name].default, was=was, patience=patience, confirmed=confirmed)
    _change(name, lambda data: _drop(data, name), was, patience, confirmed)
    return get(name, Path.home())


def shown(value: Value) -> Any:
    """The value as `config show` prints it: a secret is named, never read."""
    if not BY_NAME[value.key].secret or not value.value:
        return value.value
    if "env" in value.value:
        name = value.value["env"]
        return f"env {name} ({'set' if os.environ.get(name) else 'not set'})"
    if "text" in value.value:
        return f"text in the file ({'used' if secret(value.key) else 'not used'})"
    if "path" in value.value:  # the path is not shown: one that leads nowhere may be the key
        return f"a file of its own ({'used' if secret(value.key) else 'not used'})"
    return "command (not run)"


if __name__ == "__main__":  # python -m ww.settings <key>: for the hooks
    try:
        print(json.dumps(get(sys.argv[1])) if not BY_NAME[sys.argv[1]].secret else "")
    except Exception:  # noqa: BLE001 - a hook that asks must never fail on the answer
        pass
