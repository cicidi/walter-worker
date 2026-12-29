"""`ww tmux note` and `resume` (tmux TST-G, TST-H), against a tmux server of the test's own.

Only Claude Code is a stand-in: a program `claude` that lists the sessions the
test wrote down, and that notes the folder when it is asked to resume one.
"""
from __future__ import annotations

import json
import os
import shlex
import stat
import subprocess
import sys
import threading
from pathlib import Path

import click
import pytest
from click.testing import CliRunner
from tmux_server import tmux_server, wait_for

from ww import cli_tmux, places, tmux_sessions
from ww.dashboard import live

ONE, TWO, THREE = (f"{n}aaaaaaa-1111-4222-8333-444444444444" for n in "123")
RUNS = "exec sleep 1000"
TEAMMATE = f"exec sh -c 'sleep 1000; :' claude --agent-name x --parent-session-id {ONE}"
SLOW = f"exec {sys.executable} -c \"import os, time; time.sleep(2); os.execvp('sh', ['sh'])\""
CLAUDE = """#!/bin/sh
case "$1" in
agents) cat "$HOME/agents.json" ;;
--resume) echo "$2 $(pwd)" >> "$HOME/resumed" ;;
esac
"""


class World:
    """The server, the saves and the answer of Claude Code."""

    def __init__(self, server):
        self.server, self.home = server, server.home
        self.saves = self.home / ".tmux" / "resurrect"
        self.saves.mkdir(parents=True)
        places.make_folder()
        self.notes = self.home / ".ww" / "tmux" / "claude"
        self.log = self.home / ".ww" / "logs" / "tmux.log"
        self.claude = []
        self.tell()

    def tell(self):
        (self.home / "agents.json").write_text(json.dumps(self.claude))

    def save(self, stamp):
        name = f"tmux_resurrect_{stamp}.txt"
        (self.saves / name).write_text("pane\n")
        (self.saves / "last").unlink(missing_ok=True)
        (self.saves / "last").symlink_to(name)

    def session(self, name, program="", folder=None):
        """A tmux session; the shell of `program` empty is the server's own, sh."""
        self.server.tmux("new-session", "-d", "-s", name, "-c", str(folder or self.home), *([program] if program else []))
        return self.server.tmux("display-message", "-p", "-t", f"={name}:", "#{pane_pid}")

    def runs(self, sid, pid, **more):
        self.claude.append({"sessionId": sid, "pid": int(pid), "cwd": str(self.home), "status": "idle",
                            "kind": "interactive", "startedAt": 1, "name": "SECRET TITLE", **more})
        self.tell()

    def ends(self, sid):
        self.claude = [entry for entry in self.claude if entry["sessionId"] != sid]
        self.tell()

    def call(self, *args):
        live._list.update(at=0.0, before=0.0, sessions=None)
        main = click.Group()
        cli_tmux.register_tmux(main)
        out = CliRunner().invoke(main, ["tmux", *args])
        assert out.exit_code == 0, out.output
        return out.output

    def noted(self, stamp):
        path = self.notes / f"tmux_resurrect_{stamp}.json"
        return {entry["session"]: entry["tmux"] for entry in json.loads(path.read_text())}

    def write_note(self, *entries, stamp="1"):
        """A save and its note, as they stand after a restart of the machine."""
        self.save(stamp)
        self.notes.mkdir(parents=True, exist_ok=True)
        (self.notes / f"tmux_resurrect_{stamp}.json").write_text(json.dumps([
            {"tmux": name, "window": 0, "pane": 0, "session": sid, "cwd": str(cwd)} for name, sid, cwd in entries]))

    def screen(self, name):
        return self.server.tmux("capture-pane", "-p", "-J", "-t", f"={name}:")

    def shows(self, name, text):
        wait_for(lambda: text in self.screen(name), what=f"{text!r} in {name}")

    def logged(self):
        return self.log.read_text() if self.log.exists() else ""


@pytest.fixture
def world(monkeypatch):
    with tmux_server() as server:
        programs = server.root / "bin"
        programs.mkdir()
        (programs / "claude").write_text(CLAUDE)
        (programs / "claude").chmod(0o755)
        server.env["PATH"] = f"{programs}{os.pathsep}{server.env['PATH']}"
        # A pane's shell is a login shell. On macOS /etc/profile puts the system's folders first (path_helper), and an
        # installed Claude Code would run in place of the stand-in. ~/.profile is read after it.
        (server.home / ".profile").write_text(f'PATH="{programs}:$PATH"\n')
        with monkeypatch.context() as patch:
            # As in a hook. The socket is named, so a bare `tmux` cannot reach another server.
            patch.setenv("TMUX", f"{server.socket},1,0")
            for name in ("HOME", "PATH", "TMUX_TMPDIR"):
                patch.setenv(name, server.env[name])
            patch.setenv("LC_ALL", "C")
            patch.delenv("XDG_DATA_HOME", raising=False)
            patch.setattr(tmux_sessions, "WAIT_S", 0)
            patch.setattr(tmux_sessions, "AGAIN_S", 0.1)
            yield World(server)


# ---- note (TST-G)


def test_note_writes_place_id_and_folder_and_nothing_else(world):
    world.runs(ONE, world.session("été", RUNS))
    world.save("1")
    world.call("note")
    path = world.notes / "tmux_resurrect_1.json"
    assert json.loads(path.read_text()) == [
        {"tmux": "été", "window": 0, "pane": 0, "session": ONE, "cwd": str(world.home)}]
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(world.notes.stat().st_mode) == 0o700
    assert not world.logged()


def test_a_session_started_from_the_shell_of_a_pane_is_noted(world):
    world.session("main", "exec sh -c 'sleep 1000 & echo $! > $HOME/pid; wait'")
    world.save("1")
    pid = wait_for(lambda: (world.home / "pid").exists() and (world.home / "pid").read_text().strip())
    world.runs(ONE, pid)
    world.call("note")
    assert world.noted("1") == {ONE: "main"}


def test_a_teammate_and_a_session_outside_tmux_are_not_noted(world):
    world.runs(ONE, world.session("lead", RUNS))
    world.runs(TWO, world.session("mate", TEAMMATE))
    world.runs(THREE, os.getpid())
    world.save("1")
    world.call("note")
    assert world.noted("1") == {ONE: "lead"}


def test_of_two_sessions_in_a_pane_the_first_started_is_noted(world):
    pid = world.session("lead", RUNS)
    world.runs(TWO, pid, startedAt=2)
    world.runs(ONE, pid, startedAt=1)
    world.save("1")
    world.call("note")
    assert world.noted("1") == {ONE: "lead"}


def test_a_note_whose_save_is_gone_is_deleted(world):
    world.runs(ONE, world.session("main", RUNS))
    for stamp in "123":
        world.save(stamp)
        world.call("note")
    (world.saves / "tmux_resurrect_1.txt").unlink()
    world.call("note")
    assert sorted(path.stem[-1] for path in world.notes.glob("*.json")) == ["2", "3"]


def _noted_after(world):
    world.save("2")
    world.call("note")
    return world.noted("2")


@pytest.mark.parametrize("program", ["", "exec cat"], ids=["a shell", "a program, such as vim"])
def test_a_session_not_started_yet_stays_noted_whatever_its_pane_runs(world, program):
    world.session("main", program)
    world.write_note(("main", ONE, world.home))
    assert _noted_after(world) == {ONE: "main"}


def test_it_goes_when_its_pane_is_gone(world):
    world.session("main")
    world.write_note(("main", ONE, world.home), ("gone", TWO, world.home))
    assert _noted_after(world) == {ONE: "main"}


def test_it_goes_from_its_old_pane_when_it_runs_again(world):
    world.session("old")
    world.write_note(("old", ONE, world.home))
    world.runs(ONE, world.session("new", RUNS))
    assert _noted_after(world) == {ONE: "new"}


def test_it_goes_when_it_runs_again_outside_tmux(world):
    world.session("old")
    world.write_note(("old", ONE, world.home))
    world.runs(ONE, os.getpid())
    assert _noted_after(world) == {}


@pytest.mark.parametrize(("program", "noted"), [(RUNS, {TWO: "main"}), (TEAMMATE, {})], ids=["a session", "a teammate"])
def test_it_goes_when_another_session_runs_in_its_pane(world, program, noted):
    world.write_note(("main", ONE, world.home))
    world.runs(TWO, world.session("main", program))
    assert _noted_after(world) == noted


def test_the_note_of_a_save_that_changed_nothing_is_written_again(world):
    pid = world.session("main", RUNS)
    world.save("1")
    world.call("note")
    assert world.noted("1") == {}
    world.runs(ONE, pid)
    world.call("note")
    assert world.noted("1") == {ONE: "main"}


def test_the_old_note_stays_when_claude_code_cannot_be_asked(world):
    world.session("main")
    world.write_note(("main", ONE, world.home), ("gone", TWO, world.home))
    (world.home / "agents.json").unlink()
    world.save("2")
    world.call("note")
    assert world.noted("1") == world.noted("2") == {ONE: "main", TWO: "gone"}


def test_a_server_of_another_name_notes_and_types_nothing(world, monkeypatch):
    world.write_note(("main", ONE, world.home), stamp="1")
    world.save("2")
    other = world.server.other("team")
    other.start()
    monkeypatch.setenv("TMUX", f"{other.socket},1,0")
    world.call("note")
    assert world.call("resume") == ""
    assert [path.stem for path in world.notes.glob("*.json")] == ["tmux_resurrect_1"]
    assert "claude" not in other.tmux("capture-pane", "-p", "-t", "=main:")


def test_the_folder_of_the_saves_is_the_one_tmux_resurrect_uses(world, monkeypatch):
    world.session("main")
    assert tmux_sessions.saves_dir() == world.saves
    world.server.tmux("set-option", "-g", "@resurrect-dir", "~/saves")
    assert tmux_sessions.saves_dir() == world.home / "saves"
    world.server.tmux("set-option", "-gu", "@resurrect-dir")
    world.saves.rmdir()
    assert tmux_sessions.saves_dir() == world.home / ".local" / "share" / "tmux" / "resurrect"
    monkeypatch.setenv("XDG_DATA_HOME", "/data")
    assert tmux_sessions.saves_dir() == Path("/data/tmux/resurrect")


def test_an_error_goes_to_the_log_and_not_to_tmux(world):
    world.call("note")  # there is no server
    assert "note: " in world.logged()


# ---- resume (TST-H)


def test_resume_types_the_command_and_the_user_starts_it(world):
    world.session("main")
    world.write_note(("main", ONE, world.home))
    world.call("resume")
    world.shows("main", f"claude --resume {ONE}")
    assert "cd " not in world.screen("main")
    assert not (world.home / "resumed").exists()
    world.server.tmux("send-keys", "-t", "=main:", "Enter")
    wait_for((world.home / "resumed").exists)
    assert (world.home / "resumed").read_text() == f"{ONE} {world.home}\n"


def test_from_another_folder_it_goes_to_the_noted_one_first(world):
    folder = world.home / "it's $HOME; a folder"
    folder.mkdir()
    world.session("main")
    world.write_note(("main", ONE, folder))
    world.call("resume")
    world.shows("main", f"&& claude --resume {ONE}")
    world.server.tmux("send-keys", "-t", "=main:", "Enter")
    wait_for((world.home / "resumed").exists)
    assert (world.home / "resumed").read_text() == f"{ONE} {folder}\n"


def test_it_waits_for_a_shell_that_starts_slowly(world, monkeypatch):
    monkeypatch.setattr(tmux_sessions, "WAIT_S", 15)
    world.session("main", SLOW)
    world.write_note(("main", ONE, world.home))
    world.call("resume")
    world.shows("main", f"claude --resume {ONE}")


def test_it_types_once_also_when_two_run_at_the_same_moment(world):
    world.session("main")
    world.write_note(("main", ONE, world.home))
    main = click.Group()
    cli_tmux.register_tmux(main)
    code = ("import click; from ww.cli_tmux import register_tmux; "
            "main = click.Group(); register_tmux(main); main()")
    source = str(Path(cli_tmux.__file__).parent.parent)
    both = [threading.Thread(target=subprocess.run, args=([sys.executable, "-c", code, "tmux", "resume"],),
                             kwargs={"env": {**os.environ, "PYTHONPATH": source}, "check": True}) for _ in range(2)]
    for one in both:
        one.start()
    for one in both:
        one.join()
    world.call("resume")
    world.shows("main", ONE)
    assert world.screen("main").count("--resume") == 1


def test_a_pane_that_runs_a_program_or_is_gone_gets_nothing_and_stays_noted(world):
    world.session("busy", "exec cat")
    world.write_note(("busy", ONE, world.home), ("gone", TWO, world.home))
    assert world.call("resume") == ""
    assert "claude" not in world.screen("busy")
    assert ONE in world.logged() and TWO in world.logged()
    assert world.noted("1") == {ONE: "busy", TWO: "gone"}


def test_a_pane_in_copy_mode_gets_nothing(world):
    """There the letters would be keys of the mode."""
    world.session("main")
    world.server.tmux("copy-mode", "-t", "=main:")
    world.write_note(("main", ONE, world.home))
    assert world.call("resume") == ""


def test_a_session_that_runs_is_not_typed(world):
    world.runs(ONE, world.session("other", RUNS))
    world.session("main")
    world.write_note(("main", ONE, world.home))
    assert world.call("resume") == ""
    assert "claude" not in world.screen("main")


@pytest.mark.parametrize("sid", ["; reboot", ONE + "; reboot", ONE + "\n", ONE[:-1]])
def test_an_id_of_another_form_is_not_typed(world, sid):
    world.session("main")
    world.write_note(("main", sid, world.home))
    assert world.call("resume") == ""
    assert "claude" not in world.screen("main") and "resume: " in world.logged()


def test_a_folder_with_a_line_break_is_not_typed(world):
    world.session("main")
    world.write_note(("main", ONE, "/tmp/a\nreboot"))
    assert world.call("resume") == ""


def test_nothing_is_typed_when_claude_code_cannot_be_asked(world):
    world.session("main")
    world.write_note(("main", ONE, world.home))
    (world.home / "agents.json").unlink()
    assert world.call("resume") == ""
    assert "claude" not in world.screen("main") and "cannot be asked" in world.logged()


def test_list_prints_the_line_and_types_nothing(world):
    world.session("main")
    world.write_note(("main", ONE, world.home))
    assert world.call("resume", "--list") == f"main:0.0  claude --resume {ONE}\n"
    assert "claude" not in world.screen("main")
    assert world.call("resume") != ""


# ---- both together, with the real tmux-resurrect


def test_a_session_comes_back_through_a_real_save_and_restore(world):
    scripts = world.server.install_plugins() / "tmux-resurrect" / "scripts"
    code = ("import click; from ww.cli_tmux import register_tmux; "
            "main = click.Group(); register_tmux(main); main()")
    source = Path(cli_tmux.__file__).parent.parent
    program = shlex.join(["env", f"PYTHONPATH={source}", sys.executable, "-c", code, "tmux"])
    (world.home / ".tmux.conf").write_text(
        f"set -g @resurrect-hook-post-save-all {shlex.quote(program + ' note')}\n"
        f"set -g @resurrect-hook-post-restore-all {shlex.quote(program + ' resume >/dev/null 2>&1 &')}\n")
    run = {"env": {**world.server.env, "TMUX": f"{world.server.socket},1,0"}, "capture_output": True}

    def noted():
        return world.noted((world.saves / "last").resolve().stem.removeprefix("tmux_resurrect_"))

    folder = world.home / "work"
    folder.mkdir()
    world.runs(ONE, world.session("work", RUNS, folder), cwd=str(folder))
    subprocess.run([scripts / "save.sh", "quiet"], check=True, **run)
    assert noted() == {ONE: "work"}

    world.server.kill()
    world.ends(ONE)
    world.server.start("main")
    subprocess.run([scripts / "restore.sh"], check=False, **run)
    world.shows("work", f"claude --resume {ONE}")
    assert "cd " not in world.screen("work")
    subprocess.run([scripts / "save.sh", "quiet"], check=True, **run)
    assert noted() == {ONE: "work"}
    assert not world.logged()
