"""Changes of the settings file that do not get lost (core-cli IMPL-W, TST-BK to TST-BQ)."""
from __future__ import annotations

import fcntl
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import backup, config, places, settings, settings_page
from ww.cli import main


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in places.both_names({key.env: "" for key in settings.KEYS if key.env} | {settings.FILE_ENV: ""}):
        monkeypatch.delenv(name, raising=False)
    places.make_folder()
    monkeypatch.setattr(config, "GLOBAL_DIR", home / ".ww")
    monkeypatch.setattr(config, "GLOBAL_CONFIG", home / ".ww" / "coworker.yaml")
    return home


@pytest.fixture
def file(home):
    return home / ".ww" / "walter-worker.json"


def copies():
    return sorted(p for p in backup.BACKUP_ROOT.glob("*-config")) if backup.BACKUP_ROOT.is_dir() else []


def left_behind(file):
    """What a write left beside the file, apart from the lock and the marker of the folder."""
    return [p.name for p in file.resolve().parent.iterdir() if p.name.endswith(".tmp")]


class held:
    """Another program that holds the lock of the file; `after` seconds it lets go."""

    def __init__(self, file, after=None):
        self.path, self.after = file.resolve().with_name(f".{file.resolve().name}.lock"), after

    def __enter__(self):
        self.lock = open(self.path, "a")
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        if self.after:
            threading.Timer(self.after, self.lock.close).start()

    def __exit__(self, *_exc):
        self.lock.close()


# ── TST-BK: two writers ─────────────────────────────────────────────────────

WRITER = """
import sys
from pathlib import Path
from ww import backup, settings
backup.BACKUP_ROOT = Path(sys.argv[3])
for n in range(1, 301):
    settings.set_user(sys.argv[1], int(sys.argv[2]) + n)
"""


@pytest.mark.parametrize("linked", [False, True], ids=["one name", "one of them through a link"])
def test_two_programs_lose_no_change(home, file, tmp_path, linked):
    """Two processes with 300 changes each to different settings, ten times."""
    file.write_text("{}\n")
    other = tmp_path / "elsewhere" / "linked.json"
    other.parent.mkdir()
    other.symlink_to(file)
    env = {**os.environ, "PYTHONPATH": str(Path(settings.__file__).parents[1])}
    for run in range(10):
        started = [subprocess.Popen([sys.executable, "-c", WRITER, name, str(base), str(tmp_path / "copies")], stderr=subprocess.PIPE,
                                    env=env | ({"WW_CONFIG": str(other)} if linked and base else {}))
                   for name, base in (("llm.timeout", 0), ("memory.skill_threshold", 100))]
        said = [p.communicate(timeout=100)[1].decode() for p in started]
        assert [p.returncode for p in started] == [0, 0], (run, said)
        assert json.loads(file.read_text()) == {"llm": {"timeout": 300}, "memory": {"skill_threshold": 400}}, run
        settings.set_user("llm.timeout", 1)
        settings.set_user("memory.skill_threshold", 1)


# ── TST-BL: the value that was seen ─────────────────────────────────────────


def test_a_setting_that_was_changed_meanwhile_is_not_written_over(file):
    settings.set_user("llm.timeout", 60)
    seen = settings.get("llm.timeout")
    file.write_text('{"llm": {"timeout": 90}}')  # by hand
    with pytest.raises(settings.Changed, match="llm.timeout.*changed"):
        settings.set_user("llm.timeout", 30, was=seen)
    assert file.read_text() == '{"llm": {"timeout": 90}}'


def test_another_setting_that_was_changed_meanwhile_is_kept(file):
    seen = settings.get("llm.timeout")
    file.write_text('{"profile": "personal"}')
    settings.set_user("llm.timeout", 30, was=seen)
    assert json.loads(file.read_text()) == {"profile": "personal", "llm": {"timeout": 30}}


def test_of_the_seats_the_users_own_are_compared(file):
    mine = {"mine": "claude:claude-haiku-5-5"}
    settings.set_user("ask.seats", mine, was={}, confirmed=True)
    settings.set_user("ask.seats", {}, was=mine)
    with pytest.raises(settings.Changed):
        settings.set_user("ask.seats", {}, was=mine)


# ── TST-BM: the lock ────────────────────────────────────────────────────────


def test_a_command_waits_says_so_and_then_writes(file, monkeypatch):
    with held(file, after=0.5):
        done = CliRunner().invoke(main, ["config", "set", "llm.timeout", "60"])
    assert done.exit_code == 0 and "Waiting for another ww" in done.output
    assert settings.get("llm.timeout") == 60


def test_a_command_gives_up_and_changes_nothing(file, monkeypatch):
    assert config.LOCK_PATIENCE == 30 and settings.PAGE_PATIENCE == 2
    monkeypatch.setattr(config, "LOCK_PATIENCE", 0.3)
    with held(file):
        done = CliRunner().invoke(main, ["config", "set", "llm.timeout", "60"])
    assert done.exit_code == 1 and "Nothing was changed" in done.output
    assert not file.exists() and copies() == []


def test_a_page_waits_a_shorter_time_and_is_refused(home, file, monkeypatch, capfd):
    monkeypatch.setattr(settings, "PAGE_PATIENCE", 0.3)
    with held(file):
        begun = time.monotonic()
        with pytest.raises(settings.Busy):
            settings_page.change("hooks.peers", {"was": True, "value": False}, in_browser=True)
        assert time.monotonic() - begun < 5
    assert "Waiting" not in "".join(capfd.readouterr()), "nobody reads the output of the dashboard"
    settings_page.change("hooks.peers", {"was": True, "value": False}, in_browser=True)
    assert settings.get("hooks.peers") is False


# ── TST-BN: a file that cannot be changed ───────────────────────────────────


@pytest.mark.parametrize("text", ['{"llm": {"timeout": 60},}', '["llm"]', '{"llm": "off"}'], ids=["no JSON", "a list", "llm is a text"])
def test_a_damaged_file_stays_as_it_is(file, text):
    file.write_text(text)
    for change in (lambda: settings.set_user("llm.timeout", 30), lambda: settings.set_user("llm.fallback", "gemini")):
        with pytest.raises(settings.Damaged) as refused:
            change()
        assert str(file) in str(refused.value)
    assert file.read_text() == text and copies() == [] and left_behind(file) == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write everything")
@pytest.mark.parametrize("closed", ["file", "folder"])
def test_a_file_that_may_not_be_written_stays_as_it_is(home, file, tmp_path, monkeypatch, closed):
    real = tmp_path / "closed" / "ww.json"
    real.parent.mkdir()
    real.write_text('{"profile": "personal"}')
    file.symlink_to(real)
    settings.set_user("llm.timeout", 20)  # so the lock is there already
    before, kept = real.read_bytes(), len(copies())
    at = real if closed == "file" else real.parent
    at.chmod(0o444 if closed == "file" else 0o555)
    try:
        with pytest.raises(settings.Damaged) as refused:
            settings.set_user("llm.timeout", 30)
        assert ".json" in str(refused.value) and "ermission denied" in str(refused.value)
        assert real.read_bytes() == before and len(copies()) == kept and left_behind(file) == []
    finally:
        at.chmod(0o755)


def test_a_link_that_leads_nowhere_is_not_followed(home, file):
    file.symlink_to(home / "dotfiles" / "gone.json")
    with pytest.raises(settings.Damaged, match="leads nowhere"):
        settings.set_user("llm.timeout", 30)
    assert file.is_symlink() and not (home / "dotfiles").exists()


# ── TST-BO: the copy before a change ────────────────────────────────────────


def restore_config():
    return CliRunner().invoke(main, ["restore", "config", "--yes"])


def test_the_file_is_copied_before_a_change_and_comes_back(file):
    settings.set_user("llm.timeout", 60)
    assert copies() == [], "there was nothing to copy before the very first change"
    file.write_text('{ "llm": {"timeout": 70} }')  # not written as ww writes it
    before = file.read_bytes()
    settings.set_user("llm.timeout", 80)
    assert len(copies()) == 1
    for refused in ("no number", 0):
        with pytest.raises(settings.Refused):
            settings.set_user("llm.timeout", refused)
    settings.set_user("llm.timeout", 80)
    assert len(copies()) == 1, "neither a refused change nor one that changes nothing makes a copy"
    done = restore_config()
    assert done.exit_code == 0, done.output
    assert file.read_bytes() == before


def test_at_most_twenty_copies_stay(file):
    for seconds in range(1, 27):
        settings.set_user("llm.timeout", seconds)
    assert len(copies()) == backup.KEEP_PER_LABEL == 20
    restore_config()
    assert settings.get("llm.timeout") == 25


def test_a_change_says_nothing_of_the_copy_to_a_script(file, capfd):
    """setup/opencode-cursor.sh takes what is printed for the answer."""
    settings.set_user("profile", "work")
    settings.set_user("profile", "personal")
    assert len(copies()) == 1 and capfd.readouterr() == ("", "")


def test_going_back_waits_for_the_lock(file, monkeypatch):
    settings.set_user("llm.timeout", 60)
    settings.set_user("llm.timeout", 70)
    monkeypatch.setattr(config, "LOCK_PATIENCE", 0.3)
    with held(file):
        done = restore_config()
    assert done.exit_code == 1 and "Nothing was changed" in done.output and settings.get("llm.timeout") == 70
    monkeypatch.setattr(config, "LOCK_PATIENCE", 30)
    with held(file, after=0.5):
        assert restore_config().exit_code == 0
    assert settings.get("llm.timeout") == 60


# ── TST-BP: what is kept ────────────────────────────────────────────────────


def test_a_name_that_nobody_knows_is_kept_and_named(file):
    file.write_text('{"of": {"tomorrow": 1}, "llm": {"later": true}}')
    settings.set_user("llm.timeout", 60)
    assert json.loads(file.read_text()) == {"of": {"tomorrow": 1}, "llm": {"later": True, "timeout": 60}}
    assert {p.key for p in settings.explain()[1]} == {"of.tomorrow", "llm.later"}


def test_the_mode_and_the_link_stay(home, file):
    file.write_text("{}")
    file.chmod(0o640)
    settings.set_user("llm.timeout", 60)
    assert file.stat().st_mode & 0o777 == 0o640
    real = home / "dotfiles" / "ww.json"
    real.parent.mkdir()
    shutil.move(file, real)
    file.symlink_to(real)
    settings.set_user("llm.timeout", 70)
    assert file.is_symlink() and json.loads(real.read_text()) == {"llm": {"timeout": 70}}
    assert (real.parent / ".ww.json.lock").exists(), "two names of one file have one lock"


def test_a_new_file_is_for_its_user_only(file):
    settings.set_user("llm.timeout", 60)
    assert file.stat().st_mode & 0o777 == 0o600


# ── TST-BQ: back to the default ─────────────────────────────────────────────


def test_a_setting_is_taken_out_of_the_file_however_it_was_written(file):
    file.write_text('{"llm": {"timeout": 60, "model": "sonnet"}, "output.language": "English"}')
    assert settings.to_default("llm.timeout") == 120 and settings.to_default("output.language") == ""
    assert json.loads(file.read_text()) == {"llm": {"model": "sonnet"}}
    assert settings.find("llm.timeout").layer == settings.find("output.language").layer == "default"


def test_a_default_that_an_older_place_would_hide_is_written(home, file):
    """An older ww asks its older place when the file does not name the setting."""
    (home / ".ww" / "coworker.yaml").write_text("sdd_scope: all\noptions:\n  cloud_llm: deepseek\n")
    (home / ".ww" / "notify-off").touch()
    (home / ".ww" / "memory" / "feature-notes").mkdir(parents=True)
    (home / ".ww" / "memory" / "feature-notes" / "off").touch()
    defaults = {"llm.fallback": "off", "hooks.sdd_scope": "catalog", "hooks.notify": True, "memory.feature_notes": True}
    for name, default in defaults.items():
        assert settings.find(name).layer == "old" and settings.get(name) != default
        assert settings.to_default(name) == default
        assert settings.find(name) == settings.Value(name, default, str(file), "user")


def test_without_a_tracker_in_the_file_the_option_counts_again(home):
    (home / ".ww" / "coworker.yaml").write_text("options:\n  tracker_repo: me/tickets\n")
    settings.set_user("tracker.project", "me/other", confirmed=True)
    assert settings.to_default("tracker.project", confirmed=True) == "me/tickets"
    assert "tracker_repo" in settings.find("tracker.project").source


def test_back_to_the_default_is_refused_like_any_change(file):
    settings.set_user("llm.timeout", 60)
    with pytest.raises(settings.Changed):
        settings.to_default("llm.timeout", was=61)
    file.write_text("{,}")
    with pytest.raises(settings.Damaged):
        settings.to_default("llm.timeout")
