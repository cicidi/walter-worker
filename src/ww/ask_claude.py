"""Claude Code as a tool of `ww ask` (walter-worker-swarm DSGN-U)."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from . import asks, places, settings
from .ask_run import Done
from .ask_tool import INSTRUCTION, Answer, Failed, Tool, count, events, on_this_machine
from .seats import Seat
from .settings import Refused

#: The text goes to Anthropic itself. Without this, the profile of Anthropic's own command line could name another address.
SERVICE = "https://api.anthropic.com"
#: Otherwise Claude Code opens each file that a text names as @path and sends it. memory/llm.py uses it too.
NO_FILES = {"CLAUDE_CODE_DISABLE_ATTACHMENTS": "1"}
#: Where an organization puts settings that nobody can switch off.
MANAGED = Path("/Library/Application Support/ClaudeCode" if sys.platform == "darwin" else "/etc/claude-code")


class Claude(Tool):
    name, title, login_with = "claude", "Claude Code", "claude auth login"
    also = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")

    def folder(self) -> Path:
        """The folder by which the Live page knows that this is no session of the user's."""
        folder = places.model_calls()
        places.mkdir(folder)
        return folder

    def _refuse_other_settings(self) -> None:
        """Raises Refused when Claude Code sets variables for itself: they stand above ours, and no option leaves them out."""
        named = os.environ.get("CLAUDE_CONFIG_DIR")
        for file in ([Path(named, ".claude.json"), Path(named, ".config.json")] if named else
                     [Path.home() / ".claude.json", Path.home() / ".claude/.config.json"]):
            try:
                held = json.loads(file.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError) as exc:
                raise Refused(f"whether Claude Code sets variables for itself cannot be read from {file}: {exc}") from exc
            if isinstance(held, dict) and held.get("env"):
                raise Refused(f"Claude Code sets the variables under `env` in {file} above ours, and they could lead the text to another service")

    def environment(self, seat: Seat | None = None) -> dict[str, str]:
        return {**super().environment(seat), "DISABLE_AUTOUPDATER": "1"}  # what is left running is ended, and an update must not be cut

    def login(self, provider: str) -> None:
        self._refuse_other_settings()
        if settings.get("llm.keep_claude_env"):
            raise Refused("llm.keep_claude_env says that Claude is reached only through another company's service, "
                          "and `ww ask` sends a text only to the provider itself")
        done = self.question("auth", "status")
        try:
            there = json.loads(done.out)["loggedIn"]
        except (ValueError, KeyError, TypeError):
            raise self.unexpected(done, "auth", "status") from None
        if there is not True:
            raise Refused(f"Claude Code has no login; `{self.login_with}` makes one", asks.NOT_LOGGED_IN)

    def offers(self, provider: str) -> None:
        return None  # no command of Claude Code lists its models

    def levels(self) -> list[str]:
        """The levels that the installed Claude Code knows."""
        found = re.search(r"--effort <level>.*?\(([^)]*)\)", self.question("--help").out, re.S)
        return re.findall(r"\w+", found[1]) if found else []

    def limits(self) -> list[str]:
        there = [path for path in (MANAGED / "managed-settings.json", MANAGED / "managed-settings.d") if path.exists()]
        return [f"The settings and hooks of your organization ({there[0]}) stay in force in Claude Code"] if there else []

    def command(self, seat: Seat, service: str = "") -> tuple[list[str], dict[str, str]]:
        env = {**self.environment(seat), **NO_FILES, "CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK": "1",
               "ANTHROPIC_BASE_URL": SERVICE}
        if service:
            env |= {"ANTHROPIC_BASE_URL": on_this_machine(service), "ANTHROPIC_API_KEY": "invented"}
        argv = [str(self.program), "-p", "--safe-mode", "--setting-sources", "", "--tools", "", "--disable-slash-commands",
                "--no-session-persistence", "--model", seat.model, *(["--effort", seat.level] if seat.level else []),
                "--system-prompt", INSTRUCTION, "--settings", json.dumps({"switchModelsOnFlag": False}),
                "--output-format", "stream-json", "--verbose"]
        return argv, env

    def answer(self, done: Done) -> Answer:
        pieces, models, last = [], [], {}
        for event in events(done):
            if event.get("type") == "assistant":
                message = event.get("message") or {}
                models += [message["model"]] if message.get("model") not in (None, *models) else []
                pieces += [part.get("text", "") for part in message.get("content") or [] if part.get("type") == "text"]
            elif event.get("type") == "result":
                last = event
        if last.get("is_error"):
            raise Failed(f"Claude Code: {last.get('result') or last.get('subtype')}")
        if not last:
            raise self.no_end(done)
        if (why := last.get("stop_reason")) not in ("end_turn", "stop_sequence"):
            raise Failed(f"the answer is not complete: Claude Code stopped for the reason {why}")
        if "Unknown --effort value" in done.err:  # it says so and goes on with the level it has by default
            raise Failed(f"Claude Code did not use the level: {done.err}")
        if len(models) > 1:
            raise Failed(f"more than one model answered: {', '.join(map(str, models))}", asks.ANOTHER_MODEL)
        used = last.get("usage") or {}
        read = count(*map(used.get, ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")))
        return Answer("".join(pieces), models[0] if models else "", read, used.get("output_tokens"))
