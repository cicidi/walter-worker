"""Tests for ww init --project (mkdir; no CLAUDE.md write)."""
from click.testing import CliRunner

from ww import places
from ww.cli import main


def test_init_project_creates_the_projects_folder(tmp_path, monkeypatch):
    """Fresh init on empty dir creates .ww/coworker.yaml (mkdir fix)."""
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    # confirm "Create project config?" -> y (default)
    result = runner.invoke(main, ["init", "--project"], input="y\n")
    assert result.exit_code == 0, f"init failed: {result.output}"
    assert (tmp_path / ".ww" / "coworker.yaml").exists()


def test_init_project_writes_no_claude_md(tmp_path, monkeypatch):
    """init writes CLAUDE.local.md, never CLAUDE.md (DSGN-F), on a first run and a re-run."""
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(main, ["init", "--project"], input="y\n")
        assert result.exit_code == 0, f"init failed: {result.output}"
        assert not (tmp_path / "CLAUDE.md").exists()
        assert (tmp_path / "CLAUDE.local.md").exists()


def test_init_leaves_a_handwritten_claude_md_alone(tmp_path, monkeypatch):
    """A CLAUDE.md the user wrote is neither rewritten nor backed up."""
    monkeypatch.chdir(tmp_path)
    from ww import backup as bu
    monkeypatch.setattr(bu, "BACKUP_ROOT", tmp_path / ".ww" / "backups")

    original = "# My Hand-Written Notes\n\nimportant content\n"
    (tmp_path / "CLAUDE.md").write_text(original, encoding="utf-8")

    result = CliRunner().invoke(main, ["init", "--project"], input="y\n")
    assert result.exit_code == 0, f"init failed: {result.output}"
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == original
    # It says how the other agents get these rules, and only until they do.
    hint = "mv CLAUDE.md AGENTS.md && echo @AGENTS.md > CLAUDE.md"
    assert hint in result.output
    (tmp_path / "AGENTS.md").write_text(original, encoding="utf-8")
    assert hint not in CliRunner().invoke(main, ["init", "--project"], input="y\n").output


def test_a_second_init_keeps_the_users_own_config(tmp_path, monkeypatch):
    """The template holds nothing that was found by the scan, so writing it again could only lose settings."""
    monkeypatch.chdir(tmp_path)
    assert CliRunner().invoke(main, ["init", "--project"], input="y\n").exit_code == 0
    config = tmp_path / ".ww" / "coworker.yaml"
    mine = 'version: "1"\nmcp:\n  - name: mine\n    command: x\n'
    config.write_text(mine, encoding="utf-8")
    result = CliRunner().invoke(main, ["init", "--project"], input="y\n")
    assert result.exit_code == 0, result.output
    assert config.read_text(encoding="utf-8") == mine
    assert "Already exists" in result.output


def test_a_project_that_has_a_folder_of_the_old_name_keeps_it(tmp_path, monkeypatch):
    """Its own settings are there; a second folder beside it would only split them (ARD-Q)."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / places.OLD_FOLDER).mkdir()
    assert CliRunner().invoke(main, ["init", "--project"], input="y\n").exit_code == 0
    assert (tmp_path / places.OLD_FOLDER / "coworker.yaml").exists() and not (tmp_path / places.FOLDER).exists()
