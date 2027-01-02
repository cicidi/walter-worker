"""`ww tmux open` (tmux TST-F), against a tmux server of the test's own."""
from __future__ import annotations

import os
import pty
import shlex
import subprocess
import sys
from pathlib import Path

import click
import pytest
from click.testing import CliRunner
from tmux_server import tmux_server, wait_for

from ww import cli_tmux

SOURCE = Path(cli_tmux.__file__).parent.parent
PROGRAM = ("import click; from ww.cli_tmux import register_tmux; "
           "main = click.Group(); register_tmux(main); main()")


@pytest.fixture
def server():
    with tmux_server() as server:
        yield server


@pytest.fixture
def entered(server, monkeypatch):
    """The code under test sees only the test's server. What it would become at the end is kept, not run."""
    ran = []
    monkeypatch.setattr("os.execvp", lambda program, argv: ran.append(argv))
    monkeypatch.setenv("TMUX", f"{server.socket},1,0")
    monkeypatch.setenv("HOME", str(server.home))
    return ran


def _checkout(server, name, parent="work"):
    at = server.root / parent / name
    (at / ".git").mkdir(parents=True)
    (at / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    return at


def _open(*args):
    main = click.Group()
    cli_tmux.register_tmux(main)
    return CliRunner().invoke(main, ["tmux", "open", *map(str, args)])


def _sessions(server):
    return dict(line.split("\t") for line in server.tmux(
        "list-sessions", "-F", "#{session_name}\t#{session_path}").splitlines())


def test_the_session_has_the_name_and_the_folder_of_the_checkout(server, entered):
    at = _checkout(server, "search")
    out = _open(at)
    assert out.exit_code == 0, out.output
    assert _sessions(server) == {"search": str(at)}
    assert entered == [["tmux", "switch-client", "-t", "=search:"]]


def test_a_folder_inside_counts_as_the_checkout_and_the_current_folder_is_the_default(server, entered, monkeypatch):
    at = _checkout(server, "search")
    (at / "src" / "deep").mkdir(parents=True)
    monkeypatch.chdir(at / "src" / "deep")
    assert _open().exit_code == 0
    assert _sessions(server) == {"search": str(at)}


def test_a_second_call_enters_the_session_also_with_a_dot_in_the_name(server, entered):
    at = _checkout(server, "site.v2:x")
    for _ in range(2):
        out = _open(at)
        assert out.exit_code == 0, out.output
    assert _sessions(server) == {"site_v2_x": str(at)}
    assert entered == [["tmux", "switch-client", "-t", "=site_v2_x:"]] * 2


def test_a_number_sign_in_the_name_is_no_format(server, entered):
    """tmux reads #P as the number of a pane: the session got another name, and a folder that does not exist."""
    at = _checkout(server, "C#Project")
    for _ in range(2):
        out = _open(at)
        assert out.exit_code == 0, out.output
    assert _sessions(server) == {"C#Project": str(at)}


def test_a_name_that_only_begins_the_same_is_another_session(server, entered):
    _open(_checkout(server, "walter-worker-ui"))
    _open(_checkout(server, "walter-worker"))
    assert set(_sessions(server)) == {"walter-worker", "walter-worker-ui"}


def test_a_session_of_that_name_in_another_folder_is_refused_with_a_hint(server, entered):
    _open(_checkout(server, "search"))
    entered.clear()
    other = _checkout(server, "search", parent="elsewhere")
    out = _open(other)
    assert out.exit_code == 1 and "--name" in out.output and not entered
    assert _open(other, "--name", "search.2").exit_code == 0
    assert _sessions(server)["search_2"] == str(other)


def test_a_session_whose_pane_went_into_the_checkout_is_the_checkouts(server, entered):
    at = _checkout(server, "search")
    server.start("search")
    server.tmux("send-keys", "-t", "=search:", f"cd {at}", "Enter")
    wait_for(lambda: server.tmux("display-message", "-p", "-t", "=search:", "#{pane_current_path}") == str(at))
    assert _open(at).exit_code == 0
    assert len(entered) == 1


def test_outside_tmux_it_attaches(server):
    at = _checkout(server, "search")
    master, slave = pty.openpty()
    client = subprocess.Popen([sys.executable, "-c", PROGRAM, "tmux", "open", str(at)], stdin=slave, stdout=slave,
                              stderr=slave, env={**server.env, "PYTHONPATH": str(SOURCE)}, start_new_session=True)
    os.close(slave)
    try:
        wait_for(lambda: server.run("list-clients", "-F", "#{client_session}").stdout.strip() == "search")
    finally:
        server.kill()
        os.close(master)
        client.wait(timeout=10)


def test_inside_tmux_the_client_switches(server):
    at = _checkout(server, "search")
    server.start()
    server.attach()
    line = shlex.join(["env", f"PYTHONPATH={SOURCE}", sys.executable, "-c", PROGRAM, "tmux", "open", str(at)])
    server.tmux("send-keys", "-t", "=main:", line, "Enter")
    wait_for(lambda: server.tmux("list-clients", "-F", "#{client_session}") == "search")
