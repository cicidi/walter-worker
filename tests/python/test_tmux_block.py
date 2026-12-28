"""walter-worker's block in ~/.tmux.conf (install-and-uninstall TST-BB, BC, BD).

fixtures/tmux_by_hand.conf is a configuration as it was put together by hand
before walter-worker shipped one, with the home folder written as $HOME.
"""
import json
import shutil
import stat
from pathlib import Path

import pytest
from tmux_server import tmux_server

from ww import backup, places, setup_steps, tmux_block
from ww.tmux_block import BLOCK, END, START

BY_HAND = (Path(__file__).parent / "fixtures" / "tmux_by_hand.conf").read_bytes()
MINE = b"# m\xff\xe9 own\r\nset -g base-index 1\n\n\x0cset -g history-limit 9000"      # no UTF-8, no last newline


@pytest.fixture
def home(tmp_path, monkeypatch):
    return use(tmp_path / "home", monkeypatch)


def use(home, monkeypatch):
    home.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    for name in ("CLAUDE_CONFIG_DIR", "XDG_DATA_HOME", "TMUX"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(backup, "BACKUP_ROOT", home / ".ww" / "backups")
    monkeypatch.setattr(tmux_block, "server_runs", lambda: False)
    monkeypatch.setattr(setup_steps, "tmux_service_notes", lambda home: [])     # it would ask the real systemctl
    return home


def setup(home, answer=False):
    """The configuration step, with this answer to its question."""
    step = setup_steps.configuration_step(home)
    assert not step.failed, step.says
    if step.act:
        assert step.act(lambda question: answer)
    return step


def remove(home):
    for step in setup_steps.remove_steps(home):
        assert step.act(lambda question: False), step.name


# ── TST-BB: the block goes in ───────────────────────────────────────────────

def test_the_block_goes_to_the_top_and_the_rest_stays_byte_for_byte(home):
    conf = home / ".tmux.conf"
    conf.write_bytes(MINE)
    conf.chmod(0o640)
    setup(home)
    assert conf.read_bytes() == BLOCK.encode() + MINE
    assert stat.S_IMODE(conf.stat().st_mode) == 0o640
    before = conf.stat().st_mtime_ns
    assert setup(home).says.startswith("in place")
    assert conf.stat().st_mtime_ns == before
    for name in tmux_block.FILES:
        assert (home / ".ww/tmux" / name).read_bytes() == (tmux_block.SHIPPED / name).read_bytes()


def test_it_goes_into_a_new_file_when_there_is_none(home):
    setup(home)
    assert (home / ".tmux.conf").read_text() == BLOCK


def test_it_goes_into_the_file_a_link_points_to(home):
    real = home / "dotfiles" / "tmux.conf"
    real.parent.mkdir()
    real.write_bytes(MINE)
    (home / ".tmux.conf").symlink_to(real)
    setup(home)
    assert (home / ".tmux.conf").is_symlink() and real.read_bytes() == BLOCK.encode() + MINE
    remove(home)
    assert (home / ".tmux.conf").is_symlink() and real.read_bytes() == MINE


def test_it_goes_into_the_config_folder_when_only_that_file_is_there(home):
    conf = home / ".config" / "tmux" / "tmux.conf"
    conf.parent.mkdir(parents=True)
    conf.write_bytes(MINE)
    setup(home)
    assert conf.read_bytes() == BLOCK.encode() + MINE and not (home / ".tmux.conf").exists()
    (home / ".tmux.conf").write_text("set -g mouse off\n")      # made later: the block stays one
    assert setup(home).says.startswith("in place")


def test_a_block_that_is_there_is_brought_up_to_date_where_it_stands(home):
    conf = home / ".tmux.conf"
    conf.write_text(f"set -g @resurrect-save 'S'\n{START}\nsource-file ~/old.conf\n{END}\nset -g base-index 1\n")
    step = setup(home)
    assert conf.read_text() == f"set -g @resurrect-save 'S'\n{BLOCK}set -g base-index 1\n"
    assert not any("@resurrect-save" in note for note in step.notes)


def test_half_a_block_is_left_for_the_user(home):
    (home / ".tmux.conf").write_text(f"{START}\nset -g base-index 1\n")
    step = setup_steps.configuration_step(home)
    assert step.failed and "only a part" in step.says


def test_an_option_that_comes_too_late_is_named(home):
    (home / ".tmux.conf").write_text("set -g @resurrect-save 'S'\n")
    assert any("Move it above the block" in note for note in setup(home).notes)


def test_restore_brings_the_old_file_back(home, monkeypatch):
    (home / "setup").mkdir()        # as in walter-worker's own checkout
    monkeypatch.chdir(home)
    conf = home / ".tmux.conf"
    conf.write_bytes(BY_HAND)
    setup(home, answer=True)
    backup.restore("setup")
    assert conf.read_bytes() == BY_HAND


@pytest.mark.parametrize("old", [True, False])
def test_the_saves_are_for_the_user_only(home, old):
    saves = home / (".tmux/resurrect" if old else ".local/share/tmux/resurrect")
    if old:
        saves.mkdir(parents=True, mode=0o755)
    step = setup(home)
    assert any(str(saves) in note and "command line of every pane" in note for note in step.notes)
    for path in (saves, home / ".ww/tmux/claude"):
        assert stat.S_IMODE(path.stat().st_mode) == 0o700
    assert stat.S_IMODE(tmux_block.kept_path(home).stat().st_mode) == 0o600


# ── TST-BC: the lines the shipped file replaces ─────────────────────────────

def test_the_lines_of_the_setup_by_hand_are_found(home):
    conf = home / ".tmux.conf"
    conf.write_bytes(BY_HAND)
    step = setup(home, answer=False)
    assert conf.read_bytes() == BLOCK.encode() + BY_HAND
    notes = "\n".join(step.notes)
    for part in ("continuum_save.sh", "replaced by: status-right", "restore_on_start.sh", "resurrect.tmux",
                 "continuum.tmux", "@continuum-restore 'off'", "set -g mouse on"):
        assert part in notes

    assert setup(home, answer=True).choice
    assert [line for line in conf.read_text().removeprefix(BLOCK).splitlines() if line] == [
        "# 让 tmux 内的程序知道支持真彩色",
        'bind-key C-c display-popup -E -w 80 -h 30 "~/.cargo/bin/claude-tmux"']
    assert setup(home).says.startswith("in place") and not setup(home).choice


def test_a_second_restore_by_continuum_is_found():
    found = tmux_block.same_lines(["set -g @continuum-restore 'on'\n"])
    assert [f.replaced_by for f in found] == ["restore_on_start.sh, which restores once"]


@pytest.mark.parametrize("text", [
    "set -g mouse off\nset -g mouse on\n",                      # without the second line the first would win
    "set -g mouse off\n",
    "set mouse on\n",                                           # not global
    "set -g status-right '#H'\n",
    "set -g status-style bg=#000000\n",
    "if-shell true { \n set -g mouse on\n}\n",
    "%if 1\nset -g mouse on\n%endif\n",
    "set -g mouse on ; set -g base-index 1\n",
    "bind x {\n run-shell ~/.tmux/scripts/restore_on_start.sh\n}\n",
    "set -g mouse on\nset -g @x 'not closed\n",
    "# set -g mouse on\n"])
def test_lines_of_the_users_own_stay(text):
    assert tmux_block.same_lines(tmux_block._lines(text)) == []


def test_a_comment_goes_only_when_all_the_lines_below_it_go():
    text = "# gone\nset -g mouse on   # why\nset-option -g \\\n  status on\n\n# stays\nset -g mouse on\nset -g base-index 1\n"
    assert [(f.first, f.last) for f in tmux_block.same_lines(tmux_block._lines(text))] == [(0, 0), (1, 1), (2, 3), (6, 6)]


# ── TST-BD: --remove ────────────────────────────────────────────────────────

@pytest.mark.parametrize("answer", [False, True])
@pytest.mark.parametrize("text", [BY_HAND, MINE, b"", b"set -g mouse on", b"set -g mouse on\nset -g base-index 1"])
def test_remove_gives_the_file_back_byte_for_byte(home, text, answer):
    conf = home / ".tmux.conf"
    conf.write_bytes(text)
    setup(home, answer)
    remove(home)
    assert conf.read_bytes() == text
    assert not tmux_block.folder(home).exists() and not tmux_block.setup_ran(home)
    assert setup_steps.remove_steps(home) == []


def test_a_file_setup_made_is_deleted_and_the_saves_and_notes_stay(home):
    setup(home)
    save, note = home / ".local/share/tmux/resurrect/s.txt", home / ".ww/tmux/claude/s.json"
    save.write_text("save")
    note.write_text("note")
    remove(home)
    assert not (home / ".tmux.conf").exists()
    assert save.exists() and [str(p.relative_to(home / ".ww/tmux")) for p in
                              (home / ".ww/tmux").rglob("*")] == ["claude", "claude/s.json"]


def test_lines_go_back_to_their_place_in_a_file_the_user_changed(home):
    conf = home / ".tmux.conf"
    conf.write_text("set -g base-index 1\nset -g mouse on\nset -g renumber-windows on\n\nset -g status on\nset -g @a 1\n")
    setup(home, answer=True)
    assert conf.read_text() == BLOCK + "set -g base-index 1\nset -g renumber-windows on\n\nset -g @a 1\n"
    # A new line above, the last neighbors gone, and a line taken out in a second run.
    conf.write_text(BLOCK + "set -g @new 1\nset -g base-index 1\nset -g renumber-windows on\nset -g set-clipboard on")
    setup(home, answer=True)
    remove(home)
    assert conf.read_text() == ("set -g @new 1\nset -g base-index 1\nset -g mouse on\nset -g renumber-windows on\n"
                                "set -g set-clipboard on\nset -g status on\n")


def test_what_was_taken_out_is_kept_readable(home):
    (home / ".tmux.conf").write_bytes(BY_HAND)
    setup(home, answer=True)
    lines = json.loads(tmux_block.kept_path(home).read_text())["lines"]
    assert "".join(line for line, _ in lines).encode() == BY_HAND


def test_lines_that_a_restore_brought_back_are_not_put_in_twice(home):
    conf = home / ".tmux.conf"
    conf.write_bytes(BY_HAND)
    for _ in range(2):
        setup(home, answer=True)
        conf.write_bytes(BY_HAND)       # what `ww restore setup` does
    remove(home)
    assert conf.read_bytes() == BY_HAND


def test_xdg_config_home_names_a_file_of_the_users(home, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "xdg"))
    conf = home / "xdg" / "tmux" / "tmux.conf"
    conf.parent.mkdir(parents=True)
    conf.write_text("set -g base-index 1\n")
    setup(home)
    assert conf.read_text() == BLOCK + "set -g base-index 1\n" and not (home / ".tmux.conf").exists()
    # cron, which runs `ww check`, does not know the variable
    monkeypatch.delenv("XDG_CONFIG_HOME")
    assert tmux_block.conf_file(home) == conf


def test_the_folder_of_the_saves_is_read_from_every_file_tmux_reads(home):
    (home / ".tmux.conf").write_text("set -g base-index 1\n")
    second = home / ".config" / "tmux" / "tmux.conf"
    second.parent.mkdir(parents=True)
    second.write_text("set -g @resurrect-dir '~/my-saves'\n")
    setup(home)
    assert stat.S_IMODE((home / "my-saves").stat().st_mode) == 0o700


@pytest.mark.parametrize("name", [".tmux.conf", ".config/tmux/tmux.conf"])
def test_a_file_that_cannot_be_read_is_named(home, monkeypatch, name):
    path = home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("set -g base-index 1\n")
    read = Path.read_bytes

    def refuse(self):
        if self == path:
            raise PermissionError(13, "Permission denied")
        return read(self)
    monkeypatch.setattr(Path, "read_bytes", refuse)
    for step in (setup_steps.configuration_step(home), setup_steps.remove_steps(home)[0]):
        assert step.failed and f"{path} cannot be read: Permission denied" in step.says


# ── a running server ────────────────────────────────────────────────────────

@pytest.fixture
def server(monkeypatch):
    with tmux_server() as server:
        runs = tmux_block.server_runs
        use(server.home, monkeypatch)
        monkeypatch.setattr(tmux_block, "server_runs", runs)
        # By the path of the socket: never the server of the person who runs this.
        monkeypatch.setattr(tmux_block, "_tmux", lambda *args: server.run(*args))
        yield server


def test_a_running_server_keeps_the_users_values_and_its_sessions(server):
    conf = server.home / ".tmux.conf"
    text = "set -g mouse off\nset -g status-left 'mine'\n"
    conf.write_text(text)
    server.start("work")
    hooks = ("@resurrect-hook-post-save-all", "@resurrect-hook-post-restore-all")
    setup(server.home)
    assert server.tmux("show", "-gv", "mouse") == "off" and server.tmux("show", "-gv", "status-left") == "mine"
    assert "continuum_save.sh" in server.tmux("show", "-gv", "status-right")
    assert all(server.tmux("show", "-gqv", hook) for hook in hooks)

    remove(server.home)
    assert conf.read_text() == text
    assert not any(server.tmux("show", "-gqv", hook) for hook in hooks)
    assert "continuum_save.sh" not in server.tmux("show", "-gv", "status-right")
    assert server.tmux("show", "-gv", "status-left") == "mine"
    assert server.tmux("list-sessions", "-F", "#{session_name}") == "work"


def test_a_running_server_reads_all_of_the_users_files(server):
    (server.home / ".tmux.conf").write_text("set -g base-index 1\n")
    second = server.home / ".config" / "tmux" / "tmux.conf"
    second.parent.mkdir(parents=True)
    second.write_text("set -g mouse off\n")
    server.start()
    assert server.tmux("show", "-gv", "mouse") == "off"
    setup(server.home)
    assert server.tmux("show", "-gv", "mouse") == "off"


def test_the_server_reads_the_old_setup_again_after_remove(server):
    conf = server.home / ".tmux.conf"
    conf.write_text("set -g status-right '#(/x/continuum_save.sh) old'\n")
    server.start()
    setup(server.home, answer=True)
    assert not server.tmux("show", "-gv", "status-right").endswith(" old")
    remove(server.home)
    assert server.tmux("show", "-gv", "status-right") == "#(/x/continuum_save.sh) old"


# ── a status-right of the user's own (TST-BK) ───────────────────────────────

OWN = "set -g base-index 1\nset -g status-right '%H:%M #[fg=red]mine'\nset -g @last 1\n"


@pytest.mark.parametrize("text, stops", [
    (OWN, True),
    ("set -g status-right x\nset -ga status-right '#(/p/continuum_save.sh)'\n", False),
    ("set -g status-right '#(/p/continuum_save.sh) x'\n", False),
    ("set -ga status-right x\n", False),
    ("set -g status-right '#(/p/continuum_save.sh)'\nset -g status-right x\n", True),
    ("set -g status-left x\n", False),
    ("set -g status-right 'not closed\n", False),
])
def test_a_status_right_that_stops_the_saving_is_found(home, text, stops):
    (home / ".tmux.conf").write_text(text)
    assert bool(tmux_block.stops_saving(home)) is stops
    notes = "\n".join(setup_steps.configuration_step(home).notes)
    assert ("so nothing is saved" in notes) is stops and (tmux_block.ADDED in notes) is stops


def test_with_a_yes_it_stays_and_saves_and_remove_takes_only_the_line_out(server):
    conf = server.home / ".tmux.conf"
    conf.write_text(OWN)
    server.start()
    setup(server.home, answer=False)
    assert conf.read_text() == BLOCK + OWN, "kept when the user says no"
    assert "continuum_save.sh" not in server.tmux("show", "-gv", "status-right")

    step = setup_steps.configuration_step(server.home)
    assert step.act(lambda question: True)
    for _ in range(2):  # read once more, it is still there once
        tmux_block.reload(server.home)
        shown = server.tmux("show", "-gv", "status-right")
        assert shown.startswith("%H:%M #[fg=red]mine") and shown.count("continuum_save.sh") == 1
    assert "mine" == server.tmux("display-message", "-p", "#{T;=/200:status-right}")[-4:].strip(), "the call shows nothing"
    assert tmux_block.stops_saving(server.home) is None, "nothing is left to ask"

    remove(server.home)
    assert conf.read_text() == OWN


def test_a_new_status_right_below_the_line_is_found_again(home):
    conf = home / ".tmux.conf"
    conf.write_text(OWN)
    setup(home, answer=True)
    conf.write_text(conf.read_text() + "set -g status-right other")
    setup(home, answer=True)
    assert conf.read_text().count(tmux_block.ADDED) == 1 and conf.read_text().endswith(tmux_block.save_line())
    assert tmux_block.stops_saving(home) is None


def key(server, name):
    return server.run("list-keys", "-T", "prefix", name).stdout


def test_remove_unbinds_only_the_keys_that_call_walter_workers_plugin(server):
    server.install_plugins()
    (server.home / ".tmux.conf").write_text("bind-key C-s display-message mine\n")
    server.start()
    setup(server.home)
    assert f"{places.OLD_FOLDER}/tmux/plugins" in key(server, "C-r") and "mine" in key(server, "C-s")
    remove(server.home)
    assert not key(server, "C-r") and "mine" in key(server, "C-s")


def test_remove_unbinds_the_key_of_the_waiting_sessions(server):
    (server.home / ".tmux.conf").write_text("set -g mouse on\n")
    server.start()
    setup(server.home)
    assert "ww lead inbox" in key(server, "a")
    remove(server.home)
    assert not key(server, "a")


def test_a_plugin_the_users_file_loads_has_its_keys_after_remove(server):
    shutil.copytree(server.install_plugins(), server.home / ".tmux" / "plugins", symlinks=True)
    (server.home / ".tmux.conf").write_text("run-shell ~/.tmux/plugins/tmux-resurrect/resurrect.tmux\n")
    server.start()
    setup(server.home, answer=True)
    assert all(f"{places.OLD_FOLDER}/tmux/plugins" in key(server, name) for name in ("C-s", "C-r"))
    remove(server.home)
    assert all("/.tmux/plugins/tmux-resurrect/" in key(server, name) for name in ("C-s", "C-r"))


@pytest.mark.parametrize("held", [
    [], {"lines": 5}, {"lines": [1, 2]}, {"lines": [["a"]]}, {"lines": [[1, True]]}, {"conf": 7},
])
def test_a_kept_file_changed_by_hand_is_refused_with_its_path(tmp_path, monkeypatch, held):
    """`ww setup --remove` ended in a Python error."""
    monkeypatch.setenv("HOME", str(tmp_path))
    places.make_folder()
    tmux_block.kept_path(tmp_path).write_text(json.dumps(held))
    with pytest.raises(tmux_block.BlockError, match="cannot be read"):
        tmux_block.load_kept(tmp_path)
