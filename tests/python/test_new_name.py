"""The names of today: `ww` for the program (TST-Z) and the package (TST-AE), ~/.ww for the folder (TST-AC, TST-AD) and
WW_<NAME> (DSGN-L).

Everything runs in a temporary home folder. The disk matters to the move: --basetemp on another one tries that.
"""
import errno
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest
from click.testing import CliRunner
from test_installer import FAKE_UV, make_source

from ww import backup, cli, folder_move, installer, migrate, places, purge, service, tmux_block
from ww.analytics import lookups

ROOT = Path(__file__).resolve().parents[2]
OLD_LINE = {"type": "command", "command": "~/.coworker/bin/coworker statusline draw", "padding": 1}


@pytest.fixture
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    (folder / ".coworker/bin").mkdir(parents=True)
    (folder / ".coworker/bin/ww").touch(0o755)
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setattr(service, "_system", lambda platform=None: "systemd")  # not sys.platform: the move asks that
    monkeypatch.setattr(backup, "BACKUP_ROOT", tmp_path / "backups")
    monkeypatch.setattr(service, "_run", lambda cmd, check=True: subprocess.CompletedProcess(cmd, 0, "", ""))
    # No process that a test starts reads the machine's crontab or meets its services.
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    for name in ("crontab", "systemctl", "launchctl", "tmux", "claude"):
        (fakes / name).write_text("#!/bin/sh\nexit 1\n")
        (fakes / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{fakes}{os.pathsep}{os.environ['PATH']}")
    return folder


def settings(home, line):
    path = home / ".claude/settings.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"model": "x", "statusLine": line}))
    return path


def names(*args):
    said = CliRunner().invoke(cli.main, ["migrate", "names", *args])
    assert said.exit_code == 0, said.output
    return said.output


def test_the_status_line_the_service_and_tmux_run_ww(home):
    at = settings(home, OLD_LINE)
    unit = service.systemd_dir(home) / service.SD_DASHBOARD
    unit.parent.mkdir(parents=True)
    unit.write_text(f"[Service]\nEnvironment=MINE=1\nExecStart={home}/.coworker/bin/coworker analytics dashboard\n")
    conf = tmux_block.folder(home) / "tmux.conf"
    conf.parent.mkdir(parents=True)
    conf.write_text("run ~/.coworker/bin/coworker tmux note\n")
    tmux_block.save_kept(home, {})
    said = names()
    assert json.loads(at.read_text()) == {"model": "x", "statusLine": {**OLD_LINE, "command": "~/.coworker/bin/ww statusline draw"}}
    assert unit.read_text() == f"[Service]\nEnvironment=MINE=1\nExecStart={home}/.coworker/bin/ww analytics dashboard\n"
    assert conf.read_bytes() == (tmux_block.SHIPPED / "tmux.conf").read_bytes() and b"bin/coworker" not in conf.read_bytes()
    assert str(at) in said and str(unit) in said and str(conf) in said
    assert [json.loads(p.read_text())["statusLine"] for p in backup.BACKUP_ROOT.rglob("*settings.json*")] == [OLD_LINE]
    assert names() == "Nothing runs the old name.\n"


def test_what_is_the_users_own_stays(home):
    at = settings(home, {"type": "command", "command": "~/my-line.sh"})
    before = at.read_bytes()
    assert names() == "Nothing runs the old name.\n"
    assert at.read_bytes() == before and not tmux_block.folder(home).exists()


def test_a_build_without_ww_changes_nothing(home):
    at = settings(home, OLD_LINE)
    (home / ".coworker/bin/ww").unlink()
    assert names() == "Nothing runs the old name.\n"
    assert json.loads(at.read_text())["statusLine"] == OLD_LINE


def test_the_line_under_the_old_name_is_still_known_as_ours():
    assert migrate.draws_status_line({"statusLine": OLD_LINE})
    assert migrate.draws_status_line({"statusLine": {"command": migrate.draw_command()}})
    assert not migrate.draws_status_line({"statusLine": {"command": "coworker-line"}})


@pytest.mark.parametrize("person", [True, False])
def test_the_old_name_tells_a_person_and_no_hook(monkeypatch, capsys, person):
    monkeypatch.setattr(cli, "main", lambda: print("the answer"))
    monkeypatch.setattr(sys.stderr, "isatty", lambda: person, raising=False)
    cli.old_name()
    out, err = capsys.readouterr()
    assert out == "the answer\n"
    assert ("is called ww now" in err) is person and (person or not err)


@pytest.mark.parametrize("name", ["ww", "coworker"])
def test_a_question_to_the_memory_counts_under_both_names(name):
    call = {"command": f"cd /x && {name} memory search 'tmux restore' --project shop"}
    assert lookups.questions("Bash", call) == ["tmux restore"]
    assert lookups.searched_in("Bash", call) == ["shop"]


# ── TST-AC: the move ────────────────────────────────────────────────────────


def tree(home, below=""):
    """Every path below a folder, and what it is: a link with where it leads, a file with its content, mode and inode."""
    out = {}
    for p in (home / below).rglob("*"):
        st = p.lstat()
        out[str(p.relative_to(home / below))] = (
            f"link to {os.readlink(p)}" if p.is_symlink() else "folder" if p.is_dir()
            else (p.read_bytes(), st.st_mode, st.st_mtime_ns, st.st_ino))
    return out


def fill(home):
    """A folder as a machine has it: files, a private one, an empty folder, and links in and out."""
    ours = home / ".coworker"
    for name, text in {"coworker.yaml": "version: 1\n", "analytics/live/s1.json": "{}", "backups/20260101-000000-x/etc/a": "a",
                       "features/a b/ü.yaml": "x"}.items():
        (ours / name).parent.mkdir(parents=True, exist_ok=True)
        (ours / name).write_text(text)
    (ours / "secret").write_text("s")
    (ours / "secret").chmod(0o600)
    (ours / "logs").mkdir()
    (ours / "bin/python").symlink_to(ours / "bin/ww")
    (ours / "nowhere").symlink_to("/no/such/place")
    return tree(home, ".coworker")


def no_call(*_):
    raise OSError(errno.EINVAL, "Invalid argument")


@pytest.fixture(params=["one call", "no such call on this disk", "no such call in this system"])
def way(request, monkeypatch):
    """The move with the exchange, and both ways to be without it."""
    if request.param.endswith("disk"):
        monkeypatch.setattr(folder_move, "_swap", no_call)
    elif request.param.endswith("system"):
        monkeypatch.setattr(folder_move, "_swap", lambda *_: object().renameat2)
    return request.param


def moved(home, before, more=()):
    """The folder is ~/.ww with everything that was in it, and the older name is the link."""
    assert os.readlink(home / ".coworker") == ".ww" and not (home / ".ww").is_symlink()
    after = tree(home, ".ww")
    assert {k: v for k, v in after.items() if k not in more} == {**before, ".walter-worker": after[".walter-worker"]}
    assert places.folder() == home / ".ww" and places.why_old() == ""
    return True


def test_the_exchange_works_here(home):
    """Else every test of it below would try the other way without saying so."""
    if not sys.platform.startswith(("linux", "darwin")) or os.environ.get("CI"):
        pytest.skip("the other way is used where the system or the disk has no such call")
    (home / "a").mkdir()
    (home / "b").symlink_to("b")
    folder_move._swap(home / "b", home / "a")
    assert (home / "b").is_dir() and os.readlink(home / "a") == "b"


def test_the_move_keeps_every_file_and_a_second_one_changes_nothing(home, way):
    before = fill(home)
    said = names("--folder")
    assert moved(home, before)
    assert f"folder {home}/.ww" in said
    whole = tree(home)
    assert names("--folder") == "Nothing runs the old name.\n" and tree(home) == whole


@pytest.mark.parametrize("before", ["the older folder", "a move that was stopped", "nothing to move"])
def test_a_dry_run_says_what_the_real_run_does_and_changes_nothing(home, before):
    at = settings(home, OLD_LINE)
    unit = service.systemd_dir(home) / service.SD_DASHBOARD
    unit.parent.mkdir(parents=True)
    unit.write_text(f"[Service]\nExecStart={home}/.coworker/bin/coworker analytics dashboard\n")
    tmux_block.save_kept(home, {})
    (home / ".local/bin").mkdir(parents=True)
    (home / ".local/bin/ww").symlink_to(home / ".coworker/bin/ww")
    if before != "the older folder":
        names("--folder")
        settings(home, OLD_LINE)
    if before == "a move that was stopped":
        (home / ".coworker").unlink()
        (home / ".coworker/analytics").mkdir(parents=True)
        (home / ".coworker/analytics/late").write_text("x")
    whole = tree(home)
    said = names("--folder", "--dry-run").splitlines()
    assert tree(home) == whole and not list(home.glob(".ww/backups/*folder-move*"))
    assert said.pop() == "Nothing was changed."
    done = [line for line in names("--folder").splitlines() if line.startswith("Now: ")]
    assert [line.removeprefix("Would change: ") for line in said if "is moved into" not in line] == \
        [line.removeprefix("Now: ").partition(" (as it was:")[0] for line in done]
    assert any("is moved into" in line for line in said) is (before == "a move that was stopped")
    assert len(done) == {"the older folder": 6, "a move that was stopped": 2, "nothing to move": 1}[before], done
    assert json.loads(at.read_text())["statusLine"]["command"] == "~/.ww/bin/ww statusline draw"


def test_the_real_command_moves_it(tmp_path):
    """In a process of its own, with nothing replaced. backups/ goes to the folder too, and is no trap."""
    home = tmp_path / "home"
    (home / ".coworker/bin").mkdir(parents=True)
    (home / ".coworker/bin/ww").touch(0o755)
    before = fill(home)
    settings(home, OLD_LINE)
    done = command(home, "migrate", "names", "--folder")
    assert done.returncode == 0, done.stderr
    assert os.readlink(home / ".coworker") == ".ww" and before.items() <= tree(home, ".ww").items()
    assert json.loads((home / ".claude/settings.json").read_text())["statusLine"]["command"] == "~/.ww/bin/ww statusline draw"
    assert list((home / ".ww/backups").glob("*-json-sync"))


def command(home, *args, **more):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("WW_", "COWORKER_", "CLAUDE_"))}
    return subprocess.run([sys.executable, "-c", "from ww.cli import main; main()", *args], capture_output=True, text=True,
                          env={**env, "HOME": str(home), "PYTHONPATH": str(ROOT / "src"), **more}, timeout=120)


@pytest.mark.parametrize("journal", ["WAL", "DELETE"])
def test_an_open_database_goes_on(home, way, journal):
    fill(home)
    at = home / ".coworker/analytics/a.db"
    con = sqlite3.connect(at, isolation_level=None)
    assert con.execute(f"pragma journal_mode={journal}").fetchone()[0] == journal.lower()
    con.execute("create table t (n)")
    con.execute("begin")
    con.execute("insert into t values (1)")
    names("--folder")
    con.execute("insert into t values (2)")
    con.execute("commit")
    con.execute("insert into t values (3)")
    for name in (".ww", ".coworker"):
        other = sqlite3.connect(home / name / "analytics/a.db")
        assert other.execute("select n from t order by n").fetchall() == [(1,), (2,), (3,)]
        assert other.execute("pragma integrity_check").fetchone() == ("ok",)
        other.close()
    con.close()


WRITER = """
import json, os, sqlite3, sys, time
home, me = sys.argv[1:]
con, wrote, failed, n = None, [], [], 0
end = time.time() + 60  # with a full disk the file `stop` cannot be made, and four of these filled /tmp for 37 minutes
while time.time() < end and not os.path.exists(f"{home}/stop"):
    n += 1
    at = f"{home}/.coworker/analytics/sessions/{me}-{n % 7}"
    try:
        if n % 20 == 0:  # not each time: a new file for each write filled /tmp
            os.makedirs(at, exist_ok=True)
            with open(f"{at}/{n}", "w") as f:
                f.write(str(n))
            wrote.append(f"analytics/sessions/{me}-{n % 7}/{n}")
            with open(f"{home}/{me}", "a") as f:
                f.write(".")  # one for each file, so that the test sees how far it is
        with open(f"{home}/.coworker/analytics/{me}.log", "a") as f:
            f.write(f"{n}\\n")
    except OSError as e:
        failed.append(str(e))
print(json.dumps([wrote, failed]))
"""


def test_processes_that_write_meanwhile_lose_nothing(home, way):
    """What a writer was told is written is there afterwards. With the exchange no write even fails.

    Without it four writers that never pause can keep the link from being made for the whole of PATIENCE, on a slow
    machine. The move then stops and says so, and the next run finishes it.
    """
    before = fill(home)
    writers = [subprocess.Popen([sys.executable, "-c", WRITER, str(home), f"w{n}"], stdout=subprocess.PIPE, text=True)
               for n in range(4)]

    def each_writes(more):
        """However slow the machine is: the move has writes before it and after it."""
        wrote = [home / f"w{n}" for n in range(4)]
        until = [(at.stat().st_size if at.exists() else 0) + more for at in wrote]
        end = time.monotonic() + 50
        while not all(at.exists() and at.stat().st_size >= size for at, size in zip(wrote, until)):
            assert time.monotonic() < end, "the writers do not write"
            time.sleep(0.01)

    try:
        each_writes(11)
        first = CliRunner().invoke(cli.main, ["migrate", "names", "--folder"])
        each_writes(11)
    finally:
        (home / "stop").touch()
    results = [json.loads(writer.communicate(timeout=60)[0]) for writer in writers]
    if first.exit_code:
        assert way != "one call" and "keeps making the folder again" in first.output, first.output
        names("--folder")
    assert os.readlink(home / ".coworker") == ".ww" and before.items() <= tree(home, ".ww").items()
    everywhere = {str(p).rpartition("/analytics/sessions/")[2] for p in (home / ".ww").rglob("*")}
    for wrote, failed in results:
        assert len(wrote) > 20
        assert not [w for w in wrote if w.removeprefix("analytics/sessions/") not in everywhere]
        assert way != "one call" or failed == []


def test_two_moves_at_once_make_one(home):
    before = fill(home)
    started = [subprocess.Popen([sys.executable, "-c", "from ww import folder_move; print(len(folder_move.move()))"],
                                env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, stdout=subprocess.PIPE, text=True)
               for _ in range(6)]
    assert sorted(p.communicate(timeout=60)[0] for p in started) == ["0\n"] * 5 + ["1\n"]
    assert moved(home, before)


def test_a_folder_on_another_disk_stays_there(home, tmp_path, way):
    before = fill(home)
    (home / ".coworker").rename(tmp_path / "disk")
    (home / ".coworker").symlink_to(tmp_path / "disk")
    names("--folder")
    assert os.readlink(home / ".ww") == str(tmp_path / "disk") and os.readlink(home / ".coworker") == ".ww"
    assert before.items() <= tree(tmp_path, "disk").items() and places.folder() == home / ".ww"


# A hook that runs `mkdir -p` and writes when the folder has its new name and the link is not there yet.


def a_hook_comes_between(home, monkeypatch, times=1):
    link, left = Path.symlink_to, [times]

    def symlink_to(path, target, *rest):
        if path == home / ".coworker" and left[0]:
            left[0] -= 1
            for name, text in {"analytics/live/s2.json": "new", "analytics/live/s1.json": "in both", "new/deep/file": "new",
                               "coworker.yaml": "in both", "analytics/a.db": "theirs", "analytics/a.db-wal": "theirs",
                               "analytics/b.db": "new", "analytics/b.db-wal": "new"}.items():
                (path / name).parent.mkdir(parents=True, exist_ok=True)
                (path / name).write_text(text)
            (path / ".walter-worker").touch()
        return link(path, target, *rest)
    monkeypatch.setattr(Path, "symlink_to", symlink_to)


@pytest.mark.parametrize("times", [1, 3, 150])
def test_what_a_hook_writes_between_the_two_steps_is_kept(home, monkeypatch, times):
    monkeypatch.setattr(folder_move, "_swap", no_call)
    fill(home)
    (home / ".coworker/analytics/a.db").write_text("ours")
    before = tree(home, ".coworker")
    a_hook_comes_between(home, monkeypatch, times)
    said = names("--folder")
    ours = home / ".ww"
    assert os.readlink(home / ".coworker") == ".ww"
    after = tree(home, ".ww")
    assert before.items() <= after.items(), "a file that was there was changed"
    for new in ("analytics/live/s2.json", "new/deep/file", "analytics/b.db", "analytics/b.db-wal"):
        assert (ours / new).read_text() == "new"
    # The log of the other a.db is with its own database. Beside ours it would damage it.
    assert not (ours / "analytics/a.db-wal").exists()
    kept = sorted((ours / "backups").glob("*-folder-move*"))
    assert len(kept) == times
    for name in ("analytics/live/s1.json", "coworker.yaml", "analytics/a.db", "analytics/a.db-wal"):
        copy = kept[0] / str(home).lstrip("/") / ".coworker" / name
        assert copy.is_file() and str(copy) in said
    assert backup.is_snapshot(kept[0])


@pytest.mark.parametrize("links", ["the disk has hard links", "it has none"])
def test_what_comes_into_the_new_folder_meanwhile_is_not_overwritten(home, monkeypatch, links):
    """~/.ww is in use while what a hook wrote is moved in, so a name that was free can be taken a moment later."""
    monkeypatch.setattr(folder_move, "_swap", no_call)
    if links == "it has none":
        monkeypatch.setattr(folder_move.os, "link", lambda *_, **__: no_call())
    fill(home)
    a_hook_comes_between(home, monkeypatch)
    ours, listdir = home / ".ww", os.listdir

    def then_somebody_writes(at="."):
        names = listdir(at)
        if Path(at) == ours and (home / ".coworker").is_dir() and not (home / ".coworker").is_symlink():
            for name in ("new/deep/other", "new/deep/file"):
                (ours / name).parent.mkdir(parents=True, exist_ok=True)
                (ours / name).write_text("theirs")
        if Path(at) == ours / "analytics":
            (ours / "analytics/b.db").write_text("theirs")
        if Path(at) == ours / "analytics/live":
            (ours / "analytics/live/s2.json").write_text("theirs")
        return names
    monkeypatch.setattr(folder_move.os, "listdir", then_somebody_writes)
    names("--folder")
    assert os.readlink(home / ".coworker") == ".ww"
    for name in ("new/deep/other", "new/deep/file", "analytics/b.db", "analytics/live/s2.json"):
        assert (ours / name).read_text() == "theirs", name
    assert not (ours / "new/new").exists() and not (ours / "analytics/b.db-wal").exists()
    copies = [p for p in (ours / "backups").rglob("*") if p.is_file()]
    for name in ("new/deep/file", "analytics/b.db", "analytics/b.db-wal", "analytics/live/s2.json"):
        assert [p.read_text() for p in copies if str(p).endswith(f".coworker/{name}")] == ["new"], name


def test_a_backup_of_the_move_can_be_restored(home, monkeypatch):
    monkeypatch.setattr(folder_move, "_swap", no_call)
    fill(home)
    a_hook_comes_between(home, monkeypatch)
    names("--folder")
    monkeypatch.setattr(backup, "BACKUP_ROOT", home / ".ww/backups")
    assert CliRunner().invoke(cli.main, ["restore", "--yes", "folder-move"]).exit_code == 0
    assert (home / ".ww/coworker.yaml").read_text() == "in both"


def test_a_run_that_is_broken_off_is_finished_by_the_next(home, monkeypatch, way):
    """At every step: each call that changes a name is broken off once, before it and after it."""
    before = fill(home)
    shutil.copytree(home, home.parent / "copy", symlinks=True)

    class Killed(BaseException):
        pass

    steps = 0
    for number in range(40):
        shutil.rmtree(home)
        shutil.copytree(home.parent / "copy", home, symlinks=True)
        kept = tree(home, ".coworker")
        left = [number]

        def broken(real):
            def call(*args, **kw):
                for when in ("before", "after"):
                    if left[0] == 0:
                        left[0] = -1
                        raise Killed
                    left[0] -= 1
                    if when == "before":
                        out = real(*args, **kw)
                return out
            return call

        with monkeypatch.context() as m:
            m.setattr(folder_move, "_swap", broken(folder_move._swap))
            m.setattr(folder_move.os, "rename", broken(os.rename))
            m.setattr(Path, "symlink_to", broken(Path.symlink_to))
            m.setattr(Path, "unlink", broken(Path.unlink))
            m.setattr(Path, "touch", broken(Path.touch))
            try:
                folder_move.move()
            except Killed:
                steps += 1
            else:
                break
        assert places.folder().is_dir(), "between the two runs a hook finds the folder"
        assert (places.folder() / "coworker.yaml").is_file()
        folder_move.move()
        assert moved(home, kept)
    assert steps == number and steps >= 5
    assert before.keys() == kept.keys()


def test_a_stopped_run_with_a_folder_that_a_hook_made_since(home):
    before = fill(home)
    (home / ".coworker").rename(home / ".ww")
    (home / ".ww/.walter-worker").touch()
    (home / ".coworker/logs").mkdir(parents=True)
    (home / ".coworker/logs/late.log").write_text("late")
    names("--folder")
    assert (home / ".ww/logs/late.log").read_text() == "late"
    assert moved(home, before, more=["logs/late.log"])


def refused(home):
    whole = tree(home)
    said = CliRunner().invoke(cli.main, ["migrate", "names", "--folder"])
    assert said.exit_code == 1 and tree(home) == whole, said.output
    message, = said.output.splitlines()
    return message


FOREIGN = {
    "a folder": lambda at: (at / "x").mkdir(parents=True),
    "an empty folder": lambda at: at.mkdir(),
    "a file": lambda at: at.write_text("theirs"),
    "a link to nowhere": lambda at: at.symlink_to("/no/such/place"),
    "a link to the old folder": lambda at: at.symlink_to(".coworker"),
}


@pytest.mark.parametrize("make", FOREIGN.values(), ids=FOREIGN)
def test_a_folder_of_that_name_that_is_not_ours_stops_the_move(home, make, way):
    fill(home)
    make(home / ".ww")
    assert f"{home}/.ww is there and has no file .walter-worker" in refused(home)


@pytest.mark.skipif(os.geteuid() == 0, reason="root writes everywhere")
def test_a_home_folder_that_cannot_be_written(home, way):
    fill(home)
    home.chmod(0o555)
    try:
        assert "could not be moved: Permission denied" in refused(home)
    finally:
        home.chmod(0o755)


def test_a_rename_that_fails(home, monkeypatch):
    fill(home)
    monkeypatch.setattr(folder_move, "_swap", no_call)
    monkeypatch.setattr(folder_move.os, "rename", lambda *_: (_ for _ in ()).throw(OSError(errno.EBUSY, "Device or resource busy")))
    assert "Device or resource busy" in refused(home)


def test_a_link_that_cannot_be_made_brings_the_folder_back(home, monkeypatch):
    fill(home)
    monkeypatch.setattr(folder_move, "_swap", no_call)
    link = Path.symlink_to

    def symlink_to(path, *rest):
        if path == home / ".coworker":
            raise OSError(errno.ENOSPC, "No space left on device")
        return link(path, *rest)
    monkeypatch.setattr(Path, "symlink_to", symlink_to)
    assert "No space left on device" in refused(home)


@pytest.mark.parametrize("entry", [1, 2, 3])
def test_a_disk_with_no_entry_left_changes_nothing(home, monkeypatch, way, entry):
    """No entry for the marker, for ~/.ww as a link to itself, or, without the exchange, for the link at the end."""
    if entry == 3 and way == "one call":
        pytest.skip("the exchange makes no third entry")
    fill(home)
    left, full = [entry - 1], OSError(errno.ENOSPC, "No space left on device")

    def limited(real):
        def make(path, *args, **more):
            if left[0] == 0:
                raise full
            left[0] -= 1
            return real(path, *args, **more)
        return make
    monkeypatch.setattr(Path, "touch", limited(Path.touch))
    monkeypatch.setattr(Path, "symlink_to", limited(Path.symlink_to))
    assert "No space left on device. Nothing was changed." in refused(home)


def test_an_old_folder_that_is_away_or_a_file(home):
    shutil.rmtree(home / ".coworker")
    (home / ".coworker").symlink_to("/no/such/disk")
    assert "no folder" in refused(home)
    (home / ".coworker").unlink()
    (home / ".ww").mkdir()
    (home / ".ww/.walter-worker").touch()
    (home / ".coworker").symlink_to("/no/such/disk")
    assert f"{home}/.ww is used" in refused(home)


# ── only the owner's word moves it ──────────────────────────────────────────


@pytest.fixture
def machine(home, tmp_path, monkeypatch):
    """The home folder with a build of the installer, by a stand-in for uv, on a machine with the older folder."""
    shutil.rmtree(home / ".coworker/bin")
    uv = tmp_path / "fakebin/uv"
    uv.parent.mkdir()
    uv.write_text(FAKE_UV)
    uv.chmod(0o755)
    for name, value in {"WW_UV": uv, "FAKE_UV_LOG": tmp_path / "uv.log", "FAKE_PYTHON": sys.executable,
                        "FAKE_COWORKER_LOG": tmp_path / "calls.log",
                        "PATH": f"{uv.parent}{os.pathsep}{os.environ['PATH']}"}.items():
        monkeypatch.setenv(name, str(value))
    return home


def install(home, version="v1"):
    return installer.run("script", home, source=make_source(home.parent / version, version))


def answer(program):
    return subprocess.run([str(program)], capture_output=True, text=True, check=True).stdout.strip()


def test_a_build_and_the_installed_names_do_not_move_the_folder(machine):
    fill_after = install(machine)
    assert fill_after.status == "built"
    settings(machine, OLD_LINE)
    names()
    assert install(machine, "v2").status == "built"
    assert service.install(machine)
    entry = ROOT / "setup/coworker-installer.sh"
    done = subprocess.run(["sh", str(entry), "script", "--source", str(make_source(machine.parent / "v3", "v3"))],
                          capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != "WW_UV"})
    assert done.returncode == 0 and '"built"' in done.stdout, done
    assert not (machine / ".coworker").is_symlink() and not os.path.lexists(machine / ".ww")
    assert json.loads((machine / ".claude/settings.json").read_text())["statusLine"]["command"] == "~/.coworker/bin/ww statusline draw"
    # What is written on a machine that has not moved names the folder it has.
    for unit in service.installed_units(machine):
        assert ".ww/" not in unit.read_text()
    assert os.readlink(machine / ".local/bin/ww") == str(machine / ".coworker/bin/ww")


# ── after the move ──────────────────────────────────────────────────────────


def test_after_the_move_what_is_installed_names_the_new_folder(machine, monkeypatch):
    monkeypatch.setenv("COWORKER_QDRANT_URL", "http://127.0.0.1:6333")
    install(machine)
    service.install(machine)
    units = service.installed_units(machine)
    for unit in units:  # as a version before this one wrote them
        unit.write_text(unit.read_text().replace("WW_QDRANT_URL", "COWORKER_QDRANT_URL"))
    dropin = service.systemd_dir(machine) / f"{service.SD_DASHBOARD}.d/public.conf"
    dropin.parent.mkdir()
    dropin.write_text("[Service]\nExecStart=\nExecStart=%h/.coworker/bin/coworker analytics dashboard\n")
    at = settings(machine, OLD_LINE)
    mine = dropin.read_text()

    said = names("--folder")
    assert json.loads(at.read_text())["statusLine"] == {**OLD_LINE, "command": "~/.ww/bin/ww statusline draw"}
    texts = "".join(unit.read_text() for unit in units)
    assert not re.search(r"\.coworker\b|COWORKER_", texts)
    assert f"ExecStart={machine}/.ww/bin/ww check\n" in texts and "Environment=WW_QDRANT_URL=http" in texts
    assert {name: (machine / ".local/bin" / name).readlink() for name in ("ww", "coworker")} == {
        "ww": machine / ".ww/bin/ww", "coworker": machine / ".ww/bin/coworker"}
    assert dropin.read_text() == mine, "a drop-in is the user's"
    for changed in (at, *service.installed_units(machine)[:2], machine / ".local/bin/ww"):
        assert str(changed) in said
    assert names() == "Nothing runs the old name.\n"


def test_after_the_move_the_old_build_runs_and_a_new_one_is_right(machine):
    install(machine)
    old = answer(machine / ".coworker/bin/coworker")
    names("--folder")
    for name in (".ww", ".coworker"):
        assert answer(machine / name / "bin/ww") == answer(machine / name / "bin/coworker") == old
        assert answer(machine / ".local/bin/ww") == old
        assert subprocess.run([str(machine / name / "bin/python"), "-c", "print(6)"], capture_output=True, text=True).stdout == "6\n"
    again = install(machine)
    assert (again.status, again.message) == ("unchanged", None), "our own links are not taken for another program's"
    assert install(machine, "v2").status == "built"
    assert answer(machine / ".local/bin/ww").endswith("/v2")
    assert os.readlink(machine / ".ww/bin/coworker").startswith(f"{machine}/.ww/tools/")
    assert os.readlink(machine / ".coworker") == ".ww"


def test_after_the_move_the_installer_renews_a_link_of_ours_and_leaves_another(machine):
    install(machine)
    names("--folder")
    link, other = machine / ".local/bin/ww", machine / ".local/bin/coworker"
    link.unlink()
    link.symlink_to(machine / ".coworker/bin/ww")
    other.unlink()
    other.symlink_to("/opt/coworker")
    said = install(machine).message
    assert os.readlink(link) == f"{machine}/.ww/bin/ww"
    assert os.readlink(other) == "/opt/coworker" and f"rm {other}" in said and str(link) not in said


def test_after_the_move_the_purge_knows_what_is_ours(machine, monkeypatch):
    install(machine)
    at = settings(machine, OLD_LINE)
    names("--folder")
    # As they were before the move: a machine where the rest was not renewed.
    at.write_text(json.dumps({"statusLine": OLD_LINE}))
    skill = machine / ".cursor/skills/a"
    skill.parent.mkdir(parents=True)
    skill.symlink_to(machine / ".coworker/src/walter-worker/skills/a")
    assert purge.blockers(machine) == ["ww statusline off", "sh ~/.ww/src/walter-worker/setup/opencode-cursor.sh uninstall"]
    assert migrate.old_skill_copies(machine, {"a"}) == []
    at.unlink()
    skill.unlink()
    for name in ("ww", "coworker"):
        (machine / ".local/bin" / name).unlink()
        (machine / ".local/bin" / name).symlink_to(machine / ".coworker/bin" / name)
    plan = purge.plan(machine)
    assert [d.path for d in plan.data] == [machine / ".ww"] and plan.names == [machine / ".coworker"]
    assert {link.name for link in plan.links} == {"ww", "coworker"}
    listed = "\n".join(purge.describe(plan))
    assert f"{machine}/.ww/ " in listed and f"{machine}/.coworker " in listed
    assert purge.execute(plan, machine) == []
    assert not [p for p in (".ww", ".coworker", ".local/bin/ww", ".local/bin/coworker") if os.path.lexists(machine / p)]


# ── whose a link is: the purge and the uninstall delete what is ours ────────


@pytest.fixture(params=["only the older folder", "after the move", "the folder is gone"])
def links(request, tmp_path, monkeypatch):
    """A home folder in each state, with a function that makes ~/.local/bin/ww as a link that says a text."""
    at = tmp_path / "links"
    (at / ".local/bin").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(at))
    if request.param == "only the older folder":
        (at / ".coworker/bin").mkdir(parents=True)
    elif request.param == "after the move":
        (places.make_folder() / "bin").mkdir()

    def leads(text, sub="bin"):
        link = at / ".local/bin/ww"
        link.unlink(missing_ok=True)
        link.symlink_to(text)
        return places.leads_into(link, sub)
    leads.home, leads.state = at, request.param
    return leads


def test_a_link_into_our_folder_is_ours_by_either_name(links):
    assert links(links.home / ".coworker/bin/ww")
    assert links(links.home / ".coworker/src/lab/skills/a", "src")
    assert links("../../.coworker/bin/ww"), "a relative link"
    # Where only the older folder is there, nothing of ours has the new name.
    assert links(links.home / ".ww/bin/ww") is (links.state != "only the older folder")
    assert links("../../.ww/bin/ww") is (links.state != "only the older folder")


@pytest.mark.parametrize("text", ["other/bin/ww", ".ww-other/bin/ww", ".coworker-old/bin/ww", ".ww/bin-other/ww", ".ww/src/ww",
                                  ".coworker/ww", ".coworker/bin/../../other/ww"])
def test_a_link_to_another_place_is_the_users(links, text):
    assert not links(links.home / text)
    assert not links(f"../../{text}")
    (links.home / text).parent.mkdir(parents=True, exist_ok=True)
    assert not links(links.home / text)


@pytest.mark.parametrize("older", [True, False])
def test_a_link_into_a_folder_of_that_name_that_is_not_ours_is_the_users(tmp_path, monkeypatch, older):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".ww/bin").mkdir(parents=True)
    if older:
        (tmp_path / ".coworker/bin").mkdir(parents=True)
    for text in (tmp_path / ".ww/bin/ww", ".ww/bin/ww"):
        (tmp_path / "link").unlink(missing_ok=True)
        (tmp_path / "link").symlink_to(text)
        assert not places.leads_into(tmp_path / "link", "bin")


def test_a_link_into_the_second_folder_is_ours(links):
    if links.state != "after the move":
        pytest.skip("only then are there two")
    (links.home / ".coworker").unlink()
    (links.home / ".coworker/bin").mkdir(parents=True)
    assert links(links.home / ".coworker/bin/ww") and links(links.home / ".ww/bin/ww")


def test_a_home_folder_that_is_reached_through_a_link(links, tmp_path, monkeypatch):
    real, other = links.home, tmp_path / "other-name"
    other.symlink_to(real)
    for home, said in ((other, real), (real, other), (other, other)):
        monkeypatch.setenv("HOME", str(home))
        assert links(said / ".coworker/bin/ww"), (home, said)
        assert not links(said / "other/bin/ww")


def test_a_relative_link_in_a_folder_that_is_a_link(links, tmp_path):
    """~/.local/bin of a dotfiles folder: `..` counts from where the link really is."""
    real = links.home / "dotfiles/deep/bin"
    real.mkdir(parents=True)
    (links.home / ".local/bin").rmdir()
    (links.home / ".local/bin").symlink_to(real)
    assert links("../../../.coworker/bin/ww")
    assert not links("../../.coworker/bin/ww")


def test_what_is_no_link_is_not_ours(links):
    ours = links.home / ".coworker/bin"
    ours.mkdir(parents=True, exist_ok=True)
    (ours / "ww").touch()
    for path in (ours / "ww", ours, links.home / "nothing", ours / "ww" / "below a file"):
        assert not places.leads_into(path, "bin")


# ── TST-AD: a new machine, the purge and the uninstall ──────────────────────


def test_a_new_machine_has_the_folder_and_the_link(machine, monkeypatch):
    """The shell runs before any Python of ours; then the hooks, the commands and the services write."""
    shutil.rmtree(machine / ".coworker")
    entry = ROOT / "setup/coworker-installer.sh"
    source = make_source(machine.parent / "v1")
    done = subprocess.run(["sh", str(entry), "script", "--source", str(source)], capture_output=True, text=True,
                          env={k: v for k, v in os.environ.items() if k != "WW_UV"})
    assert done.returncode == 0, done
    service.install(machine)
    project = machine / "project/demo"
    project.mkdir(parents=True)
    said = json.dumps({"session_id": "s1", "cwd": str(project), "source": "startup", "prompt": "hello"})
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    for hook in ("on-session-start.sh", "on-user-prompt.sh", "on-session-end.sh"):
        ran = subprocess.run(["bash", str(ROOT / "src/ww/analytics/hooks" / hook)], input=said, capture_output=True,
                             text=True, env=env, timeout=120)
        assert ran.returncode == 0, ran.stderr
    for args in (["config", "set", "hooks.notify", "false"], ["project", "add", "demo", "--path", str(project)],
                 ["feature", "create", "one"], ["check"]):
        ran = command(machine, *args)
        assert "Traceback" not in ran.stderr, ran.stderr
    assert os.readlink(machine / ".coworker") == ".ww" and not (machine / ".ww").is_symlink()
    assert (machine / ".ww/.walter-worker").is_file() and (machine / ".ww/analytics/sessions/s1").is_dir()
    assert (machine / ".ww/walter-worker.json").is_file()
    assert os.readlink(machine / ".local/bin/ww") == str(machine / ".ww/bin/ww")


@pytest.mark.parametrize("layout", ["a new machine", "moved", "two folders", "not ours"])
def test_the_purge_removes_the_folder_and_the_link(home, monkeypatch, layout):
    fill(home)
    gone, stays = [".ww", ".coworker"], []
    if layout == "a new machine":
        shutil.rmtree(home / ".coworker")
        places.make_folder()
    elif layout == "moved":
        names("--folder")
    elif layout == "two folders":
        (home / ".ww/a").mkdir(parents=True)
        (home / ".ww/.walter-worker").touch()
    else:
        (home / ".ww/theirs").mkdir(parents=True)
        gone, stays = [".coworker"], [".ww/theirs"]
    from ww import cli_purge
    monkeypatch.setattr(cli_purge, "_stdin_is_tty", lambda: True)
    whole = tree(home)
    listed = CliRunner().invoke(cli.main, ["purge", "--dry-run"]).output
    assert all(re.search(rf"^  {re.escape(str(home / name))}/? ", listed, re.M) for name in gone), listed
    assert not any(str(home / name) in listed for name in stays)
    assert CliRunner().invoke(cli.main, ["purge"], input="no\n").exit_code == 1 and tree(home) == whole
    assert CliRunner().invoke(cli.main, ["purge"], input="yes\n").exit_code == 0
    assert not any(os.path.lexists(home / name) for name in gone) and all((home / name).is_dir() for name in stays)


# ── TST-AB for these commands: the same data under either name reads the same ──


def test_each_layout_of_the_folder_gives_the_same_answers(tmp_path, monkeypatch):
    from ww import cli_check, installer
    answers = {}
    for layout in ("only the older", "only the new", "the new and the link"):
        at = tmp_path / layout.replace(" ", "-")
        ours = at / (".coworker" if layout == "only the older" else ".ww")
        (at / ".local/bin").mkdir(parents=True)
        (ours / "bin").mkdir(parents=True)
        (ours / "bin/ww").touch(0o755)
        (ours / "install-manifest.json").write_text('{"files": ["a"]}')
        (ours / "project.yaml").write_text("projects: []\n")
        (ours / "build.json").write_text('{"build": "b1"}')
        if ours.name == ".ww":
            (ours / ".walter-worker").touch()
        if layout == "the new and the link":
            (at / ".coworker").symlink_to(".ww")
        (at / ".local/bin/ww").symlink_to(ours / "bin/ww")
        monkeypatch.setenv("HOME", str(at))
        monkeypatch.setattr(backup, "BACKUP_ROOT", ours / "backups")
        plan = purge.plan(at)
        said = {"manifest": migrate.manifest_path(at).read_text(), "units": service.systemd_units(at, {}),
                "status": str(cli_check.status_dir(at)), "links": [str(link) for link in plan.links],
                "parts": [(p.name, n) for data in plan.data for p, n in data.parts if p.name != ".walter-worker"],
                "ours": str(installer.local_link(at, "ww")), "draw": migrate.draw_command(),
                "backup": str(backup.snapshot([ours / "project.yaml"], "x").parent)}
        answers[layout] = json.dumps(said).replace(str(at), "HOME").replace(".coworker", ".ww")
    assert len(set(answers.values())) == 1, answers


# ── TST-AE: the package `ww`, and `coworker` that leads to it ───────────────

BEFORE = "46bf2b49"  # the last master with the package `coworker` only
SITE = [p for p in sys.path if Path(p).name in ("site-packages", "dist-packages")]


def python(code, *flags, path=ROOT / "src", **kw):
    """Code, or a module with `-m`, in a Python of its own."""
    return subprocess.run([sys.executable, *flags, *([] if "-m" in flags else ["-c"]), *([code] if isinstance(code, str) else code)],
                          capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(path)}, timeout=120, **kw)


@pytest.mark.parametrize("lines", [
    "import coworker.memory.storage as old; import ww.memory.storage as new",
    "import ww.memory.storage as new; import coworker.memory.storage as old",
    "from coworker.memory import storage as old; from ww.memory import storage as new",
    "from ww import lead as new; from coworker import lead as old",
    "import coworker as old; import ww as new",
    "import ww as new; import coworker as old",
    "import importlib; old = importlib.import_module('coworker.dashboard.app'); import ww.dashboard.app as new",
])
def test_both_names_are_one_module(lines):
    said = python(f"""{lines}
import importlib
assert old is new, (old, new)
name = new.__name__
assert name.split('.')[0] == 'ww' and new.__spec__.name == name and new.__spec__.loader is new.__loader__
assert new.__loader__.name == name and not new.__spec__._initializing
assert importlib.import_module('coworker' + name[2:]) is new
""")
    assert said.returncode == 0, said.stderr


def test_a_name_from_the_older_package_is_the_same_object():
    said = python("from coworker.places import make_folder as a; from ww.places import make_folder as b; assert a is b\n"
                  "import coworker.settings, ww.settings; coworker.settings.get = 1; assert ww.settings.get == 1")
    assert said.returncode == 0, said.stderr


def test_no_file_of_the_package_is_loaded_twice():
    """Every module by its older name first, then by its own: a copy would hold settings and caches of its own."""
    said = python("""
import importlib, pkgutil, sys, coworker, ww
names = [m.name[3:] for m in pkgutil.walk_packages(ww.__path__, 'ww.')]
for package in ('coworker', 'ww'):
    for name in names:
        importlib.import_module(f'{package}.{name}')
files = {}
for name, module in list(sys.modules.items()):
    if (getattr(module, '__file__', None) or '').startswith(ww.__path__[0]):
        files.setdefault(module.__file__, {})[id(module)] = name
print(len(names))
print([list(copies.values()) for copies in files.values() if len(copies) > 1])
""")
    assert said.returncode == 0, said.stderr
    count, twice = said.stdout.splitlines()
    assert int(count) > 80 and twice == "[]"


def test_python_m_runs_the_module_of_ww_by_its_older_name(home):
    readable = settings(home, OLD_LINE)
    (home / "bad.json").write_text("{")
    for package in ("ww", "coworker"):
        run = [python([f"{package}.{name}", *args], "-W", "error", "-m") for name, *args in (
            ("settings", "hooks.notify"), ("migrate", "readable", str(readable)), ("migrate", "readable", str(home / "bad.json")), ("detach",))]
        assert [r.returncode for r in run] == [0, 0, 1, 2], [r.stderr for r in run]
        assert run[0].stdout == "true\n" and "ww.detach" in run[3].stderr
    # A module that imports its neighbours when it runs, as the memory server in an MCP file does.
    ask = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                      "params": {"name": "query_memory_graph", "arguments": {"query": "x"}}}) + "\n"
    old, new = (python([f"{package}.memory.mcp_server"], "-m", input=ask) for package in ("coworker", "ww"))
    assert old.stdout == new.stdout and json.loads(old.stdout)["id"] == 1 and "error" not in json.loads(old.stdout), old


def test_a_module_that_is_not_there_is_named_as_it_was_asked_for():
    for asked in ("coworker.nothing", "coworker.places.nothing"):
        said = python(f"import {asked}")
        assert f"No module named '{asked}'" in said.stderr
    assert "No module named coworker.nothing" in python(["coworker.nothing"], "-m").stderr


def test_the_older_package_is_one_file():
    """A branch from before the rename adds its new files here; they belong in src/ww."""
    if (ROOT / ".git").exists():
        files = subprocess.run(["git", "ls-files", "src/coworker"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    else:  # a copy that `git archive` made holds the tracked files and what Python wrote
        files = [str(p.relative_to(ROOT)) for p in (ROOT / "src/coworker").rglob("*") if p.is_file() and p.suffix != ".pyc"]
    assert files == ["src/coworker/__init__.py"]


def test_the_wheel_has_both_packages(tmp_path):
    source, wheels, installed = tmp_path / "source", tmp_path / "wheels", tmp_path / "installed"
    shutil.copytree(ROOT / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    shutil.copy(ROOT / "pyproject.toml", source)
    wheels.mkdir()
    built = subprocess.run([sys.executable, "-c", f"from setuptools import build_meta; build_meta.build_wheel({str(wheels)!r})"],
                           cwd=source, capture_output=True, text=True, timeout=300)
    assert built.returncode == 0, built.stderr
    # All in it is Python, so to install it is to unpack it.
    shutil.unpack_archive(next(wheels.glob("*.whl")), installed, "zip")
    said = python("import coworker.cli, ww.cli; assert coworker.cli is ww.cli; print(ww.__file__)", path=installed, cwd=tmp_path)
    assert said.stdout.strip() == str(installed / "ww/__init__.py"), said
    assert python(["coworker.settings", "hooks.notify"], "-m", path=installed, cwd=tmp_path).stdout == "true\n"
    assert {p.name for p in installed.iterdir() if p.suffix != ".dist-info"} == {"ww", "coworker"}
    agents = installed / "ww/dashboard/static/agents"
    for name in ("claude.svg", "openai.svg", "opencode.svg", "NOTICE.txt"):
        assert (agents / name).read_bytes() == (ROOT / "src/ww/dashboard/static/agents" / name).read_bytes()
    scripts = next(installed.glob("*.dist-info")).joinpath("entry_points.txt").read_text()
    assert "ww = ww.start:main" in scripts and "coworker = ww.cli:old_name" in scripts
    here = {p.relative_to(ROOT / "src/ww") for p in (ROOT / "src/ww").rglob("*") if p.suffix in (".html", ".js", ".css", ".tcss", ".conf")}
    assert here and not [p for p in here if not (installed / "ww" / p).is_file()]


@pytest.fixture(scope="module")
def before(tmp_path_factory):
    """src/ of the last version that has only the package `coworker`."""
    if subprocess.run(["git", "cat-file", "-e", f"{BEFORE}^{{commit}}"], cwd=ROOT, capture_output=True).returncode:
        assert not os.environ.get("CI"), "CI has to fetch the whole history"
        pytest.skip(f"this clone has no commit {BEFORE}")
    at = tmp_path_factory.mktemp("before")
    packed = subprocess.run(["git", "archive", BEFORE, "src"], cwd=ROOT, capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(at)], input=packed, check=True)
    return at / "src"


def program(path, text):
    path.write_text(f"#!/bin/sh\n{text}\n")
    path.chmod(0o755)


def python_of(source):
    """A line that starts a Python whose only walter-worker is the one in `source`: -S leaves out the editable install."""
    return f"PYTHONPATH={shlex.quote(os.pathsep.join([str(source), *SITE]))} exec {shlex.quote(sys.executable)} -S \"$@\""


@pytest.fixture(params=["new hooks, older build", "older hooks, new build", "both new"])
def mixed(request, home, before, tmp_path):
    """A session whose hooks and build are of different versions: the hooks of the plugin run what was built last."""
    shutil.rmtree(home / ".coworker")
    ours = places.make_folder()
    (ours / "bin").mkdir()
    now = ROOT / "src"
    build = before if "older build" in request.param else now
    program(ours / "bin/python", python_of(build))
    calls = tmp_path / "calls"
    for name in ("ww", "coworker"):
        program(ours / "bin" / name, f'echo "$*" >> {calls}')
    fakes = tmp_path / "fakes"
    program(fakes / "setsid", "exit 1")  # so work that arrives went through detach.py
    repo = tmp_path / "app"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "CLAUDE.local.md").write_text("<!-- FEATURE:search START -->\n<!-- FEATURE:search END -->\n")
    (ours / "project.yaml").write_text(f"projects:\n- name: app\n  local_path: {repo}\n")
    program(fakes / "claude", "echo '" + json.dumps([
        {"sessionId": f"{name}-0000-1", "name": name, "pid": 99999990 + n, "status": "idle", "cwd": str(repo),
         "startedAt": int(time.time() * 1000)} for n, name in enumerate(("me", "lead"))]) + "'")

    def hook(name, **more):
        said = json.dumps({"session_id": "me-0000-1", "cwd": str(repo), **more})
        package = before / "coworker" if "older hooks" in request.param else now / "ww"
        env = {k: v for k, v in os.environ.items() if k not in ("TMUX", "TMUX_PANE")}
        ran = subprocess.run(["bash", str(package / "analytics/hooks" / name)], input=said, capture_output=True, text=True,
                             cwd=repo, env=env, timeout=60)
        assert ran.returncode == 0, ran.stderr
        return ran.stdout

    def called(what):
        for _ in range(100):
            if calls.exists() and what in calls.read_text().splitlines():
                return True
            time.sleep(0.1)
        return False
    has = subprocess.run([str(ours / "bin/python"), "-c", "import ww"], capture_output=True).returncode == 0
    assert has is (build == now), "the stand-in for the older build has no package ww"
    hook.called, hook.ours = called, ours
    return hook


def test_a_message_is_answered_whatever_was_built(mixed):
    said = json.loads(mixed("on-user-prompt.sh", prompt="go on"))
    assert "lead (idle, id lead-000)" in said["hookSpecificOutput"]["additionalContext"]


def test_a_session_ends_whatever_was_built(mixed):
    mixed("on-session-end.sh")
    assert mixed.called("memory capture") and mixed.called("handoff auto")


def test_a_session_starts_whatever_was_built(mixed):
    said = json.loads(mixed("on-session-start.sh", source="startup"))
    assert "run this in a terminal: ww setup" in said["systemMessage"], "it read tmux_block of the package"
    assert mixed.called("memory fetch-model")
