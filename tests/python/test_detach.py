"""coworker.detach: start a command in its own session and return at once (DSGN-I, QUES-A)."""
from __future__ import annotations

import os
import subprocess
import sys
import time

from coworker import detach


def _wait_for(path, seconds=5.0):
    end = time.time() + seconds
    while time.time() < end:
        if path.exists() and path.read_text().strip():
            return path.read_text().split()
        time.sleep(0.05)
    raise AssertionError(f"{path} was not written")


def test_child_outlives_the_parent_in_a_new_session(tmp_path):
    out = tmp_path / "child"
    child = (
        "import os, sys, time; time.sleep(2); "
        "open(sys.argv[1], 'w').write(f'{os.getpid()} {os.getsid(0)}')"
    )
    start = time.time()
    done = subprocess.run(
        [sys.executable, "-m", "coworker.detach", "--", sys.executable, "-c", child, str(out)],
        capture_output=True, text=True, timeout=10,
    )
    assert done.returncode == 0
    assert time.time() - start < 1.5, "the parent must return before the child's work is done"
    assert not out.exists()

    pid, sid = (int(x) for x in _wait_for(out))
    assert sid == pid, "the child leads a session of its own"
    assert sid != os.getsid(0)


def test_child_reads_nothing_and_writes_nowhere(tmp_path):
    done = subprocess.run(
        [sys.executable, "-m", "coworker.detach", "--", "sh", "-c", "echo out; echo err >&2"],
        capture_output=True, text=True, timeout=10,
    )
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def test_no_command_is_a_usage_error(capsys):
    assert detach.main(["--"]) == 2
    assert "usage" in capsys.readouterr().err
