"""The rule that lets every session of Codex run one form of `ww ask` outside its sandbox (walter-worker-swarm PRD-BC, DSGN-AB).

Codex can only fix how a command begins: `<our folder>/bin/ww ask --from-codex`. What may stand after it is decided here,
and here is also what must be true of this machine, when the user is asked and again at every call.
"""
from __future__ import annotations

import fcntl
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from . import ask_places, config, places, seats, settings
from .analytics import codex
from .settings import Refused
from .tmux_block import write_atomic

#: Each option of `ww ask` by the name of its value: True when it may stand after --from-codex. Any other one is refused.
OPTIONS = {"file": True, "minutes": True, "check": True, "as_json": True, "role": True, "team": True, "about": True, "out": False}
MOST_SEATS = 5
MOST_BYTES = 500_000
NAME = "walter-worker.rules"
RECORD = "codex-rule.json"
NO_CODEX = "Codex is not on this machine"
PLUGIN = "walter-worker@walter-worker"
#: The file of this running code; a test puts one of its own here.
CODE = __file__
SECONDS = 30
#: Longer than the step of the clock that a file system writes its times by, which is 10 ms at most.
PAUSE = 0.05
COMMENT = '''# Written by "ww setup" of walter-worker. "ww setup --remove" takes it out.
# It lets every session of Codex send files of your catalog's projects to your seats, without asking you.
'''


def program() -> Path:
    """`ww` in our folder: a link that stays when walter-worker is updated."""
    return places.folder() / "bin/ww"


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


def _own_folder() -> Path | None:
    """The folder of walter-worker that the running code was built into, or None for the files of a checkout."""
    return next((at.parent for at in Path(CODE).resolve().parents if at.name == "tools"), None)


def not_met(at: Places) -> str:
    """The first condition for the rule that is not met, or ""."""
    home, tmp, own = Path.home().resolve(), Path(at.tmp), _own_folder()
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
    for path, what in ((Path(at.settings), WHAT["settings"]), (Path(at.folder, RECORD), WHAT["folder"]), (Path(at.folder, "bin/ww"), WHAT["folder"]),
                       (config.PROJECT_CATALOG_PATH, "the catalog of your projects"), (at.rule, WHAT["codex_home"])):
        if top := ask_places.lies_in(path, [*projects, tmp, ask_places.SYSTEM_TMP.resolve()]):
            return f"{what} is reached by {path}, and that leads into {top}, where a session could change it"
    return ""


# ── the record of what the user agreed to ───────────────────────────────────


@dataclass(frozen=True)
class Record:
    places: Places
    text: str
    programs: dict[str, str]  # a tool that was not there is not in it
    codex_version: str


def record() -> Record | None:
    try:
        held = json.loads((places.folder() / RECORD).read_text(encoding="utf-8"))
        return Record(Places(**held["places"]), held["text"], dict(held["programs"]), held["codex_version"])
    except (OSError, ValueError, LookupError, TypeError):
        return None


def _keep(kept: Record) -> None:
    data = {"places": vars(kept.places), "text": kept.text, "programs": kept.programs, "codex_version": kept.codex_version}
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


def allow(names: tuple[str, ...]) -> tuple[Record, list[Path]]:
    """What the user agreed to, and the folders whose files may be sent. Raises Refused when this call is not allowed."""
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
    return kept, [*tops, Path(now.tmp)]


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
    if why := not_met(now):
        raise Refused(f"no rule: {why}")
    return Record(now, text(), programs, version_of(programs["codex"], now.codex_home)), {tool: why for tool, (_, why) in found.items() if why}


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
    try:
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
    off = seats.usable("ask.off")
    names = ", ".join(name for name, seat in seats.configured().items() if not seats.switched_off(seat, off))
    return f"""\
Let Codex sessions ask other models without a question?

- They can send any file in your catalog's projects and in the temporary folder, even one that Codex
  itself keeps from them. Common forms of keys are taken out first.
- The text goes to the companies behind your seats: {names or 'none at the moment'}.
- Each call costs money or counts against your plan. Nothing limits how many calls they make.
- This holds for every later session of Codex, whichever folder it starts in, and for runs without a person.
- Never start Codex in your home folder: a session there can change walter-worker itself, and then run anything.
- `ww setup --remove` takes this back.
"""
