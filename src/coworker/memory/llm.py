"""LLM client with Claude Haiku primary + automatic provider fallback chain.

Fallback order: Claude Haiku → DeepSeek Flash → Gemini Flash → raise.
Claude Haiku is reached through the `claude` command (`claude -p`), so it runs on
the user's Claude login and needs no API key. The backups are accessed via the
OpenAI-compatible API and are tried only when their key is set.
"""

from __future__ import annotations

import logging
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field

from openai import OpenAI

logger = logging.getLogger(__name__)

CLAUDE_CLI: dict[str, str] = {"provider": "claude", "model": "haiku"}

# Variables that route `claude` to another endpoint or bill an API key. A hook
# started from `claude-proxy deepseek` inherits them; dropped, the call runs on
# the user's own Claude login, which is the point of asking Claude.
_CLAUDE_ROUTING_ENV = ("ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")

def claude_cli() -> str | None:
    """Path of the `claude` command, or None when it is not installed."""
    return shutil.which("claude")


FALLBACK_CHAIN: list[dict[str, str]] = [
    {
        "provider": "deepseek",
        "model": "deepseek-v4-flash",
        "base_url": "https://api.deepseek.com",
        "api_key_env": "DEEPSEEK_API_KEY",
    },
    {
        # The alias, not a pinned version. This entry was "gemini-2.5-flash",
        # which the API still lists but now answers 404 for — "no longer
        # available to new users" — so a user without DEEPSEEK_API_KEY got a
        # hard failure and no fallback at all. A fallback's whole job is to
        # work when the primary does not, so it should not be the thing that
        # expires; the pin is what broke it.
        "provider": "gemini",
        "model": "gemini-flash-latest",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "api_key_env": "GEMINI_API_KEY",
    },
]


@dataclass
class LLMResponse:
    """Result from an LLM chat completion call."""

    content: str
    model: str
    provider: str
    usage: dict = field(default_factory=dict)


class LLMClient:
    """Thin wrapper around chat completions with fallback.

    Primary provider is Claude Haiku through the `claude` command. On failure,
    falls back through DeepSeek Flash → Gemini Flash, each only when its key is
    set. Passing provider or base_url makes that OpenAI-compatible service the
    primary instead. Raises RuntimeError if all are exhausted.
    """

    def __init__(
        self,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: int = 30,
        max_retries: int = 3,
        fallback: bool | tuple[str, ...] = True,
    ):
        if provider is None and base_url is None:
            self._primary = {**CLAUDE_CLI, "model": model or CLAUDE_CLI["model"]}
        else:
            self._primary = {
                "provider": provider or "deepseek",
                "model": model or "deepseek-v4-flash",
                "base_url": base_url or "https://api.deepseek.com",
                "api_key": api_key or os.environ.get("DEEPSEEK_API_KEY", ""),
            }
        self._timeout = timeout
        self._max_retries = max_retries
        # False: the text may go to the primary provider only; a tuple of
        # provider names: only those backups may see it.
        self._fallback = [c for c in FALLBACK_CHAIN if c["provider"] != self._primary["provider"]
                          and (fallback is True or (fallback and c["provider"] in fallback))]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def chat(
        self,
        messages: list[dict],
        *,
        temperature: float = 0.3,
        max_tokens: int = 1000,
        response_format: dict | None = None,
    ) -> LLMResponse:
        """Send a chat completion request with automatic provider fallback.

        Args:
            messages: List of {"role": ..., "content": ...} dicts.
            temperature: Sampling temperature (0.0–2.0).
            max_tokens: Maximum tokens in the response.
            response_format: Optional OpenAI-style format spec
                (e.g. ``{"type": "json_object"}``).

        Returns:
            LLMResponse with content, model, provider, and token usage.

        Raises:
            RuntimeError: All providers exhausted.
        """
        providers = self._build_provider_list()
        last_error: Exception | None = None

        for cfg in providers:
            try:
                return self._call_provider(cfg, messages, temperature, max_tokens, response_format)
            except Exception as exc:
                logger.warning("LLM provider %s failed: %s", cfg["provider"], exc)
                last_error = exc
                continue

        raise RuntimeError(f"All LLM providers exhausted. Last error: {last_error}")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_provider_list(self) -> list[dict[str, str]]:
        """Return the ordered list of provider configs to try.

        Supports COWORKER_LLM_MODELS env var override:
        e.g. COWORKER_LLM_MODELS="sonnet" (replaces the primary's model)
        """
        providers: list[dict[str, str]] = []

        # Allow env var override of model names
        override = os.environ.get("COWORKER_LLM_MODELS", "")
        model_overrides = [m.strip() for m in override.split(",") if m.strip()] if override else []

        if (claude_cli() if self._primary["provider"] == "claude" else self._primary.get("api_key")):
            primary = dict(self._primary)
            if model_overrides:
                primary["model"] = model_overrides[0]
            providers.append(primary)

        for cfg in self._fallback:
            api_key = cfg.get("api_key") or os.environ.get(str(cfg["api_key_env"]), "")
            if api_key:
                providers.append({**cfg, "api_key": api_key})
        if not providers:
            # Named providers only. This advertised ANTHROPIC_API_KEY, which
            # no code path reads — FALLBACK_CHAIN holds gemini and nothing
            # else — so a user who set it got the same error again. The message
            # is built from the chain instead of listing keys by hand, so it
            # cannot drift from what actually works.
            keys = [str(c["api_key_env"]) for c in FALLBACK_CHAIN]
            raise RuntimeError(
                "No LLM provider configured. Install the `claude` command and log in, or set "
                + ", ".join(keys[:-1]) + " or " + keys[-1] + " in the environment."
            )
        return providers

    def _call_provider(
        self,
        cfg: dict[str, str],
        messages: list[dict],
        temperature: float,
        max_tokens: int,
        response_format: dict | None,
    ) -> LLMResponse:
        """Call a single provider with retry logic."""
        if cfg["provider"] == "claude":
            return self._call_claude_cli(cfg, messages, response_format)
        api_key = str(cfg["api_key"])
        client = OpenAI(base_url=str(cfg["base_url"]), api_key=api_key, timeout=self._timeout)

        last_error: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                kwargs: dict = dict(
                    model=str(cfg["model"]),
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                if response_format:
                    kwargs["response_format"] = response_format

                resp = client.chat.completions.create(**kwargs)
                msg = resp.choices[0].message
                content = msg.content or ""

                # DeepSeek v4: if reasoning consumed all tokens, content may be empty.
                # Fall back to reasoning_content so callers always get usable text.
                if not content and msg.model_extra:
                    reasoning = msg.model_extra.get("reasoning_content", "")
                    if reasoning:
                        content = f"[reasoning] {reasoning}"

                return LLMResponse(
                    content=content,
                    model=str(cfg["model"]),
                    provider=str(cfg["provider"]),
                    usage={
                        "prompt_tokens": resp.usage.prompt_tokens if resp.usage else 0,
                        "completion_tokens": resp.usage.completion_tokens if resp.usage else 0,
                        "total_tokens": resp.usage.total_tokens if resp.usage else 0,
                    },
                )
            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries - 1:
                    time.sleep(2**attempt)
                continue

        raise last_error  # type: ignore[misc]


    def _call_claude_cli(
        self,
        cfg: dict[str, str],
        messages: list[dict],
        response_format: dict | None,
    ) -> LLMResponse:
        """Ask Claude through `claude -p`, with retry logic.

        --safe-mode leaves out CLAUDE.md, hooks, skills and MCP servers, so the
        model reads only these messages and the call cannot start a SessionEnd
        hook that asks for another summary. --no-session-persistence keeps the
        call out of the session list. The command has no temperature or token
        limit; those arguments apply to the API providers only.
        """
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        turns = [m for m in messages if m["role"] != "system"]
        if len(turns) == 1:
            prompt = turns[0]["content"]
        else:
            prompt = "\n\n".join(f"{m['role'].capitalize()}: {m['content']}" for m in turns)
        if response_format and response_format.get("type") == "json_object":
            system = (system + "\n\nReply with one JSON object only, no other text.").strip()
        cmd = ["claude", "-p", "--safe-mode", "--model", str(cfg["model"]), "--output-format", "json",
               "--no-session-persistence", "--tools", ""]
        if system:
            cmd += ["--system-prompt", system]
        env = {k: v for k, v in os.environ.items() if k not in _CLAUDE_ROUTING_ENV}

        last_error: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, env=env,
                                      cwd=tempfile.gettempdir(), timeout=self._timeout)
                out = json.loads(proc.stdout or "{}")
                if proc.returncode != 0 or out.get("is_error") or "result" not in out:
                    raise RuntimeError(f"claude exited {proc.returncode}: {(out.get('result') or proc.stderr)[:300]}")
                content = out["result"]
                if response_format:  # Claude may still fence the JSON
                    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip())
                usage = out.get("usage") or {}
                prompt_tokens = sum(usage.get(k, 0) for k in
                                    ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
                completion_tokens = usage.get("output_tokens", 0)
                return LLMResponse(
                    content=content,
                    model=next(iter(out.get("modelUsage") or {}), str(cfg["model"])),
                    provider="claude",
                    usage={
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": prompt_tokens + completion_tokens,
                    },
                )
            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries - 1:
                    time.sleep(2**attempt)
                continue

        raise last_error  # type: ignore[misc]
