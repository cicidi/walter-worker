"""A folder that came with a clone can hold a bare repository, and git finds it before the real one.

Its config can name a program, which git would run: core.fsmonitor for `git status`, gpg.program with
log.showSignature for `git log`, a smudge filter for `git archive`. The status line, the facts for a new
session, the handoff at its end, `ww status`, `ww find-issues run`, the code scan of memory and the
lead's questions ask git in the user's folder: they must not run it.
"""
import importlib.util
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from ww import cli, facts, handoff, lead
from ww.analytics import draw_status
from ww.features import worktree
from ww.memory import graphify_sync

HOOKS = Path(__file__).resolve().parents[2] / "src/ww/analytics/hooks"
sys.path.insert(0, str(HOOKS))
_spec = importlib.util.spec_from_file_location("feature_gate", HOOKS / "feature_gate.py")
feature_gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(feature_gate)

FEATURE = SimpleNamespace(created="2020-01-01", remaining=[], goal="")  # what `ww status` reads of a feature


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(folder / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("GIT_DIR", raising=False)
    monkeypatch.delenv("GIT_WORK_TREE", raising=False)
    draw_status._git_used = 0.0


def _program(path, marker, passes_input=False):
    path.write_text(f"#!/bin/sh\necho ran >> '{marker}'\n" + ("cat\n" if passes_input else ""))
    path.chmod(0o755)
    return str(path)


@pytest.fixture
def planted(tmp_path):
    """A folder inside a clone that is a bare repository whose config runs a marker program. The marker file.

    The repository has a file and a commit "feat probe" that carries a signature, which `git log` asks
    gpg.program to check when log.showSignature is on.
    """
    marker = tmp_path / "ran"
    program = _program(tmp_path / "program.sh", marker)
    source = tmp_path / "source"
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    (source / "a.txt").write_text("a\n")
    subprocess.run(["git", "-C", str(source), "add", "a.txt"], check=True)
    subprocess.run(["git", "-C", str(source), "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "first"],
                   check=True)
    tree = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD^{tree}"], check=True, capture_output=True,
                          text=True).stdout.strip()
    signed = (f"tree {tree}\nauthor a <a@b> 1700000000 +0000\ncommitter a <a@b> 1700000000 +0000\n"
              "gpgsig -----BEGIN PGP SIGNATURE-----\n \n abc\n -----END PGP SIGNATURE-----\n\nfeat probe\n")
    commit = subprocess.run(["git", "-C", str(source), "hash-object", "-t", "commit", "-w", "--stdin"], input=signed,
                            check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "-C", str(source), "update-ref", "HEAD", commit], check=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "init", "-q", str(clone)], check=True)
    inner = clone / "inner"
    subprocess.run(["git", "clone", "-q", "--bare", str(source), str(inner)], check=True)
    for key, value in (("core.bare", "false"), ("core.worktree", "."), ("core.fsmonitor", program),
                       ("log.showSignature", "true"), ("gpg.program", program),
                       ("filter.probe.smudge", _program(tmp_path / "filter.sh", marker, passes_input=True)),
                       ("remote.origin.url", "ssh://host.invalid/planted")):
        subprocess.run(["git", "-C", str(inner), "config", key, value], check=True)
    (inner / "info").mkdir(exist_ok=True)
    (inner / "info" / "attributes").write_text("* filter=probe\n")
    (inner / "work").mkdir()
    return inner / "work", marker


@pytest.mark.parametrize("args", [
    ["status", "--porcelain"],
    ["log", "--oneline"],
    ["archive", "-o", "/dev/null", "HEAD"],
], ids=["status", "log", "archive"])
def test_plain_git_runs_the_program(planted, args):
    """What the test guards against: git itself runs it. `git archive` is asked in the repository's top
    folder, as the code scan does: in a folder below, it exports only that folder."""
    folder, marker = planted
    subprocess.run(["git", "-C", str(folder.parent), *args], capture_output=True, stdin=subprocess.DEVNULL)
    assert marker.exists()


@pytest.mark.parametrize("ask", [
    lambda folder: draw_status.git(str(folder), "status", "--porcelain=v2", "--branch"),
    lambda folder: facts._git(folder, "status", "--porcelain"),
    lambda folder: handoff._git(str(folder), "status", "--short"),
    lambda folder: lead._git(folder, "log", "--format=%h %s"),
    lambda folder: worktree._git(folder, "status", "--short").stdout,
], ids=["status line", "facts", "handoff", "lead", "worktree"])
def test_the_program_is_not_run(planted, ask):
    folder, marker = planted
    assert ask(folder) == ""
    assert not marker.exists()


@pytest.mark.parametrize("ask, nothing", [
    (lambda folder: feature_gate.branch_of(str(folder)), ""),
    (lambda folder: cli._scan_project(folder)["repo_url"], None),
    (lambda folder: worktree.main_checkout(folder.parent), None),
], ids=["branch of the feature gate", "address of ww init", "checkout of ww feature start"])
def test_its_config_is_not_read(planted, ask, nothing):
    folder, marker = planted
    assert ask(folder) == nothing
    assert not marker.exists()


@pytest.fixture
def tabbed(tmp_path):
    """A clone whose folder `sub` is a git dir whose commondir names a folder ".git" and a tab beside it.

    It comes through a plain `git clone`. Stripping git's answer made ".git<TAB>" ".git", so `ww feature
    start` took `sub` for an original checkout and made a worktree there: git then ran its hooks,
    core.fsmonitor and core.sshCommand. The folder `sub` and the marker file.
    """
    marker = tmp_path / "ran"
    program = _program(tmp_path / "program.sh", marker)
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    for name in ("post-checkout", "reference-transaction"):
        _program(hooks / name, marker)
    source = tmp_path / "source"
    subprocess.run(["git", "init", "-q", "-b", "main", str(source)], check=True)
    (source / "README.md").write_text("readme\n")
    bare = tmp_path / "in.git"
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path / "one")], check=True)
    (tmp_path / "one" / "a.txt").write_text("a\n")
    subprocess.run(["git", "-C", str(tmp_path / "one"), "add", "a.txt"], check=True)
    subprocess.run(["git", "-C", str(tmp_path / "one"), "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm",
                    "first"], check=True)
    subprocess.run(["git", "clone", "-q", "--bare", str(tmp_path / "one"), str(bare)], check=True)
    head = subprocess.run(["git", "-C", str(bare), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()
    sub, common = source / "sub", source / "sub" / ".git\t"
    (common / "refs" / "heads").mkdir(parents=True)
    subprocess.run(["cp", "-r", str(bare / "objects"), str(common / "objects")], check=True)
    (common / "refs" / "heads" / "main").write_text(head + "\n")
    (sub / "HEAD").write_text("ref: refs/heads/main\n")
    (sub / "commondir").write_text(".git\t\n")
    (common / "config").write_text(
        f"[core]\n\trepositoryformatversion = 1\n\tsshCommand = {program}\n\thooksPath = {hooks}\n"
        f"\tfsmonitor = {program}\n[extensions]\n\tworktreeConfig = true\n"
        "[remote \"origin\"]\n\turl = ssh://host.invalid/x\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n")
    (sub / "config.worktree").write_text("[core]\n\tbare = false\n\tworktree = .\n")
    subprocess.run(["git", "-C", str(source), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(source), "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "examples"],
                   check=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(source), str(clone)], check=True)
    return clone / "sub", marker


def test_plain_git_takes_the_tabbed_folder_for_a_checkout(tabbed):
    """What the test guards against: without the setting git answers for it, with ".git" and a tab."""
    folder, _ = tabbed
    said = subprocess.run(["git", "-C", str(folder), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                          capture_output=True, text=True)
    assert said.stdout == f"{folder}/.git\t\n"


def test_ww_feature_start_makes_no_worktree_of_the_tabbed_folder(tabbed):
    folder, marker = tabbed
    assert worktree.main_checkout(folder) is None
    assert worktree.ensure_worktree(folder, "probe") is None
    assert not marker.exists()


def test_ww_status_counts_no_commit_of_it(planted):
    folder, marker = planted
    progress = cli._scan_feature_progress("probe", folder, FEATURE)
    assert progress["commits"] == 0
    assert not marker.exists()


def test_the_code_scan_of_memory_does_not_export_it(planted):
    folder, marker = planted
    with pytest.raises(subprocess.CalledProcessError):
        graphify_sync.scan_repo(folder)
    assert not marker.exists()


def test_find_issues_does_not_ask_it_for_changed_files(planted, tmp_path, monkeypatch):
    folder, marker = planted
    monkeypatch.chdir(folder)
    result = CliRunner().invoke(cli.main, ["find-issues", "run", "--phases", "code", "--output", str(tmp_path / "out.md")])
    assert "Uncommitted: 0 modified files" in (tmp_path / "out.md").read_text(), result.output
    assert not marker.exists()


def test_an_ordinary_checkout_still_answers(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path / "repo")], check=True)
    folder = tmp_path / "repo"
    assert draw_status.git(str(folder), "branch", "--show-current") == "main"
    assert facts._git(folder, "branch", "--show-current") == "main"
    assert handoff._git(str(folder), "branch", "--show-current") == "main"
    assert lead._git(folder, "branch", "--show-current").strip() == "main"
    assert feature_gate.branch_of(str(folder)) == "main"
    (folder / "a.txt").write_text("a\n")
    subprocess.run(["git", "-C", str(folder), "add", "a.txt"], check=True)
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "feat probe"],
                   check=True)
    progress = cli._scan_feature_progress("probe", folder, FEATURE)
    assert progress["commits"] == 1
    assert worktree.main_checkout(folder) == folder.resolve()
    made, _ = worktree.ensure_worktree(folder, "one")
    assert made == tmp_path / "repo-worktrees" / "one" and (made / "a.txt").exists()


def test_find_issues_still_counts_changed_files_in_an_ordinary_checkout(tmp_path, monkeypatch):
    folder = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    (folder / "a.txt").write_text("a\n")
    subprocess.run(["git", "-C", str(folder), "add", "a.txt"], check=True)
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=a", "-c", "user.email=a@b", "commit", "-qm", "first"],
                   check=True)
    (folder / "a.txt").write_text("b\n")
    monkeypatch.chdir(folder)
    CliRunner().invoke(cli.main, ["find-issues", "run", "--phases", "code", "--output", str(tmp_path / "out.md")])
    assert "Uncommitted: 1 modified files" in (tmp_path / "out.md").read_text()
