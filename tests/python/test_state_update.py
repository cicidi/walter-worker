"""G9 tests: state-update opt-in gate + per-day file."""
import datetime

import pytest
from click.testing import CliRunner

from coworker import places
from coworker.cli import main


def test_state_update_noop_outside_coworker(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    runner = CliRunner()
    result = runner.invoke(main, ["state-update"], catch_exceptions=False)
    assert result.exit_code == 0
    assert not (tmp_path / "docs").exists()


@pytest.mark.parametrize("folder", places.FOLDERS)
def test_state_update_activates_in_a_project_with_our_folder(tmp_path, monkeypatch, folder):
    (tmp_path / folder).mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    runner = CliRunner()
    result = runner.invoke(main, ["state-update"], catch_exceptions=False)
    assert result.exit_code == 0
    state_dir = tmp_path / "docs" / "state"
    assert state_dir.is_dir()
    files = list(state_dir.glob("state-*.md"))
    assert len(files) == 1
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    assert today in files[0].name


def test_two_stops_one_file(tmp_path, monkeypatch):
    (tmp_path / ".ww").mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    runner = CliRunner()
    runner.invoke(main, ["state-update"], catch_exceptions=False)
    runner.invoke(main, ["state-update"], catch_exceptions=False)
    state_dir = tmp_path / "docs" / "state"
    assert state_dir.is_dir()
    files = list(state_dir.glob("state-*.md"))
    assert len(files) == 1
    content = files[0].read_text()
    assert content.count("## Update —") == 1
