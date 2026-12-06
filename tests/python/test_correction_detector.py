"""G12: correction-detector precision tests."""
import json
import subprocess
import sys
import os
from pathlib import Path


HOOK = Path(__file__).resolve().parents[2] / "src" / "coworker" / "analytics" / "hooks" / "on-correction.py"


def _run(prompt: str, tmp_path) -> str | None:
    home = tmp_path / "home"
    home.mkdir(parents=True)
    payload = json.dumps({"prompt": prompt})  # hook payloads are flat
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin"),
           "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload, text=True, capture_output=True, timeout=10, env=env,
        cwd=str(tmp_path),
    )
    assert r.returncode == 0, r.stderr
    td = home / ".coworker" / "analytics" / "traces"
    traces = list(td.glob("correction-*.md")) if td.is_dir() else []
    return traces[0].read_text() if traces else None


def test_correction_detected(tmp_path):
    content = _run("no, that's wrong", tmp_path)
    assert content is not None, "should have detected correction"
    assert "status: draft" in content


def test_plain_no_does_not_fire(tmp_path):
    assert _run("no", tmp_path) is None


def test_slash_command_skipped(tmp_path):
    assert _run("/help", tmp_path) is None


def test_normal_prompt_no_trace(tmp_path):
    assert _run("please add a login page", tmp_path) is None
