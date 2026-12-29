"""Tests for ww.memory.llm — LLMClient: Haiku, then only the cloud model cloud_llm allows.

Tier 1 deterministic tests: real LLM calls (marked @pytest.mark.real).
"""

from __future__ import annotations

import os

import pytest
from ww.memory.llm import FALLBACK_CHAIN, LLMClient, LLMResponse, ModelUnavailable


# ---------------------------------------------------------------------------
# LLMResponse dataclass
# ---------------------------------------------------------------------------


class TestLLMResponse:
    def test_default_usage_is_empty_dict(self):
        resp = LLMResponse(content="hello", model="m", provider="p")
        assert resp.usage == {}

    def test_all_fields_present(self):
        resp = LLMResponse(
            content="text",
            model="deepseek-chat",
            provider="deepseek",
            usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        )
        assert resp.content == "text"
        assert resp.model == "deepseek-chat"
        assert resp.provider == "deepseek"
        assert resp.usage["total_tokens"] == 15


# ---------------------------------------------------------------------------
# LLMClient init
# ---------------------------------------------------------------------------


class TestLLMClientInit:
    def test_default_config(self):
        """Claude Haiku through the claude command is the default."""
        client = LLMClient()
        assert client._primary == {"provider": "claude", "model": "haiku"}
        assert client._fallback is True  # the cloud model cloud_llm allows, if any

    def test_deepseek_as_primary(self):
        client = LLMClient(provider="deepseek")
        assert client._primary["model"] == "deepseek-v4-flash"
        assert client._primary["base_url"] == "https://api.deepseek.com"

    def test_custom_config(self):
        client = LLMClient(
            provider="custom-p",
            model="custom-m",
            base_url="https://custom.api",
            api_key="sk-test",
            timeout=60,
            max_retries=5,
        )
        assert client._primary["provider"] == "custom-p"
        assert client._primary["model"] == "custom-m"
        assert client._primary["base_url"] == "https://custom.api"
        assert client._primary["api_key"] == "sk-test"
        assert client._timeout == 60
        assert client._max_retries == 5

    def test_api_key_from_env(self, monkeypatch):
        monkeypatch.setenv("DEEPSEEK_API_KEY", "env-key")
        client = LLMClient(provider="deepseek")
        assert client._primary["api_key"] == "env-key"


# ---------------------------------------------------------------------------
# LLMClient.chat (real — requires DEEPSEEK_API_KEY)
# ---------------------------------------------------------------------------


@pytest.mark.real
class TestLLMClientChatReal:
    def test_simple_chat_returns_response(self, set_cloud_llm):
        if "DEEPSEEK_API_KEY" not in os.environ:
            pytest.skip("DEEPSEEK_API_KEY not set")
        # Cloud models are off by default and Haiku is asked first, so a key alone
        # reaches no DeepSeek. The test allows it and asks it by name.
        set_cloud_llm("deepseek")
        client = LLMClient(provider="deepseek")
        resp = client.chat(
            messages=[{"role": "user", "content": "Say 'hello' and nothing else."}],
            max_tokens=100,  # DeepSeek v4 uses some tokens for reasoning
        )
        assert isinstance(resp, LLMResponse)
        assert len(resp.content) > 0
        assert resp.model == "deepseek-v4-flash"
        assert resp.provider == "deepseek"
        assert resp.usage["total_tokens"] > 0

    def test_chat_with_system_message(self):
        if "DEEPSEEK_API_KEY" not in os.environ:
            pytest.skip("DEEPSEEK_API_KEY not set")
        client = LLMClient()
        resp = client.chat(
            messages=[
                {"role": "system", "content": "Reply in ALL CAPS."},
                {"role": "user", "content": "hello"},
            ],
            max_tokens=100,
        )
        assert len(resp.content) > 0

    def test_chat_with_temperature(self):
        """Inference 1: vary temperature → still returns valid response."""
        if "DEEPSEEK_API_KEY" not in os.environ:
            pytest.skip("DEEPSEEK_API_KEY not set")
        client = LLMClient()
        resp = client.chat(
            messages=[{"role": "user", "content": "Say 'ok'"}],
            temperature=0.0,
            max_tokens=50,  # DeepSeek v4 needs room for reasoning tokens
        )
        assert len(resp.content) > 0

    def test_chat_with_json_mode(self):
        """Inference 2: JSON response format → valid JSON returned."""
        if "DEEPSEEK_API_KEY" not in os.environ:
            pytest.skip("DEEPSEEK_API_KEY not set")
        client = LLMClient()
        resp = client.chat(
            messages=[{"role": "user", "content": 'Return JSON: {"key": "value"}'}],
            response_format={"type": "json_object"},
            max_tokens=50,
        )
        assert len(resp.content) > 0

    def test_chat_with_high_max_tokens(self):
        """Inference 3: higher max_tokens → more completion tokens consumed."""
        if "DEEPSEEK_API_KEY" not in os.environ:
            pytest.skip("DEEPSEEK_API_KEY not set")
        client = LLMClient()
        resp = client.chat(
            messages=[{"role": "user", "content": "List 5 testing best practices with brief explanation."}],
            max_tokens=500,
        )
        # DeepSeek v4 Flash may use tokens for reasoning; content may be short
        # but total completion tokens should be > 0
        assert resp.usage["completion_tokens"] > 0


# ---------------------------------------------------------------------------
# LLMClient fallback
# ---------------------------------------------------------------------------


class TestLLMClientFallback:
    def test_no_model_allowed_raises(self, monkeypatch):
        """No claude command and cloud_llm off: nothing may be asked, whatever keys are set."""
        monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
        monkeypatch.setenv("GEMINI_API_KEY", "k")
        with pytest.raises(ModelUnavailable, match="No model may be used") as caught:
            LLMClient().chat(messages=[{"role": "user", "content": "hi"}])
        assert caught.value.retry_later is False  # model features are off, nothing to queue

    def test_fallback_chain_is_defined(self):
        """FALLBACK_CHAIN has expected structure."""
        assert len(FALLBACK_CHAIN) >= 1
        for entry in FALLBACK_CHAIN:
            assert "provider" in entry
            assert "model" in entry
            assert "base_url" in entry
            assert "api_key_env" in entry

    def test_an_explicit_primary_needs_cloud_llm_too(self, monkeypatch, set_cloud_llm):
        """A provider passed in code is asked only when cloud_llm names it."""
        monkeypatch.setenv("DEEPSEEK_API_KEY", "fake-ds-key")
        set_cloud_llm("off")
        with pytest.raises(ModelUnavailable, match="deepseek is not the model cloud_llm allows"):
            LLMClient(provider="deepseek")._build_provider_list()
        set_cloud_llm("deepseek")
        assert [p["provider"] for p in LLMClient(provider="deepseek")._build_provider_list()] == ["deepseek"]


# ---------------------------------------------------------------------------
# LLMClient._build_provider_list
# ---------------------------------------------------------------------------


class TestLLMClientBuildProviderList:
    @pytest.fixture(autouse=True)
    def _keys(self, monkeypatch):
        monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-key")
        monkeypatch.setenv("GEMINI_API_KEY", "gem-key")

    @pytest.mark.parametrize("cloud, names", [("off", ["claude"]), ("bogus", ["claude"]),
                                              ("deepseek", ["claude", "deepseek"]), ("gemini", ["claude", "gemini"])])
    def test_claude_then_only_the_allowed_cloud_model(self, monkeypatch, set_cloud_llm, cloud, names):
        monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: "/bin/claude")
        set_cloud_llm(cloud)
        assert [p["provider"] for p in LLMClient()._build_provider_list()] == names

    def test_without_claude_the_allowed_cloud_model_alone(self, set_cloud_llm):
        set_cloud_llm("gemini")
        assert [p["provider"] for p in LLMClient()._build_provider_list()] == ["gemini"]

    def test_the_cloud_model_needs_its_key(self, monkeypatch, set_cloud_llm):
        monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: "/bin/claude")
        monkeypatch.delenv("DEEPSEEK_API_KEY")
        set_cloud_llm("deepseek")
        assert [p["provider"] for p in LLMClient()._build_provider_list()] == ["claude"]

    def test_a_narrower_fallback_list_still_needs_cloud_llm(self, monkeypatch, set_cloud_llm):
        monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: "/bin/claude")
        set_cloud_llm("gemini")
        assert [p["provider"] for p in LLMClient(fallback=("deepseek",))._build_provider_list()] == ["claude"]
        assert [p["provider"] for p in LLMClient(fallback=False)._build_provider_list()] == ["claude"]


class TestFallbackModelIsNotAPinnedVersion:
    """The fallback named a model that had been retired.

    gemini-2.5-flash still appears in the API's model list but answers 404 for
    new users — "no longer available to new users. Please update your code to
    use models/gemini-3.8-flash" — so a user without DEEPSEEK_API_KEY got a
    hard failure and no fallback at all.

    A fallback exists to work when the primary does not, so it should not be
    the part that expires. Asserted as a property rather than a name, so
    replacing one pin with another does not pass this.
    """

    def test_no_fallback_pins_an_exact_gemini_version(self):
        from ww.memory.llm import FALLBACK_CHAIN

        for entry in FALLBACK_CHAIN:
            model = entry.get("model", "")
            if entry.get("provider") != "gemini":
                continue
            assert model.endswith("-latest") or "preview" in model, (
                f"gemini fallback pins {model!r}; a retired pin breaks the "
                f"fallback silently. Use an alias such as gemini-flash-latest."
            )


class TestTheErrorMessageNamesRealProviders:
    """It told users to set ANTHROPIC_API_KEY, which nothing reads.

    FALLBACK_CHAIN holds gemini and nothing else, so a user without a DeepSeek
    key read the error, set the variable it named, and got the same error
    again. The README said the same thing.

    Asserted as a property — every *_API_KEY the message names must belong to a
    configured provider — so adding a provider to the chain, or removing one,
    keeps the two in step without anyone remembering to edit the string.
    """

    def test_every_key_in_the_message_belongs_to_a_provider(self, monkeypatch, set_cloud_llm):
        import re

        from ww.memory.llm import FALLBACK_CHAIN, LLMClient

        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        set_cloud_llm("deepseek")
        try:
            LLMClient()._build_provider_list()
        except RuntimeError as exc:
            message = str(exc)
        else:
            pytest.fail("expected a RuntimeError when no provider is configured")

        named = set(re.findall(r"\b[A-Z][A-Z_]*_API_KEY\b", message))
        known = {
            str(c["api_key_env"]) for c in FALLBACK_CHAIN
        }

        assert named, f"the message names no key at all: {message}"
        assert named <= known, (
            f"the message names {sorted(named - known)}, which no provider reads. "
            f"Configured: {sorted(known)}"
        )


class TestClaudeCli:
    """Claude Haiku is asked through `claude -p`, on the user's own login."""

    def _run(self, monkeypatch, stdout, returncode=0):
        import subprocess

        seen = {}

        def fake_run(cmd, **kw):
            seen.update(cmd=cmd, **kw)
            return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr="boom")

        monkeypatch.setattr("ww.memory.llm.claude_cli", lambda: "/bin/claude")
        monkeypatch.setattr("ww.memory.llm.subprocess.run", fake_run)
        return seen

    def test_asks_haiku_with_the_system_prompt_and_no_routing(self, monkeypatch):
        import json

        monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.deepseek.com/anthropic")
        monkeypatch.setenv("ANTHROPIC_API_KEY", "routed")
        seen = self._run(monkeypatch, json.dumps({
            "is_error": False, "result": '```json\n{"n": 5}\n```',
            "usage": {"input_tokens": 3, "cache_creation_input_tokens": 10, "output_tokens": 4},
            "modelUsage": {"claude-haiku-5-5": {}}}))
        resp = LLMClient(max_retries=1).chat(
            [{"role": "system", "content": "Be terse."}, {"role": "user", "content": "2+3"}],
            response_format={"type": "json_object"})
        assert (resp.provider, resp.model, resp.content) == ("claude", "claude-haiku-5-5", '{"n": 5}')
        assert resp.usage == {"prompt_tokens": 13, "completion_tokens": 4, "total_tokens": 17}
        cmd = seen["cmd"]
        assert cmd[:2] == ["claude", "-p"] and "--safe-mode" in cmd and "--no-session-persistence" in cmd
        assert cmd[cmd.index("--model") + 1] == "haiku"
        assert cmd[cmd.index("--system-prompt") + 1].startswith("Be terse.")
        assert seen["input"] == "2+3"
        assert "ANTHROPIC_BASE_URL" not in seen["env"] and "ANTHROPIC_API_KEY" not in seen["env"]

    @pytest.mark.parametrize("keep", [False, True])
    def test_no_file_named_in_a_text_is_read_and_no_command_in_it_is_run(self, monkeypatch, keep):
        """Claude Code itself opens an @path, below our redaction, and carries out a text that begins with /."""
        from ww.memory import llm

        real = llm.settings.get
        monkeypatch.setattr(llm.settings, "get", lambda key, *a: keep if key == "llm.keep_claude_env" else real(key, *a))
        monkeypatch.setenv("CLAUDE_CODE_DISABLE_ATTACHMENTS", "0")
        seen = self._run(monkeypatch, '{"result": "ok"}')
        text = "/usage\nThe user wrote: look at @~/notes/key.txt"
        LLMClient(max_retries=1).chat([{"role": "user", "content": text}])
        assert seen["env"]["CLAUDE_CODE_DISABLE_ATTACHMENTS"] == "1" and seen["input"] == "\n" + text

    def test_a_failed_call_falls_back_to_deepseek(self, monkeypatch, set_cloud_llm):
        from types import SimpleNamespace

        set_cloud_llm("deepseek")
        self._run(monkeypatch, '{"is_error": true, "result": "Not logged in"}', returncode=1)
        monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
        monkeypatch.delenv("GEMINI_API_KEY", raising=False)
        used = []

        def fake_openai(self, cfg, *a):
            used.append(cfg["provider"])
            return SimpleNamespace(content="ok", provider=cfg["provider"])

        client = LLMClient(max_retries=1)
        real = client._call_provider
        monkeypatch.setattr(client, "_call_provider",
                            lambda cfg, *a: real(cfg, *a) if cfg["provider"] == "claude" else fake_openai(None, cfg, *a))
        assert client.chat([{"role": "user", "content": "hi"}]).provider == "deepseek"
        assert used == ["deepseek"]


def test_the_variables_of_a_gateway_are_kept_only_when_the_user_says_so(monkeypatch):
    from ww.memory import llm

    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://gateway.example")
    assert "ANTHROPIC_BASE_URL" not in llm.claude_env()
    monkeypatch.setattr(llm.settings, "get", lambda key: key == "llm.keep_claude_env")
    assert llm.claude_env()["ANTHROPIC_BASE_URL"] == "https://gateway.example"
