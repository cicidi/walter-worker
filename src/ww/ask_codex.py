"""Codex as a tool of `ww ask` (walter-worker-swarm DSGN-W)."""
from __future__ import annotations

import getpass
import json
import os
import re
from pathlib import Path

from . import asks
from .ask_run import Done
from .ask_tool import INSTRUCTION, Answer, Failed, Tool, events, on_this_machine
from .seats import Seat
from .settings import Refused

#: Everything of Codex that would give the model a tool.
FEATURES = ("shell_tool", "unified_exec", "code_mode_host", "multi_agent", "sleep_tool", "apps", "plugins", "image_generation",
            "view_image", "goals", "hooks", "skill_search", "tool_suggest", "browser_use", "computer_use", "in_app_browser",
            "shell_snapshot")  # the last one runs the start files of the user's shell
#: Everything that Codex would add to the text.
ADDED = ("include_environment_context", "include_permissions_instructions", "include_collaboration_mode_instructions",
         "include_apps_instructions", "skills.include_instructions", "skills.bundled.enabled")
#: What the catalog says of the model instead, so that Codex offers it no tool.
NO_TOOLS = {"shell_type": "disabled", "apply_patch_tool_type": None, "tool_mode": "direct", "experimental_supported_tools": [],
            "supports_search_tool": False, "multi_agent_version": "disabled", "input_modalities": ["text"], "model_messages": None,
            "base_instructions": INSTRUCTION}
#: What Codex names among the levels and a seat cannot have, with the reason (tried with 0.180.0).
NO_LEVELS = {"ultra": "works with several agents, which a seat does not have",
             "persistent": "is for long tasks of a session; a single text is answered without thinking there, and with a tool"}
SYSTEM_SKILLS = Path("/etc/codex/skills")
#: Where an organization puts settings. Some of them stand above what a call says, and none is left out with the user's.
MANAGED = (Path("/etc/codex"), Path("/Library/Managed Preferences"))
_PLIST = "com.openai.codex.plist"


class Codex(Tool):
    name, title, login_with = "codex", "Codex", "codex login"
    also = ("CODEX_HOME",)
    no_levels = NO_LEVELS

    @property
    def home(self) -> Path:
        return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")

    def _refuse_other_settings(self) -> None:
        """Raises Refused when settings are in force that no option of the call keeps out."""
        if there := self.first_of(MANAGED, ("config.toml", "managed_config.toml", "requirements.toml", _PLIST, f"{getpass.getuser()}/{_PLIST}")):
            raise Refused(f"Codex takes settings of your organization from {there}, and they could give the model tools or lead the text to another service")
        home = self.home
        source = home / ".env"
        try:
            if source.is_file() and any(line.strip() and not line.lstrip().startswith("#") for line in source.read_text(errors="replace").splitlines()):
                raise Refused(f"Codex sets the variables of {source} above ours, and they could lead the text to another service")
            source = home  # Directory listing errors belong to the configuration directory.
            for source in [home / "cloud-config-bundle-cache.json", *sorted(home.glob("managed-config-*.json"))]:
                if source.exists() and any(part["enterprise_managed"] for part in json.loads(source.read_text())["signed_payload"]["bundle"].values()):
                    raise Refused(f"Codex has settings of your organization from its login ({source}), and they could give the model tools "
                                  "or lead the text to another service")
        except Refused:
            raise
        except (OSError, ValueError, LookupError, TypeError, AttributeError) as exc:
            raise Refused(f"Codex settings could not be read from {source}: {exc}") from exc

    def login(self, provider: str) -> None:
        self._refuse_other_settings()
        done = self.question("login", "status")
        if done.code:
            if "not logged in" in (done.out + done.err).lower():
                raise Refused(f"Codex has no login; `{self.login_with}` makes one", asks.NOT_LOGGED_IN)
            raise self.unexpected(done, "login", "status")

    @property
    def version(self) -> str:
        return (re.findall(r"\d[\w.-]*", self.question("--version").out) or ["of an unknown version"])[0]

    def _catalog(self) -> list[dict]:
        """The models that are built into the program; without --bundled a router of the user's would answer."""
        args = ("debug", "models", "--bundled")
        done = self.question(*args)
        if done.code:
            raise self.unexpected(done, *args)
        try:
            models = json.loads(done.out)["models"]
            if not isinstance(models, list):
                raise TypeError
            entries = [entry for entry in models if isinstance(entry["slug"], str)]
        except (ValueError, KeyError, TypeError, RecursionError):
            raise Refused("Codex did not return a valid bundled model catalog") from None
        for entry in entries:
            levels = entry.get("supported_reasoning_levels", [])
            if not isinstance(levels, list) or any(
                not isinstance(level, dict) or not isinstance(level.get("effort"), str) for level in levels
            ):
                raise Refused("Codex bundled model catalog has invalid reasoning levels")
        return entries

    def offers(self, provider: str) -> dict[str, list[str]]:
        return {
            entry["slug"]: [
                level["effort"] for level in entry.get("supported_reasoning_levels", [])
                if level["effort"] not in NO_LEVELS
            ]
            for entry in self._catalog()
        }

    def ready(self, seat: Seat) -> None:
        """Start the whole call with no text: Codex reads its settings first, and then says that the text is missing."""
        argv, env = self.command(seat)
        done = self.question(*argv[1:])
        if "No prompt provided" not in done.err + done.out:
            raise Refused(f"Codex {self.version} does not accept the settings that keep tools and files from the model: "
                          f"{done.err or done.out}")
        self._refuse_other_settings()  # once more: Codex has just fetched those that come with the login

    def limits(self) -> list[str]:
        there = [self.home / name for name in ("AGENTS.override.md", "AGENTS.md") if (self.home / name).is_file()]
        return [f"Codex sends its own file {there[0]} along with the text"] if there else []

    def _skills(self) -> str:
        """Switches every installed skill off by its path: a text with $name would bring the skill's file along."""
        tops = (self.home / "skills", Path.home() / ".agents/skills", SYSTEM_SKILLS)
        files = sorted({str(file) for top in tops for folder, _, names in os.walk(top, followlinks=True)
                        for file in [Path(folder, "SKILL.md")] if "SKILL.md" in names})
        return "skills.config=[" + ",".join(f"{{path={json.dumps(file)},enabled=false}}" for file in files) + "]"

    def command(self, seat: Seat, service: str = "") -> tuple[list[str], dict[str, str]]:
        catalog = self.scratch / f"codex-{seat.model.replace('/', '-')}.json"
        entries = [{**entry, **NO_TOOLS} for entry in self._catalog() if entry["slug"] == seat.model]
        catalog.write_text(json.dumps({"models": entries}))
        argv = [str(self.program), "exec", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules",
                "--strict-config", "-s", "read-only", "--json", "-m", seat.model, *(["--effort", seat.level] if seat.level else []),
                "--web-search", "disabled"]
        for feature in FEATURES:
            argv += ["--disable", feature]
        for setting in ADDED:
            argv += ["-c", f"{setting}=false"]
        argv += ["-c", self._skills(), "-c", f"model_catalog_json={json.dumps(str(catalog))}", "-c", "project_doc_max_bytes=0",
                 "-c", 'model_provider="openai"']
        env = self.environment(seat)
        if service:
            env["WW_TRIAL_KEY"] = "invented"
            argv += ["-c", f'model_providers.trial={{name="trial",base_url={json.dumps(on_this_machine(service) + "/v1")},'
                           'wire_api="responses",env_key="WW_TRIAL_KEY"}', "-c", 'model_provider="trial"']
        return [*argv, "-"], env

    def answer(self, done: Done) -> Answer:
        pieces, model, last, finished = [], "", "", None
        for event in events(done):
            item = event.get("item") or {}
            if event.get("type") == "item.completed" and item.get("type") == "agent_message":
                pieces.append(item.get("text") or "")
            elif event.get("type") == "error":  # one for each connection that Codex opens again, so it is no end
                last = event.get("message") or last
            elif event.get("type") == "turn.failed":
                last, finished = (event.get("error") or {}).get("message") or last or "the turn failed", None
            elif event.get("type") == "turn.completed":
                finished = event
        if other := re.search(r"model rerouted: \S+ -> (\S+)", done.out + done.err):
            model = other[1]
        if finished is None:
            if "Incomplete response" in last:
                raise Failed(f"the answer is not complete: {last}")
            raise Failed(f"Codex: {last}") if last else self.no_end(done)
        used = finished.get("usage") or {}
        return Answer("".join(pieces), finished.get("model") or model, used.get("input_tokens"), used.get("output_tokens"))
