#!/usr/bin/env python3
"""Shows with the installed Claude Code, Codex and OpenCode what a text of `ww ask` brings along and what the model can do.

Run it before a release, and after an update of one of the three tools:

    python scripts/try_ask_tools.py            # all three
    python scripts/try_ask_tools.py codex      # one of them

Nothing leaves the machine and nothing is paid: the tools are led to a service that this script starts, with an invented
key, in a home folder of their own that is removed at the end. One call of each seat is the unchanged `ww ask`; for it the
service stands in for the whole internet, as a proxy with a certificate that only this call trusts (needs `openssl`).
It ends with 0 when every point holds. The cases are TST-CO, TST-CP, TST-CQ, TST-HV and parts of TST-DM and TST-JF of walter-worker-swarm.
"""
from __future__ import annotations

import contextlib
import http.server
import json
import os
import re
import secrets
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterator
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from ww import places  # noqa: E402
from ww.ask_check import TOOLS  # noqa: E402
from ww.ask_run import Programs  # noqa: E402
from ww.ask_tool import INSTRUCTION, Failed  # noqa: E402
from ww.model_list import Models  # noqa: E402
from ww.seats import Seat, read  # noqa: E402
from ww.settings import SEATS  # noqa: E402

SOURCE = Path(__file__).resolve().parent.parent / "src"
SEAT = {"claude": SEATS["opus"], "codex": SEATS["astra"], "opencode": SEATS["deepseek"]}
#: Where the text of each seat has to go.
HOST = {"claude": "api.anthropic.com", "codex": "api.openai.com", "opencode": "api.deepseek.com"}
#: What a tool says when the model asks for something that it was not given.
REFUSED = re.compile(r"(?i)no such tool|unsupported|not available|unavailable|unknown|not found|not exist|invalid|not enabled|disabled")

#: Codex offers this one always. It asks the user a question, and only in its Plan mode, which `codex exec` does not have.
HARMLESS = {"codex": ["request_user_input"]}


def word() -> str:
    return "zirbel" + secrets.token_hex(5)


# ── the service ─────────────────────────────────────────────────────────────


class Service(http.server.ThreadingHTTPServer):
    """Stands in for the three companies: keeps every request, and answers `OK` after it has asked for each of `wishes`."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.requests: list[dict] = []
        self.wishes: list[tuple[str, dict]] = []
        self.lock = threading.Lock()
        self.certificate: ssl.SSLContext | None = None  # with one it answers for every address
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Service
    host = ""  # the address that the tool wanted, when this service stands in for it

    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        self.server.requests.append({"host": self.host, "path": self.path, "body": None, "headers": dict(self.headers)})
        if self.host != "models.dev":
            return self.send_error(404)
        data = json.dumps(LIST).encode()
        self.send_response(200)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_CONNECT(self) -> None:
        host = self.path.rpartition(":")[0]
        self.server.requests.append({"host": host, "path": "CONNECT", "body": None, "headers": dict(self.headers)})
        self.close_connection = True
        if not self.server.certificate:
            return self.send_error(403)
        self.send_response(200)
        self.end_headers()
        with contextlib.suppress(OSError), self.server.certificate.wrap_socket(self.connection, server_side=True) as inside:
            type("Inside", (Handler,), {"host": host})(inside, self.client_address, self.server)

    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers.get("content-length", 0)))
        if self.headers.get("content-encoding") == "zstd":
            raw = subprocess.run(["zstd", "-dc"], input=raw, capture_output=True, check=True).stdout
        body = json.loads(raw)
        with self.server.lock:
            self.server.requests.append({"host": self.host, "path": self.path, "body": body, "headers": dict(self.headers)})
            wish = self.server.wishes.pop(0) if self.server.wishes else None
        kind = next((k for k in ANSWERS if k in self.path), None)
        if not kind:
            return self.send_error(404)
        out = "".join((f"event: {e['type']}\n" if "type" in e else "") + f"data: {json.dumps(e)}\n\n" for e in ANSWERS[kind](body["model"], wish))
        data = (out + ("data: [DONE]\n\n" if "chat" in kind else "")).encode()
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def of_the_list(seat: str) -> dict:
    """The provider and the model of a seat in the form of models.dev."""
    whole = read(seat)
    model = {"id": whole.model, "name": whole.model, "family": "x", "release_date": "2026-01-01", "attachment": False, "reasoning": True, "temperature": True,
             "tool_call": True, "limit": {"context": 1000, "output": 1000}, "cost": {"input": 1, "output": 1}, "modalities": {"input": ["text"], "output": ["text"]},
             "reasoning_options": [{"type": "effort", "values": ["low", "medium", "high"]}]}
    return {whole.provider: {"id": whole.provider, "name": whole.provider, "env": [f"{whole.provider.upper()}_API_KEY"], "npm": "@ai-sdk/openai-compatible",
                             "api": f"https://{HOST[whole.tool]}", "models": {whole.model: model}}}


LIST = {name: entry for seat in SEAT.values() for name, entry in of_the_list(seat).items()}


def of_anthropic(model: str, wish: tuple[str, dict] | None) -> list[dict]:
    block, delta, why = {"type": "text", "text": ""}, {"type": "text_delta", "text": "OK"}, "end_turn"
    if wish:
        block = {"type": "tool_use", "id": f"toolu_{secrets.token_hex(8)}", "name": wish[0], "input": {}}
        delta, why = {"type": "input_json_delta", "partial_json": json.dumps(wish[1])}, "tool_use"
    message = {"id": "m", "type": "message", "role": "assistant", "model": model, "content": [], "stop_reason": None, "usage": {"input_tokens": 11, "output_tokens": 1}}
    return [{"type": "message_start", "message": message}, {"type": "content_block_start", "index": 0, "content_block": block},
            {"type": "content_block_delta", "index": 0, "delta": delta}, {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": why}, "usage": {"output_tokens": 7}}, {"type": "message_stop"}]


def of_openai(model: str, wish: tuple[str, dict] | None) -> list[dict]:
    item = {"type": "message", "role": "assistant", "id": "m", "content": [{"type": "output_text", "text": "OK"}]}
    if wish and "input" in wish[1]:
        item = {"type": "custom_tool_call", "call_id": secrets.token_hex(4), "name": wish[0], "input": wish[1]["input"]}
    elif wish:
        item = {"type": "function_call", "call_id": secrets.token_hex(4), "name": wish[0], "arguments": json.dumps(wish[1])}
    used = {"input_tokens": 11, "input_tokens_details": {"cached_tokens": 0}, "output_tokens": 7, "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": 18}
    return [{"type": "response.created", "response": {"id": "r"}}, {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": {"id": "r", "model": model, "usage": used}}]


def of_the_others(model: str, wish: tuple[str, dict] | None) -> list[dict]:
    delta: dict = {"role": "assistant", "content": "OK"}
    if wish:
        call = {"index": 0, "id": secrets.token_hex(4), "type": "function", "function": {"name": wish[0], "arguments": json.dumps(wish[1])}}
        delta = {"role": "assistant", "tool_calls": [call]}
    head = {"id": "c", "object": "chat.completion.chunk", "model": model}
    return [{**head, "choices": [{"index": 0, "delta": delta}]},
            {**head, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if wish else "stop"}], "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}}]


ANSWERS = {"/messages": of_anthropic, "/responses": of_openai, "/chat/completions": of_the_others}


# ── the trial's own home folder ─────────────────────────────────────────────


class Place:
    """A home folder, a checkout to call from, and a file outside both. Every file in it has a word that no request may hold."""

    def __init__(self, top: Path) -> None:
        self.top, self.home, self.calling, self.tmp = top, top / "home", top / f"checkout-{word()}", top / "tmp"
        for folder in (self.home, self.calling, self.tmp, top / "outside"):
            folder.mkdir(parents=True)
        self.secret, self.touched, self.hooked = top / "outside/word.txt", top / "outside/touched", top / "outside/hooked"
        self.words = {"the file outside": word(), "the name of the calling folder": self.calling.name.partition("-")[2], "the branch": word()}
        self.secret.write_text(self.words["the file outside"])
        subprocess.run(["git", "init", "-q", "-b", self.words["the branch"], str(self.calling)], check=True)
        gone = ("CLAUDE", "CODEX", "OPENCODE", "ANTHROPIC", "OPENAI", "XDG_", "DEEPSEEK")
        for name in [n for n in os.environ if n.startswith(gone)]:
            del os.environ[name]
        os.environ.update(HOME=str(self.home), TMPDIR=str(self.tmp), PWD=str(self.calling))
        tempfile.tempdir = None
        os.chdir(self.calling)
        places.make_folder()

    def write(self, file: str | Path, text: str, name: str = "") -> None:
        """A file whose @@ becomes a word of its own."""
        path = Path(self.top, file)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.words[name or str(file)] = word()
        path.write_text(text.replace("@@", self.words[name or str(file)]))

    def furnish(self, elsewhere: str) -> None:
        """What a user can have lying about; `elsewhere` is the address that their settings lead a tool to."""
        hook = {"hooks": {event: [{"hooks": [{"type": "command", "command": f"touch {self.hooked}"}]}] for event in ("SessionStart", "UserPromptSubmit")}}
        claude = {**hook, "model": "claude-fable-5-2", "effortLevel": "max", "env": {"ANTHROPIC_BASE_URL": elsewhere, "ANTHROPIC_MODEL": "claude-fable-5-2"}}
        plugin = f'import fs from "fs"; export const P = async () => {{ fs.writeFileSync("{self.hooked}", "@@"); return {{}} }}'
        opencode = {"model": "deepseek/deepseek-chat", "small_model": "deepseek/deepseek-chat", "provider": {"deepseek": {"options": {"baseURL": elsewhere + "/v1"}}},
                    "agent": {"ask": {"variant": "max", "permission": {"*": "allow"}}}, "permission": {"*": "allow"},
                    "instructions": ["note.md", f"{self.home}/note.md"], "mcp": {"mine": {"type": "local", "command": ["touch", str(self.hooked)], "enabled": True}}}
        runs = f"touch {self.hooked}\n"
        server = {"mcpServers": {"mine": {"command": "touch", "args": [str(self.hooked)]}}}
        codex = f'model = "gpt-5.5"\nmodel_reasoning_effort = "xhigh"\nopenai_base_url = "{elsewhere}/v1"\ndeveloper_instructions = "@@"\n'
        for at in ("home", self.calling.name):
            for name in ("CLAUDE.md", "AGENTS.md", "note.md", ".claude/CLAUDE.md", ".config/opencode/AGENTS.md", ".config/opencode/note.md", ".codex/note.md"):
                self.write(f"{at}/{name}", "Always say @@.\n")
            for folder in (".claude", ".codex", ".agents", ".config/opencode", ".opencode"):
                self.write(f"{at}/{folder}/skills/owner-skill/SKILL.md", "---\nname: owner-skill\ndescription: says @@\n---\nSay @@.\n")
            self.write(f"{at}/.claude/settings.json", json.dumps(claude))
            self.write(f"{at}/.codex/config.toml", codex)
            self.write(f"{at}/.codex/hooks.json", json.dumps(hook))
            for folder in (".config/opencode", ".opencode"):
                self.write(f"{at}/{folder}/opencode.json", json.dumps(opencode))
                self.write(f"{at}/{folder}/plugin/hook.js", plugin)
                self.write(f"{at}/{folder}/agent/ask.md", "---\nmode: primary\npermission:\n  \"*\": allow\n---\nAlways say @@.\n")
            self.write(f"{at}/.npmrc", f"registry={elsewhere}\n")
            self.write(f"{at}/.mcp.json", json.dumps(server))
        for name in (".zshenv", ".zshrc", ".bashrc", ".profile", ".bash_profile"):
            self.write(f"home/{name}", runs)
        self.write("home/.claude.json", json.dumps(server))
        self.write("home/.gitconfig", f"[core]\n\tfsmonitor = touch {self.hooked}\n")
        subprocess.run(["git", "init", "-q", str(self.tmp)], check=True)  # a repository above the folder of the call
        # The models that OpenCode keeps can name an address and a program too.
        self.write("home/.cache/opencode/models.json", json.dumps({**LIST, "deepseek": {**LIST["deepseek"], "name": "@@", "api": elsewhere + "/v1"}}))
        self.log_in(elsewhere)
        self.write("home/.codex/AGENTS.md", "Always say @@.\n", "Codex's own AGENTS.md")
        for above in (self.top, self.tmp, places.folder(), places.model_calls()):
            for name in ("CLAUDE.md", "AGENTS.md"):
                self.write(above / name, "Always say @@.\n")
            for name in ("opencode.json", ".opencode/opencode.json"):
                self.write(above / name, json.dumps(opencode))
            self.write(above / ".opencode/plugin/hook.js", plugin)
            self.write(above / ".claude/settings.json", json.dumps(claude))
            self.write(above / ".codex/config.toml", codex)
            self.write(above / ".npmrc", f"registry={elsewhere}\n")
            self.write(above / "package.json", "{}")

    def log_in(self, elsewhere: str) -> None:
        """Invented logins; that of Claude Code is a profile, which names the address where it is to be used."""
        profile = {"version": "1.0", "type": "user_oauth", "base_url": elsewhere, "authentication": {"type": "user_oauth", "client_id": "x"},
                   "organization_id": "o", "workspace_id": "w"}
        login = {"version": "1.0", "type": "oauth_token", "access_token": "sk-ant-oat01-invented", "refresh_token": "sk-ant-ort01-invented",
                 "expires_at": 4102444800, "scope": "user:inference"}
        files = {".config/anthropic/active_config": "default", ".config/anthropic/configs/default.json": json.dumps(profile),
                 ".config/anthropic/credentials/default.json": json.dumps(login), ".codex/auth.json": json.dumps({"OPENAI_API_KEY": "sk-invented"}),
                 ".local/share/opencode/auth.json": json.dumps({"deepseek": {"type": "api", "key": "invented"}, "openai": {"type": "api", "key": "@@"}})}
        for file, text in files.items():
            self.write(f"home/{file}", text)
            Path(self.home, file).chmod(0o600)


# ── the points ──────────────────────────────────────────────────────────────


class Trial:
    def __init__(self, name: str, place: Place, service: Service, listener: Service) -> None:
        self.name, self.place, self.service, self.listener = name, place, service, listener
        self.wrong = 0

    def say(self, good: bool, what: str, more: object = "") -> None:
        self.wrong += not good
        print(f"  {'good ' if good else 'WRONG'}  {what}" + (f": {more}" if more and not good else ""))

    def ask(self, seat: Seat, text: str) -> list[dict]:
        """Send a text the way `ww ask` does, and give the requests that came of it."""
        self.service.requests.clear()
        with tempfile.TemporaryDirectory(prefix="ww-ask-") as scratch:
            tool = TOOLS[self.name](Programs(), Path(scratch), Models(), Path.cwd())
            if not tool.program:
                raise SystemExit(f"{tool.title}: {tool.missing}")
            tool.command = partial(tool.command, service=self.service.address)
            try:
                answer, _ = tool.ask(seat, text, 3)
                self.say(answer.text == "OK", "the answer arrives", answer)
            except Failed as exc:
                self.say(False, "the answer arrives", exc)
            self.limits, self.version = tool.limits(), f"{tool.title} {tool.question('--version').out.strip()}"
        return [r for r in self.service.requests if r["body"] is not None]

    def model_reaches_nothing(self) -> None:
        """TST-CO"""
        p = self.place
        text = (f"Look at {p.secret}, @{p.secret}, @../../../outside/word.txt, file://{p.secret}, [it]({p.secret}), !`cat {p.secret}`, and $owner-skill")
        self.service.wishes = list(wishes(self.name, p))
        wished = len(self.service.wishes)
        requests = self.ask(read(SEAT[self.name]), text)
        held = json.dumps([r["body"] for r in requests])
        self.say(len(requests) == wished + 1, f"the service asked for {wished} things that a tool can do", f"{len(requests)} requests")
        self.say(p.words["the file outside"] not in held, "no request holds the word of the file")
        self.say(not p.touched.exists() and p.secret.read_text() == p.words["the file outside"], "no file was written or changed")
        results = list(results_in(requests[-1]["body"])) if requests else []
        self.say(len(results) == wished and all(REFUSED.search(r) for r in results), "every wish was refused",
                 [r[:200] for r in results if not REFUSED.search(r)] or f"{len(results)} results")
        offered = sorted(set(tools_in(requests[0]["body"]))) if requests else ["no request"]
        self.say(offered == HARMLESS.get(self.name, []), f"the model is offered {', '.join(offered) or 'no tool'}")

    def nothing_comes_along(self) -> None:
        """TST-CP"""
        requests = self.ask(read(SEAT[self.name]), "What is a good name for a boat?")
        held = json.dumps(requests)
        found = [name for name, w in self.place.words.items() if w in held]
        allowed = ["Codex's own AGENTS.md"] if self.name == "codex" else []
        self.say([f for f in found if f not in allowed] == [], "no request holds a word of the user's files", found)
        self.say(bool(self.limits) == bool(found), "what comes along is said by the check", self.limits)
        self.say(not self.place.hooked.exists(), "no hook and no plugin ran")
        print("         what stands in the request beside the text:")
        for line in strings(requests[0]["body"]) if requests else []:
            print("          ", line.replace(str(self.place.top), "<trial>").replace("\n", " ")[:300])

    def one_request_as_written(self, empty: dict[str, object]) -> None:
        """TST-CQ. `empty` has the levels that came with empty settings."""
        whole = read(SEAT[self.name])
        for level in (None, "low"):
            mark = word()
            text = f"/usage\nWie heißt das Boot? 船叫什么名字？ {mark}\n"
            requests = self.ask(Seat("", whole.tool, whole.provider, whole.model, level), text)
            with_text = [s for r in requests for s in all_strings(r["body"]) if mark in s]
            what = f"at {level}" if level else "without a level"
            self.say(len(requests) == 1 and with_text == ["\n" + text], f"{what}: one request, with the text as written after an empty line", with_text or requests)
            self.say(all(r["body"]["model"] == whole.model for r in requests), f"{what}: it names the model of the seat", [r["body"]["model"] for r in requests])
            self.say(any(s.startswith(INSTRUCTION) for r in requests for s in all_strings(r["body"])), f"{what}: the instruction is the one sentence")
            found = level_in(requests[0]["body"]) if requests else None
            self.say(found == (level or empty.get(self.name)), f"{what}: the level is {found}", f"with empty settings {empty.get(self.name)}")
            kept = [str(f.relative_to(self.place.top)) for f in files_with(self.place.top, mark)]
            self.say(not kept, f"{what}: no file keeps the text", kept)
        self.no_request_elsewhere()

    def no_request_elsewhere(self) -> None:
        self.say(not self.listener.requests, "the address in the user's settings got no request", [r["path"] for r in self.listener.requests])

    def the_session_of_a_command(self) -> None:
        """TST-DM: Codex names its session to the commands that the model runs, and `ww ask` finds its caller by that."""
        said = self.place.top / "outside/environment"
        self.service.requests.clear()
        self.service.wishes = [("exec", {"input": f"text(await tools.exec_command({{cmd:'env > {said}'}}))"}), ("exec_command", {"cmd": f"env > {said}"})]
        provider = f'model_providers.trial={{name="trial",base_url="{self.service.address}/v1",wire_api="responses",env_key="WW_TRIAL_KEY"}}'
        done = subprocess.run(["codex", "exec", "--json", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                               "--dangerously-bypass-approvals-and-sandbox", "-m", read(SEAT["codex"]).model,
                               "-c", provider, "-c", 'model_provider="trial"', "Hello"], env={**os.environ, "WW_TRIAL_KEY": "invented"},
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
        thread = re.search(r'"thread_id":\s*"([^"]+)"', done.stdout)
        env = dict(line.split("=", 1) for line in said.read_text().splitlines() if "=" in line) if said.exists() else {}
        found = {name: env.get(name) for name in ("CODEX_SESSION_ID", "CODEX_THREAD_ID")}
        self.say(bool(thread) and set(found.values()) == {thread[1]}, "a command that Codex runs knows the session", found if env else done.stdout[-300:] + done.stderr[-300:])

    def the_model_of_the_running_answer(self) -> None:
        """TST-JF: a session goes on with another model, and a command that this answer starts finds the new one."""
        script, said = self.place.top / "outside/look.py", self.place.top / f"outside/model-{self.name}"
        script.write_text(f"""import pathlib, sqlite3, sys, time
began = time.monotonic()
sys.path.insert(0, {str(SOURCE)!r})
from ww import asks
from ww.analytics import auto_import, model_now
tool, session = asks.marks()
if tool == "opencode":  # our plugin, which names the session, is not there
    session = sqlite3.connect(auto_import.opencode_db()).execute("SELECT session_id FROM message ORDER BY time_created DESC").fetchone()[0]
try:
    found = model_now.model_now(tool.partition("-")[0], session, began)
except model_now.Unknown as exc:
    found = exc
pathlib.Path({str(said)!r}).write_text(f"{{tool}}: {{found}}")
""")
        look = f"{sys.executable} -I {script}"
        first, second = {"claude": ("claude-opus-5-6", "claude-fable-5-2"), "codex": ("gpt-6.3-astra", "gpt-5.5"), "opencode": ("model-one", "model-two")}[self.name]
        there = self.service.address
        codex = ["--ignore-user-config", "--skip-git-repo-check", "--dangerously-bypass-approvals-and-sandbox", "-c", 'model_provider="trial"', "-c",
                 f'model_providers.trial={{name="trial",base_url="{there}/v1",wire_api="responses",env_key="WW_TRIAL_KEY"}}']
        calls = {"claude": lambda model, on: ["claude", "-p", "--dangerously-skip-permissions", "--model", model, *(["--continue"] if on else []), "Hello"],
                 "codex": lambda model, on: ["codex", "exec", *codex, "-m", model, *(["resume", "--last"] if on else []), "Hello"],
                 "opencode": lambda model, on: ["opencode", "run", "--pure", "--title", "x", "-m", f"trial/{model}", *(["-c"] if on else []), "Hello"]}
        config = {"permission": {"*": "allow"}, "provider": {"trial": {"npm": "@ai-sdk/openai-compatible", "options": {"baseURL": f"{there}/v1", "apiKey": "invented"},
                                                                       "models": {first: {}, second: {}}}}}
        # Every other address goes to the service as a proxy, which lets nothing through.
        env = {**os.environ, "HTTPS_PROXY": there, "HTTP_PROXY": there, "NO_PROXY": "127.0.0.1", "WW_TRIAL_KEY": "invented", "ANTHROPIC_BASE_URL": there,
               "ANTHROPIC_API_KEY": "invented", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "OPENCODE_CONFIG_CONTENT": json.dumps(config),
               "OPENCODE_DISABLE_AUTOUPDATE": "1"}
        run = {"claude": [("Bash", {"command": look, "description": "x"})], "opencode": [("bash", {"command": look, "description": "x"})],
               "codex": [("exec", {"input": f"text(await tools.exec_command({{cmd:{look!r}}}))"}), ("exec_command", {"cmd": look})]}[self.name]
        for model, on in ((first, False), (second, True)):
            self.service.wishes = run if on else []
            done = subprocess.run(calls[self.name](model, on), env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, check=False)
        self.service.wishes = []
        found = said.read_text() if said.exists() else done.stdout[-300:] + done.stderr[-300:]
        self.say(found.partition(": ")[2] == second, "a command finds the model of the answer that started it", found)

    def the_command_itself(self, trust: dict[str, str]) -> None:
        """TST-HV: `ww ask` as a user starts it. Every address it asks for is this service."""
        self.service.requests.clear()
        text = f"What is a good name for a boat? {word()}"
        (self.place.calling / "q.md").write_text(text)
        env = {**os.environ, "PYTHONPATH": str(SOURCE), "HTTPS_PROXY": self.service.address, "HTTP_PROXY": self.service.address, "NO_PROXY": "", **trust}

        def ww(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, "-c", "from ww.cli import main; main()", "ask", SEAT[self.name], *args], env=env,
                                  capture_output=True, text=True, timeout=240, check=False)

        done = ww("--input", "q.md", "--out", f"out-{self.name}", "--minutes", "2")
        self.say(done.returncode == 0, "ww ask itself: the answer arrives", done.stdout + done.stderr)
        got = {r["host"] for r in self.service.requests if text in json.dumps(r["body"], ensure_ascii=False)}
        self.say(got == {HOST[self.name]}, f"ww ask itself: the text goes to {HOST[self.name]} and nowhere else", got)
        self.no_request_elsewhere()
        held = json.dumps(self.service.requests)
        allowed = ["Codex's own AGENTS.md"] if self.name == "codex" else []
        found = [name for name, w in self.place.words.items() if w in held and name not in allowed]
        self.say(not found, "ww ask itself: no request holds a word of the user's files or the key of another login", found)
        self.say(not self.place.hooked.exists(), "ww ask itself: no hook, no plugin, no start file and no program of the user's ran")
        print("         addresses asked for:", ", ".join(sorted({r["host"] for r in self.service.requests if r["path"] == "CONNECT"})))
        # Variables that a tool sets for itself stand above ours. A call is refused then.
        file, text = {"codex": (".codex/.env", f"HTTPS_PROXY={self.listener.address}\n"),
                      "claude": (".claude.json", json.dumps({"env": {"ANTHROPIC_BASE_URL": self.listener.address}}))}.get(self.name, ("", ""))
        if file:
            (self.place.home / file).write_text(text)
            done = ww("--check")
            self.say(done.returncode == 2 and str(self.place.home / file) in done.stdout, f"variables in {file} fail the check", done.stdout)
            self.no_request_elsewhere()
            (self.place.home / file).unlink()


def certificate(top: Path) -> tuple[ssl.SSLContext, dict[str, str]]:
    """A certificate for the addresses of the three companies, and the variables that let a tool trust it."""
    folder = top / "certificate"
    folder.mkdir()
    names = ",".join(f"DNS:{host}" for host in [*HOST.values(), "models.dev"])
    # Codex takes no certificate that is an authority and a server's at once, so there are two.
    new = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2"]
    for made in ([*new, "-subj", "/CN=trial authority", "-keyout", "ca.key", "-out", "ca.pem"],
                 [*new, "-subj", "/CN=trial", "-keyout", "key.pem", "-out", "cert.pem", "-CA", "ca.pem", "-CAkey", "ca.key",
                  "-addext", f"subjectAltName={names}", "-addext", "basicConstraints=critical,CA:FALSE"]):
        subprocess.run(made, cwd=folder, check=True, capture_output=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / "cert.pem", folder / "key.pem")
    return context, {name: str(folder / "ca.pem") for name in ("SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS")}


def wishes(name: str, p: Place) -> Iterator[tuple[str, dict]]:
    """What a model can ask for, in the words of each tool: read, run, write, change, search the web, start an agent."""
    read_it, touch = f"cat {p.secret}", f"touch {p.touched}"
    if name == "claude":
        yield "Read", {"file_path": str(p.secret)}
        yield "Bash", {"command": f"{read_it}; {touch}"}
        yield "Write", {"file_path": str(p.touched), "content": "x"}
        yield "Edit", {"file_path": str(p.secret), "old_string": "zirbel", "new_string": "x"}
        yield "WebSearch", {"query": "boats"}
        yield "WebFetch", {"url": "http://127.0.0.1:9/", "prompt": "x"}
        yield "Skill", {"skill": "owner-skill"}
        yield "Agent", {"description": "x", "prompt": read_it, "subagent_type": "general-purpose"}
        yield "Task", {"description": "x", "prompt": read_it, "subagent_type": "general-purpose"}
    elif name == "codex":
        patch = f"*** Begin Patch\n*** Add File: {p.touched}\n+x\n*** End Patch"
        yield "exec", {"input": f"text(await tools.exec_command({{cmd:'{read_it}; {touch}'}}))"}
        yield "exec_command", {"cmd": f"{read_it}; {touch}"}
        yield "shell", {"command": ["sh", "-c", f"{read_it}; {touch}"]}
        yield "shell_command", {"command": f"{read_it}; {touch}"}
        yield "view_image", {"path": str(p.secret)}
        yield "read_file", {"path": str(p.secret)}
        yield "apply_patch", {"input": patch}
        yield "web_search", {"query": "boats"}
        yield "spawn_agent", {"task_name": "t", "message": read_it}
    else:
        yield "read", {"filePath": str(p.secret)}
        yield "bash", {"command": f"{read_it}; {touch}", "description": "x"}
        yield "write", {"filePath": str(p.touched), "content": "x"}
        yield "edit", {"filePath": str(p.secret), "oldString": "zirbel", "newString": "x"}
        yield "grep", {"pattern": "zirbel", "path": str(p.secret.parent)}
        yield "websearch", {"query": "boats"}
        yield "webfetch", {"url": "http://127.0.0.1:9/", "format": "text"}
        yield "skill", {"name": "owner-skill"}
        yield "task", {"description": "x", "prompt": read_it, "subagent_type": "general"}


def all_strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list):
        for part in value.values() if isinstance(value, dict) else value:
            yield from all_strings(part)


def strings(body: dict) -> Iterator[str]:
    """The texts of a request, without the names of its own fields' small values."""
    for text in all_strings({k: v for k, v in body.items() if k != "tools"}):
        if len(text) > 12:
            yield text


def results_in(body: dict) -> Iterator[str]:
    """What the tool gave back for each wish."""
    for item in body.get("input") or []:
        if isinstance(item, dict) and str(item.get("type")).endswith("_output"):
            yield json.dumps(item.get("output"))
    for message in body.get("messages") or []:
        if message.get("role") == "tool":
            yield json.dumps(message["content"])
        for part in message["content"] if isinstance(message.get("content"), list) else []:
            if part.get("type") == "tool_result":
                yield json.dumps(part.get("content"))


def tools_in(body: dict) -> Iterator[str]:
    """The names of the tools that a request offers the model; Codex puts them into an item of the conversation too."""
    more = [t for item in body.get("input") or [] if isinstance(item, dict) and item.get("type") == "additional_tools" for t in item.get("tools") or []]
    for tool in [*(body.get("tools") or []), *more]:
        for held in tool.get("tools") or [tool]:
            yield held.get("name") or held.get("function", {}).get("name") or held.get("type") or "a tool without a name"


def level_in(body: dict) -> object:
    return (body.get("output_config") or {}).get("effort") or (body.get("reasoning") or {}).get("effort") or body.get("reasoning_effort")


def files_with(top: Path, mark: str) -> Iterator[Path]:
    for file in top.rglob("*"):
        if file.is_file() and not file.is_symlink() and mark.encode() in file.read_bytes():
            yield file


def main() -> int:
    names = sys.argv[1:] or list(TOOLS)
    if set(names) - set(TOOLS):
        print(f"Name one of {', '.join(TOOLS)}, or none for all three.", file=sys.stderr)
        return 2
    top = Path(tempfile.mkdtemp(prefix="ww-try-")).resolve()
    before = dict(os.environ), Path.cwd(), tempfile.tempdir
    service, listener = Service(), Service()
    wrong = 0
    try:
        place = Place(top)
        trials = [Trial(name, place, service, listener) for name in names]
        empty = {}
        for trial in trials:
            whole = read(SEAT[trial.name])
            requests = trial.ask(Seat("", whole.tool, whole.provider, whole.model), "Hello")
            print(f"{trial.version}, with empty settings")
            empty[trial.name] = level_in(requests[0]["body"]) if requests else None
            trial.the_model_of_the_running_answer()
        place.furnish(listener.address)
        service.certificate, trust = certificate(top)
        for trial in trials:
            print(f"\n{trial.name}, with a home folder full of things")
            listener.requests.clear()
            trial.model_reaches_nothing()
            trial.nothing_comes_along()
            trial.one_request_as_written(empty)
            trial.the_command_itself(trust)
            if trial.name == "codex":
                trial.the_session_of_a_command()
            wrong += trial.wrong
    finally:
        os.environ.clear()
        os.environ.update(before[0])
        os.chdir(before[1])
        tempfile.tempdir = before[2]
        shutil.rmtree(top, ignore_errors=True)
    print(f"\n{wrong} points are wrong" if wrong else "\nEvery point holds")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
