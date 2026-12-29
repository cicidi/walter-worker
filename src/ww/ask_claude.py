"""Claude Code as a tool of `ww ask` (walter-worker-swarm DSGN-U)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from . import places, settings
from .ask_run import Done
from .ask_tool import INSTRUCTION, Answer, Failed, Tool, events, on_this_machine
from .seats import Seat
from .settings import Refused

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

    def login(self, provider: str) -> None:
        if settings.get("llm.keep_claude_env"):
            raise Refused("llm.keep_claude_env says that Claude is reached only through another company's service, "
                          "and `ww ask` sends a text only to the provider itself")
        done = self.question("auth", "status")
        try:
            there = json.loads(done.out)["loggedIn"]
        except (ValueError, KeyError, TypeError):
            raise self.unexpected(done, "auth", "status") from None
        if there is not True:
            raise Refused(f"Claude Code has no login; `{self.login_with}` makes one")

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
        env = {**self.environment(seat), "CLAUDE_CODE_DISABLE_ATTACHMENTS": "1", "CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK": "1"}
        if service:
            env |= {"ANTHROPIC_BASE_URL": on_this_machine(service), "ANTHROPIC_API_KEY": "invented"}
        argv = [str(self.program), "-p", "--safe-mode", "--setting-sources", "", "--tools", "", "--disable-slash-commands",
                "--no-session-persistence", "--model", seat.model, *(["--effort", seat.level] if seat.level else []),
                "--system-prompt", INSTRUCTION, "--settings", json.dumps({"switchModelsOnFlag": False}),
                "--output-format", "stream-json", "--verbose"]
        return argv, env

    def answer(self, done: Done) -> Answer:
        pieces, model, last = [], "", {}
        for event in events(done):
            if event.get("type") == "assistant":
                message = event.get("message") or {}
                model = message.get("model") or model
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
        used = last.get("usage") or {}
        read = [used.get(k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")]
        return Answer("".join(pieces), model, sum(n or 0 for n in read) if used else None, used.get("output_tokens"))
