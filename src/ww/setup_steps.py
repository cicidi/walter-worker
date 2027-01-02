"""The steps of `ww setup` and of `ww setup --remove` (install-and-uninstall DSGN-S, DSGN-T).

Making a step only looks: it says what is there and what it would do. Its `act`
does it, and returns False when the machine is not as it should be afterwards.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

import click

from . import backup, codex_rule, codex_title, migrate, places, tmux_block
from .adapters.claude import _write_json_atomic
from .cli_migrate import switch_status_line
from .settings import Refused
from .tmux_block import TMUX_NEEDED, new_enough, tmux_version

#: The two plugins and the commit each is fetched at (tmux ARD-D).
PLUGINS = {
    "tmux-resurrect": "cff343cf9e81983d3da0c8562b01616f12e8d548",
    "tmux-continuum": "0698e8f4b17d6454c71bf5212895ec055c578da0",
}
PLUGIN_URL = "https://github.com/tmux-plugins/{}"
MANAGERS = {     # the first that is there, on Linux
    "apt-get": ["sudo", "apt-get", "install", "-y", "tmux"],
    "dnf": ["sudo", "dnf", "install", "-y", "tmux"],
    "pacman": ["sudo", "pacman", "-S", "--noconfirm", "tmux"],
}
CLAUDE_TMUX = ["cargo", "install", "claude-tmux", "--locked"]

#: Asks the user one question. With --yes the answer is no: these are the questions --yes does not answer.
Ask = Callable[[str], bool]


@dataclass
class Step:
    name: str
    says: str
    act: Callable[[Ask], bool] | None = None    # None: nothing to do, or nothing setup can do
    choice: bool = False                        # all that is left is a question about something of the user's
    failed: bool = False                        # setup cannot put it right
    notes: list[str] = field(default_factory=list)


def _in_place(name: str, what: str = "") -> Step:
    return Step(name, "in place" + (f" ({what})" if what else ""))


def _run(command: list[str]) -> bool:
    """Run it with the user watching. False when it failed or is not there."""
    try:
        return subprocess.run(command, check=False).returncode == 0
    except OSError as error:
        click.echo(f"  {command[0]}: {error.strerror}")
        return False


# ── tmux ────────────────────────────────────────────────────────────────────

def install_command() -> list[str] | None:
    if sys.platform == "darwin":
        return ["brew", "install", "tmux"] if shutil.which("brew") else None
    return next((command for name, command in MANAGERS.items() if shutil.which(name)), None)


def tmux_step() -> Step:
    version = tmux_version()
    if new_enough(version):
        return _in_place("tmux", version)
    needed = ".".join(map(str, TMUX_NEEDED))
    has = f"tmux {version} is older than {needed}" if version else "tmux is missing"
    command = install_command()
    if not command:
        return Step("tmux", f"{has}, and no {'brew' if sys.platform == 'darwin' else ', '.join(MANAGERS)} is here. "
                            f"Install tmux {needed} or later by hand.", failed=True)
    shown = shlex.join(command)

    def act(ask: Ask) -> bool:
        if command[0] == "sudo" and not ask(f"Run this as the administrator: {shown}"):
            click.echo(f"tmux was not installed. To install it: {shown}")
            return False
        if not _run(command):
            click.echo(f"tmux was not installed: this failed: {shown}")
            return False
        now = tmux_version()
        if not new_enough(now):
            click.echo(f"tmux is {'version ' + now if now else 'not found'} after the install, and {needed} is needed. "
                       "Install a newer one by hand.")
            return False
        click.echo(f"tmux {now} is installed.")
        return True

    notes = (["A tmux server runs. New windows may not reach it with the new tmux until it is restarted."]
             if tmux_block.server_runs() else [])
    return Step("tmux", f"{has}: install it with {shown}", act, notes=notes)


# ── the plugins ─────────────────────────────────────────────────────────────

def plugin_folder(home: Path, name: str) -> Path:
    return tmux_block.folder(home) / "plugins" / name


def plugin_there(home: Path, name: str) -> bool:
    """Whether the plugin is there at its commit. Reads two files and runs no program."""
    place = plugin_folder(home, name)
    try:
        return ((place / ".git" / "HEAD").read_text().strip() == PLUGINS[name]
                and (place / f"{name.removeprefix('tmux-')}.tmux").is_file())
    except OSError:
        return False


def missing_plugins(home: Path) -> list[str]:
    return [name for name in PLUGINS if not plugin_there(home, name)]


def fetch_plugin(home: Path, name: str) -> str:
    """Fetch it beside its place, compare the commit, and only then put it there. Returns what went wrong, or ""."""
    place, commit = plugin_folder(home, name), PLUGINS[name]
    places.mkdir(place.parent)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"GIT_TERMINAL_PROMPT": "0"}
    with tempfile.TemporaryDirectory(dir=place.parent, prefix=f".{name}-") as beside:
        new, old = Path(beside) / "new", Path(beside) / "old"

        def git(*args: str) -> str:
            return subprocess.run(["git", "-C", str(new), *args], env=env, capture_output=True, text=True,
                                  timeout=300, check=True).stdout.strip()
        try:
            new.mkdir()
            git("init", "-q")
            git("fetch", "-q", "--depth", "1", PLUGIN_URL.format(name), commit)
            git("checkout", "-q", "--detach", "FETCH_HEAD")
            got = git("rev-parse", "HEAD")
            if got != commit:
                return f"commit {got} came instead of {commit}"
            if place.exists():
                place.rename(old)
            try:
                new.rename(place)
            except OSError:
                if old.exists():
                    old.rename(place)
                raise
        except subprocess.CalledProcessError as error:
            return (error.stderr or "").strip() or f"git ended with status {error.returncode}"
        except (OSError, subprocess.TimeoutExpired) as error:
            return str(error)
    return ""


def plugins_step(home: Path) -> Step:
    names = missing_plugins(home)
    if not names:
        return _in_place("plugins", ", ".join(PLUGINS))

    def act(ask: Ask) -> bool:
        good = True
        for name in names:
            wrong = fetch_plugin(home, name)
            if wrong:
                kept = "the one that is there is kept" if plugin_folder(home, name).exists() else "it is missing"
                click.echo(f"{name} was not fetched, {kept}: {wrong}")
                good = False
            else:
                click.echo(f"{name} is fetched.")
        return good

    return Step("plugins", f"fetch {' and '.join(names)} from github.com/tmux-plugins with git, "
                           f"into {tmux_block.folder(home) / 'plugins'}", act)


# ── the configuration ───────────────────────────────────────────────────────

def tmux_service_notes(home: Path) -> list[str]:
    """What becomes of a systemd service `tmux.service` of the user's (DSGN-T).

    tmux-continuum disables it when it is loaded without `@continuum-boot on`
    (systemd_disable.sh at 0698e8f). With that option it enables it, and where
    ~/.config/systemd/user/ has no such file it first writes one of its own
    (systemd_enable.sh), which hides a unit from another folder. And `disable`
    deletes a unit that is a link. So the advice is only for a file in that folder.
    """
    if not sys.platform.startswith("linux") or tmux_block.boot_is_on(home):
        return []
    try:
        said = subprocess.run(["systemctl", "--user", "is-enabled", "tmux.service"], capture_output=True, text=True,
                              timeout=5, check=False).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return []
    if said != "enabled":
        return []
    notes = ["Your systemd service tmux.service is enabled. tmux-continuum will disable it when tmux loads it."]
    unit = home / ".config" / "systemd" / "user" / "tmux.service"
    if unit.is_file() and not unit.is_symlink():
        # After setup, because a new block goes above everything the user has.
        notes.append(f"To keep it, after setup put this line above walter-worker's block in {tmux_block.conf_file(home)}: "
                     "set -g @continuum-boot on")
        notes.append("Then run: systemctl --user enable tmux.service")
    return notes


def configuration_step(home: Path) -> Step:
    name = "configuration"
    try:
        conf = tmux_block.conf_file(home)
        found = tmux_block.found_in(home)
        tmux_block.load_kept(home)
        late = tmux_block.too_late(home)
        silent = tmux_block.stops_saving(home)
        block, files = tmux_block.block_current(home), not tmux_block.shipped_differ(home)
        private = tmux_block.are_private(home)
        saves = tmux_block.saves(home)
    except (tmux_block.BlockError, OSError) as error:
        return Step(name, str(error), failed=True)
    unread = bool(missing_plugins(home)) and tmux_block.server_runs()     # it loads the plugins when it reads the file
    ready = block and files and private and tmux_block.setup_ran(home) and not unread
    when = "" if private else " after this"
    notes = [f"The saves are in {saves}. They hold the command line of every pane; only you can read that folder{when}."]
    notes += [f"{option} in {conf} stands below walter-worker's block, where the plugin does not see it. "
              "Move it above the block." for option in late]
    if not ready or missing_plugins(home):
        notes += tmux_service_notes(home)
    if silent:
        notes.append(f"This line of yours in {conf} replaces the status-right that saves the tmux sessions, so nothing is saved:")
        notes.append(f"  {shlex.join(silent.words)}")
        notes.append("It can stay. Setup asks whether to put this line below it, which saves and shows nothing:" if not silent.inside
                     else "It can stay. Put this line below it, which saves and shows nothing:")
        notes.append(f"  {tmux_block.save_line().rstrip()}")
        silent = None if silent.inside else silent
    if found:
        notes.append(f"These lines of yours in {conf} do what walter-worker's file does. Setup asks whether to take "
                     "them out; they are kept for `ww setup --remove`:")
        for one in found:
            notes += [f"  {line}" for line in one.text.split("\n")]
            if one.replaced_by:
                notes.append(f"    replaced by: {one.replaced_by}")

    def act(ask: Ask) -> bool:
        try:
            taken = found if found and ask(f"Take the lines listed above out of {conf}?") else None
            saving = bool(silent) and ask(f"Put the line that saves the sessions below your status-right in {conf}?")
            if ready and not taken and not saving:
                return True
            tmux_block.copy_shipped(home)
            tmux_block.make_private(home)
            tmux_block.put_block(home, taken)
            if saving:
                tmux_block.add_save_line(home)
            click.echo(f"{conf} reads walter-worker's tmux configuration."
                       + (" The lines were taken out." if taken else "")
                       + (" Your status-right saves the sessions now." if saving else ""))
            if tmux_block.server_runs():
                wrong = tmux_block.reload(home)
                click.echo(f"The running tmux server read {', '.join(map(str, tmux_block.conf_files(home)))}" + (f", and said: {wrong}" if wrong else "."))
        except (tmux_block.BlockError, OSError, subprocess.TimeoutExpired) as error:
            click.echo(f"The configuration was not finished: {error}")
            return False
        return True

    if ready:
        return Step(name, f"in place ({conf})", act if found or silent else None, choice=bool(found or silent), notes=notes)
    does = [] if files else [f"write {tmux_block.folder(home)}"]
    does += [] if block else [f"put a block of three lines at the top of {conf}"]
    does += [] if private else [f"let only you read {saves}"]
    does += ["let the running tmux server read it"] if unread and not does else []
    return Step(name, ", ".join(does) or f"note in {tmux_block.kept_path(home)} that setup ran", act, notes=notes)


# ── claude-tmux ─────────────────────────────────────────────────────────────

def claude_tmux_step(home: Path) -> Step:
    path = os.pathsep.join([os.environ.get("PATH", os.defpath), str(home / ".cargo" / "bin")])
    if shutil.which("claude-tmux", path=path):
        return _in_place("claude-tmux")
    shown = shlex.join(CLAUDE_TMUX)
    cargo = shutil.which("cargo", path=path)
    if not cargo:
        return Step("claude-tmux", f"optional, and not here. To get it, install Rust and run: {shown}")

    def act(ask: Ask) -> bool:
        if not _run([cargo, *CLAUDE_TMUX[1:]]):
            click.echo(f"claude-tmux was not installed. It is optional; to try again: {shown}")
        return True

    return Step("claude-tmux", f"install it with {shown}", act)


# ── the status bar ──────────────────────────────────────────────────────────

def status_bar_step(home: Path) -> Step:
    """claude-status-bar DSGN-B."""
    name = "status bar"
    settings = migrate._read_json(migrate.settings_path(home))
    if migrate.draws_status_line(settings):
        return _in_place(name)
    before = settings.get("statusLine") if isinstance(settings, dict) else None

    def act(ask: Ask) -> bool:
        if before and not ask("Replace your status line with walter-worker's?"):
            click.echo("Your status line is kept. To replace it later: ww statusline on --replace")
            return True
        try:
            ran, kept = tmux_block.setup_ran(home), tmux_block.load_kept(home)
            tmux_block.save_kept(home, kept | {"status_line": before})
            try:
                done = switch_status_line(home, True, replace=bool(before))
            except (click.ClickException, OSError):
                # Not switched on by setup: --remove must not switch off what the user turns on later.
                tmux_block.save_kept(home, kept) if ran else tmux_block.kept_path(home).unlink()
                raise
        except (click.ClickException, tmux_block.BlockError, OSError) as error:
            click.echo(f"The status bar was not switched on: {error}")
            return False
        click.echo(done)
        return True

    if before:
        runs = before.get("command", before) if isinstance(before, dict) else before
        return Step(name, f"you have one of your own, which runs: {runs}", act, choice=True,
                    notes=["Setup asks whether to replace it. --yes keeps it."])
    return Step(name, f"switch walter-worker's on in {migrate.settings_path(home)}", act)


# ── Codex ───────────────────────────────────────────────────────────────────

def codex_step() -> Step | None:
    """The line by which the Live page finds the window of a Codex session. None on a machine without Codex."""
    name, path = "Codex", codex_title.config()
    if not path.parent.is_dir():
        return None
    try:
        if codex_title.is_set():
            return _in_place(name)
        added = codex_title.with_line(codex_title.read())
    except (OSError, ValueError) as error:
        return Step(name, f"{path} cannot be read ({error}). To answer Codex from the Live page, put this under [tui] there: {codex_title.LINE}")
    if added is None:
        return Step(name, f"{path} is left alone: it sets a title of its own, or has no sure place for the line. To answer Codex "
                          f"from the Live page, put this under [tui] there: {codex_title.LINE}")

    def act(ask: Ask) -> bool:
        if not ask(f"Put the line for the window title into {path}?"):
            click.echo("Codex is left as it is.")
            return True
        try:
            added = codex_title.with_line(codex_title.read())  # again: it may have changed while setup asked
            if added is None:
                raise ValueError("it changed meanwhile")
            codex_title.write(added)
        except (OSError, ValueError) as error:
            click.echo(f"{path} was not changed: {error}")
            return False
        click.echo(f"{path} has the line. Windows of Codex that are open now need to be opened again.")
        return True

    return Step(name, f"its settings in {path} are yours, and one line is missing there to answer Codex from the Live page", act, choice=True,
                notes=[f"Setup asks whether to put it under [tui]: {codex_title.LINE}",
                       "The title of a Codex window is then the id of its session. --yes leaves the file as it is."])


RULE = "Codex rule"


def _lines(text: str) -> list[str]:
    return [f"  {line}" for line in text.splitlines()]


def _rules_out(why: str = "") -> list[Step]:
    """A step for each file with the rule. One that the user changed is shown, and goes only after a question of its own."""
    def step(file: Path, changed: bool) -> Step:
        def act(ask: Ask) -> bool:
            if changed and not ask(f"Delete {file}, which was changed?"):
                click.echo(f"{file} is left as it is.")
                return True
            try:
                if changed:
                    backup.snapshot([file], "codex-rule")
                codex_rule.take_out(file)
            except OSError as error:
                click.echo(f"{file} was not deleted: {error}")
                return False
            click.echo(f"{file} is deleted. A session of Codex that runs now keeps the rule until it ends.")
            return True

        return Step(RULE, f"take out {file}, which lets sessions of Codex run `ww ask --from-codex` without a question"
                    + (f": {why}" if why else ""), act, notes=["This file was changed:", *_lines(codex_rule.shown(file))] if changed else [])

    return [step(file, changed) for file, changed in codex_rule.standing().items()]


def codex_rule_step(home: Path) -> Step | None:
    """The rule for Codex (walter-worker-swarm DSGN-AB). None on a machine without Codex and without the rule."""
    standing, before = codex_rule.standing(), codex_rule.record()
    try:
        new, missing = codex_rule.wanted()
        facts = codex_rule.question()
    except Refused as why:
        if not standing:
            return Step(RULE, str(why)) if str(why) != codex_rule.NO_CODEX else None
        step = _rules_out(str(why))[0]
        step.choice = next(iter(standing.values()))  # --yes takes it out, but not one that was changed
        return step
    file = new.places.rule
    if other := next((one for one in standing if one != file), None):
        return Step(RULE, f"{other} stands for another settings folder of Codex. To have it in {file.parent} instead, "
                          "run `ww setup --remove` first")
    changed = standing.get(file, False)

    def put() -> bool:
        try:
            if changed:
                backup.snapshot([file], "codex-rule")
            codex_rule.put(new)
        except (Refused, OSError) as error:
            click.echo(f"The rule for Codex was not written: {error}")
            return False
        return True

    if file in standing and not changed and before:
        if before == new:
            return _in_place(RULE, str(file))
        if replace(before, codex_version=new.codex_version) == new:
            return Step(RULE, f"prove {file} again: Codex is {new.codex_version} now, and it was {before.codex_version}", lambda ask: put())

    def act(ask: Ask) -> bool:
        if changed and not ask(f"Replace {file}, which was changed?"):
            click.echo(f"{file} is left as it is.")
            return True
        click.echo(facts)
        if not ask("Allow it?"):
            click.echo("Codex goes on asking you at each call." if not standing else f"{file} is left as it is.")
            return True
        if not put():
            return False
        click.echo(f"{file} is written. A session of Codex that runs now keeps what it had; the rule holds for those that start after this.")
        click.echo(f"What they can run then, by this full path only: {codex_rule.program()} ask --from-codex SEAT... --input FILE")
        return True

    was = before.variables if file in standing and before else new.variables
    differ = sorted(name for name in {*was, *new.variables} if was.get(name) != new.variables.get(name))
    agreed = before.seats if file in standing and before else new.seats
    seats_differ = sorted(name for name in {*agreed, *new.seats} if agreed.get(name) != new.seats.get(name))
    notes = [*(["This file is there and was changed:", *_lines(codex_rule.shown(file))] if changed else []),
             "Setup asks whether to write this rule. --yes does not write it.", *_lines(new.text),
             f"A call works with these variables of this shell, whatever Codex passes on: {', '.join(sorted(new.variables))}.",
             *([f"They differ from what you agreed to in: {', '.join(differ)}."] if differ else []),
             *(["The seats differ from those you agreed to:"] if seats_differ else []),
             *(f"  {name}: {codex_rule.shown_target(agreed[name]) if name in agreed else 'not agreed to'} -> "
               f"{codex_rule.shown_target(new.seats[name]) if name in new.seats else 'not asked any more'}" for name in seats_differ),
             f"The temporary folder is {new.places.tmp}, and your settings are in {new.places.settings}.",
             "These programs would be started:", *(f"  {at}" for at in new.programs.values()), *(f"  not {tool}: {why}" for tool, why in missing.items())]
    return Step(RULE, f"let sessions of Codex ask other models without a question, with a rule in {file}", act, choice=True, notes=notes)


def setup_steps(home: Path) -> list[Step]:
    steps = [tmux_step(), plugins_step(home), configuration_step(home), claude_tmux_step(home), status_bar_step(home), codex_step(),
             codex_rule_step(home)]
    return [step for step in steps if step]


# ── --remove ────────────────────────────────────────────────────────────────

def _status_bar_back(home: Path, before) -> str:
    """Put the kept value back in its place; without one, switch the bar off."""
    if not before:
        return switch_status_line(home, False, False)
    path = migrate.settings_path(home)
    backup.snapshot([path], "statusline-off")
    _write_json_atomic(path, migrate._read_json(path) | {"statusLine": before})
    return f"Your status line from before is back, in {path}."


def remove_steps(home: Path) -> list[Step]:
    """The steps in order. When one fails the next must not run: setup.json holds what still has to be put back."""
    try:
        conf = tmux_block.conf_file(home)
        kept = tmux_block.load_kept(home)
        block = tmux_block.block_there(home)
        saves = tmux_block.saves(home)
    except (tmux_block.BlockError, OSError) as error:
        return [*_rules_out(), Step("configuration", str(error), failed=True)]
    steps = _rules_out()

    def configuration(ask: Ask) -> bool:
        try:
            path = tmux_block.take_block_out(home)
        except (tmux_block.BlockError, OSError) as error:
            click.echo(f"The block was not taken out: {error}")
            return False
        click.echo(f"{path} is as it was without setup." if path.exists() else f"{path}, which setup made, is deleted.")
        return True

    if block or kept.get("lines"):
        steps.append(Step("configuration", f"take the block out of {conf}"
                          + (" and put your lines back" if kept.get("lines") else ""), configuration))

    def status_bar(ask: Ask) -> bool:
        try:
            click.echo(_status_bar_back(home, kept["status_line"]))
        except (click.ClickException, OSError) as error:
            click.echo(f"The status bar was not switched off: {error}")
            return False
        return True

    if "status_line" in kept and migrate.draws_status_line(migrate._read_json(migrate.settings_path(home))):
        steps.append(Step("status bar", "put your status line from before back" if kept["status_line"]
                          else "switch walter-worker's off", status_bar))

    def codex(ask: Ask) -> bool:
        try:
            codex_title.write(codex_title.without_line(codex_title.read()))
        except (OSError, ValueError) as error:
            click.echo(f"{codex_title.config()} was not changed: {error}")
            return False
        click.echo(f"The line for the window title is out of {codex_title.config()}.")
        return True

    try:
        text = codex_title.read()
        ours = codex_title.without_line(text) != text
    except (OSError, ValueError):
        ours = False
    if ours:
        steps.append(Step("Codex", f"take the line for the window title out of {codex_title.config()}", codex))

    def files(ask: Ask) -> bool:
        try:
            if tmux_block.server_runs():
                wrong = tmux_block.leave_server(home)
                click.echo("The running tmux server left walter-worker's files" + (f", and said: {wrong}" if wrong else "."))
            tmux_block.delete_files(home)
        except (OSError, subprocess.TimeoutExpired) as error:
            click.echo(f"Not everything was deleted: {error}")
            return False
        click.echo("walter-worker's tmux files are deleted.")
        return True

    if tmux_block.folder(home).exists() or tmux_block.setup_ran(home):
        stays = f"Your saved tmux sessions stay, in {saves}. tmux and claude-tmux stay too."
        steps.append(Step("files", f"delete {tmux_block.folder(home)}, except the notes in it", files, notes=[stays]))
    return steps
