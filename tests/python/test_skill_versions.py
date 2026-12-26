"""TST-Y: .githooks/pre-commit names a skill whose text changed without a new version, for a commit and in CI."""
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / ".githooks" / "pre-commit"
SKILL = "skills/one/SKILL.md"


def _text(version="0.1.0", body="do this"):
    return f"---\nname: one\nversion: {version}\n---\n{body}\n"


@pytest.fixture
def repo(tmp_path):
    """A repository with one committed skill; the returned function runs git in it."""
    def git(*args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=tmp_path,
                              check=True, capture_output=True, text=True).stdout

    git("init", "-q", "-b", "master")
    (tmp_path / "skills/one").mkdir(parents=True)
    (tmp_path / SKILL).write_text(_text())
    git("add", SKILL)
    git("commit", "-qm", "one")
    git.path = tmp_path
    return git


def _hook(repo, *args):
    done = subprocess.run(["bash", str(HOOK), *args], cwd=repo.path, capture_output=True, text=True)
    return done.returncode, done.stderr


def _stage(repo, text):
    (repo.path / SKILL).write_text(text)
    repo("add", SKILL)


def test_a_changed_text_without_a_new_version_is_named(repo):
    _stage(repo, _text(body="do that"))
    code, said = _hook(repo)
    assert code == 1 and f"{SKILL} changed and its version did not (still 0.1.0)" in said


def test_a_new_version_passes(repo):
    _stage(repo, _text("0.2.0", "do that"))
    assert _hook(repo) == (0, "")


def test_the_staged_file_counts_and_not_the_one_in_the_folder(repo):
    _stage(repo, _text(body="do that"))
    (repo.path / SKILL).write_text(_text("0.2.0", "do that"))
    assert _hook(repo)[0] == 1

    _stage(repo, _text("0.2.0", "do that"))
    (repo.path / SKILL).write_text(_text(body="do that"))
    assert _hook(repo) == (0, "")


def test_a_skill_without_a_version_is_named(repo):
    _stage(repo, "---\nname: one\n---\nversion: 0.2.0 is only talked about\n")
    code, said = _hook(repo)
    assert code == 1 and f"{SKILL} has no version: line" in said


def test_a_deleted_a_new_and_a_moved_skill_pass(repo):
    repo("mv", "skills/one", "skills/two")
    assert _hook(repo) == (0, "")
    repo("rm", "-qf", "skills/two/SKILL.md")
    assert _hook(repo) == (0, "")


def test_a_change_of_the_mode_alone_passes(repo):
    repo("update-index", "--chmod=+x", SKILL)
    assert _hook(repo) == (0, "")


def test_ci_compares_the_branch_with_where_it_began(repo):
    repo("checkout", "-qb", "work")
    _stage(repo, _text(body="do that"))
    repo("commit", "-qm", "changed")
    assert _hook(repo) == (0, "")  # nothing is staged
    code, said = _hook(repo, "master")
    assert code == 1 and SKILL in said

    _stage(repo, _text("0.2.0", "do that"))
    repo("commit", "-qm", "version")
    repo("checkout", "-q", "master")
    _stage(repo, _text("0.3.0", "on master"))
    repo("commit", "-qm", "master went on")
    repo("checkout", "-q", "work")
    assert _hook(repo, "master") == (0, "")


def test_ci_runs_the_same_check_and_fixes_the_versions_of_its_tools():
    jobs = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())["jobs"]
    lint = "\n".join(step.get("run", "") for step in jobs["lint"]["steps"])
    assert ".githooks/pre-commit" in lint and "ruff==" in lint
    shellcheck = next(s for s in jobs["shellcheck"]["steps"] if "shellcheck" in s.get("uses", ""))
    assert shellcheck["uses"].split("@")[1] != "master"
    assert shellcheck["with"]["version"].startswith("v")
