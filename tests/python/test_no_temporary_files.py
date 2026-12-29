"""tests/conftest.py: a run leaves no temporary files, also after a failure, unless --basetemp asks for them."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
TESTS = """
import pytest

@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    folder = tmp_path_factory.mktemp("shared")
    (folder / "file").touch()

def test_passes(tmp_path, shared):
    (tmp_path / "file").touch()

def test_fails(tmp_path):
    (tmp_path / "locked").mkdir()
    (tmp_path / "locked" / "file").touch()
    (tmp_path / "locked").chmod(0o500)
    assert not any(tmp_path.parent.glob("test_passes*/file")), "the files of a passed test stay during the run"
    assert 0, "as planned"
"""


@pytest.mark.parametrize("asked", [False, True])
def test_what_a_run_leaves(asked, tmp_path):
    (tmp_path / "test_it.py").write_text(TESTS)
    temp, kept = tmp_path / "temp", tmp_path / "kept"
    temp.mkdir()
    ran = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "tests.conftest", "-p", "no:cacheprovider", f"--rootdir={tmp_path}",
         *([f"--basetemp={kept}"] if asked else []), str(tmp_path / "test_it.py")],
        cwd=REPO, env={**os.environ, "TMPDIR": str(temp)}, capture_output=True, text=True)
    assert "1 failed, 1 passed" in ran.stdout, ran.stdout + ran.stderr
    if asked:
        assert any(kept.glob("test_fails*/locked/file"))
        return
    assert "as planned" in ran.stdout, ran.stdout
    assert [at for at in temp.rglob("*") if at.is_file()] == []
    # Its number is not free for a run that starts while this one ends.
    assert any(temp.glob("pytest-of-*/pytest-0"))
