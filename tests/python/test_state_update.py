"""G9 tests: state-update opt-in gate + per-day file."""
import datetime

import pytest
from click.testing import CliRunner

from ww import places
from ww.cli import main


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
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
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
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    runner = CliRunner()
    runner.invoke(main, ["state-update"], catch_exceptions=False)
    runner.invoke(main, ["state-update"], catch_exceptions=False)
    state_dir = tmp_path / "docs" / "state"
    assert state_dir.is_dir()
    files = list(state_dir.glob("state-*.md"))
    assert len(files) == 1
    content = files[0].read_text()
    assert content.count("## Update —") == 1


@pytest.mark.parametrize("folder", places.FOLDERS)
def test_the_home_folder_is_no_project(tmp_path, monkeypatch, folder):
    """Every machine has ~/.ww, so a folder of the user's that is not managed must not get a note into the home folder."""
    (tmp_path / folder).mkdir()
    repo = tmp_path / "other-repo"
    repo.mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    for at in (repo, tmp_path):
        monkeypatch.chdir(at)
        assert CliRunner().invoke(main, ["state-update"], catch_exceptions=False).output == ""
    assert not (tmp_path / "docs").exists() and not (repo / "docs").exists()
    (repo / "CLAUDE.local.md").touch()
    monkeypatch.chdir(repo)
    CliRunner().invoke(main, ["state-update"], catch_exceptions=False)
    assert len(list((repo / "docs" / "state").glob("state-*.md"))) == 1


def test_the_first_summary_is_written_too(tmp_path, monkeypatch):
    (tmp_path / "CLAUDE.local.md").touch()
    monkeypatch.chdir(tmp_path)
    for said in ("first", "second"):
        CliRunner().invoke(main, ["state-update", "task", "-s", said], catch_exceptions=False)
    text = (tmp_path / "docs/state/state-task.md").read_text(encoding="utf-8")
    assert text.startswith("# Task State: task\n") and text.index("## Progress") < text.index("first") < text.index("second")


@pytest.mark.parametrize("task, name", [("feat/login", "state-feat-login.md"), ("../../../out", "state-..-..-..-out.md")])
def test_a_slash_in_the_task_makes_no_folder(tmp_path, monkeypatch, task, name):
    (tmp_path / "CLAUDE.local.md").touch()
    monkeypatch.chdir(tmp_path)
    CliRunner().invoke(main, ["state-update", task], catch_exceptions=False)
    assert [str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*.md")
            if p.name != "CLAUDE.local.md"] == [f"docs/state/{name}"]
