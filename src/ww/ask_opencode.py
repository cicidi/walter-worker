"""OpenCode as a tool of `ww ask` (walter-worker-swarm DSGN-V)."""
from __future__ import annotations

import contextlib
import getpass
import json
import os
import re
import secrets
from functools import cached_property
from pathlib import Path

from . import asks
from .ask_run import Done
from .ask_tool import INSTRUCTION, Answer, Failed, Tool, count, events, on_this_machine, words
from .seats import Seat
from .settings import Refused

#: Where an organization puts settings. OpenCode places them above everything that a call can give it.
MANAGED = (Path("/etc/opencode"), Path("/Library/Application Support/opencode"), Path("/Library/Managed Preferences"))
_PLIST = "ai.opencode.managed.plist"
#: Variables that steer a program instead of holding a login. The list of models is fetched, and must not name one of them.
_STEERS = re.compile(r"(?i)(OPENCODE|XDG|NODE|BUN|LD|DYLD|GIT|NPM_CONFIG)_(?!API_KEY$)|(HOME|PATH)$")


class OpenCode(Tool):
    """OpenCode reads settings, agents, plugins and instructions at many places below the home folder, and new ones can come.

    So it gets a home folder of its own, which is empty but for the login of the seat.
    """

    name, title, login_with = "opencode", "OpenCode", "opencode auth login"
    #: The models of every provider with a login, once `ww models` has asked for them.
    logged_in: dict[str, dict[str, list[str]]] = {}

    @cached_property
    def agent(self) -> str:
        """The name of our agent; no agent of anybody's can be merged into it."""
        return f"ww-{secrets.token_hex(6)}"

    @cached_property
    def _logins(self) -> tuple[dict[str, dict], Path | None]:
        """The logins by provider, as OpenCode finds them, and the file they are in; None when they are in a variable."""
        file = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share", "opencode/auth.json")
        for source, where in ((lambda: os.environ["OPENCODE_AUTH_CONTENT"], None), (lambda: file.read_text(encoding="utf-8"), file.resolve())):
            with contextlib.suppress(KeyError, OSError, ValueError, AttributeError):
                return {p: login for p, login in json.loads(source()).items() if isinstance(login, dict)}, where
        return {}, None

    def _company(self) -> str:
        """The address of a login that brings settings of its own along, or ""."""
        return next((provider for provider, login in self._logins[0].items() if login.get("type") == "wellknown"), "")

    def _is_renewed(self, provider: str) -> bool:
        """Whether OpenCode may write a new login into the file, so that a copy would end the user's own."""
        return bool(self._logins[1]) and self._logins[0].get(provider, {}).get("type") == "oauth"

    def _surroundings(self, providers: list[str]) -> dict[str, str]:
        """The environment with the logins of these providers and of no other one."""
        home = self.scratch / "opencode"
        data = home / ".local/share/opencode"
        home.mkdir(exist_ok=True)
        (home / "package.json").write_text("{}")  # npm looks for settings upwards from here, and stops at this file
        logins, file = self._logins
        keys = {key: os.environ[key] for p in providers for key in self.models.login.get(p, [])
                if key in os.environ and not _STEERS.match(key)}
        # The names of the keys come from the fetched list, so everything else stands above them.
        env = {**keys, **super().environment(), "HOME": str(home), "OPENCODE_DISABLE_CLAUDE_CODE": "1", "OPENCODE_DISABLE_PROJECT_CONFIG": "1",
               "OPENCODE_DB": ":memory:", "OPENCODE_DISABLE_AUTOUPDATE": "1"}
        env.pop("OPENCODE_AUTH_CONTENT", None)
        if not self._company() and any(self._is_renewed(p) for p in providers):
            data.mkdir(parents=True, exist_ok=True)
            with contextlib.suppress(FileExistsError):
                (data / "auth.json").symlink_to(file)
            return env
        given = {p: logins[p] for p in providers if p in logins and logins[p].get("type") != "wellknown" and not self._is_renewed(p)}
        return {**env, "OPENCODE_AUTH_CONTENT": json.dumps(given)}

    def environment(self, seat: Seat | None = None) -> dict[str, str]:
        return self._surroundings([seat.provider] if seat else [])

    def _refuse_other_settings(self) -> None:
        """Raises Refused when settings are in force that a home folder of our own does not keep out."""
        if there := self.first_of(MANAGED, ("opencode.json", "opencode.jsonc", _PLIST, f"{getpass.getuser()}/{_PLIST}")):
            raise Refused(f"OpenCode takes settings of your organization from {there}. They stand above ours and could give the model "
                          "tools or lead the text to another service")

    def _models(self, *args: str) -> dict[str, dict[str, list[str]]]:
        """Provider, model and levels, as `opencode models --verbose` prints them: a name, then an object.

        `--refresh`, because the home folder is new and so has no list yet; the one inside the program can be old.
        """
        self._refuse_other_settings()
        providers = list(args) or list({**self.models.login, **self._logins[0]})
        done = self.question("models", *args, "--verbose", "--refresh", "--pure", env=self._surroundings(providers))
        if done.code:
            if "not found" in done.err + done.out and args:
                known = not self.models.rows or args[0] in self.models.rows
                raise Refused(f"OpenCode has no login at {args[0]}; `{self.login_with}` makes one" if known else
                              f"OpenCode has no login at {args[0]}, and the list of models knows no such provider", asks.NOT_LOGGED_IN)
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
        if (company := self._company()) and self._is_renewed(provider):
            raise Refused(f"OpenCode has a login at {company}, which brings settings of its own along, and the login at {provider} "
                          "cannot be used without it")
        self._models(provider)

    def offers(self, provider: str) -> dict[str, list[str]]:
        return self.logged_in.get(provider) or self._models(provider).get(provider, {})

    def all_offers(self) -> dict[str, dict[str, list[str]]]:
        """The models of every provider with a login."""
        self.logged_in = self._models()
        return self.logged_in

    def command(self, seat: Seat, service: str = "") -> tuple[list[str], dict[str, str]]:
        config: dict = {"permission": {"*": "deny"}, "agent": {self.agent: {"mode": "primary", "prompt": INSTRUCTION}}}
        if service:
            config["provider"] = {seat.provider: {"options": {"baseURL": on_this_machine(service) + "/v1", "apiKey": "invented"}}}
        # Without a title of ours OpenCode sends the text a second time to have one made.
        argv = [str(self.program), "run", "--pure", "-m", seat.full, *(["--variant", seat.level] if seat.level else []),
                "--agent", self.agent, "--title", "ask", "--format", "json"]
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
        return Answer("".join(pieces), model, count(used.get("input"), cache.get("read"), cache.get("write")),
                      count(used.get("output"), used.get("reasoning")))
