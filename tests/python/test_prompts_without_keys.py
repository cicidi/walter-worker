"""What a session's text becomes before a model reads it: keys go first, then the cut (DSGN-J of memory-platform)."""
import json

import pytest

from coworker.analytics import outcome
from coworker.memory import capture, engine
from coworker.redact import redact

KEY = ("-----BEGIN RSA PRIVATE KEY-----\n" + "\n".join("MIIEow" + "A1b2C3d4" * 7 for _ in range(27))
       + "\n-----END RSA PRIVATE KEY-----")
MENTION = "what is -----BEGIN PRIVATE KEY----- ?"


def row(text):
    return json.dumps({"type": "user", "message": {"role": "user", "content": text}})


class Model:
    """Takes out what LLMClient.chat takes out, and keeps the rest."""

    def chat(self, messages, **_):
        self.sent = redact(messages[-1]["content"])
        raise RuntimeError("no answer")


class Store:
    def search(self, **_):
        return []


def at_session_end(tmp_path, text):
    path = tmp_path / "s.jsonl"
    path.write_text(text)
    model = Model()
    capture.process_session_end(Store(), model, "s", transcript_path=str(path))
    return model.sent


def by_engine(tmp_path, text):
    model = Model()
    engine.extract_and_store(Store(), model, "s", text)
    return model.sent


@pytest.mark.parametrize("sent", [at_session_end, by_engine])
def test_a_key_whose_beginning_is_cut_off_is_not_sent(tmp_path, sent):
    key = row(KEY)
    after = row("t" * (50000 - len(key) // 2))
    assert "A1b2C3d4" not in sent(tmp_path, f"{key}\n{after}")
    assert "A1b2C3d4" not in sent(tmp_path, KEY + "\n" + "t" * (50000 - len(KEY) // 2)), "no JSON"
    assert "A1b2C3d4" not in sent(tmp_path, f"[user] {KEY}\n[assistant] saved"), "the form train.py builds"


@pytest.mark.parametrize("sent", [at_session_end, by_engine])
def test_the_mention_of_a_key_costs_only_its_own_line(tmp_path, sent):
    assert "fix the login bug" in sent(tmp_path, f"{row(MENTION)}\n{row('fix the login bug')}")


@pytest.mark.parametrize("sent", [at_session_end, by_engine])
def test_the_end_of_a_long_session_is_sent(tmp_path, sent):
    text = sent(tmp_path, "\n".join(row(f"line {n}") for n in range(2000)))
    assert "line 1999" in text and "line 1 " not in text and len(text) <= 50100
    assert "the end" in sent(tmp_path, row("x" * 60000 + "the end")), "one line longer than the limit"


def test_the_mention_of_a_key_costs_an_outcome_only_its_own_message():
    said = [{"type": "user", "content": MENTION}, {"type": "assistant", "content": "It starts a key."},
            {"type": "user", "content": "fix the login bug"}, {"type": "user", "content": KEY}]
    text = outcome.record(said)
    assert "fix the login bug" in text and "A1b2C3d4" not in text
