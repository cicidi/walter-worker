"""The shipped tmux configuration (tmux DSGN-A, DSGN-B, DSGN-D)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from tmux_server import tmux_server, wait_for

from ww.tmux_block import BLOCK, SHIPPED


# The options of the owner's ~/.tmux.conf of 2026-12-26 whose value is the same
# on every machine (PRD-A).
OPTIONS = {
    "allow-passthrough": "on",
    "mouse": "on",
    "set-clipboard": "on",
    "status": "on",
    "status-style": "bg=#102D46,fg=#EAE7DD",
    "message-style": "bg=#F2C94C,fg=#102D46",
    "pane-border-style": "fg=#30506B",
    "pane-active-border-style": "fg=#F2C94C",
    "status-left-length": "40",
    "status-left": "#[fg=#F2C94C]#{session_name} #[fg=#5F8D4E]● ",
    "status-right-length": "200",
    "window-status-current-style": "fg=#102D46,bg=#f2c94c,bold",
    "window-status-current-format": " #I:#W#F ",
    "window-status-style": "fg=#8EA2AF,bg=#102D46",
    "window-status-format": " #I:#W#F ",
    "@continuum-restore": "off",
    "@continuum-save-interval": "1",
}


@pytest.fixture
def server():
    with tmux_server() as server:
        shutil.copytree(SHIPPED, server.make_folder() / "tmux")
        (server.home / ".tmux.conf").write_text(BLOCK)
        yield server


def put_program(server, name: str, text: str) -> None:
    """A program of the test's own that is found before the real one."""
    folder = server.root / "bin"
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(f"#!/bin/sh\n{text}\n")
    (folder / name).chmod(0o755)
    if not server.env["PATH"].startswith(f"{folder}:"):
        server.env["PATH"] = f"{folder}:{server.env['PATH']}"


def saves(server) -> list[Path]:
    return sorted((server.home / ".local/share/tmux/resurrect").glob("tmux_resurrect_*.txt"))


def save_calls(server) -> int:
    return server.tmux("show", "-gv", "status-right").count("continuum_save.sh")


def assert_no_message(server) -> None:
    """tmux shows an error of its configuration in the first pane, in a mode."""
    server.attach()
    time.sleep(0.5)
    assert server.tmux("display", "-p", "-t", "=main:", "#{pane_in_mode}") == "0"


# ---- TST-A ----

def test_the_owners_settings_are_in_force(server):
    server.install_plugins()
    server.start()
    assert {name: server.tmux("show", "-gv", name) for name in OPTIONS} == OPTIONS
    keys = server.tmux("list-keys", "-T", "prefix")
    assert re.search(r"C-c +display-popup .*claude-tmux", keys)
    # tmux-resurrect and tmux-continuum are loaded
    assert re.search(r"C-s +run-shell .*tmux-resurrect/scripts/save.sh", keys)
    assert re.search(r"C-r +run-shell .*tmux-resurrect/scripts/restore.sh", keys)
    assert_no_message(server)


def test_reading_the_file_again_adds_nothing_and_prints_nothing(server):
    server.install_plugins()
    server.start()
    options = server.tmux("show", "-g"), server.tmux("show", "-s")
    for _ in range(2):
        result = server.run("source-file", str(server.home / ".tmux.conf"))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    assert (server.tmux("show", "-g"), server.tmux("show", "-s")) == options
    overrides = server.tmux("show", "-gv", "terminal-overrides").splitlines()
    for entry in ("*256col*:Tc", "gnome*:Tc", "xterm*:Tc"):
        assert overrides.count(entry) == 1
    assert server.tmux("show", "-gv", "update-environment").splitlines().count("COLORTERM") == 1


@pytest.mark.parametrize("status, terminal", [(0, "tmux-256color"), (1, "screen-256color")])
def test_the_terminal_is_one_that_the_machine_knows(server, status, terminal):
    put_program(server, "infocmp", f'[ "$1" = tmux-256color ] && exit {status}')
    server.start()
    assert server.tmux("show", "-gv", "default-terminal") == terminal


# ---- TST-B ----

def bar(server, option: str) -> str:
    """What the bar shows, without the styles and without running the save."""
    text = server.tmux("show", "-gv", option)
    text = re.sub(r"#\([^)]*\)", "", text)
    return re.sub(r"#\[[^]]*\]", "", server.tmux("display", "-p", "-t", "=main:", text))


@pytest.mark.parametrize("folder, shown", [
    ("home", "~"),
    ("home/project/walter worker", "~/project/walter worker"),
    ("home2/project", None),
    ("else", None),
])
def test_the_bar_shows_the_session_and_the_folder(server, folder, shown):
    path = server.root / folder
    path.mkdir(parents=True, exist_ok=True)
    server.start(folder=path)
    wait_for(
        lambda: server.tmux("display", "-p", "-t", "=main:", "#{pane_current_path}") == str(path),
        what="the folder of the pane",
    )
    assert bar(server, "status-left") == "main ● "
    assert bar(server, "status-right") == f"📂 {shown or path} "


def test_the_colors_of_the_window_names_reach_the_bar(server):
    """tmux expands these two styles as formats, where #F stands for the marks of a window."""
    server.start()
    for option in ("window-status-current-style", "window-status-style"):
        assert server.tmux("display", "-p", "-t", "=main:", f"#{{E:{option}}}") == OPTIONS[option]


def test_the_bar_counts_the_waiting_sessions_and_a_key_opens_them(server):
    folder = server.root / "a shop"
    folder.mkdir()
    server.start(folder=folder)
    wait_for(lambda: server.tmux("display", "-p", "-t", "=main:", "#{pane_current_path}") == str(folder), what="the folder")
    job = re.search(r"#\((\[ [^)]*)\)", server.tmux("show", "-gv", "status-right"))[1]
    shell = server.tmux("display", "-p", "-t", "=main:", job)

    def shown() -> tuple[str, str]:
        done = subprocess.run(["sh", "-c", shell], env=server.env, capture_output=True, text=True)
        return done.stdout, done.stderr

    assert shown() == ("", "")  # no program

    program = server.home / ".ww" / "bin" / "ww"
    program.parent.mkdir()
    program.write_text('#!/bin/sh\nprintf "%s|" "$@" >> ~/called\necho 3\n')
    program.chmod(0o755)
    assert shown() == ("❓3\n", "")
    called = server.home / "called"
    assert called.read_text() == f"lead|inbox|--count|--folder|{folder}|"

    called.unlink()
    server.attach()
    client = server.tmux("list-clients", "-F", "#{client_name}")
    server.tmux("send-keys", "-K", "-c", client, "C-b")
    server.tmux("send-keys", "-K", "-c", client, "a")
    wait_for(lambda: called.exists() and f"lead|inbox|--client|{client}|--folder|.|" in called.read_text(), what="the pop-up of the key")


# ---- TST-C ----

def test_a_setting_below_the_block_wins(server):
    (server.home / ".tmux.conf").write_text(
        BLOCK + "set -g mouse off\nset -g status-right mine\nset -g default-terminal xterm\n"
    )
    server.start()
    for name, value in {"mouse": "off", "status-right": "mine", "default-terminal": "xterm"}.items():
        assert server.tmux("show", "-gv", name) == value


# ---- TST-D ----

def test_the_bar_saves_once_also_beside_another_server(server):
    server.install_plugins()
    # This is the server that keeps tmux-continuum from adding its call.
    other = server.other("claude-swarm-1")
    other.start()
    other.attach()
    server.start()
    assert save_calls(server) == 1
    server.tmux("source-file", str(server.home / ".tmux.conf"))
    assert save_calls(server) == 1

    # The restore script holds the first save for a minute; do not wait for it.
    for each in (other, server):
        each.tmux("set", "-g", "@continuum-save-last-timestamp", "0")
        each.tmux("set", "-g", "status-interval", "1")
    time.sleep(3)
    assert saves(server) == []  # the other server has a client and saves nothing
    server.attach()
    wait_for(lambda: saves(server), what="the save")
    text = wait_for(lambda: saves(server)[0].read_text(), what="the text of the save")
    assert "\tmain\t" in text


def test_without_the_plugins_and_claude_tmux_there_is_no_message(server):
    server.start()
    assert_no_message(server)
    assert server.run("source-file", str(server.home / ".tmux.conf")).stderr == ""


def popup_command(server) -> str:
    """The shell command of the pop-up, as tmux gives it to the shell."""
    keys = server.tmux("list-keys", "-T", "prefix", "C-c")
    quoted = keys[keys.index('"sh -c'):]
    (server.root / "popup.conf").write_text(f"set -g @popup {quoted}\n")
    server.tmux("source-file", str(server.root / "popup.conf"))
    return server.tmux("show", "-gv", "@popup")


def run_popup(server) -> str:
    (server.home / "out").unlink(missing_ok=True)
    command = popup_command(server)
    server.tmux("new-window", "-d", f"({command}) > out < /dev/null; mv out done")
    return wait_for(
        lambda: (server.home / "done").exists() and (server.home / "done").read_text(),
        what="the pop-up",
    )


def test_the_popup_says_how_to_install_claude_tmux(server):
    server.env["PATH"] = os.pathsep.join(
        folder for folder in server.env["PATH"].split(os.pathsep) if not Path(folder, "claude-tmux").exists()
    )
    server.start()
    assert "cargo install claude-tmux --locked" in run_popup(server)


def test_the_popup_opens_claude_tmux(server):
    put_program(server, "claude-tmux", "echo it runs")
    server.start()
    assert run_popup(server) == "it runs\n"


# ---- DSGN-F: the two hooks ----

def test_the_hooks_call_coworker_and_only_when_it_is_there(server):
    server.start()
    save, restore = (
        server.tmux("show", "-gv", f"@resurrect-hook-{name}") for name in ("post-save-all", "post-restore-all")
    )
    server.tmux("run-shell", f"{save} && {restore}")  # no program: no error

    program = server.home / ".ww" / "bin" / "ww"
    program.parent.mkdir()
    program.write_text('#!/bin/sh\necho "$@" >> ~/called\necho text\n')
    program.chmod(0o755)
    result = server.run("run-shell", f"{save}; {restore}")
    assert (result.returncode, result.stdout) == (0, "")
    called = server.home / "called"
    wait_for(lambda: called.read_text() == "tmux note\ntmux resume\n", what="both calls")
