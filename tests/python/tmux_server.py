"""A tmux server of the test's own, away from the one of the person who runs it.

    from tmux_server import tmux_server

    @pytest.fixture
    def server():
        with tmux_server() as server:
            yield server

    def test_it(server):
        (server.home / ".tmux.conf").write_text("set -g mouse on\\n")
        server.start()
        assert server.tmux("show", "-gv", "mouse") == "on"

HOME and TMUX_TMPDIR are temporary folders. Code under test that calls a bare
`tmux` reaches this server when it runs with `server.env`, and only then.
"""
from __future__ import annotations

import fcntl
import os
import pty
import shutil
import struct
import subprocess
import tempfile
import termios
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

from coworker import places

PLUGINS_VARIABLE = "WW_TEST_TMUX_PLUGINS"
# A run that has to test tmux (CI's job `test`) must not pass by skipping.
REQUIRED = places.env("WW_TMUX_TESTS") == "required"
DROPPED = (
    "TMUX", "TMUX_PANE", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "ENV", "BASH_ENV",
    # tmux-continuum runs `systemctl --user disable tmux.service` when it is loaded.
    "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
)


def _skip(reason: str) -> None:
    if REQUIRED:
        pytest.fail(reason)
    pytest.skip(reason)


def wait_for(condition, timeout: float = 10, what: str = "the condition"):
    """Call condition() until it gives something true, and return that."""
    end = time.monotonic() + timeout
    while True:
        result = condition()
        if result:
            return result
        if time.monotonic() > end:
            raise AssertionError(f"waited {timeout} seconds for {what}")
        time.sleep(0.05)


class TmuxServer:
    """One server. `root` holds its HOME and its socket."""

    def __init__(self, root: Path, name: str = "default"):
        self.root = root
        self.name = name
        self.home = root / "home"
        self.home.mkdir(exist_ok=True)
        folder = root / f"tmux-{os.getuid()}"
        folder.mkdir(mode=0o700, exist_ok=True)
        self.socket = folder / name
        self.env = {k: v for k, v in os.environ.items() if k not in DROPPED}
        self.env.update(
            HOME=str(self.home), TMUX_TMPDIR=str(root), SHELL="/bin/sh", TERM="xterm-256color"
        )
        self._others: list[TmuxServer] = []
        self._clients: list[subprocess.Popen] = []

    def command(self, *args: str) -> list[str]:
        # The socket is always named by its path. With TMUX_TMPDIR alone tmux
        # falls back to /tmp, the real server, when the folder is gone.
        return ["tmux", "-u", "-S", str(self.socket), *args]

    def run(self, *args: str) -> subprocess.CompletedProcess:
        """A tmux command, with its status, stdout and stderr."""
        return subprocess.run(
            self.command(*args), check=False, env=self.env, cwd=self.home,
            capture_output=True, text=True, timeout=30,
        )

    def tmux(self, *args: str) -> str:
        """The output of a tmux command that has to succeed."""
        result = self.run(*args)
        assert result.returncode == 0, f"tmux {' '.join(args)}: {result.stderr}"
        return result.stdout.rstrip("\n")

    def start(self, session: str = "main", folder: Path | None = None) -> None:
        """Start the server, which reads ~/.tmux.conf, with one session."""
        self.tmux(
            "new-session", "-d", "-s", session, "-c", str(folder or self.home), "-x", "200", "-y", "50"
        )

    def attach(self, session: str = "main") -> subprocess.Popen:
        """A terminal attached to the session. Only then tmux draws the status bar."""
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))
        client = subprocess.Popen(
            self.command("attach", "-t", f"={session}"), env=self.env, cwd=self.home,
            stdin=slave, stdout=slave, stderr=slave, start_new_session=True,
        )
        os.close(slave)
        threading.Thread(target=_drain, args=(master,), daemon=True).start()
        self._clients.append(client)
        wait_for(lambda: self.tmux("list-clients", "-t", f"={session}"), what="the client")
        return client

    def other(self, name: str) -> TmuxServer:
        """A second server with the same HOME and another name."""
        server = TmuxServer(self.root, name)
        self._others.append(server)
        return server

    def kill(self) -> None:
        """Stop this server and wait until it is gone, so that it can start again."""
        pid = self.run("display-message", "-p", "#{pid}").stdout.strip()
        if pid:
            self.run("kill-server")
            wait_for(lambda: not _runs(int(pid)), what="the end of the server")
        for client in self._clients:
            client.wait(timeout=10)
        self._clients.clear()

    def kill_all(self) -> None:
        for server in (*self._others, self):
            server.kill()
        # A restore that is still at work would start a new server on this socket.
        # Its programs name the folder of this test, and no other program does.
        wait_for(self._no_program_left, what="the end of the programs of this test")

    def _no_program_left(self) -> bool:
        return subprocess.run(["pkill", "-KILL", "-f", str(self.root)], check=False).returncode == 1

    def make_folder(self) -> Path:
        """Our folder in this server's home, as a new machine has it: ~/.ww, and the old name as a link to it.

        One that the test made before stays."""
        with patch.dict(os.environ, HOME=str(self.home)):
            return places.make_folder()

    def install_plugins(self) -> Path:
        """Put tmux-resurrect and tmux-continuum where setup puts them, or skip."""
        source = places.env(PLUGINS_VARIABLE)
        if not source:
            _skip(f"{PLUGINS_VARIABLE} names no folder with the tmux plugins")
        target = self.make_folder() / "tmux" / "plugins"
        for plugin in ("tmux-resurrect", "tmux-continuum"):
            shutil.copytree(
                Path(source) / plugin, target / plugin, symlinks=True,
                ignore=shutil.ignore_patterns(".git", "video"),
            )
        return target


def _drain(master: int) -> None:
    try:
        while os.read(master, 65536):
            pass
    except OSError:
        pass
    finally:
        os.close(master)


def _runs(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@contextmanager
def tmux_server():
    """A server that is not started yet; it and its folder are gone at the end."""
    if not shutil.which("tmux"):
        _skip("tmux is not installed")
    # /tmp, because macOS allows about 104 characters for the path of a socket.
    # Resolved, because there /tmp is a link and tmux reports the real folder.
    root = Path(tempfile.mkdtemp(prefix="ww-tmux-", dir="/tmp")).resolve()
    server = TmuxServer(root)
    try:
        yield server
    finally:
        try:
            server.kill_all()
        finally:
            shutil.rmtree(root, ignore_errors=True)
