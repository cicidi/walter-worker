"""G12: correction-detector precision tests."""
import json
import subprocess
import sys
import os
from pathlib import Path


HOOK = Path(__file__).resolve().parents[2] / "src" / "ww" / "analytics" / "hooks" / "on-correction.py"


def _call(prompt: str, tmp_path, cwd=None):
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"prompt": prompt, **({"cwd": str(cwd)} if cwd else {})})  # hook payloads are flat
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin"),
           "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src")}
    r = subprocess.run(
        [sys.executable, str(HOOK)],
        input=payload, text=True, capture_output=True, timeout=10, env=env,
        cwd=str(tmp_path),
    )
    assert r.returncode == 0, r.stderr
    return r


def _run(prompt: str, tmp_path) -> str | None:
    _call(prompt, tmp_path)
    td = tmp_path / "home" / ".ww" / "analytics" / "traces"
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


def test_the_model_hears_of_the_trace_only_in_a_catalog_project(tmp_path):
    """install-and-uninstall DSGN-L: what this hook prints goes to the model."""
    home = tmp_path / "home"
    ours, theirs = home / "project" / "ours", home / "project" / "theirs"
    ours.mkdir(parents=True)
    theirs.mkdir(parents=True)
    (home / ".ww").mkdir()
    (home / ".ww" / ".walter-worker").touch()
    (home / ".ww" / "project.yaml").write_text(f"projects:\n- name: ours\n  local_path: {ours}\n")
    assert _call("no, that's wrong", tmp_path, cwd=theirs).stdout == ""
    assert "correction trace written" in _call("you should have asked", tmp_path, cwd=ours).stdout
    assert len(list((home / ".ww" / "analytics" / "traces").glob("correction-*.md"))) >= 1


def test_codex_corrections_in_one_second_keep_both_drafts(tmp_path, monkeypatch, capsys):
    import io
    import runpy
    from datetime import datetime
    from unittest.mock import Mock

    monkeypatch.syspath_prepend(str(HOOK.parent))
    main = runpy.run_path(str(HOOK))["main"]
    clock = Mock()
    clock.now.return_value = datetime(2026, 12, 31)
    monkeypatch.setitem(main.__globals__, "datetime", clock)
    monkeypatch.setitem(main.__globals__, "_catalogued", lambda path: True)
    monkeypatch.setattr("feature_gate.our_path", lambda *parts: tmp_path)
    paths = []
    for word in ("alpha", "beta"):
        payload = {"turn_id": word, "prompt": f"you should have used {word}"}
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        main()
        paths.append(Path(capsys.readouterr().out.strip().removeprefix("correction trace written: ")))
    assert paths[0] != paths[1]
    assert "used alpha" in paths[0].read_text()
    assert "used beta" in paths[1].read_text()
