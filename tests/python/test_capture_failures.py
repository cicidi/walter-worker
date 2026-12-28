"""TST-AR: a run of capture that fails leaves one audit line with the kind of failure, and ends at a limit (IMPL-Z)."""

from __future__ import annotations

import json
import time
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from ww import config, llm_queue
from ww.cli import main
from ww.memory import capture
from ww.memory.llm import LLMClient, ModelUnavailable
from ww.memory.mem0_client import Mem0Client, StoreBusy

PRIVATE = "the user said a private thing"


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Runs `memory capture` for a session; gives its result and the lines of the audit log."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(config, "GLOBAL_DIR", tmp_path / ".ww")
    monkeypatch.setattr("ww.memory.llm.model_available", lambda: True)
    monkeypatch.setattr(Mem0Client, "from_config", lambda **kw: SimpleNamespace(search=lambda **k: [], close=lambda: None))
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(json.dumps({"type": "user", "content": PRIVATE}))

    def go(path=transcript):
        done = CliRunner().invoke(main, ["memory", "capture"],
                                  input=json.dumps({"session_id": "s1", "transcript_path": str(path)}))
        log = tmp_path / ".ww/memory/audit.log"
        return done, log.read_text().splitlines() if log.exists() else []

    return go


def _fail(exc):
    def raise_it(*args, **kw):
        raise exc
    return raise_it


def _reason(lines):
    assert len(lines) == 1, lines
    assert PRIVATE not in lines[0]
    assert " sync stop s1 " in lines[0]
    return json.loads(lines[0].split(" error reason=")[1])


def test_a_store_held_open_elsewhere(run, monkeypatch):
    """Nothing was tried, so it waits in the queue; it was counted as a failure and the lessons were lost."""
    asked = []
    monkeypatch.setattr(LLMClient, "chat", lambda *a, **kw: asked.append(a))
    monkeypatch.setattr(Mem0Client, "from_config", _fail(StoreBusy("another process has it")))
    done, lines = run()
    assert done.exit_code == 0 and "Queued" in done.output
    assert lines == [] and asked == []
    for _ in range(llm_queue.MAX_ATTEMPTS + 1):
        assert llm_queue.retry() == []
    assert llm_queue.count() == 1, "waiting for the store is no failed attempt"


def test_a_store_taken_while_the_model_answered(run, monkeypatch):
    """The lessons were made, and then the store was busy: the session waits too."""
    stores = iter([SimpleNamespace(close=lambda: None)])

    def from_config(**kw):
        try:
            return next(stores)
        except StopIteration:
            raise StoreBusy("another process has it") from None

    monkeypatch.setattr(Mem0Client, "from_config", from_config)
    monkeypatch.setattr(LLMClient, "chat", lambda *a, **kw: SimpleNamespace(content='{"lessons": [{"memory": "x"}]}'))
    done, _ = run()
    assert done.exit_code == 0 and llm_queue.count() == 1, done.output


def test_a_store_that_does_not_open(run, monkeypatch):
    monkeypatch.setattr(Mem0Client, "from_config", _fail(OSError(PRIVATE)))
    done, lines = run()
    assert done.exit_code == 1
    assert _reason(lines) == "the store does not open (OSError)"


def test_a_transcript_that_cannot_be_read(run, tmp_path):
    done, lines = run(tmp_path / "gone.jsonl")
    assert done.exit_code == 1
    assert _reason(lines) == "the transcript cannot be read (FileNotFoundError)"


@pytest.mark.parametrize("asked, queued", [(["claude"], 1), (["claude", "deepseek"], 0)])
def test_a_provider_that_fails_is_named(run, monkeypatch, asked, queued):
    """With a cloud model allowed the job does not wait in the queue, so the line is all that is left of it."""
    monkeypatch.setattr(LLMClient, "_build_provider_list", lambda self: [{"provider": p} for p in asked])
    monkeypatch.setattr(LLMClient, "_call_provider", _fail(TimeoutError(PRIVATE)))
    done, lines = run()
    assert done.exit_code == 0
    assert _reason(lines) == "no model answered (TimeoutError)"
    assert llm_queue.count() == queued


def test_an_answer_that_is_no_json(run, monkeypatch):
    monkeypatch.setattr(LLMClient, "chat", lambda self, *a, **kw: SimpleNamespace(content=PRIVATE))
    done, lines = run()
    assert done.exit_code == 1
    assert _reason(lines) == "the answer is no JSON"


def test_any_other_failure_gives_its_type_and_no_text(run, monkeypatch):
    monkeypatch.setattr(LLMClient, "chat", _fail(KeyError(PRIVATE)))
    done, lines = run()
    assert done.exit_code == 1
    assert _reason(lines) == "KeyError"


def test_a_run_that_hangs_ends_at_the_limit(run, monkeypatch):
    """The retries of the model client catch every Exception; the limit has to get past them."""
    monkeypatch.setattr(capture, "RUN_LIMIT_SECONDS", 1)
    monkeypatch.setattr(LLMClient, "_build_provider_list", lambda self: [{"provider": "a"}, {"provider": "b"}])
    monkeypatch.setattr(LLMClient, "_call_provider", lambda self, *a: time.sleep(20))
    began = time.monotonic()
    done, lines = run()
    assert time.monotonic() - began < 10
    assert done.exit_code == 1
    assert _reason(lines) == "the run took longer than its limit"


def test_the_limit_holds_while_the_store_opens_and_for_a_queued_capture(run, monkeypatch, tmp_path):
    monkeypatch.setattr(capture, "RUN_LIMIT_SECONDS", 1)
    monkeypatch.setattr(Mem0Client, "from_config", lambda **kw: time.sleep(20))
    llm_queue.put("capture", "s1", {"session_id": "s1", "transcript_path": str(tmp_path / "t.jsonl"), "cwd": ""})
    llm_queue.retry()
    job = json.loads(next(llm_queue.queue_dir().glob("*.json")).read_text())
    assert job["attempts"] == 1
    assert _reason((tmp_path / ".ww/memory/audit.log").read_text().splitlines()) == "the run took longer than its limit"


def test_the_limit_is_ten_minutes_for_the_whole_run():
    assert capture.RUN_LIMIT_SECONDS == 600


@pytest.mark.parametrize("quiet", ["no model", "no memory extra"])
def test_a_machine_that_is_not_set_up_leaves_no_line(run, monkeypatch, quiet):
    """Capture runs after every session: a state that nobody wants changed is no failure."""
    if quiet == "no model":
        monkeypatch.setattr("ww.memory.llm.model_available", lambda: False)
    else:
        monkeypatch.setattr(Mem0Client, "from_config", _fail(ModuleNotFoundError("No module named 'mem0'", name="mem0")))
    done, lines = run()
    assert lines == []
    assert (done.exit_code == 0) == (quiet == "no model")


def test_a_model_that_is_switched_off_in_the_middle_is_no_failure(run, monkeypatch):
    monkeypatch.setattr(LLMClient, "chat", _fail(ModelUnavailable("off", retry_later=False)))
    done, lines = run()
    assert (done.exit_code, lines) == (0, [])
