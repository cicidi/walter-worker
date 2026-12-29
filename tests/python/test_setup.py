"""`ww setup`: the steps, the questions and the options (install-and-uninstall TST-AY, AZ, BA; claude-status-bar TST-C).

HOME is a temporary folder, and PATH holds only stand-ins: nothing here
installs, calls the real sudo, or reaches the network or a real tmux server.
"""
import json
import sys
import tomllib

import click
import pytest
from click.testing import CliRunner

from ww import backup, cli_setup, migrate, places, setup_steps, tmux_block

HEAD = "#!/bin/sh\nPATH=/usr/bin:/bin\necho \"$(basename \"$0\") $*\" >> \"$FAKE/calls\"\n"
TMUX = HEAD + 'case "$1" in -V) cat "$FAKE/version" ;; *) exit "${FAKE_SERVER:-1}" ;; esac\n'
INSTALLS = HEAD + ('[ -z "$FAKE_FAIL" ] || exit 1\necho "tmux ${FAKE_NEW:-3.4}" > "$FAKE/version"\n'
                   'cp "$FAKE/tmux" "$FAKE/bin/tmux"\n')
SUDO = HEAD + 'PATH="$FAKE/bin"\nexec "$@"\n'
GIT = HEAD + r'''
dir=$2; shift 2
case "$1" in
  init) mkdir "$dir/.git" ;;
  fetch) [ "$FAKE_GIT" != fail ] || { echo "no network" >&2; exit 128; }
         [ "$FAKE_GIT" != other ] || set -- "$1" "$2" "$3" "$4" "$5" 1111111111111111111111111111111111111111
         echo "$6" > "$dir/.git/FETCH_HEAD" ;;
  checkout) cp "$dir/.git/FETCH_HEAD" "$dir/.git/HEAD"; touch "$dir/resurrect.tmux" "$dir/continuum.tmux" ;;
  rev-parse) cat "$dir/.git/HEAD" ;;
esac
'''


@pytest.fixture
def group():
    @click.group()
    def main():
        pass
    cli_setup.register_setup(main)
    return main


@pytest.fixture
def machine(tmp_path, monkeypatch, group):
    """A machine with tmux 3.4 and git. `run` runs setup; answers are typed at a terminal, None is no terminal."""
    class Machine:
        home, fake = tmp_path / "home", tmp_path / "fake"

        def add(self, name, text):
            path = self.fake / "bin" / name
            path.write_text(text)
            path.chmod(0o755)

        def tmux(self, version):
            (self.fake / "version").write_text(f"tmux {version}\n")
            self.add("tmux", TMUX)

        def calls(self, name):
            log = self.fake / "calls"
            return [line for line in (log.read_text().splitlines() if log.exists() else []) if line.split()[0] == name]

        def run(self, *args, answers=None):
            monkeypatch.setattr(cli_setup, "_stdin_is_tty", lambda: answers is not None)
            return CliRunner().invoke(group, ["setup", *args], input=answers or "")

        def files(self):
            return {str(p.relative_to(self.home)): p.read_bytes() if p.is_file() else None for p in self.home.rglob("*")}

        @property
        def settings(self):
            path = self.home / ".claude" / "settings.json"
            return json.loads(path.read_text()) if path.exists() else {}

        @settings.setter
        def settings(self, value):
            (self.home / ".claude").mkdir(exist_ok=True)
            (self.home / ".claude" / "settings.json").write_text(json.dumps(value))

    made = Machine()
    (made.fake / "bin").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(made.home))
    places.mkdir(made.home / ".ww" / "bin")
    program = made.home / ".ww" / "bin" / "ww"
    program.write_text("#!/bin/sh\n")
    program.chmod(0o755)
    (made.fake / "tmux").write_text(TMUX)
    (made.fake / "tmux").chmod(0o755)
    monkeypatch.setenv("PATH", str(made.fake / "bin"))
    monkeypatch.setenv("FAKE", str(made.fake))
    for name in ("CLAUDE_CONFIG_DIR", "XDG_DATA_HOME", "TMUX", "CODEX_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(backup, "BACKUP_ROOT", made.home / ".ww" / "backups")
    monkeypatch.setattr(sys, "platform", "linux")
    made.tmux("3.4")
    made.add("git", GIT)
    return made


# ── TST-AY: tmux ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("version, good", [
    ("3.2", True), ("3.2a", True), ("3.4", True), ("next-3.6", True), ("master", True), ("10.0", True),
    ("3.1c", False), ("2.9a", False), (None, False)])
def test_tmux_must_be_3_2_or_later(version, good):
    assert setup_steps.new_enough(version) is good


@pytest.mark.parametrize("platform, manager, command", [
    ("darwin", "brew", "brew install tmux"),
    ("linux", "apt-get", "sudo apt-get install -y tmux"),
    ("linux", "dnf", "sudo dnf install -y tmux"),
    ("linux", "pacman", "sudo pacman -S --noconfirm tmux")])
@pytest.mark.parametrize("version", [None, "3.1"])
def test_a_missing_or_old_tmux_is_installed(machine, monkeypatch, platform, manager, command, version):
    monkeypatch.setattr(sys, "platform", platform)
    if version:
        machine.tmux(version)
    else:
        (machine.fake / "bin" / "tmux").unlink()
    machine.add(manager, INSTALLS)
    machine.add("sudo", SUDO)
    done = machine.run(answers="y\ny\n")
    assert done.exit_code == 0, done.output
    assert command in done.output
    assert machine.calls(command.split()[0]) == [command]
    assert (f"Run this as the administrator: {command}" in done.output) is command.startswith("sudo")
    assert machine.run(answers="").output.count("in place") == 4     # claude-tmux has no cargo here


@pytest.mark.parametrize("args, answers", [((), "y\nn\n"), (("--yes",), None), (("--yes",), "")])
def test_sudo_needs_a_yes_of_its_own(machine, args, answers):
    machine.tmux("3.0")
    machine.add("apt-get", INSTALLS)
    machine.add("sudo", SUDO)
    done = machine.run(*args, answers=answers)
    assert done.exit_code == 1
    assert "To install it: sudo apt-get install -y tmux" in done.output
    assert not machine.calls("sudo") and not machine.calls("apt-get")
    assert tmux_block.block_there(machine.home)      # the other steps are done


def test_an_install_that_brings_an_old_version_is_reported(machine, monkeypatch):
    machine.tmux("2.8")
    machine.add("apt-get", INSTALLS)
    machine.add("sudo", SUDO)
    monkeypatch.setenv("FAKE_NEW", "3.0a")
    done = machine.run(answers="y\ny\n")
    assert done.exit_code == 1
    assert "tmux is version 3.0a after the install, and 3.2 is needed" in done.output


def test_a_failed_install_is_reported(machine, monkeypatch):
    machine.tmux("2.8")
    machine.add("apt-get", INSTALLS)
    machine.add("sudo", SUDO)
    monkeypatch.setenv("FAKE_FAIL", "1")
    done = machine.run(answers="y\ny\n")
    assert done.exit_code == 1 and "this failed: sudo apt-get install" in done.output


def test_without_a_known_package_manager_the_user_installs_by_hand(machine):
    machine.tmux("3.0")
    done = machine.run("--yes")
    assert done.exit_code == 1 and "by hand" in done.output
    again = machine.run("--yes")
    assert again.exit_code == 1 and "Nothing to do." in again.output


def test_a_running_server_is_named_before_the_question(machine, monkeypatch):
    machine.tmux("3.0")
    machine.add("apt-get", INSTALLS)
    monkeypatch.setenv("FAKE_SERVER", "0")
    said = machine.run(answers="n\n").output
    assert said.index("until it is restarted") < said.index("Do this?")
    asked = [call for call in machine.calls("tmux") if call != "tmux -V"]
    assert asked and all(call.startswith("tmux -L default ") for call in asked)


# ── TST-AZ: the plugins ─────────────────────────────────────────────────────

def test_each_plugin_is_fetched_at_its_commit_and_only_once(machine):
    done = machine.run("--yes")
    assert done.exit_code == 0, done.output
    fetched = [call for call in machine.calls("git") if " fetch " in call]
    assert [call.split()[-2:] for call in fetched] == [
        [f"https://github.com/tmux-plugins/{name}", commit] for name, commit in setup_steps.PLUGINS.items()]
    assert setup_steps.missing_plugins(machine.home) == []
    plugins = tmux_block.folder(machine.home) / "plugins"
    assert sorted(p.name for p in plugins.iterdir()) == ["tmux-continuum", "tmux-resurrect"]
    before = len(machine.calls("git"))
    assert machine.run("--yes").exit_code == 0
    assert len(machine.calls("git")) == before


@pytest.mark.parametrize("how", ["other", "fail"])
def test_a_wrong_or_failed_download_leaves_the_old_plugin(machine, monkeypatch, how):
    old = setup_steps.plugin_folder(machine.home, "tmux-resurrect")
    old.mkdir(parents=True)
    (old / "resurrect.tmux").write_text("old")
    monkeypatch.setenv("FAKE_GIT", how)
    done = machine.run("--yes")
    assert done.exit_code == 1
    assert "tmux-resurrect was not fetched, the one that is there is kept" in done.output
    assert "tmux-continuum was not fetched, it is missing" in done.output
    assert [p.name for p in old.parent.iterdir()] == ["tmux-resurrect"]
    assert (old / "resurrect.tmux").read_text() == "old"
    monkeypatch.setenv("FAKE_GIT", "ok")
    assert machine.run("--yes").exit_code == 0
    assert (old / "resurrect.tmux").read_text() == ""


# ── TST-BA: the question and the options ────────────────────────────────────

@pytest.mark.parametrize("args, answers", [(("--dry-run",), "y\n"), (("--dry-run", "--yes"), None), ((), "n\n"), ((), None)])
def test_dry_run_a_no_and_no_terminal_change_nothing(machine, args, answers):
    machine.add("cargo", HEAD)
    (machine.home / ".tmux.conf").write_text("set -g mouse on\n")
    before = machine.files()
    done = machine.run(*args, answers=answers)
    assert done.exit_code == 0 and "Nothing was changed" in done.output
    for step in ("tmux", "plugins", "configuration", "claude-tmux", "status bar"):
        assert f"\n{step}:" in "\n" + done.output
    assert machine.files() == before
    assert not machine.calls("git") and not machine.calls("cargo")


def test_claude_tmux_is_optional(machine, monkeypatch):
    done = machine.run("--yes")
    assert done.exit_code == 0 and "optional" in done.output
    machine.add("cargo", HEAD + "exit 1\n")
    done = machine.run("--yes")
    assert done.exit_code == 0 and "claude-tmux was not installed" in done.output
    assert machine.calls("cargo") == ["cargo install claude-tmux --locked"]
    machine.add("claude-tmux", HEAD)
    assert "Nothing to do." in machine.run("--yes").output


def test_a_second_run_changes_nothing(machine):
    (machine.home / ".tmux.conf").write_text("set -g mouse on\nset -g base-index 1\n")
    assert not tmux_block.setup_ran(machine.home)
    assert machine.run("--yes").exit_code == 0
    assert tmux_block.setup_ran(machine.home)
    before = machine.files()
    done = machine.run("--yes")
    assert "Nothing to do." in done.output and machine.files() == before


# ── a tmux.service of the user's (DSGN-T) ───────────────────────────────────

SYSTEMCTL = HEAD + 'echo "$FAKE_UNIT"\n[ "$FAKE_UNIT" = enabled ]\n'
NOTE = "tmux-continuum will disable it"


def unit_file(machine):
    unit = machine.home / ".config" / "systemd" / "user" / "tmux.service"
    unit.parent.mkdir(parents=True)
    unit.write_text("[Service]\n")
    return unit


def test_an_enabled_tmux_service_is_named_before_the_question(machine, monkeypatch):
    machine.add("systemctl", SYSTEMCTL)
    monkeypatch.setenv("FAKE_UNIT", "enabled")
    unit = unit_file(machine)
    said = machine.run(answers="n\n").output
    assert said.index(NOTE) < said.index("@continuum-boot on") < said.index("Do this?")
    assert machine.calls("systemctl") == ["systemctl --user is-enabled tmux.service"]
    # Where the plugin would write a unit of its own, or disable would delete the link, there is no advice.
    unit.rename(unit.with_name("mine"))
    said = machine.run("--dry-run").output
    assert NOTE in said and "@continuum-boot" not in said
    unit.symlink_to(unit.with_name("mine"))
    said = machine.run("--dry-run").output
    assert NOTE in said and "@continuum-boot" not in said


def test_the_service_is_not_named_when_setup_is_done_or_the_user_keeps_it(machine, monkeypatch):
    machine.add("systemctl", SYSTEMCTL)
    monkeypatch.setenv("FAKE_UNIT", "enabled")
    conf = machine.home / ".tmux.conf"
    conf.write_text("set -g @continuum-boot on\n")
    assert NOTE in machine.run("--yes").output      # the block goes above the line, where the plugin does not see it
    done = machine.run("--yes").output
    assert "Nothing to do." in done and NOTE not in done
    tmux_block.kept_path(machine.home).unlink()     # setup has work again
    assert NOTE in machine.run("--dry-run").output
    conf.write_text("set -g @continuum-boot on\n" + tmux_block.BLOCK)
    assert NOTE not in machine.run("--dry-run").output


@pytest.mark.parametrize("how", ["disabled", "static", "missing", "failing", "hanging", "macOS"])
def test_otherwise_nothing_is_said_of_the_service(machine, monkeypatch, how):
    monkeypatch.setenv("FAKE_UNIT", "enabled" if how == "macOS" else how)
    if how == "macOS":
        monkeypatch.setattr(sys, "platform", "darwin")
    if how == "hanging":
        run, expired = setup_steps.subprocess.run, setup_steps.subprocess.TimeoutExpired

        def short(command, **kw):
            """A short limit, and a longer one while the program has not come to its first line: macOS checks a new one."""
            for limit in (0.2, 2, 20) if command[0] == "systemctl" else ():
                try:
                    return run(command, **kw | {"timeout": limit})
                except expired:
                    if machine.calls("systemctl") or limit == 20:
                        raise
            return run(command, **kw)
        monkeypatch.setattr(setup_steps.subprocess, "run", short)
    if how != "missing":
        machine.add("systemctl", {"failing": HEAD + "echo no bus >&2\nexit 1\n", "hanging": HEAD + "exec sleep 60\n"}
                    .get(how, SYSTEMCTL))
    unit_file(machine)
    done = machine.run("--dry-run")
    assert done.exit_code == 0 and "tmux.service" not in done.output
    assert len(machine.calls("systemctl")) == (0 if how in ("missing", "macOS") else 1)


# ── claude-status-bar TST-C ─────────────────────────────────────────────────

OWN = {"type": "command", "command": "my-bar.sh"}


def test_the_bar_is_switched_on_where_none_is_set(machine):
    machine.settings = {"model": "opus"}
    assert machine.run("--yes").exit_code == 0
    assert migrate.draws_status_line(machine.settings) and machine.settings["model"] == "opus"
    before = machine.files()
    assert "status bar:    in place" in machine.run("--yes").output
    assert machine.files() == before
    machine.run("--remove", "--yes")
    assert machine.settings == {"model": "opus"}


def test_a_bar_of_the_users_own_is_kept_unless_the_user_says_yes(machine):
    machine.settings = {"statusLine": OWN, "model": "opus"}
    done = machine.run("--yes")
    assert done.exit_code == 0 and "my-bar.sh" in done.output and "--yes keeps it" in done.output
    assert machine.settings["statusLine"] == OWN
    assert machine.run(answers="n\n").exit_code == 0        # the one question that is left
    assert machine.settings["statusLine"] == OWN

    assert machine.run(answers="y\n").exit_code == 0
    assert migrate.draws_status_line(machine.settings)
    saved = list((machine.home / ".ww" / "backups").glob("*-statusline-on/**/settings.json"))
    assert json.loads(saved[0].read_text())["statusLine"] == OWN
    machine.settings = machine.settings | {"model": "sonnet"}
    machine.run("--remove", "--yes")
    assert machine.settings == {"statusLine": OWN, "model": "sonnet"}


def test_a_bar_the_user_switched_on_or_changed_is_not_setups_to_remove(machine):
    machine.settings = {"statusLine": {"type": "command", "command": migrate.draw_command()}}
    machine.run("--yes")
    machine.run("--remove", "--yes")
    assert migrate.draws_status_line(machine.settings)
    machine.settings = {}
    machine.run("--yes")
    machine.settings = {"statusLine": OWN}
    machine.run("--remove", "--yes")
    assert machine.settings == {"statusLine": OWN}


def test_without_the_program_the_bar_is_not_switched_on(machine):
    (machine.home / ".ww" / "bin" / "ww").unlink()
    done = machine.run("--yes")
    assert done.exit_code == 1 and "The status bar was not switched on" in done.output
    assert machine.settings == {}


def test_a_bar_that_setup_could_not_switch_on_is_the_users_when_they_do(machine):
    program = machine.home / ".ww" / "bin" / "ww"
    program.chmod(0o644)
    assert machine.run("--yes").exit_code == 1
    program.chmod(0o755)
    machine.settings = {"statusLine": {"type": "command", "command": migrate.draw_command()}}
    machine.run("--remove", "--yes")
    assert migrate.draws_status_line(machine.settings)


def test_when_a_step_of_remove_fails_nothing_kept_is_lost(machine):
    conf = machine.home / ".tmux.conf"
    conf.write_text("set -g mouse on\nset -g base-index 1\n")
    machine.settings = {"statusLine": OWN}
    assert machine.run(answers="y\ny\ny\n").exit_code == 0
    path = machine.home / ".claude" / "settings.json"
    good = path.read_text()
    kept = tmux_block.kept_path(machine.home)
    whole = kept.read_text()
    kept.write_text("{")
    done = machine.run("--remove", "--yes")
    assert done.exit_code == 1 and "cannot be read" in done.output
    kept.write_text(whole)
    path.parent.chmod(0o500)
    try:
        done = machine.run("--remove", "--yes")
    finally:
        path.parent.chmod(0o700)
    assert done.exit_code == 1 and "Stopped here" in done.output
    assert path.read_text() == good and tmux_block.setup_ran(machine.home)
    assert machine.run("--remove", "--yes").exit_code == 0
    assert conf.read_text() == "set -g mouse on\nset -g base-index 1\n"
    assert machine.settings == {"statusLine": OWN}


# ── Codex: the line for the window title (web-dashboard TST-HR) ─────────────

LINE = 'terminal_title = ["thread-id"]'


@pytest.fixture
def codex(machine, monkeypatch):
    """The machine with everything else in place, and a config.toml of Codex to write."""
    machine.run("--yes")
    monkeypatch.setenv("CODEX_HOME", str(machine.home / "cx"))
    (machine.home / "cx").mkdir()
    return machine.home / "cx" / "config.toml"


@pytest.mark.parametrize("before", [None, "", 'model = "x"\n', '[tui]\ntheme = "a"\n\n[tui.more]\nn = 1\n', '[tui.more]\nn = 1\n',
                                    'model = "x"  # [tui]\n[tui] # mine', "a = '''\nb'''\n[features]\nx = true",
                                    'model = "x"\r\n\r\n[features]\r\nx = true\r\n', '[tui]\r\ntheme = "a"\r\n'])
def test_the_line_for_codex_is_written_after_a_yes_and_taken_out_again(machine, codex, before):
    if before is not None:
        codex.write_bytes(before.encode())
    shown = machine.run(answers="n\n")
    assert LINE in shown.output and (codex.read_bytes().decode() if codex.exists() else None) == before
    machine.run("--yes")
    assert (codex.read_bytes().decode() if codex.exists() else None) == before  # --yes is not a yes to this
    machine.run(answers="y\n")
    old, new = tomllib.loads(before or ""), tomllib.loads(codex.read_text())
    assert new.pop("tui") == {**old.pop("tui", {}), "terminal_title": ["thread-id"]} and new == old
    kept = [p.read_bytes().decode() for p in (machine.home / ".ww" / "backups").rglob("config.toml")]
    assert before is None or before in kept
    after = codex.read_bytes()
    assert after.count(b"\r\n") in (0, after.count(b"\n"))  # one kind of line end
    assert "Codex:         in place" in machine.run(answers="").output and codex.read_bytes() == after
    machine.run("--remove", answers="y\n")
    left = codex.read_bytes().decode()
    assert left == (before or "") or left == before + "\n"  # the last line has an end now


def test_what_the_user_wrote_below_the_line_stays_with_its_section(machine, codex):
    machine.run(answers="y\n")
    codex.write_text(codex.read_text() + 'theme = "a"\n')
    machine.run("--remove", answers="y\n")
    assert tomllib.loads(codex.read_text()) == {"tui": {"theme": "a"}}


@pytest.mark.parametrize(("meanwhile", "written"), [('[features]\nx = true\n', True), ('[tui]\nterminal_title = ["project"]\n', False), ("[broken", False)])
def test_what_came_into_the_file_while_setup_asked_is_kept(machine, codex, capsys, meanwhile, written):
    codex.write_text('model = "x"\n')
    step = setup_steps.codex_step()
    assert step.act(lambda question: bool(codex.write_text('model = "x"\n' + meanwhile))) is written
    assert codex.read_text().startswith('model = "x"\n' + meanwhile) and (LINE in codex.read_text()) is written
    assert written or "was not changed" in capsys.readouterr().out


@pytest.mark.parametrize("before", ['[tui]\nterminal_title = ["project"]\n', "tui.terminal_title = []\n", 'tui = { theme = "a" }\n', "tui.theme = 'a'\n", "[broken"])
def test_a_title_of_the_users_own_and_an_unclear_file_are_left_alone(machine, codex, before):
    codex.write_text(before)
    result = machine.run(answers="y\ny\n")
    assert result.exit_code == 0 and codex.read_text() == before and LINE in result.output


def test_a_line_the_user_wrote_stays_when_setup_is_removed(machine, codex):
    codex.write_text(f"[tui]\n{LINE}\n")
    machine.run("--remove", answers="y\n")
    assert LINE in codex.read_text()


def test_without_codex_setup_says_nothing_of_it(machine, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(machine.home / "none"))
    assert "Codex" not in machine.run("--dry-run").output
