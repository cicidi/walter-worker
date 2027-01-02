"""One git worktree per feature: `ww feature start` in a git checkout."""
from __future__ import annotations

import shutil
import subprocess

import pytest
from click.testing import CliRunner
from ww.cli import main
from ww.features.worktree import ensure_worktree, main_checkout, worktree_dir


def git(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def _init_repo(root):
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / "README.md").write_text("app\n")
    (root / ".gitignore").write_text("CLAUDE.local.md\n")
    git(root, "add", "README.md", ".gitignore")
    git(root, "commit", "-q", "-m", "init")
    return root


@pytest.fixture
def repo(tmp_path):
    return _init_repo(tmp_path / "app")


@pytest.fixture
def nested_repo(tmp_path):
    """The original checkout already sits in its own -worktrees folder."""
    return _init_repo(tmp_path / "app-worktrees" / "app")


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


def test_an_original_in_its_worktrees_folder_gets_features_beside_it(nested_repo):
    path, _ = ensure_worktree(nested_repo, "demo")
    assert path == nested_repo.parent / "app-demo" == worktree_dir(nested_repo, "demo")
    assert git(path, "branch", "--show-current") == "feat/demo"
    assert not (nested_repo.parent / "app-worktrees").exists()


def test_started_from_a_nested_worktree_the_new_one_sits_beside_it(nested_repo):
    first, _ = ensure_worktree(nested_repo, "one")
    second, _ = ensure_worktree(first, "two")
    assert second == nested_repo.parent / "app-two"


def test_asking_twice_reuses_the_worktree(repo):
    first, _ = ensure_worktree(repo, "demo")
    second, message = ensure_worktree(repo, "demo")
    assert first == second and "already" in message


def test_an_existing_branch_is_checked_out_not_recreated(repo):
    git(repo, "branch", "feat/demo")
    path, _ = ensure_worktree(repo, "demo")
    assert git(path, "branch", "--show-current") == "feat/demo"


@pytest.fixture
def two_machines(repo, tmp_path):
    """A clone of a repository in which another machine pushed work on feat/demo."""
    git(tmp_path, "clone", "-q", "--bare", str(repo), str(tmp_path / "origin.git"))
    for name in ("first", "second"):
        git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(tmp_path / name))
        git(tmp_path / name, "config", "user.email", "test@example.com")
        git(tmp_path / name, "config", "user.name", "Test")
    first = tmp_path / "first"
    git(first, "switch", "-q", "-c", "feat/demo")
    (first / "work.txt").write_text("from the first machine\n")
    git(first, "add", "work.txt")
    git(first, "commit", "-q", "-m", "work")
    git(first, "push", "-q", "origin", "feat/demo")
    return first, tmp_path / "second"


def test_a_branch_pushed_from_another_machine_is_taken_up(two_machines):
    path, message = ensure_worktree(two_machines[1], "demo")
    assert (path / "work.txt").read_text() == "from the first machine\n"
    assert git(path, "branch", "--show-current") == "feat/demo"
    assert git(path, "rev-parse", "--abbrev-ref", "@{upstream}") == "origin/feat/demo"
    assert "origin/feat/demo" in message


def test_a_branch_deleted_on_the_remote_does_not_come_back(two_machines):
    first, second = two_machines
    git(second, "fetch", "-q")
    git(first, "push", "-q", "origin", "--delete", "feat/demo")
    path, _ = ensure_worktree(second, "demo")
    assert not (path / "work.txt").exists()


def test_without_the_network_the_branch_known_here_is_taken(two_machines):
    second = two_machines[1]
    git(second, "fetch", "-q")
    git(second, "remote", "set-url", "origin", str(second / "gone.git"))
    path, _ = ensure_worktree(second, "demo")
    assert (path / "work.txt").exists()


def test_a_worktree_folder_deleted_by_hand_is_made_again(repo):
    path, _ = ensure_worktree(repo, "demo")
    shutil.rmtree(path)
    again, message = ensure_worktree(repo, "demo")
    assert again == path and "created worktree" in message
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
    monkeypatch.setattr("ww.memory.inject.refresh_in_background",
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


def test_feature_start_in_the_nested_layout(nested_repo, temp_features_dir):
    result = CliRunner().invoke(main, ["feature", "start", "demo", "-p", str(nested_repo)])
    assert result.exit_code == 0, result.output
    wt = nested_repo.parent / "app-demo"
    assert "<!-- FEATURE:demo START -->" in (wt / "CLAUDE.local.md").read_text()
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


# ── Recorded branch (#59) ────────────────────────────────────────────────────


@pytest.fixture
def master_repo(tmp_path):
    """A repo whose only branch is master: there is no main to record."""
    root = tmp_path / "app"
    root.mkdir()
    git(root, "init", "-q", "-b", "master")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / ".gitignore").write_text("CLAUDE.local.md\n")
    git(root, "add", ".gitignore")
    git(root, "commit", "-q", "-m", "init")
    return root


def _recorded_branches(name):
    from ww.config import load_feature
    return load_feature(name).projects[0].branches


def test_feature_start_records_the_worktree_branch(master_repo, temp_features_dir):
    result = CliRunner().invoke(main, ["feature", "start", "demo", "-p", str(master_repo)])
    assert result.exit_code == 0, result.output
    assert _recorded_branches("demo") == ["feat/demo"]
    local_md = (master_repo.parent / "app-worktrees" / "demo" / "CLAUDE.local.md").read_text()
    assert "| app | peer | feat/demo |" in local_md


def test_feature_start_reusing_the_worktree_records_its_branch(master_repo, temp_features_dir):
    ensure_worktree(master_repo, "demo")
    result = CliRunner().invoke(main, ["feature", "start", "demo", "-p", str(master_repo)])
    assert result.exit_code == 0, result.output
    assert _recorded_branches("demo") == ["feat/demo"]


def test_feature_start_without_worktree_records_the_checked_out_branch(master_repo, temp_features_dir):
    result = CliRunner().invoke(
        main, ["feature", "start", "demo", "-p", str(master_repo), "--no-worktree"]
    )
    assert result.exit_code == 0, result.output
    assert _recorded_branches("demo") == ["master"]
    assert "| app | peer | master |" in (master_repo / "CLAUDE.local.md").read_text()


def test_feature_start_outside_git_records_no_branch(tmp_path, temp_features_dir):
    plain = tmp_path / "plain"
    plain.mkdir()
    result = CliRunner().invoke(main, ["feature", "start", "demo", "-p", str(plain)])
    assert result.exit_code == 0, result.output
    assert _recorded_branches("demo") == []
    assert "| plain | peer | - |" in (plain / "CLAUDE.local.md").read_text()


def test_feature_start_given_branch_wins(master_repo, temp_features_dir):
    result = CliRunner().invoke(
        main, ["feature", "start", "demo", "-p", str(master_repo), "-b", "release,hotfix"]
    )
    assert result.exit_code == 0, result.output
    assert _recorded_branches("demo") == ["release", "hotfix"]


def test_a_worktree_takes_the_notes_of_the_original_but_not_its_feature(repo):
    (repo / "CLAUDE.local.md").write_text(
        "# notes\n<!-- FEATURE:old START -->\n## Active Feature: old\n<!-- FEATURE:old END -->\n")
    path, _ = ensure_worktree(repo, "demo")
    assert (path / "CLAUDE.local.md").read_text() == "# notes\n"


def test_activate_create_registers_a_new_name_and_copies_the_notes(repo, monkeypatch, tmp_path):
    from ww import config
    monkeypatch.setattr(config, "FEATURES_DIR", tmp_path / "features")
    (repo / "CLAUDE.local.md").write_text("# notes\n")
    tree = tmp_path / "by-hand"
    git(repo, "worktree", "add", "-q", str(tree))
    run = CliRunner().invoke
    assert run(main, ["feature", "activate", "brand-new", "-p", str(tree)]).exit_code != 0
    done = run(main, ["feature", "activate", "brand-new", "-p", str(tree), "--create"])
    assert done.exit_code == 0, done.output
    text = (tree / "CLAUDE.local.md").read_text()
    assert "# notes" in text and "<!-- FEATURE:brand-new START -->" in text
    assert not (tree / "docs").exists(), "the folder waits until the split is confirmed"


def test_the_main_issue_is_in_the_block_and_goes_with_the_feature(repo, monkeypatch, tmp_path):
    from ww import config
    monkeypatch.setattr(config, "FEATURES_DIR", tmp_path / "features")
    run, at = CliRunner().invoke, ["-p", str(repo)]
    run(main, ["feature", "activate", "one", "--create", *at])
    assert run(main, ["feature", "edit", "one", "--tracker-issue", "nonsense"]).exit_code != 0
    assert run(main, ["feature", "edit", "one", "--tracker-issue", "me/tracker#7"]).exit_code == 0
    run(main, ["feature", "activate", "one", *at])
    assert "Tracker issue: me/tracker#7" in (repo / "CLAUDE.local.md").read_text()
    run(main, ["feature", "activate", "two", "--create", *at])
    assert "me/tracker#7" not in (repo / "CLAUDE.local.md").read_text()


# ── feature remove (feature-system QUES-AA) ──────────────────────────────────

def _block(name):
    return f"# notes\n\n<!-- FEATURE:{name} START -->\n## Active Feature: {name}\n<!-- FEATURE:{name} END -->\n"


@pytest.fixture
def started(repo, temp_coworker_dir, temp_features_dir):
    """The feature demo, started in a worktree of a project of the catalog."""
    from ww.config import save_feature, save_project_catalog
    from ww.models import FeatureConfig, ProjectCatalog, ProjectEntry

    save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name="app", local_path=str(repo))]))
    save_feature(FeatureConfig(name="demo"))
    path, _ = ensure_worktree(repo, "demo")
    (path / "CLAUDE.local.md").write_text(_block("demo"))
    return path


def _remove(where):
    result = CliRunner().invoke(main, ["feature", "remove", "demo", "--force", "-p", str(where)])
    assert result.exit_code == 0, result.output
    return result.output.replace("\n", " ")


def test_remove_clears_the_worktree_and_names_what_is_left(started, repo, tmp_path):
    other, _ = ensure_worktree(repo, "other")
    (other / "CLAUDE.local.md").write_text(_block("other"))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    said = _remove(elsewhere)

    assert (started / "CLAUDE.local.md").read_text() == "# notes\n"
    assert (other / "CLAUDE.local.md").read_text() == _block("other")
    assert started.is_dir() and git(started, "branch", "--show-current") == "feat/demo"
    assert f"git -C {repo} worktree remove {started}" in said
    assert f"git -C {repo} branch -d feat/demo" in said
    assert "other" not in said
    # The commands do what they say, in this order.
    git(repo, "worktree", "remove", str(started))
    git(repo, "branch", "-d", "feat/demo")


def test_remove_run_in_the_worktree_names_it_too(started, repo):
    said = _remove(started)
    assert "FEATURE:demo" not in (started / "CLAUDE.local.md").read_text()
    assert f"git -C {repo} worktree remove {started}" in said


def test_remove_names_a_branch_that_has_no_worktree(started, repo):
    git(repo, "worktree", "remove", str(started))
    said = _remove(repo)
    assert "worktree remove" not in said
    assert f"git -C {repo} branch -d feat/demo" in said


def test_remove_says_nothing_of_worktrees_when_none_is_left(started, repo):
    git(repo, "worktree", "remove", str(started))
    git(repo, "branch", "-d", "feat/demo")
    said = _remove(repo)
    assert "git -C" not in said


def test_remove_names_a_worktree_of_another_branch_that_worked_on_the_feature(started, repo, tmp_path):
    aside = tmp_path / "aside"
    git(repo, "worktree", "add", "-q", "-b", "fix/one", str(aside))
    (aside / "CLAUDE.local.md").write_text(_block("demo"))
    said = _remove(repo)
    assert (aside / "CLAUDE.local.md").read_text() == "# notes\n"
    assert f"git -C {repo} worktree remove {aside}" in said and "fix/one" in said
    assert "branch -d fix/one" not in said      # that branch is not the feature's


def test_a_new_private_file_keeps_the_old_name_for_now(repo, temp_features_dir):
    """walter-worker TST-BE: in the checkout and in the worktree, and git shows neither."""
    for more in ([], ["--no-worktree"]):
        result = CliRunner().invoke(main, ["feature", "start", "demo", "-p", str(repo), *more])
        assert result.exit_code == 0, result.output
    for folder in (repo, repo.parent / "app-worktrees" / "demo"):
        assert (folder / "CLAUDE.local.md").is_file() and not (folder / "AGENTS.local.md").exists()
        assert git(folder, "status", "--porcelain", "--untracked-files=all") == ""


@pytest.mark.parametrize("names", [["AGENTS.local.md"], ["CLAUDE.local.md"], ["AGENTS.local.md", "CLAUDE.local.md"]])
def test_the_notes_keep_the_name_they_have(repo, names):
    """walter-worker TST-BF."""
    for name in names:
        (repo / name).write_text(f"# notes of {name}\n")
    (repo / names[0]).chmod(0o600)
    path, _ = ensure_worktree(repo, "demo")
    assert sorted(p.name for p in path.glob("*.local.md")) == names
    assert all((path / name).read_text() == f"# notes of {name}\n" for name in names)
    assert (path / names[0]).stat().st_mode & 0o777 == 0o600


def test_a_new_worktree_gets_the_users_agents_file_without_its_feature(repo):
    """walter-worker TST-CY (ARD-AL): the user's own AGENTS.md is a private file that git ignores and does not bring."""
    feature = "<!-- FEATURE:pay START -->\n## Active Feature: pay\n<!-- FEATURE:pay END -->\n"
    (repo / "AGENTS.md").write_text("# my notes\n" + feature)
    (repo / "AGENTS.local.md").write_text("# local\n")
    with open(repo / ".git/info/exclude", "a") as exclude:
        exclude.write("/AGENTS.md\nAGENTS.local.md\n")
    path, _ = ensure_worktree(repo, "demo")
    assert (path / "AGENTS.md").read_text().startswith("# my notes\n") and "FEATURE:pay" not in (path / "AGENTS.md").read_text()
    assert (path / "AGENTS.local.md").read_text() == "# local\n", "the other private file comes too"
