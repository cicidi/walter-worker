"""One git worktree per feature: `coworker feature start` in a git checkout."""
from __future__ import annotations

import subprocess

import pytest
from click.testing import CliRunner
from coworker.cli import main
from coworker.features.worktree import ensure_worktree, main_checkout, worktree_dir


def git(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "app"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / "README.md").write_text("app\n")
    (root / ".gitignore").write_text("CLAUDE.local.md\n")
    git(root, "add", "README.md", ".gitignore")
    git(root, "commit", "-q", "-m", "init")
    return root


def test_a_folder_outside_git_gets_no_worktree(tmp_path):
    assert main_checkout(tmp_path) is None
    assert ensure_worktree(tmp_path, "demo") is None


def test_a_subfolder_of_a_repo_gets_no_worktree(repo):
    sub = repo / "pkg"
    sub.mkdir()
    assert ensure_worktree(sub, "demo") is None


def test_a_repo_without_commits_gets_no_worktree(tmp_path):
    git(tmp_path, "init", "-q")
    assert ensure_worktree(tmp_path, "demo") is None


def test_the_worktree_sits_beside_the_project_on_its_own_branch(repo):
    path, message = ensure_worktree(repo, "demo")
    assert path == repo.parent / "app-worktrees" / "demo" == worktree_dir(repo, "demo")
    assert "created worktree" in message
    assert git(path, "branch", "--show-current") == "feat/demo"
    assert (path / "README.md").read_text() == "app\n"
    assert git(repo, "branch", "--show-current") == "main"


def test_asking_twice_reuses_the_worktree(repo):
    first, _ = ensure_worktree(repo, "demo")
    second, message = ensure_worktree(repo, "demo")
    assert first == second and "already" in message


def test_an_existing_branch_is_checked_out_not_recreated(repo):
    git(repo, "branch", "feat/demo")
    path, _ = ensure_worktree(repo, "demo")
    assert git(path, "branch", "--show-current") == "feat/demo"


def test_the_untracked_local_md_is_carried_over(repo):
    (repo / "CLAUDE.local.md").write_text("# notes\n")
    path, _ = ensure_worktree(repo, "demo")
    assert (path / "CLAUDE.local.md").read_text() == "# notes\n"


def test_started_from_a_worktree_the_new_one_belongs_to_the_original(repo):
    first, _ = ensure_worktree(repo, "one")
    assert main_checkout(first) == repo
    second, _ = ensure_worktree(first, "two")
    assert second == repo.parent / "app-worktrees" / "two"


def test_a_branch_checked_out_elsewhere_is_reported(repo):
    git(repo, "checkout", "-q", "-b", "feat/demo")
    with pytest.raises(RuntimeError):
        ensure_worktree(repo, "demo")


# ── CLI ──────────────────────────────────────────────────────────────────────


def test_feature_start_activates_in_the_worktree(repo, temp_features_dir, monkeypatch):
    refreshed = []
    monkeypatch.setattr("coworker.memory.inject.refresh_in_background",
                        lambda feature: refreshed.append(feature) or True)
    result = CliRunner().invoke(main, ["feature", "start", "demo", "-p", str(repo)])
    assert result.exit_code == 0, result.output
    assert refreshed == ["demo"]
    wt = repo.parent / "app-worktrees" / "demo"
    assert "<!-- FEATURE:demo START -->" in (wt / "CLAUDE.local.md").read_text()
    assert not (repo / "CLAUDE.local.md").exists()
    assert not (repo / "docs").exists()
    assert (temp_features_dir / "demo.yaml").exists()
    assert "name: app" in (temp_features_dir / "demo.yaml").read_text()


def test_feature_start_no_worktree_keeps_the_old_behaviour(repo, temp_features_dir):
    result = CliRunner().invoke(main, ["feature", "start", "demo", "-p", str(repo), "--no-worktree"])
    assert result.exit_code == 0, result.output
    assert "<!-- FEATURE:demo START -->" in (repo / "CLAUDE.local.md").read_text()
    assert not (repo.parent / "app-worktrees").exists()


def test_feature_start_falls_back_when_git_refuses(repo, temp_features_dir):
    git(repo, "checkout", "-q", "-b", "feat/demo")
    result = CliRunner().invoke(main, ["feature", "start", "demo", "-p", str(repo)])
    assert result.exit_code == 0, result.output
    assert "No worktree" in result.output
    assert "<!-- FEATURE:demo START -->" in (repo / "CLAUDE.local.md").read_text()


def test_feature_start_rejects_a_bad_name_before_touching_git(repo, temp_features_dir):
    CliRunner().invoke(main, ["feature", "start", "Bad Name", "-p", str(repo)])
    assert not (repo.parent / "app-worktrees").exists()
    assert not list(temp_features_dir.glob("*.yaml"))
