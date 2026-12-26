"""Restoring the sessions when the tmux server starts (tmux DSGN-E, TST-E)."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

import pytest
from tmux_server import tmux_server, wait_for

SHIPPED = Path(__file__).parents[2] / "src" / "coworker" / "tmux"
BLOCK = "source-file -q ~/.coworker/tmux/tmux.conf\n"
RESTORED = 4  # seconds in which a restore that should not happen would be seen


@pytest.fixture
def server():
    with tmux_server() as server:
        server.install_plugins()
        shutil.copytree(SHIPPED, server.home / ".coworker" / "tmux", dirs_exist_ok=True)
        (server.home / ".tmux.conf").write_text(BLOCK)
        # counts the restores, and says when one is finished
        program = server.home / ".coworker" / "bin" / "coworker"
        program.parent.mkdir()
        program.write_text('#!/bin/sh\n[ "$2" != resume ] || echo x >> ~/restores\n')
        program.chmod(0o755)
        yield server


def folder_of(server, name: str) -> Path:
    path = server.home / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_save(server, stamp: str, panes, folder: str = ".tmux/resurrect", command="", active=None) -> Path:
    """A save as tmux-resurrect writes it, and `last` pointing at it.

    `panes` holds (session, window, pane, folder of the pane). `command` runs in
    each pane, and `active` is the number of the active window."""
    path = folder_of(server, folder) / f"tmux_resurrect_{stamp}.txt"
    lines = []
    for session, window, pane, where in panes:
        where = str(where).replace(" ", "\\ ", 1)
        here = int(active in (None, window))
        lines.append(f"pane\t{session}\t{window}\t{here}\t:\t{pane}\ttitle\t:{where}\t1\tsh\t:{command}")
    path.write_text("\n".join(lines) + "\n")
    last = path.parent / "last"
    last.unlink(missing_ok=True)
    last.symlink_to(path.name)
    return path


def restores(server) -> int:
    try:
        return len((server.home / "restores").read_text().split())
    except FileNotFoundError:
        return 0


def panes(server) -> set[tuple[str, str, str, str]]:
    text = server.tmux(
        "list-panes", "-a", "-F", "#{session_name}\t#{window_index}\t#{pane_index}\t#{pane_current_path}"
    )
    return {tuple(line.split("\t")) for line in text.splitlines()}


def wait_for_restore(server) -> None:
    wait_for(lambda: restores(server), timeout=20, what="the restore")


def wait_for_panes(server, expected) -> None:
    """A pane shows its folder only when its shell runs."""
    expected = {(s, str(w), str(p), str(f)) for s, w, p, f in expected}
    try:
        wait_for(lambda: panes(server) >= expected, timeout=5)
    except AssertionError:
        assert panes(server) >= expected


def test_a_fresh_server_restores_the_last_save_once(server):
    saved = [
        ("alpha", 0, 0, folder_of(server, "a")),
        ("alpha", 0, 1, folder_of(server, "a/b c")),
        ("alpha", 3, 0, folder_of(server, "a3")),
        ("beta", 2, 0, folder_of(server, "with space")),
    ]
    write_save(server, "20260101T000000", saved)
    server.start()
    assert server.tmux("show", "-gv", "@restored-on-start") == "1"
    wait_for_restore(server)
    wait_for_panes(server, saved)
    assert len([p for p in panes(server) if p[0] != "main"]) == len(saved)

    server.tmux("kill-session", "-t", "=beta")
    server.tmux("source-file", str(server.home / ".tmux.conf"))
    time.sleep(RESTORED)
    assert restores(server) == 1
    assert server.run("has-session", "-t", "=beta").returncode != 0


def test_what_is_saved_comes_back_after_a_restart(server):
    """With a save that tmux-resurrect wrote, not one of this test."""
    server.start("alpha", folder_of(server, "work"))
    server.tmux("new-window", "-d", "-t", "=alpha:4", "-c", str(folder_of(server, "work/four")))
    expected = {("alpha", "0", "0", str(server.home / "work")), ("alpha", "4", "0", str(server.home / "work/four"))}
    wait_for_panes(server, expected)
    time.sleep(2.5)  # the script of this first server finds no save and ends
    server.tmux("run-shell", f"{server.tmux('show', '-gv', '@resurrect-save-script-path')} quiet")
    server.kill()

    server.start("other")
    wait_for_restore(server)
    wait_for_panes(server, expected)


def test_an_old_server_restores_nothing(server):
    write_save(server, "20260101T000000", [("alpha", 0, 0, server.home)])
    (server.home / ".tmux.conf").write_text("")
    server.start()
    time.sleep(11)
    server.tmux("source-file", str(server.home / ".coworker/tmux/tmux.conf"))
    time.sleep(RESTORED)
    assert restores(server) == 0
    assert server.tmux("list-sessions", "-F", "#{session_name}") == "main"


def test_a_server_of_another_name_restores_nothing(server):
    write_save(server, "20260101T000000", [("alpha", 0, 0, server.home)])
    other = server.other("claude-swarm-1")
    other.start()
    time.sleep(RESTORED)
    assert restores(server) == 0
    assert other.tmux("list-sessions", "-F", "#{session_name}") == "main"


def test_a_save_made_meanwhile_does_not_take_the_place(server):
    saved = [("alpha", 0, 0, folder_of(server, "a"))]
    good = write_save(server, "20260101T000000", saved)
    server.start()
    write_save(server, "20260101T000100", [("main", 0, 0, server.home)])
    wait_for_restore(server)
    wait_for_panes(server, saved)
    assert os.readlink(good.parent / "last") == good.name


def test_a_session_whose_name_begins_another_comes_back(server):
    saved = [
        ("walter-worker", 0, 0, folder_of(server, "walter-worker")),
        ("walter-worker-ui", 0, 0, folder_of(server, "walter-worker-ui")),
    ]
    write_save(server, "20260101T000000", saved)
    server.start("walter-worker-ui", folder_of(server, "walter-worker-ui"))
    wait_for_restore(server)
    wait_for_panes(server, saved)
    assert len(panes(server)) == 2


def test_the_users_folder_of_the_saves_is_followed(server):
    (server.home / ".tmux.conf").write_text(BLOCK + "set -g @resurrect-dir '~/my-saves'\n")
    write_save(server, "20260101T000000", [("wrong", 0, 0, server.home)])
    saved = [("alpha", 0, 0, folder_of(server, "a"))]
    write_save(server, "20260101T000000", saved, folder="my-saves")
    server.start()
    wait_for_restore(server)
    wait_for_panes(server, saved)
    assert server.run("has-session", "-t", "=wrong").returncode != 0


def test_without_a_save_nothing_happens(server):
    server.start()
    time.sleep(RESTORED)
    assert restores(server) == 0
    assert server.tmux("list-sessions", "-F", "#{session_name}") == "main"


def test_the_restore_does_not_wait_for_resume(server):
    write_save(server, "20260101T000000", [("alpha", 0, 0, server.home)])
    (server.home / ".coworker" / "bin" / "coworker").write_text(
        '#!/bin/sh\n[ "$2" = resume ] || exit 0\necho x >> ~/restores\nsleep 5\necho x > ~/resumed\n'
    )
    (server.home / ".tmux.conf").write_text("")
    server.start()
    server.tmux("set", "-g", "@restored-on-start", "1")  # only the restore below
    server.tmux("source-file", str(server.home / ".coworker/tmux/tmux.conf"))
    server.tmux("run-shell", server.tmux("show", "-gv", "@resurrect-restore-script-path"))
    wait_for_restore(server)
    assert not (server.home / "resumed").exists()
    wait_for(lambda: (server.home / "resumed").exists(), what="the end of resume")


def programs(server) -> list[str]:
    return server.tmux(
        "list-panes", "-a", "-F", "#{session_name}:#{window_index}.#{pane_index} #{pane_current_command}"
    ).splitlines()


def test_a_plain_tmux_is_replaced_and_the_programs_run_again(server):
    """Also when the save holds two sessions of which one name begins the other."""
    (server.home / "text").write_text("line\n" * 500)
    names = ("alpha", "walter-worker", "walter-worker-ui")
    saved = [(name, window, 0, server.home) for name in names for window in (0, 1)]
    write_save(server, "20260101T000000", saved, command="less text")
    server.start("0")
    server.attach("0")
    expected = [f"{name}:{window}.0 less" for name in names for window in (0, 1)]
    wait_for(lambda: programs(server) == expected, timeout=20, what=f"{expected}")


@pytest.mark.parametrize("base", ["0", "1"])
@pytest.mark.parametrize("attached", [False, True])
def test_a_shadowed_session_comes_back_whole(server, base, attached):
    """Its programs run, its active window is active, and nothing else is in it."""
    (server.home / ".tmux.conf").write_text(BLOCK + f"set -g base-index {base}\n")
    (server.home / "text").write_text("line\n" * 500)
    saved = [("walter-worker", w, p, server.home) for w, p in ((1, 0), (3, 0), (3, 1), (5, 0))]
    write_save(server, "20260101T000000", saved, command="less text", active=3)
    server.start("walter-worker-ui")
    if attached:
        server.attach("walter-worker-ui")
    expected = [f"walter-worker:{w}.{p} less" for _, w, p, _ in saved] + [f"walter-worker-ui:{base}.0 sh"]
    wait_for(lambda: programs(server) == expected, timeout=20, what=f"{expected}")
    assert server.tmux("display", "-p", "-t", "=walter-worker:", "#{window_index}") == "3"
