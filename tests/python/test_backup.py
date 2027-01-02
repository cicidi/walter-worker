"""Tests for the backup layer (F-BACKUP)."""
from __future__ import annotations

import errno
import multiprocessing
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, current_thread

import pytest

from ww import backup, folder_move


@pytest.fixture
def fake_backup_root(tmp_path, monkeypatch):
    root = tmp_path / "backups"
    monkeypatch.setattr(backup, "BACKUP_ROOT", root)
    # snapshot/restore mirror ABSOLUTE paths, so we must work under a real
    # absolute tmp tree — tmp_path already is one. Restore writes under '/',
    # so we point HOME-derived absolute paths at the tmp tree instead by
    # monkeypatching _mirror's resolution via a fake home.
    return root


def test_snapshot_round_trips_two_files(fake_backup_root, tmp_path):
    a = tmp_path / "a.txt"
    b = tmp_path / "nested" / "b.txt"
    a.write_text("hello", encoding="utf-8")
    b.parent.mkdir(parents=True)
    b.write_text("world", encoding="utf-8")

    dest = backup.snapshot([a, b], "test")

    assert dest.is_dir()
    assert (dest / str(a).lstrip("/")).read_text() == "hello"
    assert (dest / str(b).lstrip("/")).read_text() == "world"


def test_snapshot_skips_nonexistent_without_error(fake_backup_root, tmp_path):
    a = tmp_path / "exists.txt"
    a.write_text("x", encoding="utf-8")
    ghost = tmp_path / "nope.txt"

    dest = backup.snapshot([a, ghost], "skip")

    assert (dest / str(a).lstrip("/")).exists()
    # ghost simply absent, no exception raised
    assert not (dest / str(ghost).lstrip("/")).exists()


def test_label_appears_in_dirname(fake_backup_root, tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("x", encoding="utf-8")

    dest = backup.snapshot([f], "my-label-7")

    assert "my-label-7" in dest.name


def test_invalid_label_rejected(fake_backup_root, tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("x", encoding="utf-8")

    with pytest.raises(ValueError):
        backup.snapshot([f], "../escape")


def test_restore_by_full_dir_round_trips(fake_backup_root, tmp_path):
    # restore mirrors back to ABSOLUTE paths; to keep the test hermetic we
    # monkeypatch restore's '/' base to tmp_path via a fake filesystem root.
    f = tmp_path / "orig.txt"
    f.write_text("payload", encoding="utf-8")

    dest = backup.snapshot([f], "roundtrip")
    # mutate original
    f.write_text("CHANGED", encoding="utf-8")

    # restore will write to the original absolute path (/.../orig.txt)
    restored = backup.restore(dest)

    assert any(p.resolve() == f.resolve() for p in restored)
    assert f.read_text() == "payload"  # back to snapshot content


def test_snapshot_backs_up_directory(fake_backup_root, tmp_path):
    """snapshot handles directory paths (copytree branch)."""
    d = tmp_path / "mydir"
    d.mkdir()
    (d / "file.txt").write_text("content", encoding="utf-8")

    dest = backup.snapshot([d], "dir-backup")
    assert dest.is_dir()
    assert (dest / str(d).lstrip("/") / "file.txt").read_text() == "content"


def test_restore_by_bare_label(fake_backup_root, tmp_path):
    """restore accepts a bare label and finds the newest matching backup."""
    f = tmp_path / "data.txt"
    f.write_text("v1", encoding="utf-8")
    dest = backup.snapshot([f], "bare-test")

    assert dest.name.endswith("-bare-test")
    restored = backup.restore("bare-test")
    assert any(p.resolve() == f.resolve() for p in restored)


def test_a_folder_named_like_the_label_is_not_the_backup(fake_backup_root, tmp_path, monkeypatch):
    a = tmp_path / "a.txt"
    a.write_text("old", encoding="utf-8")
    dest = backup.snapshot([a], "setup")
    a.write_text("new", encoding="utf-8")
    (tmp_path / "setup").mkdir()
    monkeypatch.chdir(tmp_path)

    backup.restore("setup")
    assert a.read_text(encoding="utf-8") == "old"

    # The folder of a snapshot can still be given by its relative path.
    a.write_text("new", encoding="utf-8")
    backup.restore(dest.relative_to(tmp_path))
    assert a.read_text(encoding="utf-8") == "old"


def test_a_second_snapshot_in_the_same_second_keeps_the_first(fake_backup_root, tmp_path):
    """The folder's name has seconds only, and the first copy is the one the user wants back."""
    f = tmp_path / "settings.json"
    f.write_text("the original")
    made = [backup.snapshot([f], "json-sync")]
    for n in range(3):
        f.write_text(f"change {n}")
        made.append(backup.snapshot([f], "json-sync"))
    kept = [(d / str(f.resolve()).lstrip("/")).read_text() for d in made]
    assert kept == ["the original", "change 0", "change 1", "change 2"]
    assert made == sorted(made) and all(backup.is_snapshot(d) for d in made)


@pytest.mark.parametrize("same_file", [True, False])
def test_overlapping_snapshots_preserve_copy_order(fake_backup_root, tmp_path, monkeypatch, same_file):
    clock = [1_800_000_000.0]
    monkeypatch.setattr(backup.time, "time", lambda: clock[0])
    first_path = tmp_path / "config.toml"
    second_path = first_path if same_file else tmp_path / "other.toml"
    first_path.write_text("first")
    first_copied = Event()
    second_at_lock = Event()
    second_waited = Event()
    finish_first = Event()
    first_thread = None
    copy = shutil.copy2
    flock = backup.fcntl.flock

    def copy_then_pause(source, target):
        copy(source, target)
        if target.read_text() == "first":
            first_copied.set()
            assert finish_first.wait(10)

    def observe_lock(fd, operation):
        if current_thread() is first_thread:
            flock(fd, operation)
            return
        try:
            flock(fd, operation | backup.fcntl.LOCK_NB)
        except BlockingIOError:
            second_waited.set()
            second_at_lock.set()
            flock(fd, operation)
        else:
            second_at_lock.set()

    def save_first():
        nonlocal first_thread
        first_thread = current_thread()
        return backup.snapshot([first_path], "codex-sync", trim=False)

    monkeypatch.setattr(shutil, "copy2", copy_then_pause)
    monkeypatch.setattr(backup.fcntl, "flock", observe_lock)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(save_first)
        try:
            assert first_copied.wait(10)
            second_path.write_text("second")
            clock[0] += backup.RUN_S + 1
            second = pool.submit(backup.snapshot, [second_path], "codex-sync", trim=False)
            assert second_at_lock.wait(10)
            if not second_waited.is_set():
                second.result(timeout=10)
        finally:
            finish_first.set()
        first_dest = first.result(timeout=10)
        second_dest = second.result(timeout=10)

    assert backup.find("codex-sync") == second_dest
    assert first_dest < second_dest
    assert (first_dest / backup._mirror(first_path)).read_text() == "first"
    assert (second_dest / backup._mirror(second_path)).read_text() == "second"
    assert second_waited.is_set()


def test_two_processes_keep_every_snapshot_in_one_second(fake_backup_root, tmp_path, monkeypatch):
    monkeypatch.setattr(backup.time, "time", lambda: 1_800_000_000.0)
    shared = tmp_path / "config.toml"
    shared.write_text("shared configuration")
    ctx = multiprocessing.get_context("fork")
    start = ctx.Barrier(2)

    def take_snapshots(report):
        start.wait(timeout=10)
        folders = [backup.snapshot([shared], "codex-sync", trim=False, quiet=True) for _ in range(8)]
        report.send(folders)
        report.close()

    channels = [ctx.Pipe(duplex=False) for _ in range(2)]
    processes = [ctx.Process(target=take_snapshots, args=(sender,)) for _, sender in channels]
    for process in processes:
        process.start()
    try:
        folders = []
        for reader, sender in channels:
            sender.close()
            assert reader.poll(10)
            folders.extend(reader.recv())
        assert len(set(folders)) == 16
        assert list(sorted(folders)) == backup._labelled("codex-sync")
        assert all((d / backup._mirror(shared)).read_text() == "shared configuration" for d in folders)
    finally:
        for process in processes:
            process.join(timeout=2)
            if process.is_alive():
                process.kill()
                process.join(timeout=2)
        for reader, sender in channels:
            reader.close()
            sender.close()


def test_files_changed_in_one_run_are_restored_as_one(fake_backup_root, tmp_path):
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    for run in ("1", "2"):  # the second run comes within the same second
        for f in (a, b):
            f.write_text(run)
            backup.snapshot([f], "json-sync")
            f.write_text("changed")
    assert len(backup.restore("json-sync")) == 2
    assert (a.read_text(), b.read_text()) == ("2", "2")


def test_one_run_is_restored_as_one_when_the_second_changes_under_it(fake_backup_root, tmp_path, monkeypatch):
    """The first file was copied in one second and the next file in the one after: only the later came back."""
    a, b, c = (tmp_path / f"{n}.json" for n in "abc")
    clock = [1_800_000_000.0]
    monkeypatch.setattr(backup.time, "time", lambda: clock[0])
    for f in (a, b):
        f.write_text("before")
        backup.snapshot([f], "json-sync")
        f.write_text("changed")
        clock[0] += 1.2
    assert len(backup.restore("json-sync")) == 2
    assert (a.read_text(), b.read_text()) == ("before", "before")
    clock[0] += 600  # a program that runs for hours: what it changes later is another run
    c.write_text("before")
    backup.snapshot([c], "json-sync")
    assert backup.restore("json-sync") == [c]


@pytest.mark.parametrize("with_history", [False, True])
def test_clock_rollback_keeps_newest_snapshot_separate(fake_backup_root, tmp_path, monkeypatch, with_history):
    first, second = tmp_path / "before.toml", tmp_path / "after.toml"
    first.write_text("before rollback")
    second.write_text("after rollback")
    label = "codex-sync"
    clock = 1_800_000_000
    monkeypatch.setattr(backup.time, "time", lambda: clock)
    previous = backup.snapshot([first], label)
    if with_history:
        for number in range(backup.KEEP_PER_LABEL - 1):
            stamp = f"{previous.name[:15]}.{981 + number:03}"
            (fake_backup_root / f"{stamp}-{label}").mkdir()

    clock -= 60
    current = backup.snapshot([second], label)

    expected_number = 1000 if with_history else 1
    assert current.name == f"{previous.name[:15]}.{expected_number:03}-{label}"
    assert backup.find(label) == current
    assert (current / backup._mirror(second)).read_text() == "after rollback"
    assert not (current / backup._mirror(first)).exists()
    assert len(list(fake_backup_root.iterdir())) == (backup.KEEP_PER_LABEL if with_history else 2)


def test_one_run_restores_both_files_after_clock_rollback(fake_backup_root, tmp_path, monkeypatch):
    old, first, second = (tmp_path / name for name in ("old.toml", "first.toml", "second.toml"))
    for path in (old, first, second):
        path.write_text("original")
    clock = 1_800_000_000
    monkeypatch.setattr(backup.time, "time", lambda: clock)
    previous = backup.snapshot([old], "codex-sync")

    clock -= 60
    current = backup.snapshot([first], "codex-sync")
    assert current != previous
    clock += 1
    assert backup.snapshot([second], "codex-sync") == current
    for path in (first, second):
        path.write_text("changed")

    assert set(backup.restore("codex-sync")) == {first, second}
    assert all(path.read_text() == "original" for path in (first, second))


def test_a_restore_can_be_undone_at_once(fake_backup_root, tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("old")
    saved = backup.snapshot([f], "sync")
    f.write_text("mine")
    backup.restore(saved)
    backup.restore("pre-restore")
    assert f.read_text() == "mine"


def test_a_label_names_only_its_own_backups(fake_backup_root, tmp_path, monkeypatch):
    f = tmp_path / "a.txt"
    for stamp, label in (("20260101-000000", "sync"), ("20260102-000000", "json-sync")):
        copy = fake_backup_root / f"{stamp}-{label}" / str(f.resolve()).lstrip("/")
        copy.parent.mkdir(parents=True)
        copy.write_text(label)
    (tmp_path / "sync").mkdir()  # a folder of that name here does not get in the way
    monkeypatch.chdir(tmp_path)
    backup.restore("sync")
    assert f.read_text() == "sync"
    with pytest.raises(FileNotFoundError):
        backup.restore("*")


def test_restore_nonexistent_backup_fails(fake_backup_root):
    """restore raises FileNotFoundError for nonexistent backup dir."""
    with pytest.raises(FileNotFoundError, match="Backup dir not found"):
        backup.restore("/nonexistent/path/to/backup")


def test_restore_bare_label_not_found(fake_backup_root):
    """restore with bare label that doesn't match any backup raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError, match="No backup matching label"):
        backup.restore("nonexistent-label-xyz")


class TestRetention:
    """Nothing pruned the backup directory.

    It reached 1623 directories and 137MB on the development machine — 894
    `json-sync` and 714 `upgrade`, one per changed write, over months. The rest
    were deliberate snapshots with one or two directories each, which is the
    distinction the policy uses: a label that accumulates is trimmed, one that
    does not is left alone.
    """

    def _root(self, tmp_path, monkeypatch):
        from ww import backup

        root = tmp_path / "backups"
        root.mkdir(parents=True)
        monkeypatch.setattr(backup, "BACKUP_ROOT", root)
        return backup, root

    def test_only_the_accumulating_label_is_trimmed(self, tmp_path, monkeypatch):
        backup, root = self._root(tmp_path, monkeypatch)
        for i in range(40):
            (root / f"202601{i % 28 + 1:02d}-{i % 24:02d}0000-json-sync").mkdir(exist_ok=True)
        for i in range(3):
            (root / f"2026010{i + 1}-120000-upgrade").mkdir()

        backup.prune()

        left = sorted(p.name for p in root.iterdir())
        assert sum("json-sync" in n for n in left) == backup.KEEP_PER_LABEL
        assert sum("upgrade" in n for n in left) == 3, "under the cap, left alone"

    def test_deliberate_snapshots_and_pristine_survive(self, tmp_path, monkeypatch):
        backup, root = self._root(tmp_path, monkeypatch)
        for i in range(40):
            (root / f"202601{i % 28 + 1:02d}-{i % 24:02d}0000-json-sync").mkdir(exist_ok=True)
        (root / "pristine").mkdir()
        (root / "pre-scanner-fix-20260925-030417").mkdir()

        backup.prune()

        names = {p.name for p in root.iterdir()}
        assert "pristine" in names
        assert "pre-scanner-fix-20260925-030417" in names

    def test_the_directory_just_written_is_kept(self, tmp_path, monkeypatch):
        backup, root = self._root(tmp_path, monkeypatch)
        target = tmp_path / "settings.json"
        target.write_text("{}")

        newest = None
        for _ in range(backup.KEEP_PER_LABEL + 5):
            newest = backup.snapshot([target], "json-sync")

        assert newest.exists(), "the snapshot just taken must not be pruned"


# ── restore: only real snapshots, and ~/.claude.json by key ────────────────


@pytest.fixture
def fake_home(fake_backup_root, tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home


def test_backup_code_under_test_is_this_checkout():
    """An editable install of another checkout would make every test here pass vacuously."""
    assert Path(backup.__file__).resolve().is_relative_to(Path(__file__).resolve().parents[2])


def test_restore_refuses_a_folder_snapshot_did_not_make(fake_backup_root, tmp_path):
    """A hand-made folder holds its files at the top level; they went to `/`."""
    hand_made = fake_backup_root / "pristine"
    hand_made.mkdir(parents=True)
    (hand_made / "CLAUDE.md").write_text("old", encoding="utf-8")

    with pytest.raises(ValueError, match="not made by a coworker snapshot"):
        backup.restore(hand_made)
    assert not Path("/CLAUDE.md").exists()


def test_restore_copies_what_it_overwrites_first(fake_backup_root, tmp_path):
    f = tmp_path / "orig.txt"
    f.write_text("payload", encoding="utf-8")
    dest = backup.snapshot([f], "roundtrip")
    f.write_text("CHANGED", encoding="utf-8")

    backup.restore(dest)

    kept = list(fake_backup_root.glob("*-pre-restore"))
    assert len(kept) == 1
    assert (kept[0] / str(f.resolve()).lstrip("/")).read_text() == "CHANGED"


def test_restore_puts_back_only_the_mcp_servers_of_claude_state(fake_home):
    import json

    state = fake_home / ".claude.json"
    state.write_text(json.dumps({"mcpServers": {"old": {"command": "a"}}, "numStartups": 3}))
    os.chmod(state, 0o600)
    dest = backup.snapshot([state], "json-sync")
    # sync changes the server list; Claude Code keeps writing its own keys
    state.write_text(json.dumps({"mcpServers": {"new": {"command": "b"}}, "numStartups": 9, "projects": {"/p": {}}}))

    restored = backup.restore(dest)

    now = json.loads(state.read_text())
    assert now == {"mcpServers": {"old": {"command": "a"}}, "numStartups": 9, "projects": {"/p": {}}}
    assert state.resolve() in [p.resolve() for p in restored]
    assert state.stat().st_mode & 0o777 == 0o600


def test_restore_removes_the_server_list_the_snapshot_did_not_have(fake_home):
    import json

    state = fake_home / ".claude.json"
    state.write_text(json.dumps({"numStartups": 3}))
    dest = backup.snapshot([state], "json-sync")
    state.write_text(json.dumps({"mcpServers": {"new": {}}, "numStartups": 4}))

    backup.restore(dest)

    assert json.loads(state.read_text()) == {"numStartups": 4}


def test_restore_leaves_claude_state_alone_when_it_does_not_parse(fake_home, monkeypatch):
    """A read that lands in the middle of Claude Code's own write must not replace the file."""
    import json

    monkeypatch.setattr(backup.time, "sleep", lambda s: None)
    state = fake_home / ".claude.json"
    state.write_text(json.dumps({"mcpServers": {}, "numStartups": 3}))
    dest = backup.snapshot([state], "json-sync")
    state.write_text('{"numStartups": 9, "proj')

    restored = backup.restore(dest)

    assert state.read_text() == '{"numStartups": 9, "proj'
    assert restored == []


def test_restore_copies_claude_state_whole_when_it_is_gone(fake_home):
    import json

    state = fake_home / ".claude.json"
    state.write_text(json.dumps({"mcpServers": {}, "numStartups": 3}))
    dest = backup.snapshot([state], "json-sync")
    state.unlink()

    backup.restore(dest)

    assert json.loads(state.read_text()) == {"mcpServers": {}, "numStartups": 3}


def test_restore_takes_only_a_folder_under_the_backups(fake_backup_root, tmp_path, monkeypatch):
    """Any folder of the right name was copied onto the paths it mirrors."""
    target = tmp_path / "a.txt"
    target.write_text("mine")
    made = backup.snapshot([target], "demo")
    target.write_text("changed")
    elsewhere = tmp_path / "20260101-000000-x"
    copy = elsewhere / str(target.resolve()).lstrip("/")
    copy.parent.mkdir(parents=True)
    copy.write_text("from outside")
    inside = made / "20260101-000000-x"
    inside.mkdir()
    monkeypatch.chdir(tmp_path)
    for given in (elsewhere, elsewhere.name, f"../{elsewhere.name}", inside, fake_backup_root):
        with pytest.raises((FileNotFoundError, ValueError)):
            backup.restore(given)
    assert target.read_text() == "changed"
    (tmp_path / "link").symlink_to(fake_backup_root)
    backup.restore(tmp_path / "link" / made.name)
    assert target.read_text() == "mine"


# ── a copy that could not be made, and one that is cut off ──────────────────

def _full_disk(monkeypatch, of):
    """From now on, copying `of` ends in the middle, as it does when the disk is full."""
    whole = shutil.copy2

    def cut(source, target, **how):
        if Path(source).name != of:
            return whole(source, target, **how)
        Path(target).write_text(Path(source).read_text()[:5])
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(shutil, "copy2", cut)


def test_a_copy_that_is_cut_off_is_no_copy(fake_backup_root, tmp_path, monkeypatch):
    held = tmp_path / "a.json"
    held.write_text('{"first": true}')
    good = backup.snapshot([held], "config")
    monkeypatch.setattr(backup, "RUN_S", 0)
    _full_disk(monkeypatch, "a.json")
    with pytest.raises(OSError):
        backup.snapshot([held], "config")
    assert backup.find("config") == good
    assert [d.name for d in fake_backup_root.iterdir()] == [good.name], "nothing half made is left"


@pytest.mark.parametrize("error", [OSError("disk error"), KeyboardInterrupt()])
def test_an_interrupted_merge_leaves_the_published_snapshot_whole(fake_backup_root, tmp_path, monkeypatch, error):
    tmux, codex, other = (tmp_path / name for name in ("tmux.conf", "config.toml", "other.toml"))
    for file in (tmux, codex, other):
        file.write_text(file.name)
    monkeypatch.setattr(backup.time, "time", lambda: 1_800_000_000)
    published = backup.snapshot([tmux], "setup")
    replace = os.replace
    replacements = []

    def interrupted(source, target):
        replacements.append(source)
        if len(replacements) == 2:
            raise error
        replace(source, target)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupted)
        with pytest.raises(type(error)):
            backup.snapshot([codex, other], "setup")

    assert len(replacements) == 2
    assert list(fake_backup_root.iterdir()) == [published]
    assert (published / backup._mirror(tmux)).read_text() == tmux.name
    assert all(not (published / backup._mirror(file)).exists() for file in (codex, other))
    assert backup.snapshot([codex, other], "setup") == published
    assert all((published / backup._mirror(file)).read_text() == file.name for file in (tmux, codex, other))


def test_a_merge_requires_atomic_exchange_of_the_complete_snapshot(fake_backup_root, tmp_path, monkeypatch):
    tmux, codex = tmp_path / "tmux.conf", tmp_path / "config.toml"
    tmux.write_text("old tmux settings")
    codex.write_text("old Codex settings")
    monkeypatch.setattr(backup.time, "time", lambda: 1_800_000_000)
    published = backup.snapshot([tmux], "setup")

    def exchange_unavailable(staged, dest):
        assert dest == published
        assert (staged / backup._mirror(tmux)).read_text() == "old tmux settings"
        assert (staged / backup._mirror(codex)).read_text() == "old Codex settings"
        assert not (dest / backup._mirror(codex)).exists()
        raise OSError(errno.EOPNOTSUPP, "Atomic exchange unavailable")

    monkeypatch.setattr(folder_move, "_swap", exchange_unavailable)
    with pytest.raises(OSError, match="Atomic exchange unavailable"):
        backup.snapshot([codex], "setup")

    assert list(fake_backup_root.iterdir()) == [published]
    assert (published / backup._mirror(tmux)).read_text() == "old tmux settings"
    assert not (published / backup._mirror(codex)).exists()


def test_the_settings_are_put_back_in_one_step_or_not_at_all(fake_backup_root, fake_home, monkeypatch):
    """A hook that reads half a file would take every default."""
    from ww import settings

    file = settings.user_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text('{"memory": {"capture": false}}')
    backup.snapshot([file], "config")
    file.write_text('{"memory": {"capture": false}, "llm": {"timeout": 60}}')
    before, whole = file.read_text(), os.replace

    def cut(source, target, *args, **how):  # the way back only: the copy of what is there now is whole
        if Path(target) != file.resolve():
            return whole(source, target, *args, **how)
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(os, "replace", cut)
    with pytest.raises(OSError):
        backup.restore("config")
    assert file.read_text() == before and not list(file.parent.glob("*.tmp"))


@pytest.mark.parametrize("text", ['{"mem', "", "[]"])
def test_a_copy_of_the_settings_that_is_none_is_not_put_back(fake_backup_root, fake_home, text):
    from ww import settings

    file = settings.user_file()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    copy = backup.snapshot([file], "config")
    file.write_text('{"memory": {"capture": false}}')
    with pytest.raises(ValueError, match="not put back"):
        backup.restore("config")
    assert file.read_text() == '{"memory": {"capture": false}}' and [d.name for d in fake_backup_root.iterdir()] == [copy.name]


def test_the_names_of_many_copies_stay_at_the_time_they_were_made(fake_backup_root, tmp_path):
    held = tmp_path / "a.json"
    for n in range(30):
        held.write_text(str(n))
        newest = backup.snapshot([held], "config")
        assert backup.find("config") == newest and (newest / str(held).lstrip("/")).read_text() == str(n)
    assert newest.name[:15] <= time.strftime("%Y%m%d-%H%M%S")
    assert len(list(fake_backup_root.iterdir())) == backup.KEEP_PER_LABEL
    backup.restore(newest.name)
    assert held.read_text() == "29"


def test_the_settings_come_back_while_somebody_changes_them_all_the_time(fake_backup_root, fake_home):
    import threading

    from ww import settings

    settings.set_user("llm.timeout", 60)
    settings.set_user("llm.timeout", 61)
    stop = threading.Event()

    def writer():
        n = 0
        while not stop.is_set():
            n += 1
            settings.set_user("llm.timeout", 100 + n % 500)
    other = threading.Thread(target=writer)
    other.start()
    try:
        for _ in range(20):
            backup.restore("config")
    finally:
        stop.set()
        other.join()
    assert settings.get("llm.timeout") >= 60
