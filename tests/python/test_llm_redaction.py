"""Nothing goes to a model with a key, token or password still in it (PRD 2026-12-23 P0-1).

The session-end capture sent the last 50,000 characters of the transcript as
they were. The client now takes secrets out of every message it sends, so a
caller cannot forget to.
"""
from __future__ import annotations

import json

import pytest
from coworker.memory import capture
from coworker.memory.llm import LLMClient, LLMResponse
from coworker.redact import GONE

SECRET = "sk-" + "a1B2c3D4e5F6g7H8i9J0"
PASSWORD = "hunter2-very-long"


@pytest.fixture
def sent(monkeypatch):
    """What the client hands to a provider, with Haiku standing by and never called."""
    seen: list[list[dict]] = []

    def call(self, cfg, messages, temperature, max_tokens, response_format):
        seen.append(messages)
        return LLMResponse(content="{}", model="haiku", provider="claude")

    monkeypatch.setattr("coworker.memory.llm.claude_cli", lambda: "/usr/bin/claude")
    monkeypatch.setattr(LLMClient, "_call_provider", call)
    return seen


def test_the_client_takes_secrets_out_of_what_it_sends(sent):
    LLMClient().chat(messages=[
        {"role": "system", "content": "Summarize. Use at most 200 tokens: no more."},
        {"role": "user", "content": f"export OPENAI_API_KEY={SECRET}\nDB_PASSWORD={PASSWORD}\nthe build passed"},
    ])
    system, user = sent[0]
    assert SECRET not in user["content"] and PASSWORD not in user["content"]
    assert GONE in user["content"] and "the build passed" in user["content"]
    # The instructions are the program's own words and stay as written.
    assert system["content"] == "Summarize. Use at most 200 tokens: no more."


def test_the_callers_messages_are_not_changed(sent):
    messages = [{"role": "user", "content": f"token={SECRET}"}]
    LLMClient().chat(messages=messages)
    assert messages == [{"role": "user", "content": f"token={SECRET}"}]


def test_session_end_capture_sends_no_secret(sent, tmp_path):
    transcript = tmp_path / "session.jsonl"
    transcript.write_text(json.dumps({"type": "user", "message": {"content": f"curl -H 'Authorization: Bearer {SECRET}' and password: {PASSWORD}"}}) + "\n")
    capture.process_session_end(None, LLMClient(), "s-1", str(transcript), audit_dir=str(tmp_path))
    text = "\n".join(m["content"] for m in sent[0])
    assert "Session transcript:" in text
    assert SECRET not in text and PASSWORD not in text
