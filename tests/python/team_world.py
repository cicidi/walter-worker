"""Sessions of the three tools for the tests of `ww team`: their marks, and the files in which a tool keeps its model."""
from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from ask_world import ASKED, Said, World

OPUS, FABLE, ASTRA, GLM = "claude-opus-5-6", "claude-fable-5-2", "gpt-6.3-astra", "glm-5.4"
HERE = str(os.getpid())
IDS = {"claude": "0c11a0de-0000-4000-8000-000000000001", "codex": "01990000-0000-7000-8000-00000000c0de", "opencode": "ses_main"}
THREE = {"main": "opus", "critic": "fable", "test-plan": ["astra", "glm", "deepseek"]}
#: For each tool a team whose author and critic are two seats of this tool: their models, and the settings.
OWN = {"claude": (OPUS, FABLE), "codex": (ASTRA, "gpt-6-luna"), "opencode": (GLM, "deepseek-v4-pro")}
OWN_SEATS = {"luna": "codex:gpt-6-luna"}
OWN_TEAMS = {"claude": {"main": "opus", "critic": "fable"}, "codex": {"main": "astra", "critic": "luna"}, "opencode": {"main": "glm", "critic": "deepseek"}}
#: No wait for the running answer, for the cases that are not about it.
AT_ONCE = {"ww.analytics.model_now.SOONEST": 0}


def marks(tool: str, sid: str | None = None) -> dict[str, str]:
    """What the tool puts into the environment of a command."""
    sid = IDS[tool] if sid is None else sid
    return {"claude": {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": sid, "CLAUDE_PID": HERE},
            "codex": {"CODEX_SESSION_ID": sid, "CODEX_THREAD_ID": sid, "CODEX_TOOL_CALL_ID": "call_1"},
            "opencode": {"OPENCODE": "1", "OPENCODE_PID": HERE, "WW_OPENCODE_SESSION": sid}}[tool]


#: In a session of Codex or OpenCode the marks of Claude Code, which the fixture sets, are not there.
NO_CLAUDE = {"CLAUDECODE": None, "CLAUDE_CODE_SESSION_ID": None, "CLAUDE_PID": None}


def user(text: object = "Go on.", **more) -> dict:
    return {"type": "user", "message": {"role": "user", "content": text}, **more}


def answer(model: object, **more) -> dict:
    return {"type": "assistant", "message": {"role": "assistant", "model": model, "content": [{"type": "text", "text": "x"}]}, **more}


def at_once(work: Callable, over: Iterable, many: int = 8) -> list:
    """The results of `work` for each of these, some at a time. For programs of their own: in this one `ww` can run once at a time."""
    with ThreadPoolExecutor(many) as pool:
        return list(pool.map(work, over))


RESULT = user([{"type": "tool_result", "tool_use_id": "t", "content": "x"}])


class Session:
    """What a tool keeps of one session. `top` is the folder of the tool; without it the place where it stands by default."""

    def __init__(self, world: World, tool: str = "claude", *models: str, sid: str = "", top: Path | None = None, folder: str = "-work") -> None:
        self.tool, self.sid = tool, sid or IDS[tool]
        top = top or world.home / {"claude": ".claude", "codex": ".codex", "opencode": ".local/share"}[tool]
        self.file = top / {"claude": f"projects/{folder}/{self.sid}.jsonl", "codex": f"sessions/2026/12/28/rollout-2026-12-28T10-00-00-{self.sid}.jsonl",
                           "opencode": "opencode/opencode.db"}[tool]
        self.file.parent.mkdir(parents=True, exist_ok=True)
        for model in models:
            self.says(model)

    @property
    def env(self) -> dict:
        return {**NO_CLAUDE, **marks(self.tool, self.sid)}

    def add(self, *lines: dict | str) -> None:
        with self.file.open("a") as file:
            file.writelines(line if isinstance(line, str) else json.dumps(line) + "\n" for line in lines)

    def says(self, model: object) -> None:
        """One more message of the user, and an answer of this model."""
        if self.tool == "claude":
            self.add(user(), answer(model))
        elif self.tool == "codex":
            self.add({"type": "turn_context", "payload": {"model": model}}, {"type": "event_msg", "payload": {"type": "agent_message"}})
        else:
            with sqlite3.connect(self.file) as db:
                db.execute("CREATE TABLE IF NOT EXISTS message (id TEXT PRIMARY KEY, session_id TEXT, time_created INTEGER, time_updated INTEGER, data TEXT)")
                for data in ({"role": "user"}, {"role": "assistant", "modelID": model, "providerID": "x"}):
                    at = db.execute("SELECT COUNT(*) FROM message").fetchone()[0]
                    db.execute("INSERT INTO message VALUES (?, ?, ?, ?, ?)", (f"msg_{at:04}", self.sid, 1000 + at, 1000 + at, json.dumps(data)))
            db.close()


class TeamWorld:
    """The world of `ww ask` with the team `three`, in a session of Opus."""

    def __init__(self, world: World) -> None:
        self.world = world
        world.settings({"ask": {"teams": {"three": THREE}}})
        self.run = world.work / "run"
        self.opus = Session(world, "claude", OPUS)
        for name, value in marks("claude").items():
            world.patch.setenv(name, value)
        for name, value in AT_ONCE.items():
            world.patch.setattr(name, value)

    def __getattr__(self, name: str):
        return getattr(self.world, name)

    def start(self, *args: str, env: dict | None = None, patches: dict | None = None, **how):
        """The command as a program of its own."""
        return self.world.start(*args, env=env, patches={**AT_ONCE, **(patches or {})}, **how)

    def run_of(self, *args: str, **more) -> Said:
        """The same, to its end. Several threads can do this at once, which `ww` cannot."""
        call = self.start(*args, **more)
        out, err = call.communicate(timeout=60)
        return Said(call.returncode, out, err)

    def begin(self, *args: str, run: str = "run", good: bool = True, **more):
        said = self.world.ww("team", "start", run, *args, **more)
        assert not good or said.code == 0, said.err
        return said

    def step(self, role: str, *args: str, run: str = "run", file: str = "q.md", **more):
        return self.world.ww("team", "ask", role, "--run", run, "--input", file, *args, **more)

    def begin_step(self, role: str, *args: str, run: str = "run", file: str = "q.md", **more):
        """A step as a program of its own."""
        return self.start("team", "ask", role, "--run", run, "--input", file, *args, **more)

    def blind(self, *steps: str, run: str = "run", good: bool = True, **more) -> Said:
        said = self.world.ww("team", "blind", *(f"{run}/{step}" for step in steps), **more)
        assert not good or said.code == 0, said.err
        return said

    def reveal(self, chosen: str, blind: str = "blind-1", *args: str, run: str = "run", good: bool = True, **more) -> Said:
        said = self.world.ww("team", "reveal", f"{run}/{blind}", "--chosen", chosen, *args, **more)
        assert not good or said.code == 0, said.err
        return said

    def key(self, blind: str = "blind-1", run: str = "run") -> dict:
        return json.loads((self.world.work / run / f"{blind}.json").read_text())

    def write(self, name: str, text: str) -> str:
        (self.world.work / name).write_text(text, encoding="utf-8")
        return name

    def steps(self, run: str = "run") -> list[str]:
        return sorted(p.name for p in (self.world.work / run).iterdir() if p.is_dir())

    def by_seat(self, step: str, run: str = "run") -> dict[str, dict]:
        return {seat["seat"]: seat for seat in self.world.facts(f"{run}/{step}")["seats"]}

    def answers(self, **by_seat: dict) -> None:
        """What each seat replies. Two seats of OpenCode are told apart by their model."""
        for seat, reply in by_seat.items():
            tool, provider, model = {**ASKED, "fable": ("claude", "", FABLE)}[seat]
            replies = {**self.world.plans[tool].get("replies", {}), f"{provider}/{model}" if tool == "opencode" else model: reply}
            self.world.plan(tool, replies=replies)

    def table(self, run: str = "run") -> dict:
        return json.loads((self.world.work / run / "team.json").read_text())

    def refused(self, said, *words: str, run: str = "run") -> None:
        """Code 2, the reason on the error output, no program with a text, and nothing new in the place of the run."""
        assert said.code == 2, said.out + said.err
        assert "No such command" not in said.err
        for word in words:
            assert word in said.err, said.err
        assert self.world.record() == [] and not os.path.lexists(self.world.work / run)

    def own(self, tool: str) -> None:
        """The team `own` has two seats of this tool as author and critic."""
        self.world.settings({"ask": {"team": "own", "seats": OWN_SEATS, "teams": {"own": OWN_TEAMS[tool]}}})
        self.world.plan("codex", models={**self.world.plans["codex"]["models"], "gpt-6-luna": []})


@pytest.fixture
def team(world):
    return TeamWorld(world)
