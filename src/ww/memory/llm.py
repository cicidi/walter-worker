"""LLM client: Claude Haiku first, then at most the one cloud model the user allowed (DSGN-D).

Claude Haiku is reached through the `claude` command (`claude -p`), so it runs on
the user's Claude login and needs no API key. When it fails, the only other model
is the one named by the `cloud_llm` option in ~/.ww/coworker.yaml
(deepseek or gemini), reached through the OpenAI-compatible API and only when its
key is set. With `off` (the default) no cloud model is ever asked, whatever keys
are set; a key alone turns nothing on.

Whichever model is asked, keys, tokens and passwords are taken out of the
messages first (ww.redact).
"""

from __future__ import annotations

import logging
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field

from .. import places, settings
from ..ask_claude import NO_FILES
from ..ask_tool import as_text
from ..redact import redact

try:
    from openai import OpenAI
except ImportError:  # it comes with the [memory] extra, and only the cloud model needs it
    OpenAI = None

logger = logging.getLogger(__name__)

CLAUDE_CLI: dict[str, str] = {"provider": "claude", "model": "haiku"}

# Variables that route `claude` to another endpoint or bill an API key. A hook
# started from `claude-proxy deepseek` inherits them; dropped, the call runs on
# the user's own Claude login, which is the point of asking Claude. Where Claude is
# reached only through a gateway, llm.keep_claude_env keeps them.
_CLAUDE_ROUTING_ENV = ("ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


def claude_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for running `claude`, without the variables that route it elsewhere (unless the user keeps them).

    Ours are in it under both names, because the hooks it runs can be older (walter-worker DSGN-L).
    """
    keep = settings.get("llm.keep_claude_env")
    env = {k: v for k, v in os.environ.items() if keep or k not in _CLAUDE_ROUTING_ENV}
    return places.both_names(env | (extra or {}))


def claude_cli() -> str | None:
    """Path of the `claude` command, or None when it is not installed. llm.provider off does not stop it."""
    return shutil.which("claude")


EXHAUSTED = "All LLM providers exhausted"  # how the message starts when every model asked failed


class ModelUnavailable(RuntimeError):
    """No model this machine allows gave an answer.

    `retry_later` is true when Haiku was asked and failed and no cloud model was
    allowed to stand in: the job can wait in ~/.ww/llm-queue/. It is false
    when there is no model to ask at all (no `claude` command and no cloud model
    allowed): model features are then off, and nothing is queued.
    """

    def __init__(self, message: str, retry_later: bool = False):
        super().__init__(message)
        self.retry_later = retry_later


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


def cloud_provider() -> dict[str, str] | None:
    """The cloud model the setting llm.fallback allows, or None.

    The setting is the plugin option `cloud_llm` unless walter-worker.json names
    another (ww/settings.py). None for `off`.
    None too when llm.provider is off, whatever llm.fallback says: off means that
    no model is asked through an API and a key. Haiku runs on the user's own
    Claude login, through the `claude` command, and is still asked.
    llm.base_url, when set, is the address asked instead of the service's own.
    """
    if settings.get("llm.provider") == "off":
        return None
    name = settings.get("llm.fallback")
    cloud = next((c for c in FALLBACK_CHAIN if c["provider"] == name), None)
    base_url = settings.get("llm.base_url")
    return {**cloud, "base_url": base_url} if cloud and base_url else cloud


def cloud_key(cloud: dict[str, str]) -> str:
    """The cloud model's key: what llm.auth points at, else the service's own variable.

    A key that is set and leads to no value is not replaced by that variable (core-cli DSGN-Z): it may be
    meant for another address than llm.base_url. Nor is one that is written in a form that is not used.
    """
    key, why = settings.secret_or_why("llm.auth")
    return key if key or why else os.environ.get(cloud["api_key_env"], "")


def model_available() -> bool:
    """Whether any allowed model can be asked: Haiku, or the allowed cloud model with its key set."""
    cloud = cloud_provider()
    return bool(claude_cli() or (cloud and cloud_key(cloud)))


@dataclass
class LLMResponse:
    """Result from an LLM chat completion call."""

    content: str
    model: str
    provider: str
    usage: dict = field(default_factory=dict)


class LLMClient:
    """Thin wrapper around chat completions with one allowed fallback.

    Primary provider is Claude Haiku through the `claude` command. On failure,
    the cloud model named by `cloud_llm` is asked, when its key is set; no
    other. Passing provider or base_url makes that OpenAI-compatible service the
    primary instead, and it too is asked only when `cloud_llm` names it.
    Raises ModelUnavailable when no allowed model answered.
    """

    def __init__(
        self,
        provider: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: int | None = None,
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
        self._timeout = timeout or settings.get("llm.timeout")
        self._max_retries = max_retries
        # True: the cloud model `cloud_llm` allows may stand in for the primary.
        # False: the text may go to the primary only. A tuple of provider names
        # narrows it further: the allowed cloud model is used only if named.
        self._fallback = fallback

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
        # Keys, tokens and passwords are taken out here, so no caller can send
        # one by forgetting to. A system message is the program's own text and
        # stays as written.
        messages = [{**m, "content": redact(m["content"])}
                    if m.get("role") != "system" and isinstance(m.get("content"), str) else m
                    for m in messages]
        providers = self._build_provider_list()
        last_error: Exception | None = None

        for cfg in providers:
            try:
                return self._call_provider(cfg, messages, temperature, max_tokens, response_format)
            except Exception as exc:
                logger.warning("LLM provider %s failed: %s", cfg["provider"], exc)
                last_error = exc
                continue

        raise ModelUnavailable(f"{EXHAUSTED}. Last error: {last_error}",
                               retry_later=all(p["provider"] == "claude" for p in providers)) from last_error

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_provider_list(self) -> list[dict[str, str]]:
        """Return the ordered list of provider configs to try.

        Haiku when the `claude` command exists, then the cloud model `cloud_llm`
        allows when its key is set. Nothing else, whatever keys are set.

        The setting llm.model (WW_LLM_MODELS) replaces the primary's model,
        e.g. "sonnet".
        """
        providers: list[dict[str, str]] = []

        override = settings.get("llm.model")
        model_overrides = [m.strip() for m in override.split(",") if m.strip()] if override else []

        cloud = cloud_provider()
        allowed = cloud["provider"] if cloud else None
        if (claude_cli() if self._primary["provider"] == "claude"
                else self._primary["provider"] == allowed and self._primary.get("api_key")):
            primary = dict(self._primary)
            if model_overrides:
                primary["model"] = model_overrides[0]
            providers.append(primary)

        fallback = self._fallback
        if cloud and allowed != self._primary["provider"] and (fallback is True or (fallback and allowed in fallback)):
            api_key = cloud_key(cloud)
            if api_key:
                providers.append({**cloud, "api_key": api_key})
        if not providers:
            if settings.get("llm.provider") == "off":
                reason = "llm.provider is off, so no cloud model may stand in"
            elif cloud and (why := settings.secret_or_why("llm.auth")[1]):
                reason = f"cloud_llm is {allowed} but llm.auth leads to no key: {why}"
            elif cloud:
                reason = f"cloud_llm is {allowed} but {cloud['api_key_env']} is not set"
            else:
                reason = f"cloud_llm is {settings.get('llm.fallback')}, so no cloud model may stand in"
            head = ("the `claude` command is not installed" if self._primary["provider"] == "claude"
                    else f"{self._primary['provider']} is not the model cloud_llm allows")
            if settings.get("llm.provider") == "off":
                raise ModelUnavailable(f"No model may be used: {head} and {reason}. "
                                       "Install the `claude` command and log in.")
            raise ModelUnavailable(
                f"No model may be used: {head} and {reason}. "
                "Install the `claude` command and log in, or turn cloud_llm on with "
                "/plugin configure walter-worker@walter-worker and set its key."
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
        if OpenAI is None:
            raise RuntimeError("the cloud model needs the openai package: pip install 'walter-worker[memory]'")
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
        call out of the session list. NO_FILES and as_text() keep the text a text:
        without them an @path in an old session sends that file. The user's
        settings stay, because their login or gateway can stand there. The command
        has no temperature or token limit; those are for the API providers only.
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
        env = claude_env(NO_FILES)

        last_error: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                places.mkdir(places.model_calls())
                try:
                    proc = subprocess.run(cmd, input=as_text(prompt), capture_output=True, text=True, env=env,
                                          cwd=places.model_calls(), timeout=self._timeout)
                except subprocess.TimeoutExpired:  # its message is the whole command, with the system prompt
                    raise TimeoutError(f"no answer within {self._timeout} second{'' if self._timeout == 1 else 's'}") from None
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
