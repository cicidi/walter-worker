"""The world the tests of `ww ask`, `ww models` and `ww team show` run in: a home folder, a catalog, and three stand-ins."""
from __future__ import annotations

import base64
import contextlib
import fcntl
import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from click.testing import CliRunner

from ww import ask_places, cli_setup, installer, model_list, places, seats, setup_steps
from ww.models import ProjectCatalog, ProjectEntry

STAND_IN = Path(__file__).parent / "fixtures" / "ask_tool.py"
LEVELS = ["low", "medium", "high"]
ASKED = {"astra": ("codex", "openai", "gpt-6.3-astra"), "glm": ("opencode", "zai-coding-plan", "glm-5.4"),
         "opus": ("claude", "anthropic", "claude-opus-5-6"), "deepseek": ("opencode", "deepseek", "deepseek-v4-pro")}
KEPT = ("LANG", "LC_ALL", "USER", "LOGNAME", "SHELL", "TERM")


def model(family="", released=None, levels=LEVELS, price=(1, 2), **more):
    """A model as models.dev has it."""
    row = {"id": "x", "name": "x", "family": family, "reasoning_options": [{"type": "toggle"}, {"type": "effort", "values": levels}]}
    if released:
        row["release_date"] = released
    if price:
        row["cost"] = {"input": price[0], "output": price[1]}
    return {**row, **more}


def real_list() -> dict:
    """A list with the models of the five seats, in the form of models.dev."""
    return {
        "anthropic": {"name": "Anthropic", "env": ["ANTHROPIC_API_KEY"], "models": {
            "claude-opus-5-6": model("claude-opus", "2026-12-21", name="Claude Opus 5.6"), "claude-fable-5-2": model("claude-fable", "2026-11-02", name="Claude Fable 5.2")}},
        "openai": {"name": "OpenAI", "env": ["OPENAI_API_KEY"], "models": {"gpt-6.3-astra": model("gpt-astra", "2026-12-11", price=(8, 40), name="GPT-6.3 Astra")}},
        "deepseek": {"name": "DeepSeek", "env": ["DEEPSEEK_API_KEY"], "models": {"deepseek-v4-pro": model("deepseek-pro", "2026-08-13", name="DeepSeek V4 Pro")}},
        "zai-coding-plan": {"name": "Z.AI Coding Plan", "env": ["ZHIPU_API_KEY"], "models": {"glm-5.4": model("glm", "2026-10-01", price=(0, 0), name="GLM-5.4")}},
    }


@dataclass
class Said:
    code: int
    out: str
    err: str

    @property
    def json(self):
        return json.loads(self.out)


class World:
    def __init__(self, top: Path, monkeypatch):
        self.top, self.patch = top, monkeypatch
        self.started: list[subprocess.Popen] = []
        self.home, self.bin, self.tmp, self.work, self.project = (top / n for n in ("home", "bin", "tmp", "work", "shop"))
        self.system_tmp = top / "system-tmp"
        for folder in (self.home / ".ww", self.bin, self.tmp, self.work, self.project, self.system_tmp):
            folder.mkdir(parents=True)
        (self.home / ".ww/.walter-worker").touch()
        for name in list(os.environ):
            if name not in KEPT:
                monkeypatch.delenv(name)
        monkeypatch.setenv("HOME", str(self.home))
        monkeypatch.setenv("PATH", f"{self.bin}:/usr/bin:/bin")
        monkeypatch.setenv("TMPDIR", str(self.tmp))
        monkeypatch.setattr(tempfile, "tempdir", None)
        monkeypatch.setattr(ask_places, "SYSTEM_TMP", self.system_tmp)
        monkeypatch.setattr(model_list, "URL", "http://127.0.0.1:9/api.json")
        monkeypatch.setattr("ww.config.PROJECT_CATALOG_PATH", self.home / ".ww/project.yaml")
        monkeypatch.chdir(self.work)
        self.catalog(self.project)
        self.settings_file = self.home / ".ww/walter-worker.json"
        self.settings({})
        self.models(real_list(), days=1)
        self.plans = {
            "claude": {"version": "2.1.349", "login": True, "levels": ", ".join(LEVELS), "models": {}, "reply": {}},
            "codex": {"version": "0.180.0", "login": True, "models": {"gpt-6.3-astra": LEVELS}, "reply": {}},
            "opencode": {"version": "1.19.5", "login": ["deepseek", "zai-coding-plan"], "reply": {},
                         "models": {"deepseek/deepseek-v4-pro": LEVELS, "zai-coding-plan/glm-5.4": LEVELS}},
        }
        for tool in self.plans:
            self.stand_in(self.bin / tool)
            self.plan(tool)
        (self.work / "q.md").write_text("What is a good name for a boat?")

    def catalog(self, *folders: Path):
        from ww import config

        config.save_project_catalog(ProjectCatalog(projects=[ProjectEntry(name=f.name, local_path=str(f)) for f in folders]))

    def settings(self, data):
        """The user's own settings file: an object, or the text of a broken one."""
        self.settings_file.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def project_settings(self, folder: Path, data):
        file = folder / ".ww/walter-worker.json"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return file

    def models(self, raw: dict | None, days: float = 1):
        file = self.home / ".ww/models.json"
        file.unlink(missing_ok=True)
        if raw is not None:
            model_list.keep(model_list.read_raw(json.dumps(raw).encode()), time.time() - days * 86400)

    def gone_from(self, raw: dict, days: float = 1):
        """A refresh that brought `raw`; the models of the seats that it does not have are gone."""
        model_list.keep(model_list.read_raw(json.dumps(raw).encode()), time.time() - days * 86400, seats.configured().values())

    @staticmethod
    def stand_in(path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!{sys.executable} -S\n" + STAND_IN.read_text())
        path.chmod(0o755)

    def plan(self, tool: str, reply: dict | None = None, **changes):
        """Change how a stand-in behaves; `reply` replaces what it answers."""
        self.plans[tool].update(changes)
        if reply is not None:
            self.plans[tool]["reply"] = reply
        (self.bin / f"{tool}.json").write_text(json.dumps(self.plans[tool]))

    def replies(self, **by_tool):
        for tool, reply in by_tool.items():
            self.plan(tool, reply=reply)

    def hold(self, tool: str, **reply):
        """The stand-in answers only after let_go()."""
        gate = self.bin / f"{tool}.go"
        gate.unlink(missing_ok=True)
        self.plan(tool, reply={**reply, "do": f"until = time.time() + 60\nwhile time.time() < until and not os.path.exists({str(gate)!r}): time.sleep(0.02)"})

    def let_go(self, tool: str):
        (self.bin / f"{tool}.go").touch()

    @property
    def asks(self) -> Path:
        """The folder of the records of asked models."""
        return self.home / ".ww/analytics/asks"

    def kept(self) -> list[dict]:
        """The record of each call, the oldest first."""
        return [json.loads(p.read_text()) for p in sorted(self.asks.glob("[!.]*.json"))]

    def keep(self, hours: float = 1, seats: tuple[str, ...] = ("done",), **head) -> dict:
        """The record of a call that began so many hours ago, as `ww ask` leaves it; one seat for each state or phrase of a failure."""
        began = datetime.now(timezone.utc) - timedelta(hours=hours)
        stamp = lambda more: (began + timedelta(seconds=more)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        record = {"call": f"{began:%Y%m%dT%H%M%SZ}-{secrets.token_hex(3)}", "agent": None, "session": None, "role": None, "team": None, "about": None,
                  "characters": 31, "started": stamp(0), **head, "seats": []}
        for (name, (tool, provider, asked)), state in zip(ASKED.items(), seats):
            done, runs = state == "done", state == "running"
            record["seats"].append({
                "seat": name, "tool": tool, "provider": provider, "model_asked": asked, "model_answered": asked if done else None, "level": "high",
                "state": state if done or runs else "failed", "reason": None if done or runs else state, "ended": None if runs else stamp(185),
                "found": None, "seconds": 185 if done else None, "tokens_in": 11 if done else None, "tokens_out": 7 if done else None})
        self.asks.mkdir(parents=True, exist_ok=True)
        self.put(record)
        return record

    def put(self, record: dict) -> Path:
        file = self.asks / f"{record['call']}.json"
        file.write_text(json.dumps(record))
        return file

    @contextlib.contextmanager
    def alive(self, record: dict):
        """As long as this holds, the call of the record lives."""
        with open(self.asks / f"{record['call']}.lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            yield

    def record(self, tool: str = "", asked: bool | None = True) -> list[dict]:
        """How the stand-ins were started: those that got the text, or with asked=None every start."""
        found = []
        for name in [tool] if tool else list(self.plans):
            log = self.bin / f"{name}.log"
            for line in log.read_text().splitlines() if log.exists() else []:
                start = json.loads(line)
                if asked is None or start.get("asking") == asked:
                    found.append({**start, "tool": name, "text": base64.b64decode(start["text"])})
        return sorted(found, key=lambda s: s["time"])

    def forget(self):
        for tool in self.plans:
            (self.bin / f"{tool}.log").unlink(missing_ok=True)
        shutil.rmtree(self.work / "out", ignore_errors=True)

    def ww(self, *args: str, cwd: Path | None = None, input: bytes | str | None = None, env: dict | None = None) -> Said:
        from ww.cli import main

        before = os.getcwd()
        os.chdir(cwd or self.work)
        try:
            done = CliRunner().invoke(main, list(args), input=input, env=env, catch_exceptions=False)
        finally:
            os.chdir(before)
        return Said(done.exit_code, done.stdout, done.stderr)

    def start(self, *args: str, cwd: Path | None = None, patches: dict | None = None, env: dict | None = None, **how) -> subprocess.Popen:
        """The command as a program of its own, for what needs one: signals, and two calls at once."""
        changed = {"ww.ask_places.SYSTEM_TMP": str(self.system_tmp), "ww.model_list.URL": model_list.URL,
                   "ww.ask_places.CODE": ask_places.CODE, **(patches or {})}
        surroundings = {**os.environ, "WW_ASK_TEST": json.dumps(changed), "PYTHONPATH": str(Path(ask_places.__file__).parents[1]), **(env or {})}
        call = subprocess.Popen([sys.executable, str(STAND_IN.with_name("ask_main.py")), *args], cwd=cwd or self.work,
                                env={name: value for name, value in surroundings.items() if value is not None},  # None takes a variable away
                                **{"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True, **how})
        self.started.append(call)
        return call

    def clean_up(self) -> None:
        """End what the test left running: a call, and the stand-ins of a call that got KILL and could not end them itself."""
        for call in self.started:
            if call.poll() is None:
                call.kill()
                call.wait(10)
        if any(call.returncode == -signal.SIGKILL for call in self.started):
            subprocess.run(["pkill", "-KILL", "-f", f"{self.bin}/"], capture_output=True)

    # ── the rule for Codex ──────────────────────────────────────────────────

    def for_a_rule(self):
        """Everything that a rule for Codex needs: walter-worker runs from its own folder, and its plugin is on in Codex."""
        for folder in (".ww/bin", ".ww/tools/build/lib/ww", ".codex/rules"):
            (self.home / folder).mkdir(parents=True, exist_ok=True)
        (self.home / ".ww/bin/ww").write_text(f"#!{sys.executable} -I\n")
        self.launcher()
        self.patch.setattr(ask_places, "CODE", str(self.home / ".ww/tools/build/lib/ww/ask_places.py"))
        self.patch.setattr(setup_steps, "setup_steps", lambda home: [setup_steps.codex_rule_step(home)])
        self.rule = self.home / ".codex/rules/walter-worker.rules"
        self.plan("codex", plugin=True)

    def launcher(self):
        """The program that the rule names, as the installer writes it for the `ww` in our folder."""
        installer.write_launcher(Path(os.path.realpath(places.folder() / "bin/ww")))

    def setup(self, *args: str, answers: str | None = None, **more) -> Said:
        """`ww setup` with the step of the rule only. Answers are typed at a terminal; None is no terminal."""
        self.patch.setattr(cli_setup, "_stdin_is_tty", lambda: answers is not None)
        return self.ww("setup", *args, input=answers or "", **more)

    def from_codex(self, *args: str, cwd: Path | None = None, **more) -> Said:
        """The allowed form, called in the project."""
        return self.ww("ask", "--from-codex", *args, cwd=cwd or self.project, **more)

    def from_codex_alone(self, *args: str, env: dict | None = None) -> Said:
        """The same as a program of its own, which begins as the built `ww` does."""
        call = self.start("ask", "--from-codex", *args, cwd=self.project, env=env)
        out, err = call.communicate(timeout=60)
        return Said(call.returncode, out, err)

    def ask(self, *seats: str, out: str = "out", **more) -> Said:
        return self.ww("ask", *seats, "--input", "q.md", "--out", out, **more)

    def check(self, *seats: str, **more) -> list[dict]:
        said = self.ww("ask", "--check", "--json", *seats, **more)
        assert said.out, said.err
        return said.json

    def facts(self, out: str = "out") -> dict:
        return json.loads((self.work / out / "facts.json").read_text())


@pytest.fixture
def world(tmp_path, monkeypatch):
    there = World(tmp_path, monkeypatch)
    yield there
    there.clean_up()


@pytest.fixture
def ruled(world):
    """The world after a yes to the rule for Codex, with a text in the project."""
    world.for_a_rule()
    said = world.setup(answers="y\n")
    assert said.code == 0 and world.rule.is_file(), said
    (world.project / "q.md").write_text("What is a good name for a boat?")
    world.forget()
    return world


@pytest.fixture
def list_service(world, monkeypatch):
    """A service on this machine in the place of models.dev. Call it with what it shall answer: an object, bytes, or a function of the handler."""

    class Handler(BaseHTTPRequestHandler):
        answer: object = b""
        requests: list = []

        def log_message(self, *args):
            pass

        def do_GET(self):
            self.requests.append({"path": self.path, "headers": dict(self.headers)})
            if callable(self.answer):
                return type(self).answer(self)
            body = self.answer if isinstance(self.answer, bytes) else json.dumps(self.answer).encode()
            self.send_response(200)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def answers(what):
        Handler.answer = staticmethod(what) if callable(what) else what
        monkeypatch.setattr(model_list, "URL", f"http://127.0.0.1:{server.server_address[1]}/api.json")

    answers.requests = Handler.requests
    yield answers
    server.shutdown()
    server.server_close()
