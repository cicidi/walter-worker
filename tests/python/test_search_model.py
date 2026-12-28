"""TST-AO: the model that finds notes by meaning is fetched in the background, and no hook waits for it (PRD-AD)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from ww import config, llm_queue, places
from ww.cli import main
from ww.memory import capture, search_model
from ww.memory.mem0_client import Mem0Client, SearchModelMissing

HOOKS = Path(__file__).resolve().parents[2] / "src" / "ww" / "analytics" / "hooks"
READY = search_model.ready  # conftest replaces it


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A new machine: the memory extra is installed, and the model is not there. Nothing can be downloaded."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    places.make_folder()
    monkeypatch.setattr(config, "GLOBAL_DIR", home / ".ww")
    monkeypatch.delenv("FASTEMBED_CACHE_PATH", raising=False)
    monkeypatch.setattr(search_model, "ready", READY)
    monkeypatch.setattr(search_model, "installed", lambda: "0.10.0")
    monkeypatch.setattr(search_model, "_load", lambda: pytest.fail("the model was fetched"))
    monkeypatch.setitem(sys.modules, "mem0", None)  # importing it fails: it would fetch the model
    monkeypatch.setattr("ww.memory.llm.model_available", lambda: True)
    return home


def _arrives(home: Path) -> None:
    folder = home / ".ww" / "models" / "models--qdrant--bge-small-en-v1.5-onnx-q" / "snapshots" / "abc"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model_optimized.onnx").write_bytes(b"weights")
    (folder / "tokenizer.json").write_text("{}")


def _fetch(monkeypatch, load) -> str:
    monkeypatch.setattr(search_model, "_load", load)
    return search_model.fetch()


def test_the_stop_hooks_curator_stays_due_until_the_model_is_there(home, monkeypatch):
    def curate():
        return CliRunner().invoke(main, ["memory", "curate", "--if-due"])

    assert curate().exit_code == 0
    assert not (home / ".ww/memory/.curator_last_run").exists()

    monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls: object()))
    monkeypatch.setattr("ww.memory.curator.run_curator", lambda *a, **k: dict(
        stale_marked=0, archived=0, exported_entries=0))
    assert curate().exit_code == 0
    assert (home / ".ww/memory/.curator_last_run").exists()


def test_capture_waits_in_the_queue_and_is_not_dropped(home, monkeypatch, tmp_path):
    payload = {"session_id": "s1", "transcript_path": str(tmp_path / "t.jsonl"), "cwd": "/p/shop"}
    done = CliRunner().invoke(main, ["memory", "capture"], input=json.dumps(payload))
    assert done.exit_code == 0 and "Queued" in done.output
    job = home / ".ww/llm-queue/capture-s1.json"
    for _ in range(llm_queue.MAX_ATTEMPTS + 1):
        assert llm_queue.retry() == []
    assert json.loads(job.read_text())["payload"] == payload and json.loads(job.read_text())["attempts"] == 0

    seen = {}
    monkeypatch.setattr(Mem0Client, "from_config", classmethod(lambda cls: SimpleNamespace(close=lambda: None)))
    monkeypatch.setattr(capture, "process_session_end", lambda **kw: seen.update(kw) or SimpleNamespace(error=None))
    assert [line.split()[2:] for line in llm_queue.retry()] == [["done", "capture-s1"]]
    assert seen["session_id"] == "s1" and not job.exists()


def test_a_search_by_hand_says_what_to_do(home):
    said = CliRunner().invoke(main, ["memory", "search", "tabs"])
    assert said.exit_code != 0 and "memory fetch-model" in said.output


def test_a_fetched_model_is_not_fetched_again(home, monkeypatch):
    assert "fetched" in _fetch(monkeypatch, lambda: _arrives(home))
    assert search_model.ready()
    assert _fetch(monkeypatch, lambda: pytest.fail("fetched again")) == ""
    # Another version of fastembed can keep its model elsewhere: it is asked once more.
    monkeypatch.setattr(search_model, "installed", lambda: "0.11.0")
    assert not search_model.ready()


def test_without_the_memory_extra_nothing_is_fetched(home, monkeypatch):
    monkeypatch.setattr(search_model, "installed", lambda: None)
    assert search_model.fetch() == "" and not (home / ".ww/models").exists()
    with pytest.raises(ImportError):  # as before: the caller says that mem0 is not installed
        Mem0Client.from_config()


def test_two_sessions_that_start_together_download_once(home, monkeypatch):
    started, go_on, loads = threading.Event(), threading.Event(), []

    def slow():
        loads.append(1)
        started.set()
        go_on.wait(5)
        _arrives(home)

    monkeypatch.setattr(search_model, "_load", slow)
    first = threading.Thread(target=search_model.fetch)
    first.start()
    assert started.wait(5)
    assert "another session" in search_model.fetch()
    go_on.set()
    first.join()
    assert len(loads) == 1 and search_model.ready()


def test_a_failed_download_is_tried_again_at_the_next_start(home, monkeypatch):
    def offline():
        raise OSError("no network")

    monkeypatch.setattr(search_model, "_load", offline)
    done = CliRunner().invoke(main, ["memory", "fetch-model"])
    assert done.exit_code != 0 and "no network" in done.output
    with pytest.raises(SearchModelMissing):
        Mem0Client.from_config()
    assert "fetched" in _fetch(monkeypatch, lambda: _arrives(home))


def test_a_half_download_is_no_model(home, monkeypatch):
    """fastembed takes a folder that is there for the whole model, and then cannot load it."""
    half = home / ".ww/models/models--qdrant--bge-small-en-v1.5-onnx-q/snapshots/abc/tokenizer.json"
    half.parent.mkdir(parents=True)
    half.write_text("{}")
    assert not search_model.ready()

    def load():
        if half.exists():
            raise ValueError("model_optimized.onnx is not there")
        _arrives(home)

    assert "fetched" in _fetch(monkeypatch, load)
    half.with_name("model_optimized.onnx").write_bytes(b"")  # damaged later
    assert not search_model.ready()


def test_a_session_start_returns_while_the_model_is_fetched(tmp_path, monkeypatch):
    """The real hook, with a stand-in for coworker whose download takes three seconds."""
    home, bin_dir, log = tmp_path / "home", tmp_path / "home/.ww/bin", tmp_path / "log"
    monkeypatch.setenv("HOME", str(home))
    places.mkdir(bin_dir)
    (bin_dir / "coworker").write_text(f"""#!/bin/sh
[ "$*" = "memory fetch-model" ] || exit 0
echo "started $("{sys.executable}" -c 'import os; print(os.getsid(0))')" >> "{log}"
sleep 3
echo "fetched" >> "{log}"
""")
    (bin_dir / "python").write_text(f'#!/bin/sh\nPYTHONPATH="{HOOKS.parents[2]}" exec "{sys.executable}" "$@"\n')
    for name in ("coworker", "python"):
        (bin_dir / name).chmod(0o755)
    payload = json.dumps({"session_id": "s1", "cwd": str(tmp_path), "source": "resume"})
    done = subprocess.run(["bash", str(HOOKS / "on-session-start.sh")], input=payload, text=True, capture_output=True,
                          env={**os.environ, "HOME": str(home)}, cwd=tmp_path, timeout=60)
    assert done.returncode == 0, done.stderr
    assert not log.exists() or "fetched" not in log.read_text(), "the hook waited for the download"
    for _ in range(100):
        if log.exists() and "fetched" in log.read_text():
            break
        time.sleep(0.1)
    started, end = log.read_text().splitlines()
    assert end == "fetched" and int(started.split()[1]) != os.getsid(0), "it lives on when the session is closed"
