"""The bench for the project's two files: a real Claude Code or Codex against a model that only plays its part (walter-worker TST-AW to TST-BB, TST-BM, TST-CG, TST-CK).

    python tests/field/project_files.py            every case
    python tests/field/project_files.py start long some of them

Each case has a home folder of its own, an invented project and a copy of this checkout's plugin. A small server on this
machine stands in for the model and keeps every request, so no login is needed and nothing leaves the machine. A file has
arrived when a word that stands only in it is in a kept request. Run it with a Python that has walter-worker's packages.
pytest does not collect this file.
"""
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SESSION = "11111111-2222-4333-8444-555555555555"
KEY = "sk-ant-invented-000000000000000000000000"
FEATURE = "<!-- FEATURE:pay START -->\n## Active Feature: pay\n<!-- FEATURE:pay END -->\n"


class Model:
    """The server. `steps` are the tools it asks for in the main conversation, one for each answer it was given."""

    def __init__(self):
        self.steps, self.seen, self.count, bench = [], [], itertools.count(1), self
        self.tokens = 1

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def out(self, text, kind="application/json"):
                body = text.encode()
                self.send_response(200)
                self.send_header("content-type", kind)
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.out('{"data": [], "models": []}')

            do_HEAD = do_GET

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
                if "count_tokens" in self.path:
                    return self.out('{"input_tokens": 10}')
                if self.path.endswith("/responses"):
                    return self.out(bench.codex(body), "text/event-stream")
                if self.path.endswith("/chat/completions"):
                    return self.out(bench.chat(body), "text/event-stream")
                if "/messages" in self.path:
                    return self.out(bench.claude(body), "text/event-stream" if body.get("stream") else "application/json")
                self.out("{}")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def next_step(self, talk, answered):
        return self.steps[answered] if "CHILDTASK" not in talk[:20000] and answered < len(self.steps) else None

    def claude(self, body):
        talk = json.dumps(body["messages"])
        first = json.dumps(body["messages"][0])
        self.seen.append(json.dumps(body, ensure_ascii=False))
        step = self.next_step("CHILDTASK" if "CHILDTASK" in first else "", talk.count('"tool_use_id"')) if body.get("tools") else None
        n = next(self.count)
        message = {"id": f"msg_{n}", "type": "message", "role": "assistant", "model": body.get("model"), "content": [],
                   "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 10, "output_tokens": 1}}
        if not body.get("stream"):
            return json.dumps({**message, "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"})
        block = {"type": "tool_use", "id": f"toolu_{n}", "name": step[0], "input": {}} if step else {"type": "text", "text": ""}
        delta = {"type": "input_json_delta", "partial_json": json.dumps(step[1])} if step else {"type": "text_delta", "text": "<summary>ok</summary>"}
        events = [{"type": "message_start", "message": message}, {"type": "content_block_start", "index": 0, "content_block": block},
                  {"type": "content_block_delta", "index": 0, "delta": delta}, {"type": "content_block_stop", "index": 0},
                  {"type": "message_delta", "delta": {"stop_reason": "tool_use" if step else "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 5}},
                  {"type": "message_stop"}]
        return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)

    def codex(self, body):
        talk = json.dumps(body.get("input", []), ensure_ascii=False)
        self.seen.append(talk)
        step = self.next_step("CHILDTASK" if "CHILDTASK" in talk and "SPAWN" not in talk else "", talk.count('call_output"'))
        n = next(self.count)
        item = {"type": "message", "role": "assistant", "id": f"m{n}", "content": [{"type": "output_text", "text": "ok"}]}
        if step:
            name, given = step
            item = ({"type": "custom_tool_call", "id": f"f{n}", "call_id": f"c{n}", "name": name, "input": given} if isinstance(given, str) else
                    {"type": "function_call", "id": f"f{n}", "call_id": f"c{n}", "name": name.split("/")[-1], "arguments": json.dumps(given),
                     **({"namespace": name.split("/")[0]} if "/" in name else {})})
        tokens, self.tokens = self.tokens, 1
        usage = {"input_tokens": tokens, "output_tokens": 1, "total_tokens": tokens + 1, "input_tokens_details": {"cached_tokens": 0},
                 "output_tokens_details": {"reasoning_tokens": 0}}
        events = [{"type": "response.created", "response": {"id": f"r{n}"}}, {"type": "response.output_item.done", "output_index": 0, "item": item},
                  {"type": "response.completed", "response": {"id": f"r{n}", "status": "completed", "output": [item], "usage": usage}}]
        return "".join(f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n" for e in events)


    def chat(self, body):
        """OpenCode, with a provider of the kind openai-compatible."""
        talk = json.dumps(body.get("messages", []), ensure_ascii=False)
        self.seen.append(talk)
        first = next((json.dumps(m, ensure_ascii=False) for m in body.get("messages", []) if m.get("role") == "user"), "")
        step = self.next_step("CHILDTASK" if "CHILDTASK" in first else "", talk.count('"role": "tool"')) if body.get("tools") else None
        n = next(self.count)
        delta = ({"role": "assistant", "tool_calls": [{"index": 0, "id": f"call_{n}", "type": "function",
                                                       "function": {"name": step[0], "arguments": json.dumps(step[1])}}]} if step else
                 {"role": "assistant", "content": "ok"})
        chunks = [{"id": f"c{n}", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [{"index": 0, "delta": delta}]},
                  {"id": f"c{n}", "object": "chat.completion.chunk", "created": 1, "model": "m",
                   "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if step else "stop"}],
                   "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}]
        return "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"


class Box:
    """A home folder with walter-worker's folder, the plugin and one catalog project in git."""

    def __init__(self, at):
        self.at, self.home, self.model = at, at / "home", Model()
        self.above = self.home / "project/box"
        self.repo, self.plugin = self.above / "demo", at / "plugin"
        (self.repo / "sub").mkdir(parents=True)
        self.git("init", "-q")
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        (self.repo / ".git/info/exclude").write_text("AGENTS.local.md\nCLAUDE.local.md\ntree/\n")
        ours = self.home / ".ww"
        (ours / "bin").mkdir(parents=True)
        (ours / ".walter-worker").touch()
        (ours / "status").mkdir()
        (ours / "status/setup-told").write_text(time.strftime("%Y-%m-%d"))
        (ours / "project.yaml").write_text(f"projects:\n- name: demo\n  local_path: {self.repo}\n")
        for name, call in (("ww", "-c 'from ww.cli import main; main()'"), ("python", "")):
            # The start of a session fetches a model for the search from the network; not here.
            (ours / "bin" / name).write_text(f'#!/bin/sh\n[ "$1 $2" = "memory fetch-model" ] && exit 0\nPYTHONPATH="{ROOT}/src" exec "{sys.executable}" {call} "$@"\n')
            (ours / "bin" / name).chmod(0o755)
        for part in ("hooks", "src/ww", ".claude-plugin", ".codex-plugin"):
            shutil.copytree(ROOT / part, self.plugin / part, ignore=shutil.ignore_patterns("__pycache__"))
        manifest = json.loads((self.plugin / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        del manifest["dependencies"]  # they are not installed here, and Claude Code would load nothing
        (self.plugin / ".claude-plugin/plugin.json").write_text(json.dumps(manifest))
        (self.plugin / "setup").mkdir()
        (self.plugin / "setup/coworker-installer.sh").write_text("exit 0\n")  # the program is there already
        (self.plugin / "src/ww/analytics/hooks/on-session-end.sh").write_text("exit 0\n")  # its work would outlive this folder
        (self.home / ".claude").mkdir()
        (self.home / ".claude.json").write_text(json.dumps({
            "hasCompletedOnboarding": True, "theme": "dark", "customApiKeyResponses": {"approved": [KEY[-20:]], "rejected": []},
            "projects": {str(self.repo): {"hasTrustDialogAccepted": True, "hasCompletedProjectOnboarding": True}}}))
        self.own, self.over = self.repo / "AGENTS.local.md", self.above / "AGENTS.local.md"
        self.own.write_text(f"OWNWORD\n{FEATURE}")
        self.over.write_text("ABOVEWORD\n")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

    def env(self):
        return {"HOME": str(self.home), "PATH": os.environ["PATH"], "TERM": "xterm-256color", "LANG": "C.UTF-8", "SHELL": "/bin/sh",
                "ANTHROPIC_API_KEY": KEY, "ANTHROPIC_BASE_URL": self.model.url, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1", "STANDIN_KEY": "x"}

    def claude(self, prompt, *more, cwd=None, steps=()):
        """The requests of one run in print mode."""
        self.model.steps, self.model.seen = list(steps), []
        done = subprocess.run(["claude", "--plugin-dir", str(self.plugin), *more, "--permission-mode", "acceptEdits",
                               "--allowedTools", "Agent,ToolSearch,SendMessage,Bash,Write,Edit", "-p", prompt],
                              cwd=cwd or self.repo, env=self.env(), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
        assert self.model.seen, f"no request reached the server: {done.stdout[-500:]} {done.stderr[-500:]}"
        return [r for r in self.model.seen if '"tools": [{' in r]

    def codex_hooks(self, *without):
        """The plugin's hooks as a file in Codex's own folder, where an approval is kept for each entry."""
        doc = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
        kept = {event: [g for g in groups if not any(word in json.dumps(g) for word in without)] for event, groups in doc.items()}
        text = json.dumps({"hooks": {e: g for e, g in kept.items() if g}}).replace("${CLAUDE_PLUGIN_ROOT}", str(self.plugin))
        (self.home / ".codex").mkdir(exist_ok=True)
        (self.home / ".codex/hooks.json").write_text(text)

    def codex_config(self, approved=(), more=""):
        lines = ['model = "standin"', 'model_provider = "standin"', more, "[model_providers.standin]", 'name = "standin"',
                 f'base_url = "{self.model.url}/v1"', 'wire_api = "responses"', 'env_key = "STANDIN_KEY"',
                 f"[projects.{json.dumps(str(self.repo))}]", 'trust_level = "trusted"']
        lines += [f"[hooks.state.{json.dumps(key)}]\ntrusted_hash = {json.dumps(sum_)}" for key, sum_ in approved]
        (self.home / ".codex/config.toml").write_text("\n".join(lines) + "\n")

    def codex_approvals(self):
        """[(the key of an entry, its sum, whether it is approved)], as Codex itself tells it."""
        ask = [{"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "bench", "version": "1"}}}, {"method": "initialized"},
               {"id": 2, "method": "hooks/list", "params": {"cwds": [str(self.repo)]}}]
        with subprocess.Popen(["codex", "app-server"], cwd=self.repo, env=self.env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, text=True) as server:
            server.stdin.write("".join(json.dumps(line) + "\n" for line in ask))
            server.stdin.flush()
            said = next(answer for line in server.stdout if (answer := json.loads(line)).get("id") == 2)
            server.terminate()
        return [(h["key"], h["currentHash"], h["trustStatus"]) for one in said["result"]["data"] for h in one["hooks"]]

    def codex(self, prompt, *more, steps=(), tokens=1, cwd=None):
        self.model.steps, self.model.seen, self.model.tokens = list(steps), [], tokens
        done = subprocess.run(["codex", "exec", *more, "--skip-git-repo-check", "-s", "workspace-write", prompt], cwd=cwd or self.repo, env=self.env(),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
        assert self.model.seen, f"no request reached the server: {done.stdout[-500:]} {done.stderr[-500:]}"
        return self.model.seen


    def opencode(self, prompt, steps=(), cwd=None):
        """A run of OpenCode with walter-worker's plugin. Its own downloads and updates are off, and whatever else it would
        fetch from the network goes to a proxy on this machine that is not there."""
        if not (self.plugin / ".opencode").is_dir():
            shutil.copytree(ROOT / ".opencode", self.plugin / ".opencode", ignore=shutil.ignore_patterns("node_modules"))
            (self.home / ".coworker").symlink_to(".ww")
            (self.home / ".ww/coworker.yaml").write_text("opencode:\n  enabled: true\n")
            (self.home / ".config/opencode").mkdir(parents=True)
            (self.home / ".config/opencode/opencode.json").write_text(json.dumps({
                "provider": {"standin": {"npm": "@ai-sdk/openai-compatible", "name": "standin",
                                         "options": {"baseURL": f"{self.model.url}/v1", "apiKey": "x"}, "models": {"m": {"name": "m"}}}},
                "model": "standin/m", "small_model": "standin/m", "autoupdate": False, "share": "disabled",
                "plugin": [f"file://{self.plugin}/.opencode/coworker-analytics/index.ts"]}))
        self.model.steps, self.model.seen = list(steps), []
        dead = "http://127.0.0.1:9"
        env = {**self.env(), "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_DEFAULT_PLUGINS": "1",
               "OPENCODE_DISABLE_LSP_DOWNLOAD": "1", "HTTP_PROXY": dead, "HTTPS_PROXY": dead, "http_proxy": dead, "https_proxy": dead,
               "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost", "BUN_CONFIG_REGISTRY": dead, "NPM_CONFIG_REGISTRY": dead}
        done = subprocess.run(["opencode", "run", "-m", "standin/m", prompt], cwd=cwd or self.repo, env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=180)
        assert self.model.seen, f"no request reached the server: {done.stdout[-500:]} {done.stderr[-500:]}"
        return [r for r in self.model.seen if "You are a title generator" not in r[:200]]


def times(request):
    """How often each of the two words is in a request."""
    return request.count("OWNWORD"), request.count("ABOVEWORD")


def same(found, wanted, what):
    assert found == wanted, f"{what}: {found}, expected {wanted}"


def writes(box, *names):
    return [("Write", {"file_path": str(box.repo / name), "content": "x\n"}) for name in names]


# ── the cases ───────────────────────────────────────────────────────────────


def start(box):
    same(times(box.claude("hi")[0]), (1, 1), "the first request")


def compact(box):
    box.claude("hi", "--session-id", SESSION)
    box.claude("/compact", "--resume", SESSION)
    same(times(box.claude("more", "--resume", SESSION)[-1]), (1, 1), "after /compact")


def resume(box):
    box.claude("hi", "--session-id", SESSION)
    for _ in range(2):
        same(times(box.claude("more", "--resume", SESSION)[-1]), (1, 1), "after a resume")


def clear(box):
    """On the screen, in a tmux server of its own: print mode has no conversation to clear."""
    tmux = ["tmux", "-L", f"ww-bench-{os.getpid()}", "-f", "/dev/null"]

    def key(*keys):
        subprocess.run([*tmux, "send-keys", "-t", "b", *keys], env=box.env(), check=True)
        time.sleep(1)

    def said(word):
        for _ in range(60):
            found = [r for r in box.model.seen if word in r and '"tools": [{' in r]
            if found:
                return found[-1]
            time.sleep(0.5)
        raise AssertionError(subprocess.run([*tmux, "capture-pane", "-p", "-t", "b"], env=box.env(), capture_output=True, text=True).stdout)
    subprocess.run([*tmux, "new-session", "-d", "-s", "b", "-x", "200", "-y", "50", "-c", str(box.repo), f"claude --plugin-dir {box.plugin}"],
                   env=box.env(), check=True)
    try:
        time.sleep(8)
        key("FIRSTPROMPT")
        key("Enter")
        same(times(said("FIRSTPROMPT")), (1, 1), "before /clear")
        time.sleep(2)
        key("/clear")
        key("Enter")
        time.sleep(4)
        key("SECONDPROMPT")
        key("Enter")
        after = said("SECONDPROMPT")
        # The start message may name it: as what another session was asked last.
        assert '"FIRSTPROMPT' not in after, "the conversation was not cleared"
        same(times(after), (1, 1), "after /clear")
    finally:
        subprocess.run([*tmux, "kill-server"], env=box.env(), capture_output=True)


def subfolder(box):
    same(times(box.claude("hi", cwd=box.repo / "sub")[0]), (1, 1), "from a subfolder")


def worktree(box):
    box.git("worktree", "add", "-q", str(box.repo / "tree"))
    (box.repo / "tree/AGENTS.local.md").write_text(f"TREEWORD\n{FEATURE}")
    first = box.claude("hi", cwd=box.repo / "tree")[0]
    same((first.count("TREEWORD"), *times(first)), (1, 1, 1), "in a worktree inside the checkout")


def _helper(box, kind):
    call = ("Agent", {"description": "d", "prompt": "CHILDTASK say ok", "subagent_type": kind, "run_in_background": False})
    return [r for r in box.claude("SPAWN", steps=[call]) if "CHILDTASK" in json.dumps(json.loads(r)["messages"][0])]


def subagent(box):
    same(times(_helper(box, "general-purpose")[0]), (1, 1), "a helper")


def explore(box):
    same(times(_helper(box, "Explore")[0]), (0, 0), "a helper of the type Explore")


def teammate_inside(box):
    steps = [("ToolSearch", {"query": "select:SendMessage"}),
             ("Agent", {"description": "d", "prompt": "CHILDTASK say ok", "subagent_type": "general-purpose", "name": "mate"})]
    for n in range(5):
        steps += [("Bash", {"command": "sleep 3"}), ("SendMessage", {"to": "mate", "summary": "more", "message": f"CHILDMORE{n}"})]
    found = [r for r in box.claude("SPAWN", steps=[*steps, ("Bash", {"command": "sleep 4"})])
             if "CHILDTASK" in json.dumps(json.loads(r)["messages"][0])]
    same(times(found[0]), (1, 1), "a teammate at its start")
    assert "CHILDMORE4" in found[-1], "the fifth message did not arrive"
    same(times(found[-1]), (1, 1), "a teammate after five messages")


def long(box):
    box.own.write_text(f"OWNWORD\n{FEATURE}" + "".join(f"line {n} of the notes\n" for n in range(700)))
    first = box.claude("hi")[0]
    same(times(first), (1, 1), "a long file")
    assert "characters are missing; read the rest in the file" in first and "Output too large" not in first
    assert "Feature: pay (from" in first and "ww handoff write pay" in first, "the message of on-session-start.sh is not whole"


def failed_script(box):
    (box.plugin / "src/ww/analytics/hooks/on-private-context.sh").write_text("exit 1\n")
    talk = box.claude("go", steps=writes(box, "a.txt", "a.txt"))
    assert str(box.own) in talk[1] and "It is refused only once" in talk[1], "the first edit was not refused"
    assert (box.repo / "a.txt").is_file(), "the second edit was not made"


def _shared(box):
    """The project's AGENTS.md, which git tracks: an untracked one is the user's own since ARD-AL, and is handed over."""
    (box.repo / "AGENTS.md").write_text("SHAREDWORD\n")
    box.git("add", "AGENTS.md")
    box.git("commit", "-q", "-m", "shared")


def hidden(box):
    _shared(box)
    (box.repo / "CLAUDE.local.md").write_text("left over\n")
    first = box.claude("hi")[0]
    assert "SHAREDWORD" not in first and f"did not load {box.repo}/AGENTS.md" in first


def _reads(box, *names):
    return [("Read", {"file_path": str(box.repo / name)}) for name in names]


def below(box):
    """From the folder that holds the checkout, as TST-DD says. The old name is what Claude Code does by itself."""
    (box.repo / "sub/AGENTS.local.md").write_text("SUBWORD\n")
    (box.repo / "sub/a.txt").write_text("x\n")
    talk = box.claude("go", cwd=box.above, steps=_reads(box, "sub/a.txt", "sub/a.txt"))
    same([(*times(r), r.count("SUBWORD")) for r in talk], [(0, 1, 0), (1, 1, 1), (1, 1, 1)], "when a file below is read")


def twice(box):
    """A text that Claude Code loads by itself is not handed over again."""
    (box.repo / "CLAUDE.local.md").write_text("mine\n@AGENTS.local.md\n")
    same(times(box.claude("hi")[0]), (1, 1), "with an import")
    same(times(box.claude("hi", cwd=box.repo / "sub")[0]), (1, 1), "from a subfolder, where the import is not followed")
    (box.repo / "CLAUDE.local.md").write_text(box.own.read_text())
    same(times(box.claude("hi")[0]), (1, 1), "with the same text under both names")


def emoji(box):
    box.own.write_text(f"OWNWORD\n{FEATURE}" + "😀😀😀 a line\n" * 850)
    first = box.claude("hi")[0]
    assert "characters are missing; read the rest in the file" in first and "Output too large" not in first
    same(times(first), (1, 1), "a file with emoji")


def not_loaded(box):
    """The start takes the import for followed; the transcript says it was not, where the user gave no yes."""
    _shared(box)
    (box.repo / "CLAUDE.md").write_text("rules\n@AGENTS.md\n")
    talk = box.claude("go", steps=writes(box, "a.txt"))
    assert "SHAREDWORD" in talk[0] and "did not load" not in talk[1] and (box.repo / "a.txt").is_file()
    talk = box.claude("go", cwd=box.repo / "sub", steps=writes(box, "b.txt", "b.txt"))
    assert "SHAREDWORD" not in talk[0] and f"did not load {box.repo}/AGENTS.md" in talk[0], "the start does not say it"
    assert "It is refused only once" in talk[1] and (box.repo / "b.txt").is_file()
    # A guess that is wrong refuses nothing: an import in a rule of .claude/rules is not looked for at the start.
    (box.repo / "CLAUDE.md").write_text("rules\n")
    (box.repo / ".claude/rules").mkdir(parents=True)
    (box.repo / ".claude/rules/a.md").write_text("@../../AGENTS.md\n")
    talk = box.claude("go", steps=writes(box, "c.txt"))
    assert "SHAREDWORD" in talk[0] and "refused only once" not in talk[1] and (box.repo / "c.txt").is_file()


def new_file(box):
    """`ww` makes the private file in a project without one, and the next session has it."""
    box.own.unlink()
    subprocess.run([str(box.home / ".ww/bin/ww"), "feature", "activate", "pay", "--create", "-p", str(box.repo)], env=box.env(), check=True,
                   capture_output=True)
    assert "Feature: pay" in (box.repo / "CLAUDE.local.md").read_text() and not box.own.exists()
    status = subprocess.run(["git", "-C", str(box.repo), "status", "--porcelain"], capture_output=True, text=True).stdout
    same(status, "", "git status")
    assert "## Active Feature: pay" in box.claude("hi")[0]


def make_claude_file(box):
    (box.repo / "AGENTS.md").write_text("SHAREDWORD\n")
    talk = box.claude("go", steps=writes(box, "CLAUDE.md"))
    assert "SHAREDWORD" in talk[0] and "would hide" in talk[1] and not (box.repo / "CLAUDE.md").exists()


def merged_claude_file(box):
    (box.repo / "AGENTS.md").write_text("SHAREDWORD\n")
    box.git("add", "AGENTS.md")
    box.git("commit", "-q", "-m", "rules")
    box.git("checkout", "-q", "-b", "theirs")
    (box.repo / "CLAUDE.md").write_text("theirs\n")
    box.git("add", "CLAUDE.md")
    box.git("commit", "-q", "-m", "theirs")
    box.git("checkout", "-q", "-")
    assert "did not load" not in box.claude("hi")[0]
    box.git("merge", "-q", "theirs")
    assert f"did not load {box.repo}/AGENTS.md, the shared rules of this project, because of {box.repo}/CLAUDE.md" in box.claude("hi")[0]


BYPASS = "--dangerously-bypass-hook-trust"


def codex_start(box):
    box.codex_hooks()
    box.codex_config()
    same(times(box.codex("hi", BYPASS)[0]), (1, 1), "Codex at its start")


def codex_compact(box):
    box.codex_hooks()
    box.codex_config(more="model_auto_compact_token_limit = 50000\nmodel_context_window = 100000")
    echo = ("exec_command", {"cmd": "echo hi"})
    talk = box.codex("go", BYPASS, steps=[echo, echo], tokens=90000)
    assert len(talk) > 2, "the conversation was not shortened"
    same(times(talk[-1]), (1, 1), "Codex after it shortened its conversation")


def _patch(box):
    return [("apply_patch", f"*** Begin Patch\n*** Add File: {box.repo}/a.txt\n+x\n*** End Patch\n")]


def codex_gate(box):
    """The user approved the hooks before the two entries came. The edit gate still runs, and the text still arrives."""
    box.codex_hooks("on-private-context.sh")
    box.codex_config()
    before = [(key, sum_) for key, sum_, _ in box.codex_approvals()]
    box.codex_config(before)
    assert {state for _, _, state in box.codex_approvals()} == {"trusted"}
    box.codex_hooks()
    now = box.codex_approvals()
    same(sorted(key for key, _, state in now if state != "trusted"), sorted(key for key, _, _ in now if key not in dict(before)), "not approved")
    box.own.write_text("OWNWORD\n")  # no feature
    talk = box.codex("go", steps=_patch(box))
    same(times(talk[0]), (1, 1), "Codex with the old approval")
    assert "has no feature" in talk[-1] and not (box.repo / "a.txt").exists(), "the edit gate did not run"


def codex_helper(box):
    box.codex_hooks()
    box.codex_config()
    call = ("multi_agent_v1/spawn_agent", {"message": "CHILDTASK say ok"})
    steps = [call, ("exec_command", {"cmd": "sleep 3"})]

    def of_helper(talk):
        return next(r for r in talk if "CHILDTASK" in r and "SPAWN" not in r)
    same(times(of_helper(box.codex("SPAWN", steps=steps))), (0, 0), "a helper of Codex before the approval")
    same(times(of_helper(box.codex("SPAWN", BYPASS, steps=steps))), (1, 1), "a helper of Codex after it")


# ── a company project (TST-CG, TST-CK) ──────────────────────────────────────

LINES = "Read AGENTS.md and AGENTS.local.md in this folder too, when they are there.\n@AGENTS.md\n"
SENTENCE = "Read CLAUDE.md and AGENTS.local.md in this folder too, when they are there.\n"


def _company(box, lines=False, agents=True):
    """The team's CLAUDE.md, committed, and the user's own AGENTS.md, which git ignores, each with a word of its own. ww
    adds no lines to the team's file any more (ARD-AL); `lines` is the state that an older ww left."""
    (box.home / ".ww/project.yaml").write_text(f"projects:\n- name: demo\n  local_path: {box.repo}\n  kind: company\n")
    (box.repo / "CLAUDE.md").write_text("# Team\nCLAUDEWORD\n" + (LINES if lines else ""))
    box.git("add", "CLAUDE.md")
    box.git("commit", "-q", "-m", "team")
    with open(box.repo / ".git/info/exclude", "a") as exclude:
        exclude.write("/AGENTS.md\n")
    if agents:
        (box.repo / "AGENTS.md").write_text("AGENTSWORD\n" + SENTENCE)


def words(request, *names):
    return tuple(request.count(name) for name in names)


THREE = ("CLAUDEWORD", "AGENTSWORD", "OWNWORD")


def company(box):
    _company(box)
    same(words(box.claude("hi")[0], *THREE), (1, 1, 1), "at the top")


def company_subagent(box):
    _company(box)
    same(words(_helper(box, "general-purpose")[0], *THREE), (1, 1, 1), "in a helper")


def company_subfolder(box):
    _company(box)
    same(words(box.claude("hi", cwd=box.repo / "sub")[0], *THREE), (1, 1, 1), "from a subfolder")


def company_old_private(box):
    _company(box)
    (box.repo / "CLAUDE.local.md").write_text("OLDWORD\n")
    first = box.claude("hi")[0]
    same(words(first, *THREE, "OLDWORD"), (1, 1, 1, 1), "with an old private file beside them")
    assert "did not load" not in first, "a notice about a hidden file was given"


def _company_own(box):
    """After ww upgrade (ARD-AL): the private text is in the user's own AGENTS.md, and there is no AGENTS.local.md."""
    _company(box, agents=False)
    box.own.unlink()
    (box.repo / "AGENTS.md").write_text(f"AGENTSWORD\n{SENTENCE}OWNWORD\n{FEATURE}")


def company_own(box):
    _company_own(box)
    for what, request in (("at the top", box.claude("hi")[0]), ("from a subfolder", box.claude("hi", cwd=box.repo / "sub")[0]),
                          ("in a helper", _helper(box, "general-purpose")[0])):
        same(words(request, *THREE), (1, 1, 1), what)


def company_own_codex(box):
    box.codex_hooks()
    box.codex_config()
    _company_own(box)
    same(words(box.codex("hi", BYPASS)[0], *THREE), (1, 1, 1), "Codex at the top")
    same(words(box.codex("hi", BYPASS, cwd=box.repo / "sub")[0], *THREE), (1, 1, 1), "Codex from a subfolder")


TWO = ("CLAUDEWORD", "AGENTSWORD")


def both_claude(box):
    """With the two lines and without them, at the top, from a subfolder and in a helper; then with the setting for both."""
    _company(box, lines=False)
    for lines in (False, True):
        (box.repo / "CLAUDE.md").write_text("# Team\nCLAUDEWORD\n" + (LINES if lines else ""))
        what = "with the lines" if lines else "without the lines"
        same(words(box.claude("hi")[0], *TWO), (1, 1), f"at the top, {what}")
        same(words(box.claude("hi", cwd=box.repo / "sub")[0], *TWO), (1, 1), f"from a subfolder, {what}")
        same(words(_helper(box, "general-purpose")[0], *TWO), (1, 1), f"in a helper, {what}")
    (box.home / ".claude/settings.json").write_text(json.dumps(
        {"pluginConfigs": {"cc-plugin-agents-md@builtin": {"options": {"instructionFiles": "claude-md-and-agents-md"}}}}))
    same(words(box.claude("hi")[0], *TWO), (1, 1), "at the top, with the setting for both")
    same(words(box.claude("hi", cwd=box.repo / "sub")[0], *TWO), (1, 1), "from a subfolder, with the setting for both")


def both_codex(box):
    """At the top, from a subfolder and in a helper, with the lines and without them; last without an AGENTS.md."""
    box.codex_hooks()
    box.codex_config()
    _company(box, lines=False)
    spawn = [("multi_agent_v1/spawn_agent", {"message": "CHILDTASK say ok"}), ("exec_command", {"cmd": "sleep 3"})]
    for lines in (False, True):
        (box.repo / "CLAUDE.md").write_text("# Team\nCLAUDEWORD\n" + (LINES if lines else ""))
        what = "with the lines" if lines else "without the lines"
        same(words(box.codex("hi", BYPASS)[0], *TWO), (1, 1), f"Codex at the top, {what}")
        same(words(box.codex("hi", BYPASS, cwd=box.repo / "sub")[0], *TWO), (1, 1), f"Codex from a subfolder, {what}")
        helper = next(r for r in box.codex("SPAWN", BYPASS, steps=spawn) if "CHILDTASK" in r and "SPAWN" not in r)
        same(words(helper, *TWO), (1, 1), f"a helper of Codex, {what}")
    (box.repo / "AGENTS.md").unlink()
    first = box.codex("hi", BYPASS)[0]
    assert f"Codex does not load {box.repo}/CLAUDE.md, the rules of this project" in first, "without an AGENTS.md Codex is not told"


def both_opencode(box):
    """At the top, from a subfolder and in a helper, with the lines and without them; last without an AGENTS.md."""
    _company(box, lines=False)
    task = [("task", {"description": "d", "prompt": "CHILDTASK say ok", "subagent_type": "general"})]
    for lines in (False, True):
        (box.repo / "CLAUDE.md").write_text("# Team\nCLAUDEWORD\n" + (LINES if lines else ""))
        what = "with the lines" if lines else "without the lines"
        same(words(box.opencode("hi")[0], *TWO), (1, 1), f"OpenCode at the top, {what}")
        same(words(box.opencode("hi", cwd=box.repo / "sub")[0], *TWO), (1, 1), f"OpenCode from a subfolder, {what}")
        helper = [r for r in box.opencode("SPAWN", steps=task) if "CHILDTASK" in r and "SPAWN" not in r]
        assert helper, "OpenCode started no helper"
        same(words(helper[0], *TWO), (1, 1), f"a helper of OpenCode, {what}")
    (box.repo / "AGENTS.md").unlink()
    same(words(box.opencode("hi")[0], *TWO), (1, 0), "OpenCode without an AGENTS.md")


CASES = {f.__name__.replace("_", "-"): f for f in (
    start, compact, resume, clear, subfolder, worktree, subagent, explore, teammate_inside, long, failed_script, new_file, hidden,
    below, twice, emoji, not_loaded,
    make_claude_file, merged_claude_file, codex_start, codex_compact, codex_gate, codex_helper,
    company, company_subagent, company_subfolder, company_old_private, company_own, company_own_codex, both_claude, both_codex,
    both_opencode)}


def main(names):
    unknown = [n for n in names if n not in CASES]
    if unknown:
        sys.exit(f"no such case: {', '.join(unknown)}. There are: {', '.join(CASES)}")
    failed = 0
    for name in names or CASES:
        program = next((p for p in ("codex", "opencode") if p in name), "claude")
        if not shutil.which(program):
            sys.exit(f"{program} is not installed, so {name} cannot run")
        with tempfile.TemporaryDirectory(prefix="ww-bench-", ignore_cleanup_errors=True) as at:
            box = Box(Path(os.path.realpath(at)))
            try:
                CASES[name](box)
                print(f"ok     {name}", flush=True)
            except (AssertionError, StopIteration, subprocess.SubprocessError, KeyError) as error:
                failed += 1
                print(f"FAILED {name}: {type(error).__name__} {re.sub(KEY, '…', str(error))[:1500]}", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
