"""Made-up data for the sample page of both dashboards: every state, stage and kind once (ui DSGN-D).

The shapes are those of live.live_sessions and of the queries. No session of these
names runs, so an answer given on the sample page is refused and reaches nobody.
"""
from __future__ import annotations

import time

from ..asks import card
from . import live

MADE = time.time()  # the clocks of the cards go on from here
FOLDER = "/home/you/code/"
MANY = {"prd": 164, "design": 412, "impl-plan": 188, "test-plan": 97, "decision-history": 230}


def _spec(feature: str, stage: str, kinds: dict[str, int], *, stale: tuple = (), decisions: int | None = 0, questions=(0, 0, 0), tasks=(0, 0, 0, 0),
          tests=(0, 0, 0, 0)) -> dict:
    """questions: all, answered, blocking; tasks: all, done, doing, unmarked; tests: all, passed, failed, unmarked."""
    return {"feature": feature, "path": f"{FOLDER}shop/docs/features/{feature}", "stage": stage, "url": None, "stale": bool(stale), "decisions": decisions,
            "documents": [{"type": kind, "lines": lines, "stale": kind in stale, "path": f"{FOLDER}shop/docs/features/{feature}/{kind}", "url": None}
                          for kind, lines in kinds.items()],
            "questions": dict(zip(("total", "answered", "blocking"), questions)), "tasks": dict(zip(("total", "done", "doing", "unmarked"), tasks)),
            "tests": dict(zip(("total", "passed", "failed", "unmarked"), tests))}


def _first(*kinds: str) -> dict[str, int]:
    return {kind: MANY[kind] for kind in kinds}


# One feature in each stage, in the order a feature goes through them.
SPECS = [
    _spec("search", "requirements", _first("prd"), questions=(3, 1, 0)),
    _spec("checkout", "design", _first("prd", "design", "decision-history"), decisions=2, questions=(4, 2, 1)),
    _spec("refunds", "planned", MANY, decisions=5, questions=(2, 2, 0), tasks=(6, 0, 0, 0), tests=(8, 0, 0, 0)),
    _spec("invoices", "building", MANY, stale=("design",), decisions=9, questions=(6, 5, 0), tasks=(7, 3, 2, 1), tests=(12, 5, 1, 2)),
    _spec("login", "testing", MANY, decisions=4, questions=(3, 3, 0), tasks=(5, 5, 0, 0), tests=(9, 6, 2, 0)),
    _spec("profile", "done", MANY, decisions=7, questions=(5, 5, 0), tasks=(4, 4, 0, 0), tests=(11, 11, 0, 0)),
    _spec("which-index", "research", {"proposal": 80, "synthesis": 310, "monitoring-plan": 45, "verification": 120, "judgment-log": 66},
          decisions=12, questions=(3, 2, 0), tests=(5, 4, 1, 0)),
]
# What an open card says of a feature: the spec, the rule file, and the state each document gives itself.
FEATURES = [{"spec": spec, "rules": {"local": 38, "name": "AGENTS.local.md"}, "documents": {d["type"]: "final" if d["type"] == "prd" else "draft" for d in spec["documents"]}} for spec in SPECS]
BY_NAME = {feature["spec"]["feature"]: feature for feature in FEATURES}


def _status(model: str, effort: str, cost: float, minutes: float, *, added: int = 0, removed: int = 0, api_s: float = 2) -> dict:
    return {"at": MADE, "model": model, "effort": effort, "cost": cost, "added": added, "removed": removed, "elapsed": minutes * 60_000, "api": api_s * 1000}


def _session(sid: str, state: str, seconds: float, *, project: str | None = "shop", folder: str = "shop", feature: str | None = None, asks: tuple | list = (), **over) -> dict:
    """`seconds`: how long the state has lasted. The id is as long as a real one, whose first eight signs are shown."""
    known, checkout = BY_NAME.get(feature, {}), FOLDER + folder
    return {"id": f"sample-{sid}", "state": state, "since": MADE - seconds, "last": MADE - seconds, "tmux": None, "name": sid.replace("-", " "),
            "waiting_for": None, "question": None, "ask": None, "ready_for": None, "context": None, "status": None, "reply": None, "prompt": None,
            "tool": None, "detail": None, "background": False, "project": project, "cwd": checkout, "branch": "main", "checkout": checkout,
            "above_checkouts": False, "tab": folder.split("-")[0] if state not in ("unknown", "ended") else None, "place": live.place(project, checkout), "team": None, "agent_name": None, "lead": False, "lead_session": None, "task": None, "prompts": None,
            "tool_count": None, "active_min": None, "by_script": False, "asks": card(asks, state, MADE), "spec": known.get("spec"),
            "documents": known.get("documents"), "rules": {"local": 38, "name": "AGENTS.local.md", "folder": checkout, "url": None}, **over}


def _ask(kind: str, question: str = "", answers: tuple = (), **over) -> dict:
    return {"kind": kind, "question": question, "free": "", "flag": None, "suggestion": None, "command": None, "mark": f"sample-{kind}-{question}",
            "answers": [{"key": str(i), "label": label, "hint": None, "recommended": "(recommended)" in label} for i, label in enumerate(answers, 1)], **over}


def _asked(tool: str, model: str, role: str, state: str, ago: float, seconds: float | None = None, reason: str = "") -> dict:
    """A model that a session asked with `ww ask`. `ago`: how long ago the call began, in seconds."""
    return {"call": f"sample-{ago}", "seat": model, "tool": tool, "model": model, "role": role, "state": state, "reason": reason,
            "started": MADE - ago, "ended": MADE - ago + seconds if seconds else None, "found": None, "seconds": seconds}


SESSIONS = [
    _session("invoices-lead", "working", 95, feature="invoices", tmux="shop:0.0", lead=True, team="session-sample-i", prompts=12, tool_count=240, active_min=64,
             tool="Bash", detail="pytest tests/invoices", prompt="Build the invoices. Give the export to a teammate.",
             asks=[_asked("codex", "gpt-6.3-astra", "critic", "running", 130)],
             reply="The export is with **export**. I am running the tests of the first part now.", context={"tokens": 61_000, "percent": 30},
             status=_status("Opus 5", "high", 0.84, 21, added=310, removed=42, api_s=22)),
    _session("export", "waiting", 30, agent="codex", feature="invoices", tmux="shop:0.1", team="session-sample-i", agent_name="export", lead_session="sample-invoices-lead",
             task="Write an invoice as a PDF", prompts=1, tool_count=31, active_min=9, waiting_for="permission", prompt="Write an invoice as a PDF.",
             context={"tokens": 118_000, "percent": 59}, status=_status("Sonnet 5", "medium", 2.10, 44, added=95, api_s=5),
             ask=_ask("permission", "Bash command · Do you want to proceed?", ("Yes", "No"), free="2", command="pip install a-pdf-library")),
    _session("printer", "idle", 700, agent="opencode", feature="invoices", tmux="shop:0.2", team="session-sample-i", agent_name="printer", lead_session="sample-invoices-lead",
             prompts=1, tool_count=8, active_min=3, prompt="查一下 printer 的地址和端口，再告诉我怎么连上它，不要安装任何东西。",
             reply="它的地址是 192.0.2.7，在 port 9100 上应答。用 lp 命令就能打印，不需要安装别的驱动。要不要我把这几步写进 README？",
             context={"tokens": 150_000, "percent": 75}, status=_status("Haiku 5", "low", 0.12, 12, api_s=1)),
    _session("which-colors", "waiting", 140, folder="shop-checkout", branch="feat/checkout", feature="checkout", tmux="desk:1.0", prompts=104, tool_count=1520,
             active_min=410, prompt="What should the pay button look like?", reply="Which color should the pay button have?",
             asks=[_asked("codex", "gpt-6.3-astra", "critic", "running", 75), _asked("claude", "claude-opus-5-6", "critic", "running", 75),
                   _asked("opencode", "glm-5.4", "critic", "failed", 75, 4, "not logged in"), _asked("opencode", "deepseek-v4-pro", "", "done", 900, 185)],
             question="Which color should the pay button have?", context={"tokens": 182_000, "percent": 91},
             status=_status("Opus 5", "max", 12.4, 190, added=2400, removed=1800, api_s=940),
             ask=_ask("choice", "Which color should the pay button have?", ("Green (recommended)", "Blue", "The color of the page"), free="4")),
    _session("profile-page", "ready", 260, folder="shop-profile", branch="feat/profile", feature="profile", ready_for="merge", tmux="desk:0.0", prompts=9,
             tool_count=77, active_min=38, prompt="Finish the profile page.", reply="Done: 11 of 11 tests pass. The page shows the name, the picture and the address, "
             "and each of them can be changed in its place. A picture that is too large is made smaller before it is sent, and an address that does not exist "
             "is refused with a word on what is wrong. I left the page of the old profile as it is, because two other pages still lead to it. "
             "The pull request is ready to merge.",
             context={"tokens": None, "percent": None, "compacted": 171_000}, status=_status("Opus 5", "xhigh", 3.7, 70, added=12, removed=3, api_s=80),
             ask=_ask("prompt", suggestion="merge it")),
    _session("reading", "idle", 4200, agent="codex", project="notes", folder="notes", tmux="notes:0.0", prompts=3, tool_count=5, active_min=6, prompt="Read my notes on indexes.",
             reply="I have read them. What do you want to know?", context={"tokens": 24_000, "percent": None}, ask=_ask("prompt")),
    _session("numbering", "working", 12, agent="opencode", project="notes", folder="notes", background=True, prompts=2, tool_count=4, active_min=1,
             prompt="Number the headings.", reply="A program numbers them. I say when it is done."),
    _session("lost", "unknown", 9000, project="notes", folder="notes", branch=None, prompts=2, tool_count=2, active_min=2, prompt="Sort the list."),
    _session("letters", "ended", 45, project="notes", folder="notes", branch=None, prompts=6, tool_count=19, active_min=14, prompt="Thank you.", reply="You are welcome."),
]


def sessions() -> dict:
    """What live.live_sessions gives, with the made-up sessions."""
    return {"now": time.time(), "sessions": SESSIONS}


DAYS = [(f"2026-12-{day:02}", day * 7 % 11 + 1, day * 5 % 4) for day in range(1, 21)]  # day, sessions of the first agent, of the second
HEAT = [{"dow": dow, "hour": hour, "c": max(0, 12 - abs(hour - 14) * 2 - (dow in (0, 6)) * 7)} for dow in range(7) for hour in range(24)]
REASONS = [("The file was not found", 41, "accent"), ("Worked", 30, "green"), ("Failed", 18, "red"), ("Slow", 9, "yellow"), ("Another agent", 6, "blue"), ("Not known", 2, "muted")]
FUNNEL = [("Sessions recorded", 214), ("Sessions that produced lessons", 96), ("Sessions that looked memory up", 23)]
FIGURES = [("Sessions", "214", "19 of them today"), ("Prompts", "1,730", None), ("Cost", "$48.20", "150 of 214 sessions"), ("Tool failures", "3.1%", "of the known calls")]
FINDINGS = [("good", "The tests passed in all 12 sessions of this week."), ("warn", "3 sessions wait for you."), ("bad", "One tool fails in 18% of its calls."),
            ("plain", "Most work is done between 13:00 and 16:00.")]


def charts() -> dict:
    return {"days": DAYS, "heat": HEAT, "reasons": REASONS, "funnel": FUNNEL, "figures": FIGURES, "findings": FINDINGS}
