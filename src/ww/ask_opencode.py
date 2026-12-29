"""OpenCode as a tool of `ww ask` (walter-worker-swarm DSGN-V)."""
from __future__ import annotations

import json
import os
import re

from .ask_run import Done
from .ask_tool import INSTRUCTION, Answer, Failed, Tool, events, on_this_machine, words
from .seats import Seat
from .settings import Refused


class OpenCode(Tool):
    name, title, login_with = "opencode", "OpenCode", "opencode auth login"
    also = ("XDG_DATA_HOME", "OPENCODE_AUTH_CONTENT")
    #: The models of every provider with a login, once `ww models` has asked for them.
    logged_in: dict[str, dict[str, list[str]]] = {}

    def environment(self, seat: Seat | None = None) -> dict[str, str]:
        """With a seat only the key of its own provider is passed on; without one, for a list, the keys of all."""
        settings = self.scratch / "opencode-settings"  # empty: an AGENTS.md in the user's would be sent along
        settings.mkdir(exist_ok=True)
        keys = self.models.login.get(seat.provider, []) if seat else [key for held in self.models.login.values() for key in held]
        return {**super().environment(seat), **{key: os.environ[key] for key in keys if key in os.environ},
                "XDG_CONFIG_HOME": str(settings), "OPENCODE_DISABLE_CLAUDE_CODE": "1", "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
                "OPENCODE_DB": ":memory:"}

    def _models(self, *args: str) -> dict[str, dict[str, list[str]]]:
        """Provider, model and levels, as `opencode models --verbose` prints them: a name, then an object."""
        done = self.question("models", *args, "--verbose")
        if done.code:
            if "not found" in done.err + done.out and args:
                known = not self.models.rows or args[0] in self.models.rows
                raise Refused(f"OpenCode has no login at {args[0]}; `{self.login_with}` makes one" if known else
                              f"OpenCode has no login at {args[0]}, and the list of models knows no such provider")
            raise self.unexpected(done, "models", *args)
        found: dict[str, dict[str, list[str]]] = {}
        for full, body in re.findall(r"^(\S+/\S+)\n(\{.*?^\})?", done.out, re.S | re.M):
            provider, _, model = full.partition("/")
            try:
                levels = list(json.loads(body or "{}").get("variants") or {})
            except (ValueError, TypeError, AttributeError):
                levels = []
            found.setdefault(provider, {})[model] = levels
        return found

    def login(self, provider: str) -> None:
        self._models(provider)

    def offers(self, provider: str) -> dict[str, list[str]]:
        return self.logged_in.get(provider) or self._models(provider).get(provider, {})

    def all_offers(self) -> dict[str, dict[str, list[str]]]:
        """The models of every provider with a login."""
        self.logged_in = self._models()
        return self.logged_in

    def refresh(self) -> None:
        """Let OpenCode fetch its own list anew. Whether it could is not said, and does not matter here."""
        self.question("models", "--refresh")

    def command(self, seat: Seat, service: str = "") -> tuple[list[str], dict[str, str]]:
        config: dict = {"permission": {"*": "deny"}, "agent": {"ask": {"mode": "primary", "prompt": INSTRUCTION}}}
        if service:
            config["provider"] = {seat.provider: {"options": {"baseURL": on_this_machine(service) + "/v1", "apiKey": "invented"}}}
        # Without a title of ours OpenCode sends the text a second time to have one made.
        argv = [str(self.program), "run", "--pure", "-m", seat.full, *(["--variant", seat.level] if seat.level else []),
                "--agent", "ask", "--title", "ask", "--format", "json"]
        return argv, {**self.environment(seat), "OPENCODE_CONFIG_CONTENT": json.dumps(config)}

    def answer(self, done: Done) -> Answer:
        pieces, model, error, finished = [], "", "", None
        for event in events(done):
            part = event.get("part") or {}
            model = part.get("modelID") or model
            if event.get("type") == "error":
                held = event.get("error") or {}
                error = (held.get("data") or {}).get("message") or held.get("name") or "an error"
            elif event.get("type") == "text":
                pieces.append(part.get("text") or "")
                error = ""  # OpenCode got over it
            elif event.get("type") == "step_finish":
                finished, error = part, ""
        if error:
            raise Failed(f"OpenCode: {words(str(error))}")
        if finished is None:
            raise self.no_end(done)
        if (why := finished.get("reason")) != "stop":
            raise Failed(f"the answer is not complete: OpenCode stopped for the reason {why}")
        used = finished.get("tokens") or {}
        cache = used.get("cache") or {}
        return Answer("".join(pieces), model, used.get("input", 0) + cache.get("read", 0) + cache.get("write", 0) if used else None,
                      used.get("output", 0) + used.get("reasoning", 0) if used else None)
