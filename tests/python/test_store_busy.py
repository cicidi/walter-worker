"""The embedded lesson store takes one process at a time: an opening waits a moment, and long work lets go of it
between its calls (memory-platform DSGN-A, TST-AX)."""
from __future__ import annotations

import sys
import types

import pytest

from ww.memory import mem0_client, search_model
from ww.memory.mem0_client import BriefClient, ConfigError, Mem0Client, StoreBusy

HELD = "Storage folder /x is already accessed by another instance of Qdrant client."


@pytest.fixture
def store(tmp_path, monkeypatch):
    """mem0 with an embedded store. `held` is how often it is still in use when it is opened."""
    state = types.SimpleNamespace(held=0, tries=0, open=0, most=0, error=HELD)

    class Memory:
        def __init__(self):
            state.open += 1
            state.most = max(state.most, state.open)
            self.vector_store = types.SimpleNamespace(client=types.SimpleNamespace(close=self._close))

        def _close(self):
            state.open -= 1

        @classmethod
        def from_config(cls, cfg):
            state.tries += 1
            if state.tries <= state.held:
                raise RuntimeError(state.error)
            return cls()

        def search(self, **kw):
            return {"results": [{"id": "1", "memory": "x", "score": 0.9}]}

        def get(self, entry_id):
            raise RuntimeError("no such lesson")

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("FASTEMBED_CACHE_PATH", str(tmp_path / "models"))
    monkeypatch.setitem(sys.modules, "mem0", types.SimpleNamespace(Memory=Memory))
    monkeypatch.setattr(search_model, "missing", lambda: False)
    monkeypatch.setattr(mem0_client.time, "sleep", lambda s: None)
    return state


def test_it_waits_for_the_other_process(store):
    store.held = 3
    Mem0Client.from_config()
    assert store.tries == 4


def test_after_the_limit_it_says_that_the_store_is_busy(store, monkeypatch):
    monkeypatch.setattr(mem0_client, "BUSY_WAIT_SECONDS", 0.0)
    store.held = 10 ** 9
    with pytest.raises(StoreBusy, match="another process has the lesson store open"):
        Mem0Client.from_config()


def test_another_fault_is_said_at_once(store):
    store.held, store.error = 1, "the folder is damaged"
    with pytest.raises(ConfigError, match="the folder is damaged") as caught:
        Mem0Client.from_config()
    assert not isinstance(caught.value, StoreBusy) and store.tries == 1


def test_a_brief_client_has_the_store_only_during_a_call(store):
    client = BriefClient()
    assert store.tries == 0
    assert client.search(query="x", track_use=False)[0]["memory"] == "x"
    with pytest.raises(RuntimeError, match="no such lesson"):
        client.get("1")
    assert store.open == 0 and store.most == 1 and store.tries == 2


def test_training_does_not_hold_the_store_while_the_model_works(store, monkeypatch, tmp_path):
    from click.testing import CliRunner

    from ww.cli import main

    monkeypatch.setenv("WW_ANALYTICS_DB", str(tmp_path / "a.db"))
    monkeypatch.setattr("ww.memory.llm.model_available", lambda: True)
    held = []
    monkeypatch.setattr("ww.memory.train.run_training_pipeline", lambda mem0, *a, **kw: held.append(store.open) or
                        {"sessions_processed": 0, "lessons_extracted": 0, "errors": []})
    done = CliRunner().invoke(main, ["memory", "train"])
    assert done.exit_code == 0 and "Training complete" in done.output and held == [0], done.output
