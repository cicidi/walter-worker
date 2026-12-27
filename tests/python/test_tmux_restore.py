"""Restoring the sessions when the tmux server starts (tmux DSGN-E, TST-E)."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

import pytest
from tmux_server import tmux_server, wait_for

from coworker import places, tmux_block
from coworker.tmux_block import BLOCK, SHIPPED

RESTORED = 4  # seconds in which a restore that should not happen would be seen


@pytest.fixture
def server():
    with tmux_server() as server:
        server.install_plugins()
        shutil.copytree(SHIPPED, server.make_folder() / "tmux", dirs_exist_ok=True)
        (server.home / ".tmux.conf").write_text(BLOCK)
        # counts the restores, and says when one is finished
        program = server.home / ".ww" / "bin" / "ww"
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
    """The hook that counts runs shortly before the restore script is finished:
    what the script does last, closing its placeholders, has to be waited for."""
    wait_for(lambda: restores(server), timeout=30, what="the restore")


def wait_for_panes(server, expected) -> None:
    """Until the server has these panes and no other."""
    expected = {(s, str(w), str(p), str(f)) for s, w, p, f in expected}
    try:
        wait_for(lambda: panes(server) == expected, timeout=30)
    except AssertionError:
        assert panes(server) == expected  # shows the difference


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
    wait_for_panes(server, [*saved, ("main", 0, 0, server.home)])

    server.tmux("source-file", str(server.home / ".tmux.conf"))
    time.sleep(RESTORED)
    assert restores(server) == 1


def test_what_is_saved_comes_back_after_a_restart(server):
    """With a save that tmux-resurrect wrote, not one of this test."""
    server.start("alpha", folder_of(server, "work"))
    server.tmux("new-window", "-d", "-t", "=alpha:4", "-c", str(folder_of(server, "work/four")))
    expected = {("alpha", "0", "0", str(server.home / "work")), ("alpha", "4", "0", str(server.home / "work/four"))}
    wait_for_panes(server, expected)
    server.tmux("run-shell", f"{server.tmux('show', '-gv', '@resurrect-save-script-path')} quiet")
    server.kill()

    server.start("other")
    wait_for_restore(server)
    wait_for_panes(server, {*expected, ("other", "0", "0", str(server.home))})


def test_an_old_server_restores_nothing(server):
    write_save(server, "20260101T000000", [("alpha", 0, 0, server.home)])
    (server.home / ".tmux.conf").write_text("")
    server.start()
    time.sleep(11)
    server.tmux("source-file", str(server.home / ".ww/tmux/tmux.conf"))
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
    wait_for_panes(server, [*saved, ("main", 0, 0, server.home)])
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


def test_the_users_folder_of_the_saves_is_followed(server):
    (server.home / ".tmux.conf").write_text(BLOCK + "set -g @resurrect-dir '~/my-saves'\n")
    write_save(server, "20260101T000000", [("wrong", 0, 0, server.home)])
    saved = [("alpha", 0, 0, folder_of(server, "a"))]
    write_save(server, "20260101T000000", saved, folder="my-saves")
    server.start()
    wait_for_restore(server)
    wait_for_panes(server, [*saved, ("main", 0, 0, server.home)])


def test_without_a_save_nothing_happens(server):
    server.start()
    time.sleep(RESTORED)
    assert restores(server) == 0
    assert server.tmux("list-sessions", "-F", "#{session_name}") == "main"


def test_the_restore_does_not_wait_for_resume(server):
    write_save(server, "20260101T000000", [("alpha", 0, 0, server.home)])
    (server.home / ".ww" / "bin" / "ww").write_text(
        '#!/bin/sh\n[ "$2" = resume ] || exit 0\necho x >> ~/restores\nsleep 5\necho x > ~/resumed\n'
    )
    (server.home / ".tmux.conf").write_text("")
    server.start()
    server.tmux("set", "-g", "@restored-on-start", "1")  # only the restore below
    server.tmux("source-file", str(server.home / ".ww/tmux/tmux.conf"))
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
    wait_for(lambda: programs(server) == expected, timeout=30, what=f"{expected}")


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
    wait_for(lambda: programs(server) == expected, timeout=30, what=f"{expected}")
    # The placeholder is gone, so the active window was selected before.
    assert server.tmux("display", "-p", "-t", "=walter-worker:", "#{window_index}") == "3"


def open_a_terminal_during_the_restore(server) -> None:
    """Around restore.sh: walter-worker-ui appears after the check of the script
    and before walter-worker is made. After the first pass a window is opened,
    and a save of this moment takes the place of the last one."""
    script = server.home / ".ww/tmux/plugins/tmux-resurrect/scripts/restore.sh"
    script.rename(script.with_name("real.sh"))
    script.write_text("""#!/usr/bin/env bash
echo x >> ~/passes
[ "$(wc -l < ~/passes)" -gt 1 ] || tmux new-session -d -s walter-worker-ui
"$(dirname "$0")/real.sh"
if [ "$(wc -l < ~/passes)" -eq 1 ]; then
  tmux new-window -d -t =alpha:9
  ln -sfn meanwhile.txt ~/.tmux/resurrect/last
fi
""")
    script.chmod(0o755)


def passes(server) -> int:
    return (server.home / "passes").read_text().count("x")


@pytest.mark.parametrize("attached", [False, True])
def test_a_session_missed_during_the_restore_comes_in_a_second_pass(server, attached):
    open_a_terminal_during_the_restore(server)
    (server.home / "text").write_text("line\n" * 500)
    saved = [(name, window, 0, server.home) for name in ("alpha", "walter-worker") for window in (0, 2, 4)]
    good = write_save(server, "20260101T000000", saved, command="less text", active=2)
    (good.parent / "meanwhile.txt").write_text("pane\twrong\t0\t1\t:*\t0\tt\t:/\t1\tsh\t:\n")
    server.start()
    if attached:
        server.attach()

    def there():
        # Not walter-worker-ui: the first pass took it for walter-worker and
        # made the windows 2 and 4 in it.
        return [line for line in programs(server) if line.startswith(("alpha:", "walter-worker:", "wrong:"))]

    expected = [
        "alpha:0.0 less", "alpha:2.0 less", "alpha:4.0 less", "alpha:9.0 sh",
        "walter-worker:0.0 less", "walter-worker:2.0 less", "walter-worker:4.0 less",
    ]
    wait_for(lambda: there() == expected, timeout=30, what=f"{expected}")
    assert server.tmux("display", "-p", "-t", "=walter-worker:", "#{window_index}") == "2"
    assert os.readlink(good.parent / "last") == good.name
    assert passes(server) == 2


def test_no_window_lands_in_the_session_a_terminal_opens(server):
    """As the test before, with two panes open at the check and both names in the save."""
    (server.home / ".tmux.conf").write_text(BLOCK + "new-session -d -s second\n")
    open_a_terminal_during_the_restore(server)
    (server.home / "text").write_text("line\n" * 500)
    places = [("alpha", 0), ("walter-worker", 0), ("walter-worker", 2), ("walter-worker", 4), ("walter-worker-ui", 1)]
    write_save(server, "20260101T000000", [(*place, 0, server.home) for place in places], command="less text", active=2)
    server.start()
    expected = [
        "alpha:0.0 less", "alpha:9.0 sh", "main:0.0 sh", "second:0.0 sh",
        "walter-worker:0.0 less", "walter-worker:2.0 less", "walter-worker:4.0 less",
        "walter-worker-ui:0.0 sh", "walter-worker-ui:1.0 less",
    ]
    wait_for(lambda: programs(server) == expected, timeout=30, what=f"{expected}")
    assert server.tmux("display", "-p", "-t", "=walter-worker:", "#{window_index}") == "2"
    assert passes(server) == 1


def test_two_names_of_the_save_come_back_beside_open_panes(server):
    (server.home / ".tmux.conf").write_text(BLOCK + "new-session -d -s second\n")
    (server.home / "text").write_text("line\n" * 500)
    saved = [(name, window, 0, server.home) for name in ("walter-worker", "walter-worker-ui") for window in (0, 1)]
    write_save(server, "20260101T000000", saved, command="less text", active=1)
    server.start()
    expected = ["main:0.0 sh", "second:0.0 sh", *(f"{name}:{window}.0 less" for name, window, _, _ in saved)]
    wait_for(lambda: programs(server) == expected, timeout=30, what=f"{expected}")
    assert server.tmux("display", "-p", "-t", "=walter-worker:", "#{window_index}") == "1"


def test_two_passes_type_each_resume_command_once(server):
    """With the real `ww tmux resume`; only Claude Code is a stand-in."""
    open_a_terminal_during_the_restore(server)
    ids = {name: f"{n}aaaaaaa-1111-4222-8333-444444444444" for n, name in enumerate(("alpha", "walter-worker"))}
    save = write_save(server, "20260101T000000", [(name, 0, 0, server.home) for name in ids])
    notes = folder_of(server, ".ww/tmux/claude")
    (notes / f"{save.stem}.json").write_text(json.dumps([
        {"tmux": name, "window": 0, "pane": 0, "session": sid, "cwd": str(server.home)} for name, sid in ids.items()
    ]))
    (server.home / ".ww/bin/ww").write_text(
        f"""#!/bin/sh
{sys.executable} -c 'from coworker.cli import main; main()' "$@" && echo x >> ~/restores
"""
    )
    claude = server.root / "bin" / "claude"
    claude.parent.mkdir()
    claude.write_text("#!/bin/sh\necho '[]'\n")
    claude.chmod(0o755)
    server.env["PATH"] = f"{claude.parent}{os.pathsep}{server.env['PATH']}"
    server.start()

    wait_for(lambda: restores(server) == 2, timeout=60, what="the end of both calls of resume")
    assert passes(server) == 2
    for name, sid in ids.items():
        screen = server.tmux("capture-pane", "-p", "-J", "-t", f"={name}:0.0")
        assert screen.count(f"claude --resume {sid}") == 1, screen


# ---- walter-worker TST-AB: the shipped file writes one name, and finds everything where the other one counts ----

@pytest.mark.parametrize("machine", ["only the old folder", "moved", "new"])
def test_the_shipped_file_finds_its_scripts_and_plugins_in_either_folder(machine, monkeypatch):
    with tmux_server() as server:
        monkeypatch.setenv("HOME", str(server.home))
        ours = server.home / (places.OLD_FOLDER if machine == "only the old folder" else places.FOLDER)
        if machine != "new":
            ours.mkdir()
        if machine == "moved":
            (ours / places.MARKER).touch()
            (server.home / places.OLD_FOLDER).symlink_to(places.FOLDER)
        # What setup does, with the plugins copied instead of fetched.
        server.install_plugins()
        tmux_block.copy_shipped(server.home)
        tmux_block.make_private(server.home)
        tmux_block.put_block(server.home)
        assert places.folder() == ours and (ours / "tmux/plugins/tmux-resurrect").is_dir()
        places.mkdir(ours / "bin")
        (ours / "bin" / "ww").write_text('#!/bin/sh\necho "$2" >> ~/called\n')
        (ours / "bin" / "ww").chmod(0o755)

        # restore_on_start.sh, tmux-resurrect and the call after a restore
        write_save(server, "20260101T000000", [("alpha", 0, 0, server.home)], folder=".local/share/tmux/resurrect")
        server.start()
        wait_for(lambda: (server.home / "called").exists(), timeout=30, what="the restore")
        assert (server.home / "called").read_text() == "resume\n"
        wait_for_panes(server, [("alpha", 0, 0, server.home), ("main", 0, 0, server.home)])
        # the keys, and the call after a save
        assert "tmux-resurrect" in server.tmux("list-keys", "-T", "prefix", "C-s")
        server.tmux("run-shell", f"{server.tmux('show', '-gv', '@resurrect-save-script-path')} quiet")
        wait_for(lambda: "note" in (server.home / "called").read_text(), what="the note")
        # tmux-continuum: one call in the status bar, of a script that is there
        script = Path(re.search(r"#\((\S+continuum_save\.sh)\)", server.tmux("show", "-gv", "status-right"))[1])
        assert os.access(server.tmux("display-message", "-p", str(script)).replace("$HOME", str(server.home)), os.X_OK)
