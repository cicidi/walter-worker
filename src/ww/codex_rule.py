"""The rule that lets every session of Codex run one form of `ww ask` outside its sandbox (walter-worker-swarm PRD-BC, DSGN-AB).

Codex can only fix how a command begins: `<our folder>/bin/ww-codex ask --from-codex`, a launcher that the installer writes. What may stand after it is decided here,
and here is also what must be true of this machine, when the user is asked and again at every call.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
import time
from dataclasses import dataclass
from pathlib import Path

from . import ask_places, asks, config, installer, never_sent, places, seats, settings
from .analytics import codex
from .settings import Refused
from .tmux_block import write_atomic

#: Each option of `ww ask` by the name of its value: True when it may stand after --from-codex. Any other one is refused.
OPTIONS = {"file": True, "minutes": True, "check": True, "as_json": True, "role": True, "team": True, "about": True, "out": False}
MOST_SEATS = 5
MOST_BYTES = 500_000
NAME = "walter-worker.rules"
LAUNCHER = installer.LAUNCHER
RECORD = ask_places.RECORD
NO_CODEX = "Codex is not on this machine"
PLUGIN = "walter-worker@walter-worker"
SECONDS = 30
#: Longer than the step of the clock that a file system writes its times by, which is 10 ms at most.
PAUSE = 0.05
COMMENT = '''# Written by "ww setup" of walter-worker. "ww setup --remove" takes it out.
# It lets every session of Codex send files of your catalog's projects to your seats, without asking you.
'''


def program() -> Path:
    """The launcher in our folder, which the installer writes anew for each build: its path stays when walter-worker is updated."""
    return places.folder() / "bin" / LAUNCHER


def text() -> str:
    return (f'{COMMENT}prefix_rule(\n    pattern = [{json.dumps(str(program()), ensure_ascii=False)}, "ask", "--from-codex"],\n    decision = "allow",\n'
            '    justification = "walter-worker: ask other models",\n)\n')


# ── the places, and what must be true of them ───────────────────────────────


@dataclass(frozen=True)
class Places:
    """The four places that decide what a session can send. All but the first may be links of the user's."""

    tmp: str
    settings: str
    folder: str
    codex_home: str

    @property
    def rule(self) -> Path:
        return Path(self.codex_home, "rules", NAME)


WHAT = {"tmp": "the folder for temporary files", "settings": "your settings file", "folder": "walter-worker's folder",
        "codex_home": "Codex's settings folder"}


def places_now() -> Places:
    # The first with its links followed: where it lies in /tmp, a session can put a link in its place.
    return Places(str(Path(tempfile.gettempdir()).resolve()), str(settings.user_file().absolute()), str(places.folder()),
                  str(codex.folder().absolute()))


#: The start files that zsh and bash read by themselves. A tool that starts the user's shell outside the sandbox runs them.
SHELL_FILES = {"zsh": (".zshenv", ".zprofile", ".zshrc", ".zlogin", ".zlogout"),
               "bash": (".bashrc", ".bash_profile", ".bash_login", ".profile", ".bash_logout")}


def _steering(at: Places) -> list[Path]:
    """What steers the tools beside our own files: a session that changed it could lead a text, a login or a program elsewhere."""
    env, home = os.environ.get, Path.home()
    claude, data = env("CLAUDE_CONFIG_DIR"), Path(env("XDG_DATA_HOME") or home / ".local/share")
    named = [Path(value) for name in ("SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS", "SHELL") if (value := env(name))]
    return [Path(claude or home / ".claude", ".credentials.json"), Path(claude or home, ".claude.json"), data / "opencode/auth.json",
            Path(at.codex_home, "auth.json"), Path(at.codex_home, ".env"), *named]


def _start_files() -> list[tuple[Path, str]]:
    zsh = os.environ.get("ZDOTDIR")
    return [*((Path(zsh or Path.home(), name), f"a start file of zsh{' in ZDOTDIR' if zsh else ''}") for name in SHELL_FILES["zsh"]),
            *((Path.home() / name, "a start file of bash") for name in SHELL_FILES["bash"])]


def not_met(at: Places) -> str:
    """The first condition for the rule that is not met, or ""."""
    home, tmp, own = Path.home().resolve(), Path(at.tmp), ask_places.own_folder()
    try:
        at.folder.encode()
    except UnicodeEncodeError:
        return f"the path {os.fsencode(at.folder)!r} is not UTF-8, and a rule of Codex cannot name it"
    if own is None:
        return "walter-worker runs from a checkout (`ww self-install --editable`), where a session could change it"
    if own != Path(at.folder).resolve():
        return f"walter-worker's folder is {at.folder}, and this program was built into {own}"
    if ask_places.below(home, tmp):
        return f"{WHAT['tmp']}, {tmp}, holds your home folder"
    if ask_places.below(tmp, home) and any(part.startswith(".") for part in tmp.relative_to(home).parts):
        return f"{WHAT['tmp']}, {tmp}, lies in a hidden folder of your home folder"
    projects = ask_places.projects()
    if top := ask_places.lies_in(tmp / "file", projects):
        return f"{WHAT['tmp']}, {tmp}, lies in a project of the catalog ({top})"
    ww, launcher = Path(at.folder, "bin/ww"), Path(at.folder, "bin", LAUNCHER)
    for path, what in ((Path(at.settings), WHAT["settings"]), (Path(at.folder, RECORD), WHAT["folder"]), (ww, WHAT["folder"]),
                       (launcher, WHAT["folder"]),
                       (ww.resolve().with_name("python"), "the Python of walter-worker"), (asks.folder() / "x", "the folder for the records of the calls"),
                       (places.model_calls() / "x", "the folder that Claude Code runs in"),
                       (config.PROJECT_CATALOG_PATH, "the catalog of your projects"), (at.rule, WHAT["codex_home"]),
                       *((file, "the settings of Codex") for file in codex_settings(at)),
                       *((path, "what steers a tool") for path in _steering(at)), *_start_files()):
        if top := ask_places.lies_in(path, [*projects, tmp, ask_places.SYSTEM_TMP.resolve()]):
            return f"{what} is reached by {path}, and that leads into {top}, where a session could change it"
    if why := next(filter(None, map(network_is_on, codex_settings(at))), ""):
        return why
    if launcher.is_symlink() or shown(launcher) != installer.launcher_text(Path(os.path.realpath(ww))):
        return f"{launcher} is not the launcher that the installer writes for {os.path.realpath(ww)}. A new session of Claude Code writes it"
    return ""


def codex_settings(at: Places) -> list[Path]:
    """Codex's settings files: config.toml, and <profile>.config.toml, which `codex --profile <profile>` reads."""
    home = Path(at.codex_home)
    return [home / "config.toml", *sorted(file for file in home.glob("*.config.toml") if file.name != "config.toml")]


def network_is_on(file: Path) -> str:
    """Why the settings of Codex may let its sandbox reach the network, or "". A session with the network could change the
    settings of walter-worker through the dashboard on this machine, and with them what the rule sends (PRD-BC)."""
    try:
        held = tomllib.loads(file.read_text(encoding="utf-8")) if os.path.lexists(file) else {}
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        return f"{file} cannot be read ({exc}), and the rule needs to see that Codex's sandbox has no network"

    def on(table: dict, path: tuple[str, ...]) -> str:
        for key, value in table.items():
            at = (*path, key)
            if key == "network_access" and value is not False or \
                    key in ("sandbox_mode", "default_permissions") and isinstance(value, str) and value.removeprefix(":") == "danger-full-access":
                return f"{'.'.join(at)} = {json.dumps(value, default=str)}"
            if key == "network" and "permissions" in path and isinstance(value, dict) and value.get("enabled", True) is not False:
                return ".".join(at)
            if isinstance(value, dict) and (found := on(value, at)):
                return found
        return ""

    if key := on(held, ()):
        return (f"{file} lets the sandbox of Codex reach the network, or lets Codex run without it ({key}), and a session could then "
                "change your settings through the dashboard on this machine")
    return ""


#: What the system or the shell around the command reads before `ww` begins, so that `ww` cannot shut it out.
LOADER = ("LD_LIBRARY_PATH", "LD_PRELOAD", "LD_AUDIT", "GCONV_PATH", "LOCPATH", "ZDOTDIR", "BASH_ENV", "ENV",
          "DYLD_INSERT_LIBRARIES", "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH", "DYLD_FALLBACK_LIBRARY_PATH", "DYLD_FALLBACK_FRAMEWORK_PATH")


def loader_is_open() -> str:
    """Why code of a session could run in every command that is started from this shell, or ""."""
    tops = [*ask_places.projects(), Path(tempfile.gettempdir()).resolve(), ask_places.SYSTEM_TMP.resolve()]
    for name in LOADER:
        value = os.environ.get(name, "")
        files = name in ("LD_PRELOAD", "LD_AUDIT")  # an empty part means nothing there, and a name without / is one of the system's
        for part in re.split("[: ]" if files else "[:;]", value) if value else []:
            if files and "/" not in part:
                continue
            at = os.path.expanduser(os.path.expandvars(part))
            if not os.path.isabs(at):
                return f"the variable {name} has the part {part!r}, which leads to the folder that a program is started in"
            if top := ask_places.lies_in(Path(at), tops):
                return f"the variable {name} names {part}, which lies in {top}, where a session could put code of its own"
    return ""


# ── the record of what the user agreed to ───────────────────────────────────


@dataclass(frozen=True)
class Record:
    places: Places
    text: str
    programs: dict[str, str]  # a tool that was not there is not in it
    codex_version: str
    variables: dict[str, str]  # what a call works with in place of its caller's
    seats: dict[str, dict[str, str | None]]  # by name, where each seat the question named leads (target())


def target(seat: seats.Seat) -> dict[str, str | None]:
    """Where a seat leads: what the yes was for."""
    return {"tool": seat.tool, "provider": seat.provider, "model": seat.model, "level": seat.level}


def agreed_seats() -> dict[str, dict[str, str | None]]:
    """The seats that the question names: those that are not switched off. Raises Refused when the seats cannot be read."""
    off = seats.usable("ask.off")
    return {name: target(seat) for name, seat in seats.configured().items() if not seats.switched_off(seat, off)}


def record() -> Record | None:
    try:
        held = json.loads((places.folder() / RECORD).read_text(encoding="utf-8"))
        return Record(Places(**held["places"]), held["text"], dict(held["programs"]), held["codex_version"], dict(held["variables"]),
                      {name: dict(to) for name, to in held.get("seats", {}).items()})  # a record from before the seats has none
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        return None


def _keep(kept: Record) -> None:
    data = {"places": vars(kept.places), "text": kept.text, "programs": kept.programs, "codex_version": kept.codex_version,
            "variables": kept.variables, "seats": kept.seats}
    write_atomic(places.folder() / RECORD, (json.dumps(data, indent=2) + "\n").encode(), 0o600)


def standing() -> dict[Path, bool]:
    """Each file of our name that is there, the recorded one first, and whether somebody changed it."""
    kept, found = record(), {}
    for file, ours in ([(kept.places.rule, kept.text)] if kept else []) + [(places_now().rule, text())]:
        if file not in found and os.path.lexists(file):
            found[file] = shown(file) != ours
    return found


def shown(file: Path) -> str:
    try:
        return file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"(it cannot be read: {exc.strerror})\n"


def in_force() -> bool:
    kept = record()
    return bool(kept) and standing().get(kept.places.rule) is False


# ── a call of the allowed form ──────────────────────────────────────────────


def _projects_of(cwd: Path) -> list[Path]:
    """The projects of the catalog that the folder lies in, or the worktree of one."""
    projects = ask_places.projects()
    if around := [top for top in projects if ask_places.below(cwd, top)]:
        return around
    original = places.worktree_of(cwd)
    if original and any(ask_places.below(original, top) for top in projects):
        return [next(at for at in (cwd, *cwd.parents) if os.path.lexists(at / ".git"))]
    return []


def allow(names: tuple[str, ...]) -> tuple[Record, list[Path], dict[str, seats.Seat]]:
    """What the user agreed to, the folders whose files may be sent, and the seats as they were compared with the record, which
    the call must use: read again, the dashboard could have changed them in between. Raises Refused when this call is not allowed."""
    if len(names) > MOST_SEATS:
        raise Refused(f"--from-codex takes at most {MOST_SEATS} seats, and these are {len(names)} seats")
    configured = seats.configured()
    if other := [name for name in names if name not in configured]:
        raise Refused(f"--from-codex takes only seats, and {other[0]!r} is none. The seats are: {', '.join(configured)}")
    now = places_now()
    if why := not_met(now):
        raise Refused(f"--from-codex is not allowed here: {why}")
    kept = record()
    if not kept:
        raise Refused("--from-codex needs your yes to the rule for Codex; `ww setup` asks for it")
    for name, what in WHAT.items():
        if getattr(now, name) != getattr(kept.places, name):
            raise Refused(f"{what} is {getattr(now, name)}, and it was {getattr(kept.places, name)} when you agreed to the rule for Codex; "
                          "to change that, run `ww setup` again")
    try:
        cwd = Path.cwd().resolve()
    except OSError as exc:
        raise Refused(f"the folder this is called from is gone: {exc}") from exc
    tops = _projects_of(cwd)
    if not tops:
        raise Refused(f"--from-codex is called in a project of the catalog, and {cwd} is in no project of the catalog")
    for name in names:
        if name not in kept.seats:
            raise Refused(f"{name} is not among the seats that you agreed Codex may ask ({', '.join(kept.seats) or 'none'}); "
                          "to add it, run `ww setup` again")
        if (to := target(configured[name])) != kept.seats[name]:
            raise Refused(f"{name} leads to {shown_target(to)} now, and it led to {shown_target(kept.seats[name])} when you agreed to "
                          "the rule for Codex; to agree to that, run `ww setup` again")
    return kept, [*tops, Path(now.tmp)], configured


def shown_target(to: dict) -> str:
    return f"{to.get('tool')}:{to.get('provider')}/{to.get('model')}" + (f"@{to['level']}" if to.get("level") else "")


def _place_of(file: int) -> Path:
    """Where an opened file lies, with every link followed."""
    if sys.platform == "darwin":
        return Path(os.fsdecode(fcntl.fcntl(file, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0")))
    return Path(os.readlink(f"/proc/self/fd/{file}"))


def text_of_input(name: str, tops: list[Path]) -> bytes:
    """The text of --input. Everything is judged by the file that was opened, so exchanging it meanwhile changes nothing."""
    if name == "-":
        raise Refused("--from-codex reads a file and not the standard input")
    try:
        file = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
        try:
            before = os.fstat(file)
            if not any(ask_places.below(place := _place_of(file), top) for top in tops):  # before it says what the file is
                raise Refused(f"{name} is {place}, which is not in {' or '.join(map(str, tops))}")
            if not stat.S_ISREG(before.st_mode):
                raise Refused(f"{name} is not an ordinary file")
            with os.fdopen(os.dup(file), "rb") as opened:
                raw = opened.read(MOST_BYTES + 1)
            if len(raw) > MOST_BYTES:
                raise Refused(f"{name} is longer than {MOST_BYTES} bytes, the most that --from-codex sends")
            # A second name that is being taken away: for a moment the system says that there is one name, and still finds the file
            # under the other. That moment is over after the pause, and a name that came or went since then changed the time.
            time.sleep(PAUSE)
            place, now = _place_of(file), os.fstat(file)
            if not any(ask_places.below(place, top) for top in tops):
                raise Refused(f"{name} is {place}, which is not in {' or '.join(map(str, tops))}")
            if never_sent.holds(place):
                raise Refused(f"{name}: {never_sent.WHY}")
            there = os.lstat(place)
            if now.st_nlink != 1 or (there.st_dev, there.st_ino, there.st_ctime_ns) != (now.st_dev, now.st_ino, before.st_ctime_ns):
                raise Refused(f"{name} has a second name (a hard link), or was changed while it was read")
            return raw
        finally:
            os.close(file)
    except (OSError, ValueError) as exc:
        if isinstance(exc, Refused):
            raise
        raise Refused(f"{name} cannot be read: {getattr(exc, 'strerror', None) or exc}") from exc


# ── what Codex says ─────────────────────────────────────────────────────────


def _codex(at: str, home: str, *args: str) -> str:
    """The output of a command of Codex that asks no model. Raises Refused."""
    try:
        done = subprocess.run([at, *args], env={**os.environ, "CODEX_HOME": home}, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refused(f"`codex {' '.join(args[:2])}` did not work: {exc}") from exc
    if done.returncode:
        raise Refused(f"`codex {' '.join(args[:2])}` ended with code {done.returncode}: {done.stderr.strip()}")
    return done.stdout


def version_of(at: str, home: str) -> str:
    return _codex(at, home, "--version").split()[-1]


def plugin_is_on(at: str, home: str) -> bool:
    said = _codex(at, home, "plugin", "list", "--json")
    try:
        return any(one["pluginId"] == PLUGIN and one["enabled"] is True for one in json.loads(said)["installed"])
    except (ValueError, LookupError, TypeError) as exc:
        raise Refused("the output of `codex plugin list --json` is not in the form that is known") from exc


def prove(at: str, home: str) -> None:
    """Codex itself reads the rule and allows the one form. Raises Refused. Codex does not start with a file that it cannot read."""
    ww, form = str(program()), ["ask", "--from-codex", "opus", "--input", "q.md"]
    with tempfile.TemporaryDirectory(prefix="ww-rule-") as folder:
        file = Path(folder, NAME)
        file.write_text(text(), encoding="utf-8")
        for words, wanted in (([ww, *form], True), ([ww, "purge"], False), ([ww, "ask", "opus", "--input", "q.md"], False), (["ww", *form], False)):
            said = _codex(at, home, "execpolicy", "check", "--rules", str(file), "--", *words)
            try:
                allowed = json.loads(said).get("decision") == "allow"
            except (ValueError, AttributeError) as exc:
                raise Refused("the output of `codex execpolicy check` is not in the form that is known") from exc
            if allowed is not wanted:
                raise Refused(f"with the rule, Codex would {'not ' * wanted}run this without a question: {' '.join(words)}")


# ── how the rule comes and goes ─────────────────────────────────────────────


def wanted() -> tuple[Record, dict[str, str]]:
    """What the user would agree to now, and why a tool's program is not in it. Raises Refused with the reason when there can be no rule."""
    found = {tool: ask_places.find(tool, Path("/")) for tool in seats.PROVIDERS}
    programs = {tool: str(at) for tool, (at, _) in found.items() if at}
    if not shutil.which("codex"):
        raise Refused(NO_CODEX)
    now = places_now()
    if "codex" not in programs:
        raise Refused(f"no rule: {not_met(now) or 'Codex: ' + found['codex'][1]}")
    if not plugin_is_on(programs["codex"], now.codex_home):
        raise Refused("no rule is needed: walter-worker's plugin is not on in Codex")
    if why := not_met(now) or loader_is_open():
        raise Refused(f"no rule: {why}")
    return Record(now, text(), programs, version_of(programs["codex"], now.codex_home), ask_places.agreed_variables(),
                  agreed_seats()), {tool: why for tool, (_, why) in found.items() if why}


def put(kept: Record) -> None:
    """Prove the rule, write down what the user agreed to, and only then put the rule in its place. Raises Refused or OSError."""
    prove(kept.programs["codex"], kept.places.codex_home)
    _keep(kept)
    write_atomic(kept.places.rule, kept.text.encode(), 0o644)


def take_out(file: Path) -> None:
    """Take this file out; without any left, the record goes too. Raises OSError."""
    file.unlink()
    if not standing():
        (places.folder() / RECORD).unlink(missing_ok=True)


def wrong() -> str:
    """What is wrong with the rule that stands there, for `ww check`; "" when it is as it should be."""
    kept = record()
    if not kept:
        return "there is no record of your yes to it, so every call is refused"
    if standing().get(kept.places.rule) is not False:
        return "somebody changed it, or it stands in another folder"
    if why := not_met(kept.places):
        return f"every call is refused, because {why}"
    if why := loader_is_open():
        return f"a session could run code of its own with it, because {why}"
    try:
        seats_now = agreed_seats()
        if differ := sorted(name for name in {*kept.seats, *seats_now} if kept.seats.get(name) != seats_now.get(name)):
            return f"the seats {', '.join(differ)} are not as you agreed to them, so calls that name them are refused; `ww setup` asks again"
        at, home = kept.programs["codex"], kept.places.codex_home
        if not plugin_is_on(at, home):
            return "walter-worker's plugin is not on in Codex"
        if (now := version_of(at, home)) != kept.codex_version:
            return f"it was proved with Codex {kept.codex_version}, and Codex is {now} now"
    except Refused as exc:
        return str(exc)
    return ""


def question() -> str:
    """What the yes means. Raises Refused when the seats cannot be read."""
    names = ", ".join(agreed_seats())
    return f"""\
Let Codex sessions ask other models without a question?

- Anything the session can read can be sent to these models: it can copy a file into your project or
  into the temporary folder and have it sent. Common forms of keys are taken out first.
- The text goes to the companies behind your seats: {names or 'none at the moment'}.
- Each call costs money or counts against your plan. Nothing limits how many calls they make.
- Only these seats, as they are now: a seat that is added or led to another model later, or one that is
  switched off now and on later, needs `ww setup` again. One of these that is switched off and on again
  stays allowed.
- The rule assumes that Codex runs in its sandbox and that the sandbox has no network (network_access is
  off): a session that reaches the network could change your settings through the dashboard on this
  machine. walter-worker reads config.toml and each <profile>.config.toml in {places_now().codex_home}
  for it, and not /etc/codex/config.toml, a project's .codex/config.toml or `codex -c`: never turn it on there.
- This holds for every later session of Codex, whichever folder it starts in, and for runs without a person.
- Never start Codex in your home folder, or from a shell whose PATH names a folder of a project, such as an
  active venv: a session could then run anything, through walter-worker itself or through your shell's start files.
- `ww setup --remove` takes this back.
"""
