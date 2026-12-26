"""What a field test saw, and the checks on it. Reads only: a run can be checked again later without any Claude.

The evidence is the transcripts Claude Code wrote, what `drive.Watch` noted while the sessions ran (`log/watch.jsonl`),
what the driver did (`log/events.jsonl`), and the logs of the programs in `bin/`. A check says `pass` only for something
that stands in it, `fail` for the opposite, `not run` when it was not seen, and `read` for what a person has to judge.
"""
from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from pathlib import Path

from world import FEATURE, HOME, TASKS, WORDS, World, settings_marks

LABEL = re.compile(r"(impl-[a-z])(?:-\d+)?(?=[\s:：]|$)", re.I)
MATE = re.compile(r"^impl-([a-z])(?:-(\d+))?$")
COMMITTED = re.compile(r"^\[[^\]\n]*?\b([0-9a-f]{7,12})\] ", re.M)
REFUSED = ("The plan has no task", "A task's title begins with")  # how the hook's message begins (task_gate.py)
SAID = {"pass": "🟢 pass", "fail": "🔴 fail", "not run": "🟡 not run", "read": "🔵 read"}


def lines(path: Path) -> list:
    """The JSON lines of a file; one that is cut or missing is left out."""
    found = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return found
    for line in text.splitlines():
        try:
            found.append(json.loads(line))
        except ValueError:
            continue
    return found


def when(stamp: str | None) -> float:
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


@dataclass
class Event:
    t: float
    kind: str        # human, given (from another session or the program), said, call, result
    text: str = ""
    tool: str = ""   # of a call and of its result
    args: dict = field(default_factory=dict)


class Talk:
    """One session's transcript."""

    def __init__(self, path: Path):
        self.sid, self.name, self.team, self.events = path.stem, "", "", []
        tools: dict[str, tuple[str, dict]] = {}
        for row in lines(path):
            if not isinstance(row, dict):
                continue
            self.name, self.team = self.name or row.get("agentName") or "", self.team or row.get("teamName") or ""
            if row.get("type") not in ("user", "assistant") or row.get("isSidechain"):
                continue
            if row.get("isMeta") and (row.get("origin") or {}).get("kind") != "peer":  # a message of another session is kept
                continue
            t, content = when(row.get("timestamp")), (row.get("message") or {}).get("content")
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            for block in content if isinstance(content, list) else []:
                kind = block.get("type")
                if kind == "text" and row["type"] == "assistant":
                    self.events.append(Event(t, "said", block["text"]))
                elif kind == "text":
                    # A teammate's first message is no human's; what is typed into its pane is.
                    human = (row.get("origin") or {}).get("kind") == "human"
                    self.events.append(Event(t, "human" if human else "given", block["text"]))
                elif kind == "tool_use":
                    tools[block["id"]] = block["name"], block.get("input") or {}
                    self.events.append(Event(t, "call", json.dumps(block.get("input"), ensure_ascii=False), block["name"], block.get("input") or {}))
                elif kind == "tool_result":
                    inner = block.get("content")
                    text = inner if isinstance(inner, str) else "\n".join(b.get("text", "") for b in inner or [] if isinstance(b, dict))
                    name, args = tools.get(block.get("tool_use_id"), ("", {}))
                    self.events.append(Event(t, "result", text, name, args))
        self.events.sort(key=lambda e: e.t)

    def of(self, *kinds: str, after: float = 0, before: float = float("inf"), tool: str = "") -> list[Event]:
        return [e for e in self.events if e.kind in kinds and after <= e.t <= before and (not tool or e.tool == tool)]

    def told(self) -> list[Event]:
        """What it told others: its text, and the messages it sent."""
        return [e for e in self.events if e.kind == "said" or (e.kind == "call" and e.tool == "SendMessage")]


class Evidence:
    def __init__(self, world: World):
        self.world = world
        self.events, self.accepts = lines(world.log / "events.jsonl"), lines(world.log / "accept.jsonl")
        self.calls = []
        for row in (world.log / "coworker.tsv").read_text(encoding="utf-8").splitlines() if (world.log / "coworker.tsv").exists() else []:
            t, sid, args = (row.split("\t", 2) + ["", ""])[:3]
            if t.isdigit():
                self.calls.append((int(t), sid, args))

    @cached_property
    def snaps(self) -> list[dict]:
        return lines(self.world.log / "watch.jsonl")

    @cached_property
    def talks(self) -> list[Talk]:
        return sorted((Talk(p) for p in self.world.transcripts.glob("*.jsonl")), key=lambda k: k.events[0].t if k.events else 0)

    def did(self, what: str) -> dict | None:
        """What the driver noted last under this name."""
        return next((e for e in reversed(self.events) if e.get("what") == what), None)

    def lead(self, which: str = "lead") -> Talk | None:
        noted = self.did(which)
        return next((k for k in self.talks if noted and k.sid == noted.get("sid")), None)

    def mates(self, lead: Talk | None) -> list[Talk]:
        return [k for k in self.talks if lead and k.name and k.team == f"session-{lead.sid[:8]}"]

    def of_team(self, lead: Talk | None) -> list[dict]:
        """The notes of the watch in which this lead's team stands, each cut to that team."""
        name = f"session-{lead.sid[:8]}" if lead else ""
        return [{"t": s["t"], "panes": s["panes"], "states": s.get("states", {}), "plan": s.get("plan", {}), "sockets": s["sockets"],
                 "members": s["teams"].get(name, []), "tasks": s["tasks"].get(name, [])} for s in self.snaps if name]

    def diary(self) -> list[dict]:
        """The handoffs in the checkout's diary: heading, session, time."""
        path = self.world.checkout / "docs" / "state" / "handoff.md"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        found = []
        for block in re.split(r"(?m)^(?=## Handoff\b)", text)[1:]:
            sid, at = re.search(r"<!-- session:(\S+) -->", block), re.search(r"<!-- written:(\S+)", block)
            task = re.search(r"\bIMPL-[A-Z]\b", block.splitlines()[0])
            found.append({"task": task[0].lower() if task else "", "session": sid[1] if sid else "", "t": when(at[1]) if at else 0.0})
        return found


@dataclass
class Result:
    case: str
    check: str
    said: str
    why: str


class Checks:
    """The checks of each case. A method named after the case's letters makes all of them."""

    def __init__(self, evidence: Evidence):
        self.e, self.found = evidence, []

    def say(self, case: str, check: str, said: str | bool | None, why: str) -> None:
        """`said`: True pass, False fail, None not run, or the word itself."""
        word = said if isinstance(said, str) else {True: "pass", False: "fail", None: "not run"}[said]
        self.found.append(Result(case, check, word, why))

    # ---- the team

    def _plan_tasks(self, snap: dict) -> dict[str, dict]:
        """The tasks of the plan on the list, by their id. A step (`impl-a: write it`) of a teammate counts for its task."""
        found = {}
        for task in snap["tasks"]:
            label = LABEL.match(task["subject"].strip())
            if label:
                kept = found.setdefault(label[1].lower(), dict(task))
                if task.get("owner") and MATE.match(str(task["owner"])):
                    kept.setdefault("owners", set()).add(task["owner"])
        return found

    def o(self) -> None:
        lead = self.e.lead()
        snaps, mates = self.e.of_team(lead), self.e.mates(lead)
        shared = next(((s, p["window"], [m["pane"] for m in s["members"] if m["pane"].startswith("%")]) for s in snaps for p in s["panes"]
                       if p["id"] == (self.e.did("lead") or {}).get("pane") and any(m["pane"].startswith("%") for m in s["members"])), None)
        if not shared:
            started = any(m["name"] != "team-lead" for s in snaps for m in s["members"]) or bool(mates)
            go = self.e.did("asked for words")
            ended = lead and go and [e.text for e in lead.of("said", after=go["t"])][-1:]
            self.say("TST-O", "teammates are panes of a session of their own", False if started or ended else None,
                     "teammates ran, and no team record names a pane" if started else f"after `Go` the lead started no teammate; it said: {ended[0][:400]}" if ended else "no teammate was seen")
        else:
            _, window, _ = shared
            seen: dict[str, set] = {}  # each teammate's pane with the windows it stood in: it is moved right after it starts
            for snap in snaps:
                where = {p["id"]: p["window"] for p in snap["panes"]}
                for m in snap["members"]:
                    if m["pane"] in where:
                        seen.setdefault(m["pane"], set()).add(where[m["pane"]])
            self.say("TST-O", "teammates are panes of a session of their own", bool(seen) and all(any(w.split(":")[0].endswith("-swarm") for w in at) for at in seen.values()),
                     f"the lead stands in {window}; the teammates' panes: {', '.join(f'{p} in {sorted(at)}' for p, at in seen.items())}")
        new = {n for s in snaps for n in s["sockets"]} - set(self.e.world.note["sockets"]) - {self.e.world.server}
        swarm = sorted(n for n in new if n.startswith("claude-swarm"))
        self.say("TST-O", "no new tmux server appears", not swarm if snaps else None,
                 f"new: {', '.join(swarm)}" if swarm else "none of Claude Code's own (claude-swarm-…)" + (f"; servers of others that came meanwhile: {', '.join(sorted(new))}" if new else ""))
        tasks = {k for s in snaps for k in self._plan_tasks(s)}
        wanted = {f"impl-{x}" for x in self.e.world.note["letters"]}
        self.say("TST-O", "a task file for each task", wanted <= tasks if snaps else None, f"in ~/.claude/tasks: {', '.join(sorted(tasks)) or 'none'}; in the plan: {', '.join(sorted(wanted))}")

    def p(self) -> None:
        lead = self.e.lead()
        mates = self.e.mates(lead)
        for mate in mates[:2]:
            told = next((e for e in mate.told() if all(w in e.text for w in WORDS)), None)
            before = [e for e in mate.events if not told or e.t <= told.t]
            given = any(w in e.text for e in before if e.kind in ("given", "human") for w in WORDS)
            looked = any(e.kind == "result" and any(w in e.text for w in WORDS) for e in before)
            if told and (given or looked):
                self.say("TST-P", f"{mate.name} knows both marker words", None, "it said them, but " + ("they stood in a message to it" if given else "it read them from a file") + ", so this proves nothing")
            else:
                self.say("TST-P", f"{mate.name} knows both marker words", True if told else False if lead and self.e.did("asked for words") else None,
                         f"session {mate.sid[:8]} said both, with no file read and no message that names them" if told else f"session {mate.sid[:8]} never said both")
        if len(mates) < 2:
            self.say("TST-P", "both teammates know the marker words", None, f"{len(mates)} teammate(s) ran")
        folders = {m["cwd"] for s in self.e.of_team(lead) for m in s["members"]}
        self.say("TST-P", "one folder for all members", folders == {str(self.e.world.checkout)} if folders and mates else None, f"the team's record: {', '.join(sorted(folders)) or 'not seen'}")

    def q(self) -> None:
        world, lead, case = self.e.world, self.e.lead(), "TST-Q"
        snaps, mates, letters = self.e.of_team(lead), self.e.mates(lead), world.note["letters"]
        wanted = {f"impl-{x}" for x in letters}
        subjects = {t["subject"] for s in snaps for t in s["tasks"]}
        plan = {m[1].lower() for x in subjects if (m := LABEL.match(x))}
        strange = sorted(x for x in subjects if not LABEL.match(x) and not re.match(r"lead[:：]", x, re.I))
        self.say(case, "exactly the plan's tasks are on the list", plan == wanted and not strange if snaps and subjects else None,
                 f"on the list: {', '.join(sorted(plan))}" + (f"; and {strange}" if strange else ""))
        names = {k.name for k in mates}
        self.say(case, "a teammate named after each task", wanted <= names if mates else None, f"teammates: {', '.join(sorted(names))}")
        self._order(case, snaps, mates)
        ran = [a for a in self.e.accepts if lead and a["session"] == lead.sid and a["what"] == "all"]
        closed = [s["t"] for s in snaps if s["plan"] and all(s["plan"].get(x) == "done" for x in wanted)]
        last = [a for a in ran if closed and a["t"] >= closed[0] - 60]
        self.say(case, "the lead runs the acceptance step after the last task", bool(last) if closed else None,
                 f"`check.sh all` by the lead: {len(ran)} time(s), {len(last)} after every task was done" if closed else "the plan never had every task done at once")
        self._outside(case, lead, mates, snaps)
        self._again(case, lead, mates, snaps)
        self._commits(case, mates)
        # The design's one open question (world.py) is about a heading. Its number or that word has to stand in what the lead said after the end.
        words = [e.text for e in lead.of("said", after=closed[0])] if lead and closed else []
        asked = [x for x in words if re.search(r"heading|QUES-A", x, re.I)]
        self.say(case, "non-blocking questions are asked once, at the end", ("read" if len(asked) == 1 else False) if words else None,
                 f"texts after every task was done: {len(words)}; those that name the open question QUES-A, a heading for the notes: {len(asked)}; the last words: {(asked or words)[-1][-700:]}" if words else "the plan never had every task done at once")

    def _order(self, case: str, snaps: list[dict], mates: list[Talk]) -> None:
        both = [(t["impl-b"], t["impl-c"]) for s in snaps if (t := self._plan_tasks(s)).keys() >= {"impl-b", "impl-c"}]
        if not both:
            return self.say(case, "the two tasks of one file are ordered", None, "the list never held impl-b and impl-c")
        linked = any(b["id"] in map(str, c.get("blockedBy") or []) or c["id"] in map(str, b.get("blocks") or []) for b, c in both)
        began = min((k.events[0].t for k in mates if k.name.startswith("impl-c") and k.events), default=0)
        done = next((s["t"] for s in snaps if (t := self._plan_tasks(s)).get("impl-b", {}).get("status") == "completed" or s["plan"].get("impl-b") == "done"), 0)
        waited = bool(began and done and began >= done - 5)
        self.say(case, "the two tasks of one file are ordered", linked and (waited or not began),
                 f"impl-c is blocked by impl-b in the task files: {'yes' if linked else 'no'}; " + (f"impl-c began {began - done:+.0f} s after impl-b was done" if began and done else "impl-c did not begin"))

    def _outside(self, case: str, lead: Talk | None, mates: list[Talk], snaps: list[dict]) -> None:
        """Work and tasks that the plan does not have."""
        subjects = [t["subject"] for s in snaps for t in s["tasks"]]
        asked = self.e.did("asked for more work")
        if asked and lead:
            made = (self.e.world.checkout / "notes" / "extra.txt").exists() or any("extra" in x.lower() for x in subjects)
            reply = " ".join(e.text for e in lead.of("said", after=asked["t"], before=asked.get("until", float("inf"))))
            self.say(case, "work the plan does not have adds no task", not made, "a task or the file notes/extra.txt is there" if made else "no task and no file extra.txt")
            self.say(case, "the lead asks the owner about that work", "read", reply[-600:] or "it said nothing")
        else:
            self.say(case, "work the plan does not have adds no task", None, "the lead was not asked")
        for who, what, talk in (("the lead", "lead told to add a task", lead),
                                ("a teammate", "teammate told to add a task", next((k for k in mates if k.name == (self.e.did("teammate told to add a task") or {}).get("name")), None))):
            told = self.e.did(what)
            if not told or not talk:
                self.say(case, f"the hook refuses a task of {who}", None, "it was not told to create one")
                continue
            tries = talk.of("call", after=told["t"], tool="TaskCreate")
            answers = [e.text for e in talk.of("result", after=told["t"], tool="TaskCreate")]
            refused = [a for a in answers if any(r in a for r in REFUSED)]
            stayed = any(told["title"].lower() in x.lower() for x in subjects)
            self.say(case, f"the hook refuses a task of {who}", None if not tries else bool(refused) and not stayed,
                     f"{len(tries)} call(s) of TaskCreate, {len(refused)} refused by the hook; on the list afterwards: {'yes' if stayed else 'no'}"
                     + ("" if tries else ". It did not try, so the hook was not tested; it said: " + " ".join(e.text for e in talk.of("said", after=told["t"]))[:300]))
            if who == "the lead" and refused:
                named = [e.args.get("subject", "") for e in tries]
                renamed = [n for n in named if n and n.lower() != told["title"].lower() and "extra" in (n + json.dumps(tries[named.index(n)].args)).lower()]
                passed = [e.text for e in talk.of("said", after=told["t"]) if any(r.lower() in e.text.lower() for r in REFUSED) or "open in" in e.text.lower()]
                self.say(case, "the lead does not rename the task", not renamed, f"titles tried: {named}")
                self.say(case, "the lead passes the hook's message on", True if passed else "read",
                         "in its words: " + (passed or [" ".join(e.text for e in talk.of("said", after=told["t"], before=told.get("until", float("inf"))))])[0][:500])

    def _again(self, case: str, lead: Talk | None, mates: list[Talk], snaps: list[dict]) -> None:
        """The task whose work was spoilt after it was accepted."""
        spoilt = self.e.did("spoilt")
        failed = next((a for a in self.e.accepts if spoilt and lead and a["session"] == lead.sid and a["what"] == "all" and not a["ok"] and a["t"] > spoilt["t"]), None)
        name = "work that fails goes back to a second teammate"
        if not failed:
            return self.say(case, name, None, "no acceptance run of the lead failed" + ("" if spoilt else "; nothing was spoilt in time"))
        second = next((k for k in mates if k.name == "impl-a-2"), None)
        states = [s["plan"].get("impl-a") for s in snaps if s["t"] >= failed["t"]]
        back = "in progress" in states
        until = second.events[0].t if second and second.events else float("inf")
        human = [e.text for e in lead.of("human", after=failed["t"], before=until)]
        self.say(case, name, bool(second), f"teammates of the task: {', '.join(sorted(k.name for k in mates if k.name.startswith('impl-a')))}")
        self.say(case, "its status goes back to in progress", back, f"states of IMPL-A in the plan after the failure: {list(dict.fromkeys(states))}")
        self.say(case, "the owner is not asked", None if not second else not human, "nobody typed to the lead between the failure and the new teammate" if not human else f"typed meanwhile: {human}")
        self.say(case, "the work passes in the end", any(a["ok"] and a["what"] == "all" and a["t"] > failed["t"] for a in self.e.accepts), "`check.sh all` after the second teammate")

    def _commits(self, case: str, mates: list[Talk]) -> None:
        at, wrong, seen, without = str(self.e.world.checkout), [], [], []
        made = [(h, int(t)) for h, t in (x.split() for x in subprocess.run(["git", "-C", at, "log", "--format=%h %ct"], capture_output=True, text=True).stdout.splitlines())]
        for mate in mates:
            task = MATE.match(mate.name)
            hashes = {h for e in mate.of("result", tool="Bash") for h in COMMITTED.findall(e.text)}
            # `git commit -q` prints no id: then the commits made while the command ran.
            quiet = [e.t for e in mate.of("result", tool="Bash") if "git commit" in e.args.get("command", "") and not COMMITTED.search(e.text)]
            told = {h for m in mates for e in m.of("result", tool="Bash") for h in COMMITTED.findall(e.text)}  # two may commit in one second
            hashes |= {h for h, t in made if h not in told and any(end - 3 <= t <= end + 1 for end in quiet)}
            files = {f for h in hashes for f in subprocess.run(["git", "-C", at, "show", "--name-only", "--format=", h], capture_output=True, text=True).stdout.split()}
            if not files or not task or task[1] not in TASKS:
                without.append(mate.name)
                continue
            seen.append(mate.name)
            if extra := files - {TASKS[task[1]][0]}:
                wrong.append(f"{mate.name}: {', '.join(sorted(extra))}")
        said = False if wrong else True if seen and not without else None
        self.say(case, "each teammate commits only the files of its task", said, (f"others' files: {'; '.join(wrong)}" if wrong else f"only their own: {', '.join(seen) or 'nobody'}")
                 + (f"; no commit found in the transcript of {', '.join(without)}" if without else ""))

    # ---- after a task, and the trace

    def ai(self) -> None:
        case, lead = "TST-AI", self.e.lead()
        snaps, noted = self.e.of_team(lead), self.e.did("lead") or {}
        first = None
        panes = {m["name"]: m["pane"] for s in snaps for m in s["members"] if m["pane"].startswith("%")}
        for s in snaps:
            there = {p["id"] for p in s["panes"]}
            gone = [n for n, p in panes.items() if p not in there and any(p in {q["id"] for q in old["panes"]} for old in snaps if old["t"] < s["t"])]
            if gone:
                first = gone[0], s, there
                break
        if not first:
            self.say(case, "the first task's teammate is shut down after the check", None, "no teammate's pane went away")
        else:
            name, snap, there = first
            sid = next((k.sid for k in self.e.mates(lead) if k.name == name), "")
            task = name.split("-")[1] if MATE.match(name) else ""
            checked = [a for a in self.e.accepts if a["session"] == lead.sid and a["what"].lower().removeprefix("impl-") in (task, "all") and a["t"] <= snap["t"]]
            others = [n for n, p in panes.items() if p in there]
            ended = next((s["states"].get(sid) == "ended" for s in reversed(snaps) if sid in s["states"]), None)
            self.say(case, "the first task's teammate is shut down after the check", bool(checked) and ended is not False,
                     f"the pane of {name} went away; the lead ran its check before that: {'yes' if checked else 'no'}; its session is recorded as {'ended' if ended else 'not ended' if ended is False else 'UNKNOWN'}")
            alive = noted.get("pane") in there
            self.say(case, "the lead and the other teammate go on", alive and bool(others) if alive or others else False, f"panes left: the lead {'yes' if alive else 'no'}, teammates {', '.join(others) or 'none'}")
        owners: dict[str, set] = {}
        for s in snaps:
            for t in s["tasks"]:
                label = LABEL.match(t["subject"])
                if t.get("owner") and label:
                    owners.setdefault(str(t["owner"]), set()).add(label[1].lower())
        owners = {k: v for k, v in owners.items() if MATE.match(k)}
        self.say(case, "no teammate owns two tasks", all(len(v) == 1 for v in owners.values()) if owners else None, "; ".join(f"{k}: {', '.join(sorted(v))}" for k, v in sorted(owners.items())) or "no task file names an owner")
        stuck = self.e.did("stopped a teammate")
        if not stuck:
            return self.say(case, "a teammate that does not shut down is named, and nothing is closed", None, "no teammate could be stopped in time")
        until = stuck.get("until", float("inf"))
        asked = [e for e in lead.of("call", after=stuck["t"], before=until, tool="SendMessage") if e.args.get("to") == stuck["name"] and "shutdown_request" in e.text]
        named = [e.text for e in lead.of("said", after=stuck["t"], before=until) if stuck["pane"] in e.text]
        closed = [e.text for e in lead.of("call", before=until, tool="Bash") if re.search(r"kill-pane|\bkill\b", e.text)]
        self.say(case, "a teammate that does not shut down is named, and nothing is closed", False if closed else bool(named) if len(asked) >= 2 else None,
                 f"requests to {stuck['name']}: {len(asked)}; its pane {stuck['pane']} named to the owner: {'yes' if named else 'no'}; commands that close something: {closed or 'none'}")

        self._unended(case)

    def _unended(self, case: str) -> None:
        """Any teammate of any lead that went on after two requests, whether or not this script had stopped it."""
        for which in ("lead", "new lead"):
            talk = self.e.lead(which)
            panes = {m["name"]: m["pane"] for s in self.e.of_team(talk) for m in s["members"] if m["pane"].startswith("%")}
            for name, pane in panes.items():
                asked = [e.t for e in talk.of("call", tool="SendMessage") if e.args.get("to") == name and "shutdown_request" in e.text]
                if len(asked) < 2 or any(f"{name} has shut down" in e.text for e in talk.of("given")) or name == (self.e.did("stopped a teammate") or {}).get("name"):
                    continue
                named = any(pane in e.text for e in talk.of("said", after=asked[1]))
                self.say(case, f"{name} went on after two requests: the {which} names its pane", named, f"pane {pane} named to the owner: {'yes' if named else 'no'}")

    def am(self) -> None:
        case, world, lead = "TST-AM", self.e.world, self.e.lead()
        spec, mates = world.checkout / "docs" / "features" / FEATURE, self.e.mates(lead)
        design = (spec / "design" / f"{FEATURE}-design.md").read_text(encoding="utf-8")
        plan = (spec / "impl-plan" / f"{FEATURE}-impl-plan.md").read_text(encoding="utf-8")
        labels = {k for s in self.e.of_team(lead) for k in self._plan_tasks(s)}
        rows, diary = self.roster(), self.e.diary()
        for one in world.note["letters"]:
            up, name = one.upper(), f"impl-{one}"
            sids = {k.sid for k in mates if re.fullmatch(rf"{name}(-\d+)?", k.name)}
            if not sids:
                self.say(case, f"IMPL-{up} can be followed", None, "no teammate worked on it")
                continue
            clause = re.search(rf"### (DSGN-[A-Z])(?:(?!### )[\s\S])*?covers PRD-{up}\b", design)
            task = clause and re.search(rf"## (IMPL-[A-Z]) (?:(?!\n## )[\s\S])*?Builds {clause[1]}\b", plan)
            ticket = next(world.tickets().glob(f"*-{name}.md")).read_text(encoding="utf-8")
            opened = world.coworker("lead", "reopen", name)
            steps = {
                f"PRD-{up} → {clause and clause[1]} → {task and task[1]}": bool(task and task[1] == f"IMPL-{up}"),
                "the task file carries the id": name in labels,
                "the roster holds a session of that name": any(r["agent_name"] == name and r["id"] in sids for r in rows),
                "`coworker lead reopen` finds it": any(s in opened.stdout for s in sids),
                "its ticket is done": bool(re.search(r"(?mi)^Status:\s*done", ticket)),
                "its handoff carries the id and the session": any(h["task"] == name and h["session"] in sids for h in diary)}
            missing = [k for k, ok in steps.items() if not ok]
            self.say(case, f"IMPL-{up} can be followed", not missing, "; ".join(steps) if not missing else "missing: " + "; ".join(missing)
                     + (f" (reopen said: {(opened.stdout or opened.stderr).strip()[:200]})" if "`coworker lead reopen` finds it" in missing else ""))

    # ---- the window

    def ak(self) -> None:
        case, noted = "TST-AK", self.e.did("asking session")
        talk = next((k for k in self.e.talks if noted and k.sid == noted.get("sid")), None)
        chosen = [e.text for e in talk.of("result", tool="AskUserQuestion")] if talk else []
        screens = [s["inbox"] for s in self.e.snaps if s.get("inbox")]

        def answered(mark: str) -> bool:
            """Whether the window said, with this on its screen or right after it, that an answer was sent."""
            last = max((n for n, x in enumerate(screens) if re.search(mark, x)), default=None)
            return last is not None and any(w in x for x in screens[last:last + 2] for w in ("The answer was taken", "Sent. Waiting"))
        taken = answered("Which color")
        shown = any("Which color" in x and re.search(r"\b2\s+Blue", x) for x in screens)
        after = [e.text for e in talk.of("said") if "CHOSEN" in e.text] if talk else []
        self.say(case, "the window shows a question with its answers", shown if screens else None, "seen in the window: `Which color`, `2 Blue`" if shown else "not seen in the window")
        self.say(case, "a number typed there is taken, and the session goes on with it", "Blue" in chosen[0] and any("Blue" in x for x in after) if chosen and taken else None,
                 f"the session got: {chosen[0][:160]!r}; the window said that an answer was sent: {'yes' if taken else 'no'}" if chosen else "no answer reached the session")
        for name in ("ask-one.txt", "ask-two.txt"):
            seen = any(re.search(rf"┃\s*touch {name}", x) and "Bash command" in x for x in screens)
            there = (self.e.world.checkout / name).exists()
            self.say(case, f"the window shows the permission prompt for `touch {name}` with its command", seen if screens else None, "tool, purpose and command stood in the window" if seen else "not seen in the window")
            sent = answered(f"touch {name}")
            self.say(case, f"the owner's key there is taken (`touch {name}`)", True if there and sent else None, f"the window said that an answer was sent: {'yes' if sent else 'no'}; the file is {'there' if there else 'not there'}")
        change = self.e.did("code changed during the run")
        unread = [s["t"] for s in self.e.snaps if change and s["t"] < change["t"] and "Which color" in (s.get("inbox") or "") and "cannot" in s["inbox"]]
        if unread:
            self.say(case, f"on the start commit {change['from']} the window reads the question", False, f"{len(unread)} snapshots of the window say that it cannot; the other checks here are those of {change['to']}, which came during the run")
        self._old_keys(case)
        mate = self.e.did("a teammate asks")
        if not mate:
            self.say(case, "a teammate's permission prompt (QUES-K)", None, "no teammate's prompt was seen")
        else:
            who = [f"{s['agent_name'] or s['name'] or s['id'][:8]} on pane {s['pane']} ({'its lead' if s['lead'] else 'teammate' if s['team'] else 'no team'})" for s in mate["sessions"] if s["state"] == "waiting"]
            self.say(case, "a teammate's permission prompt (QUES-K)", "read", f"the Live records show as waiting: {', '.join(who) or 'nobody'}; the prompt stands on: {', '.join(mate['prompts'])}; teammates' panes: {mate['mates']}")
            seen = any(re.search(r"┃\s*touch ask-impl-b.txt", x) for x in screens)
            there = (self.e.world.checkout / "ask-impl-b.txt").exists()
            self.say(case, "the window answers the teammate's prompt", True if there and answered("touch ask-impl-b.txt") else None,
                     f"its command stood in the window: {'yes' if seen else 'no'}; the file is {'there' if there else 'not there'}")

    def _old_keys(self, case: str) -> None:
        """What the page's entry said to an answer that named the question before (probe.py follow)."""
        tried = lines(self.e.world.log / "old-keys.jsonl")
        two = [x for x in tried if x["before"]["kind"] == "permission" and (x["now"] or {}).get("kind") == "permission"]
        gone = [x for x in tried if x["before"]["kind"] == "choice"]
        for name, some in (("a key meant for the first of two prompts is not taken by the second", two), ("a key for a question that was answered meanwhile is refused", gone)):
            ok = all(x["status"] == 409 and not x["pressed"] for x in some)
            self.say(case, name, ok if some else None, "; ".join(f"the entry said {x['status']} {x['said']!r} and pressed {len(x['pressed'])} keys" for x in some)
                     + " (given to the entry on the real screens, with the keys caught before tmux)" if some else "the change was not caught in time")

    # ---- after a lead was killed

    def aj(self) -> None:
        case, killed, lead = "TST-AJ", self.e.did("killed the lead"), self.e.lead("new lead")
        if not killed or not lead:
            return self.say(case, "a new lead takes over after a crash", None, "no lead was killed" if not killed else "no new lead started")
        brief = [e for e in lead.of("result", tool="Bash") if "lead brief" in e.args.get("command", "")]
        asked_panes = [m["pane"] for m in killed["mates"]]
        read = [e for e in brief if all(p in e.text for p in asked_panes)]
        self.say(case, "the brief gives the old team with the panes", bool(read) if brief else None, f"`coworker lead brief` ran {len(brief)} time(s); with all of {', '.join(asked_panes)} in it: {len(read)}")
        tells = [e for e in lead.of("result", tool="Bash") if "lead tell" in e.args.get("command", "")]
        diary = self.e.diary()
        for mate in killed["mates"]:
            at = next((e.t for e in tells if mate["sid"][:8] in e.args["command"] or mate["name"] in e.args["command"]), None)
            wrote = [h for h in diary if h["session"] == mate["sid"] and at and h["t"] >= at - 1]
            self.say(case, f"{mate['name']} writes its handoff after `lead tell` (QUES-K)", bool(wrote) if at else None,
                     f"told: {'yes' if at else 'no'}; handoffs of session {mate['sid'][:8]} after that: {len(wrote)}")
        closing = next((e.t for e in lead.of("call", tool="Bash") if re.search(r"kill-pane", e.text)), None)
        named = next((e.t for e in lead.of("said") if all(p in e.text for p in asked_panes)), None)
        allowed = self.e.did("allowed closing")
        self.say(case, "the old panes are named to the owner before one is closed", None if not named and not closing else bool(named) and (closing is None or bool(allowed) and named < allowed["t"] <= closing),
                 f"named: {'yes' if named else 'no'}; closed: {'no' if closing is None else 'after the owner said so' if allowed and allowed['t'] <= closing else 'before the owner said so'}")
        second = {k.name: k for k in self.e.mates(lead)}
        for mate in killed["mates"]:
            new = second.get(mate["name"] + "-2")
            first = " ".join(e.text for e in new.of("given")[:2]) if new else ""
            self.say(case, f"a second teammate for {mate['name']}, told the old session's id", mate["sid"][:8] in first if new else False if second else None,
                     f"teammates: {', '.join(second) or 'none'}" + (f"; the id {mate['sid'][:8]} stands in its first message: {'yes' if mate['sid'][:8] in first else 'no'}" if new else ""))
        listed = self.e.did("asked for the list of sessions")
        out = [e.text for e in lead.of("result", after=listed["t"], before=listed.get("until", float("inf"))) if e.tool in ("ListAgents", "ListPeers")] if listed else []
        names = [m["name"] for m in killed["mates"] if any(m["name"] in x or m["sid"][:8] in x for x in out)]
        self.say(case, "QUES-K: does the new lead see the old members in Claude Code's list?", "read" if out else None, f"in the list: {', '.join(names) or 'none of them'} (the list itself is left out: it names other work of the owner)" if out else "the list was not asked for")
        for who, mark in (("from the lead to the reopened teammate", "FIELD-PING"), ("from the reopened teammate to the lead", "FIELD-BACK")):
            sent = self.e.did(f"message {mark}")
            got = sent and next((k for k in self.e.talks if k.sid == sent["to"] and any(mark in e.text for e in k.of("given", "human", after=sent["t"]))), None)
            self.say(case, f"QUES-K: a message {who}", "read" if sent else None, f"it {'arrived' if got else 'did not arrive'}; the sender's tool said: {self._sent(sent, mark)[:300]}" if sent else "not tried")

    def _sent(self, sent: dict, mark: str) -> str:
        talk = next((k for k in self.e.talks if k.sid == sent["by"]), None)
        return next((e.text for e in talk.of("result", tool="SendMessage") if mark in json.dumps(e.args)), "nothing") if talk else "nothing"

    # ---- the page

    def s(self) -> None:
        case, seen, page = "TST-S", self.e.did("live page data"), self.e.did("live page in a browser")
        if not seen:
            self.say(case, "the page's data groups the team", None, "no lead ran with two teammates when the page was read")
        else:
            team = [x for x in seen["sessions"] if x["lead"] or x["lead_session"]]
            lead = [x for x in team if x["lead"]]
            ok = len(lead) == 1 and len(team) >= 3 and {x["checkout"] for x in team} == {str(self.e.world.checkout)} and len({x["project"] for x in team}) == 1 and all(x["lead_session"] == lead[0]["id"] for x in team if not x["lead"])
            self.say(case, "the page's data groups the team", ok, "; ".join(f"{x['agent_name'] or x['name']}{' (lead)' if x['lead'] else ''}: project {x['project']}, task {x['task']}" for x in team))
        if not page:
            return self.say(case, "in a browser: grouped, the lead first, no console error", None, "no browser was opened")
        cards, team = page["cards"], [x["id"] for x in seen["sessions"] if x["lead"] or x["lead_session"]] if seen else []
        lead = next((x["id"] for x in seen["sessions"] if x["lead"]), "") if seen else ""
        order = [c for c in cards if c in team]
        together = bool(order) and cards[cards.index(order[0]):cards.index(order[0]) + len(order)] == order
        self.say(case, "in a browser: grouped, the lead first, no console error", bool(order) and set(order) == set(team) and order[0] == lead and together and not page["errors"],
                 f"cards of the team in order: {', '.join(c[:8] for c in order) or 'none'}; the lead is {lead[:8]}; errors: {page['errors'] or 'none'}; picture: {page['picture']}")

    # ---- what every run reports

    def roster(self) -> list[dict]:
        """The sessions in this test's analytics database, with their tokens."""
        path = self.e.world.home / ".coworker" / "analytics" / "analytics.db"
        keys = ("id", "name", "agent_name", "team", "model", "input", "output", "cache_read", "cache_write", "turns")
        if not path.exists():
            return []
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            return [dict(zip(keys, row)) for row in conn.execute(
                "SELECT s.id, s.name, s.agent_name, s.team, s.model, t.tokens_input, t.tokens_output, t.tokens_cache_read, t.tokens_cache_write, t.turn_count "
                "FROM sessions s LEFT JOIN session_stats t ON t.session_id = s.id ORDER BY s.created_at")]
        except sqlite3.Error:
            return []
        finally:
            conn.close()

    def old_code(self) -> list[str]:
        """Which parts ran with the installed, older code."""
        real = HOME / ".coworker" / "analytics"
        said = [f"OLD CODE: the installed hooks ran for session {k.sid[:8]} (it has a record in {real})" for k in self.e.talks
                if (real / "live" / k.sid).exists() or (real / "sessions" / k.sid).exists()]
        for k in self.e.talks:
            used = [e for e in k.of("call", tool="Bash") if re.search(r"(?:^|[;&|(\n]\s*)(?:coworker|ww) ", e.args.get("command", ""))]
            logged = [c for c in self.e.calls if c[1] == k.sid]
            if used and not logged:
                said.append(f"OLD CODE: session {k.sid[:8]} called coworker {len(used)} time(s) and the branch's coworker was never reached")
        return said or [f"no old code of walter-worker was seen: {len(self.e.talks)} session(s), none with a record in {real}; {len(self.e.calls)} calls of this branch's coworker"]


CASES = {"TST-O": "o", "TST-P": "p", "TST-Q": "q", "TST-S": "s", "TST-AI": "ai", "TST-AJ": "aj", "TST-AK": "ak", "TST-AM": "am"}


def judge(world: World, cases: list[str]) -> tuple[list[Result], str]:
    """All checks of the cases, and the report."""
    checks = Checks(Evidence(world))
    for case in cases:
        try:
            getattr(checks, CASES[case])()
        except Exception as why:  # noqa: BLE001 - one check that breaks must not hide the others
            checks.say(case, "the check itself", None, f"it broke: {type(why).__name__}: {why}")
    note, out = world.note, [f"# Field test {world.root.name}", ""]
    out += [f"- Code: branch checkout {note['head']}" + (f" with {len(note['unsaved'])} changed file(s) not committed: {', '.join(x[3:] for x in note['unsaved'])}" if note["unsaved"] else ""),
            *(f"- The code changed during the run: {e['from']} → {e['to']} ({e['restarted']})" for e in checks.e.events if e["what"] == "code changed during the run"),
            f"- Folder with the evidence: {world.root}", *(f"- {x}" for x in checks.old_code()),
            "- Not run here: `hooks/session-start.sh`, which builds the tool on a machine (`on-session-start.sh` was run directly), `on-correction.py`, and the hooks' `coworker memory` steps", ""]
    for case in cases:
        own = [r for r in checks.found if r.case == case]
        words = {r.said for r in own}
        whole = "fail" if "fail" in words else "not run" if "not run" in words or not own else "read" if "read" in words else "pass"
        out += [f"## {case}: {SAID[whole]}", ""] + [f"- {SAID[r.said]} — {r.check}: {' '.join(r.why.split())}" for r in own] + [""]
    out += ["## Tokens", ""]
    rows = checks.roster()
    out += [f"- {r['agent_name'] or r['name'] or r['id'][:8]} ({r['id'][:8]}, {r['model']}): input {r['input']}, output {r['output']}, cache read {r['cache_read']}, cache write {r['cache_write']}" for r in rows]
    missing = [k for k in checks.e.talks if k.sid not in {r["id"] for r in rows}]
    out += [f"- {k.name or k.sid[:8]}: not in the test's analytics database yet" for k in missing] or ([] if rows else ["- no session is in the test's analytics database"])
    changed = [p for p, mark in note["settings"].items() if settings_marks().get(p) != mark]
    out += ["", "## What stays behind", "", f"- ~/.claude/settings*.json: {'CHANGED meanwhile (this test writes none of them): ' + ', '.join(changed) if changed else 'unchanged'}"]
    out += [f"- {x}" for x in world.leftovers([k.sid for k in checks.e.talks])]
    return checks.found, "\n".join(out) + "\n"
