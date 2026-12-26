"""TST-AH: a changed text of a shipped skill comes with a changed version (core-cli PRD-V)."""
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
REQUIRED = os.environ.get("COWORKER_SKILL_VERSIONS") == "required"  # GitHub's checks set it


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def version(text):
    return next((line for line in text.splitlines() if line.startswith("version:")), "")


def unchanged_versions(root, base):
    """The shipped skills whose text differs from the commit `base` and whose version does not."""
    changed = git(root, "diff", "--name-only", "--diff-filter=M", base, "--", "skills/*/SKILL.md").stdout.split()
    return [f for f in changed if version((root / f).read_text(encoding="utf-8")) == version(git(root, "show", f"{base}:{f}").stdout)]


def test_a_skill_this_branch_changes_gets_a_new_version():
    base = git(ROOT, "merge-base", "origin/master", "HEAD").stdout.strip()
    if not base:
        assert not REQUIRED, "origin/master is not here to compare with"
        pytest.skip("no origin/master to compare with")
    assert unchanged_versions(ROOT, base) == [], "change `version:` in these too"


def test_only_a_changed_text_without_a_new_version_is_named(tmp_path):
    def write(name, number, text):
        (tmp_path / "skills" / name).mkdir(parents=True, exist_ok=True)
        (tmp_path / "skills" / name / "SKILL.md").write_text(f"---\nname: {name}\nversion: {number}\n---\n{text}\n")

    for name in ("same", "raised", "forgotten", "gone"):
        write(name, "0.1.0", "old")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "skills")
    git(tmp_path, "-c", "user.name=a", "-c", "user.email=a@b.invalid", "commit", "-qm", "x")
    write("raised", "0.1.1", "new")
    write("forgotten", "0.1.0", "new\nversion: 0.2.0")
    write("added", "0.1.0", "new")
    (tmp_path / "skills/gone/SKILL.md").unlink()
    assert unchanged_versions(tmp_path, "HEAD") == ["skills/forgotten/SKILL.md"]
