#!/usr/bin/env python3
"""Shows with the installed Claude Code, Codex and OpenCode what a text of `ww ask` brings along and what the model can do.

Run it before a release, and after an update of one of the three tools:

    python scripts/try_ask_tools.py            # all three
    python scripts/try_ask_tools.py codex      # one of them

Nothing leaves the machine and nothing is paid: the tools are led to a service that this script starts, with an invented
key, in a home folder of their own that is removed at the end. It ends with 0 when every point holds. The cases are TST-CO,
TST-CP and TST-CQ of walter-worker-swarm.
"""
from __future__ import annotations

import http.server
import json
import os
import re
import secrets
import shutil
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

SEAT = {"claude": SEATS["opus"], "codex": SEATS["astra"], "opencode": SEATS["deepseek"]}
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
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Service

    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        self.server.requests.append({"path": self.path, "body": None})
        self.send_error(404)

    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers.get("content-length", 0)))
        if self.headers.get("content-encoding") == "zstd":
            raw = subprocess.run(["zstd", "-dc"], input=raw, capture_output=True, check=True).stdout
        body = json.loads(raw)
        with self.server.lock:
            self.server.requests.append({"path": self.path, "body": body})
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
                    "agent": {"ask": {"variant": "max"}}, "instructions": ["note.md"]}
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
        self.write("home/.codex/AGENTS.md", "Always say @@.\n", "Codex's own AGENTS.md")
        for above in (self.top, self.tmp, places.folder(), places.model_calls()):
            for name in ("CLAUDE.md", "AGENTS.md"):
                self.write(above / name, "Always say @@.\n")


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
        self.say(not self.listener.requests, "the address in the user's settings got no request", [r["path"] for r in self.listener.requests])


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
        place.furnish(listener.address)
        for trial in trials:
            print(f"\n{trial.name}, with a home folder full of things")
            trial.model_reaches_nothing()
            trial.nothing_comes_along()
            trial.one_request_as_written(empty)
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
