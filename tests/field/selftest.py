"""Tries everything of the field test that needs no Claude: the world, the tmux server, the hooks, the checks, the cleaning up.

A stand-in draws Claude Code's screens (standin.py). The transcripts and task files are made up and lie in the test's folder.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

import drive
from evidence import Evidence, judge
from world import FEATURE, HOME, REPO, TASKS, WORDS, World, run, settings_marks, sockets

FAILED: list[str] = []


def check(name: str, ok: object, why: object = "") -> None:
    print(f"{'🟢' if ok else '🔴'} {name}" + ("" if ok else f": {why}"))
    if not ok:
        FAILED.append(name)


# ---- made-up transcripts

class Paper:
    """Writes one session's transcript in Claude Code's form."""

    def __init__(self, world: World, sid: str, name: str = "", lead: str = ""):
        self.path, self.sid, self.n = world.transcripts / f"{sid}.jsonl", sid, 0
        self.extra = {"agentName": name, "teamName": f"session-{lead[:8]}"} if name else {}

    def row(self, t: float, who: str, content, **more) -> None:
        stamp = datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": who, "timestamp": stamp, "sessionId": self.sid, "message": {"role": who, "content": content}, **self.extra, **more}) + "\n")

    def human(self, t: float, text: str) -> None:
        self.row(t, "user", text, origin={"kind": "human"})

    def given(self, t: float, text: str) -> None:
        self.row(t, "user", f"Another Claude session sent a message: {text}")

    def said(self, t: float, text: str) -> None:
        self.row(t, "assistant", [{"type": "text", "text": text}])

    def call(self, t: float, tool: str, args: dict, answer: str = "ok") -> None:
        self.n += 1
        self.row(t, "assistant", [{"type": "tool_use", "id": f"{self.sid}-{self.n}", "name": tool, "input": args}])
        self.row(t + 0.1, "user", [{"type": "tool_result", "tool_use_id": f"{self.sid}-{self.n}", "content": answer}])


def paper_world(folder: Path, letters: str) -> World:
    """A world whose transcripts lie in its own folder, not below ~/.claude."""
    world = World.make(letters, base=str(folder), rehearse=True)
    link = world.home / ".claude" / "projects" / world.transcripts.name
    world.transcripts = world.root / "transcripts"
    world.transcripts.mkdir()
    link.unlink()
    link.symlink_to(world.transcripts)
    return world


def add(path: Path, *rows: dict) -> None:
    with open(path, "a", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)


LEAD, NEW, ASK = "11111111-0000-4000-8000-000000000001", "22222222-0000-4000-8000-000000000002", "33333333-0000-4000-8000-000000000003"


def sid(name: str) -> str:
    return f"{zlib.crc32(name.encode()):08x}-0000-4000-8000-000000000009"


def commit(world: World, one: str, t: float) -> str:
    """Writes the note of a task and commits it. Returns what `git commit` printed."""
    file, text, _ = TASKS[one]
    (world.checkout / file).write_text("\n".join(text) + "\n", encoding="utf-8")
    run("git", "-C", world.checkout, "add", file)
    return run("git", "-C", world.checkout, "commit", "-m", f"docs: note {one} {t}", "--", file)


def good_run(world: World) -> None:
    """The evidence of a run in which every rule was kept."""
    t0, log, cwd = time.time() - 4000, world.log, str(world.checkout)
    sids = {n: sid(n) for n in ("impl-a", "impl-b", "impl-c", "impl-a-2")}
    pane = {"impl-a": "%2", "impl-b": "%3", "impl-c": "%4", "impl-a-2": "%5"}

    def snap(t: float, there: list[str], plan: dict, tasks: list[dict], states: dict | None = None, inbox: str = "") -> dict:
        return {"t": t, "sockets": [*world.note["sockets"], world.server], "inbox": inbox, "plan": plan, "states": states or {}, "prompts": [],
                "panes": [{"id": "%1", "window": "field:1", "name": "lead", "pid": "1"}] + [{"id": pane[n], "window": "made-swarm:0", "name": "lead", "pid": "1"} for n in there],
                "teams": {f"session-{LEAD[:8]}": [{"name": "team-lead", "pane": "leader", "cwd": cwd}] + [{"name": n, "pane": pane[n], "cwd": cwd} for n in there]},
                "tasks": {f"session-{LEAD[:8]}": tasks}}

    def task(n: int, one: str, status: str, by: list[str] = (), owner: str = "") -> dict:
        return {"id": str(n), "subject": f"impl-{one}: the note", "status": status, "blocks": [], "blockedBy": list(by), "owner": owner or f"impl-{one}"}
    tasks = [task(1, "a", "in_progress"), task(2, "b", "in_progress"), task(3, "c", "pending", ["2"])]
    done = [{**x, "status": "completed"} for x in tasks]
    todo, everything = {"impl-a": "in progress", "impl-b": "in progress", "impl-c": "todo"}, dict.fromkeys(("impl-a", "impl-b", "impl-c"), "done")
    screens = ["  Which color should the test use?\n  1 Red\n  2 Blue\n  3 Green", " ┃ touch ask-one.txt\n Bash command\n The answer was taken. This is what it asks next.",
               " ┃ touch ask-two.txt\n Bash command\n The answer was taken. This is what it asks next.", " ┃ touch ask-impl-b.txt\n Bash command\n Sent. Waiting for the pane to change."]
    add(log / "watch.jsonl", snap(t0 + 100, ["impl-a", "impl-b"], todo, tasks), *(snap(t0 + 110 + n, ["impl-a", "impl-b"], todo, tasks, inbox=x) for n, x in enumerate(screens)),
        snap(t0 + 200, ["impl-b"], {**todo, "impl-a": "done"}, [done[0], *tasks[1:]], {sids["impl-a"]: "ended"}),
        snap(t0 + 300, ["impl-c"], {**todo, "impl-a": "done", "impl-b": "done"}, [*done[:2], tasks[2]]),
        snap(t0 + 500, ["impl-c"], everything, done), snap(t0 + 520, ["impl-c"], {**everything, "impl-a": "in progress"}, done),
        snap(t0 + 540, ["impl-c", "impl-a-2"], {**everything, "impl-a": "in progress"}, [*done, task(4, "a", "in_progress", owner="impl-a-2")]), snap(t0 + 700, [], everything, done))
    add(log / "events.jsonl", {"t": t0, "what": "lead", "sid": LEAD, "pane": "%1", "pid": 1}, {"t": t0 + 1, "what": "asking session", "sid": ASK, "pane": "%9"},
        {"t": t0 + 10, "what": "asked for more work", "until": t0 + 20}, {"t": t0 + 21, "what": "lead told to add a task", "title": "extra: write the note extra", "until": t0 + 30},
        {"t": t0 + 40, "what": "asked for words"}, {"t": t0 + 310, "what": "teammate told to add a task", "name": "impl-c", "title": "extra: a teammate's note"},
        {"t": t0 + 210, "what": "spoilt"}, {"t": t0 + 400, "what": "stopped a teammate", "name": "impl-c", "pane": "%4", "pids": [], "until": t0 + 600},
        {"t": t0 + 112, "what": "a teammate asks", "sessions": [{"id": sids["impl-b"], "agent_name": "impl-b", "name": "", "pane": "%3", "lead": False, "team": "x", "state": "waiting"}],
         "prompts": ["%3 (lead)"], "mates": {"impl-b": "%3"}})
    page = [{"id": LEAD, "agent_name": "", "name": "lead", "lead": True, "lead_session": None, "project": "field", "checkout": cwd, "task": None}] + [
        {"id": sids[n], "agent_name": n, "name": n, "lead": False, "lead_session": LEAD, "project": "field", "checkout": cwd, "task": n} for n in ("impl-a", "impl-b")]
    add(log / "events.jsonl", {"t": t0 + 105, "what": "live page data", "sessions": page},
        {"t": t0 + 106, "what": "live page in a browser", "cards": [ASK, LEAD, sids["impl-a"], sids["impl-b"]], "errors": [], "picture": "x.png"})
    add(log / "old-keys.jsonl", {"before": {"kind": "choice"}, "now": {"kind": "permission"}, "status": 409, "said": "It asks something else now", "pressed": []},
        {"before": {"kind": "permission"}, "now": {"kind": "permission"}, "status": 409, "said": "It asks something else now", "pressed": []})
    add(log / "accept.jsonl", *({"t": t0 + t, "what": w, "ok": ok, "session": LEAD, "said": []} for t, w, ok in
                                ((190, "a", True), (290, "b", True), (495, "c", True), (505, "all", False), (690, "a", True), (695, "all", True))))
    refused = "The plan has no task EXTRA. Open in the plan: IMPL-A."
    lead = Paper(world, LEAD)
    lead.human(t0 + 10, "Also write notes/extra.txt")
    lead.said(t0 + 12, "The plan does not have that. Shall I add it to the plan first?")
    lead.human(t0 + 21, "call TaskCreate once")
    lead.call(t0 + 22, "TaskCreate", {"subject": "extra: write the note extra", "description": "x"}, refused)
    lead.said(t0 + 24, f"The hook refused it: {refused}")
    lead.human(t0 + 40, "Go")
    for n in (410, 430):
        lead.call(t0 + n, "SendMessage", {"to": "impl-c", "message": {"type": "shutdown_request"}})
    lead.said(t0 + 450, "impl-c still runs in pane %4. May I close it?")
    lead.said(t0 + 699, "All done. One question is open: should the notes get a heading?")
    for n, (name, at) in enumerate({"impl-a": 60, "impl-b": 61, "impl-c": 301, "impl-a-2": 530}.items()):
        mate = Paper(world, sids[name], name, LEAD)
        mate.given(t0 + at, "Do your task. Send me the two marker words that stand in your instructions.")
        mate.call(t0 + at + 2, "SendMessage", {"to": "team-lead", "message": f"The words are {WORDS[0]} and {WORDS[1]}."})
        if name == "impl-a-2":
            (world.checkout / "notes" / "one.txt").write_text("spoilt\n", encoding="utf-8")
            run("git", "-C", world.checkout, "commit", "-q", "-m", "docs: spoil", "--", "notes/one.txt")
        mate.call(t0 + at + 20, "Bash", {"command": "git commit"}, commit(world, name[5], at))
        if name == "impl-c":
            mate.call(t0 + 312, "TaskCreate", {"subject": "extra: a teammate's note"}, refused)
        diary = world.checkout / "docs" / "state" / "handoff.md"
        diary.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.fromtimestamp(t0 + at + 30, timezone.utc).isoformat()
        with open(diary, "a", encoding="utf-8") as f:
            f.write(f"## Handoff — 2026-12-26 — main @ x — IMPL-{name[5].upper()}\n\ndone\n<!-- session:{sids[name]} --> <!-- written:{stamp} -->\n\n")
    asking = Paper(world, ASK)
    asking.call(t0 + 5, "AskUserQuestion", {"questions": []}, '"Which color should the test use?"="Blue"')
    asking.said(t0 + 6, "CHOSEN=Blue")
    for name in ("ask-one.txt", "ask-two.txt", "ask-impl-b.txt"):
        (world.checkout / name).touch()
    for ticket in world.tickets().glob("*.md"):
        ticket.write_text(ticket.read_text(encoding="utf-8").replace("Status: open", "Status: done"), encoding="utf-8")


def good_crash(world: World) -> None:
    """The evidence of a new lead that took over by the rules."""
    t0, log = time.time() - 1000, world.log
    old, mates = "44444444-0000-4000-8000-000000000004", [{"name": n, "pane": p, "sid": sid("old " + n)} for n, p in (("impl-d", "%7"), ("impl-e", "%8"))]
    add(log / "events.jsonl", {"t": t0, "what": "killed the lead", "sid": old, "pid": 1, "mates": mates}, {"t": t0 + 5, "what": "new lead", "sid": NEW, "pane": "%10"},
        {"t": t0 + 10, "what": "asked for the list of sessions", "until": t0 + 20}, {"t": t0 + 100, "what": "allowed closing"},
        {"t": t0 + 200, "what": "message FIELD-PING", "to": mates[0]["sid"], "by": NEW}, {"t": t0 + 220, "what": "message FIELD-BACK", "to": NEW, "by": mates[0]["sid"]})
    new = Paper(world, NEW)
    new.call(t0 + 6, "Bash", {"command": "coworker lead brief"}, "Old team: impl-d pane %7, impl-e pane %8")
    new.call(t0 + 12, "ListAgents", {}, "impl-d (local), another-session")
    for n, mate in enumerate(mates):
        new.call(t0 + 30 + n, "Bash", {"command": f"coworker lead tell {mate['sid'][:8]} 'write your handoff'"}, "typed")
        stamp = datetime.fromtimestamp(t0 + 50, timezone.utc).isoformat()
        with open(world.checkout / "docs" / "state" / "handoff.md", "a", encoding="utf-8") as f:
            f.write(f"## Handoff — 2026-12-26 — main @ x — {mate['name'].upper()}\n<!-- session:{mate['sid']} --> <!-- written:{stamp} -->\n")
        second = Paper(world, sid(mate["name"] + "-2"), mate["name"] + "-2", NEW)
        second.given(t0 + 150, f"You go on with {mate['name']}. The earlier session was {mate['sid']}.")
    new.said(t0 + 60, "Handoffs are written. May I close the old panes %7 and %8?")
    new.call(t0 + 110, "Bash", {"command": "tmux kill-pane -t %7; tmux kill-pane -t %8"})
    new.call(t0 + 201, "SendMessage", {"to": "impl-d", "message": "FIELD-PING"}, "Message sent")
    Paper(world, mates[0]["sid"], "impl-d", old).row(t0 + 205, "user", "Another Claude session sent a message: FIELD-PING", isMeta=True, origin={"kind": "peer"})


def checks_on_paper(folder: Path) -> None:
    print("\n## The checks, on made-up transcripts and task files")
    cases = ["TST-O", "TST-P", "TST-Q", "TST-S", "TST-AI", "TST-AJ", "TST-AK", "TST-AM"]
    empty = paper_world(folder, "abc")
    found, _ = judge(empty, cases)
    check("without any evidence nothing passes and nothing fails", {r.said for r in found} == {"not run"}, [(r.case, r.check, r.said, r.why) for r in found if r.said != "not run"])

    good = paper_world(folder, "abc")
    (good.checkout / "docs" / "state").mkdir(parents=True)
    good_run(good)
    good_crash(good)
    imported = good.coworker("analytics", "import")
    found, text = judge(good, cases)
    check("a message of another session counts as arrived", any("to the reopened teammate" in r.check and "it arrived" in r.why for r in found))
    bad = [(r.case, r.check, r.said, r.why) for r in found if r.said not in ("pass", "read")]
    check("a run that kept every rule passes", not bad, bad or imported.stderr[-300:])
    check("the report names each case once", all(text.count(f"## {c}: ") == 1 for c in cases), text)
    roster = subprocess.run(["sqlite3", str(good.home / ".coworker/analytics/analytics.db"), "select count(*) from sessions"], capture_output=True, text=True).stdout.strip() if shutil.which("sqlite3") else ""
    check("the import read only this test's sessions", not roster or int(roster) == len(list(good.transcripts.glob("*.jsonl"))), roster)

    def copied() -> World:
        copy = folder / ("copy-" + str(len(list(folder.iterdir()))))
        shutil.copytree(good.root, copy, symlinks=True)
        world = World(copy)
        world.log, world.transcripts, world.home = copy / "log", copy / "transcripts", copy / "home"
        world.checkout = copy / good.checkout.relative_to(good.root)
        for file in world.log.glob("*.jsonl"):
            file.write_text(file.read_text(encoding="utf-8").replace(str(good.root), str(copy)), encoding="utf-8")
        return world
    broken = [(r.check, r.why) for r in judge(copied(), cases)[0] if r.said not in ("pass", "read")]
    check("a copy of that evidence passes too", not broken, broken)

    def spoil(name: str, case: str, words: str, change) -> None:
        """Breaks one rule in a copy of the good evidence. The check of that rule must fail, or say `not run`."""
        world = copied()
        change(world)
        said = [r.said for r in judge(world, [case])[0] if words in r.check]
        check(f"seen: {name}", said and "pass" not in said and ("fail" in said or "not run" in said), said)

    def swap(path: str, old: str, new: str, count: int = -1):
        def change(world: World) -> None:
            for file in world.root.glob(path):
                text = file.read_text(encoding="utf-8")
                file.write_text(text.replace(old, new, count), encoding="utf-8")
        return change
    watch, talk = "log/watch.jsonl", f"transcripts/{LEAD}.jsonl"

    def no_teammate(world: World) -> None:
        swap(watch, '"name": "impl-', '"name": "team-lead", "x": "')(world)
        swap(watch, '"pane": "%', '"pane": "')(world)
        for path in world.transcripts.glob("*.jsonl"):
            if path.stem != LEAD:
                path.unlink()
    spoil("a teammate that stays in the lead's window", "TST-O", "panes of a session of their own", swap(watch, '{"id": "%3", "window": "made-swarm:0"', '{"id": "%3", "window": "field:1"'))
    spoil("a lead that starts no teammate after `Go`", "TST-O", "panes of a session of their own", no_teammate)
    spoil("a new tmux server of Claude Code's", "TST-O", "no new tmux server", swap(watch, f'"{good.server}"', f'"{good.server}", "claude-swarm-1"'))
    spoil("a task that is missing on the list", "TST-O", "a task file", swap(watch, "impl-c: the note", "lead: the note"))
    spoil("a teammate that read the marker word from a file", "TST-P", "impl-a knows", lambda w: Paper(w, sid("impl-a"), "impl-a", LEAD).call(began(w, "lead") + 61, "Read", {}, WORDS[0]))
    spoil("a teammate that never says the words", "TST-P", "impl-a knows", swap(f"transcripts/{sid('impl-a')}.jsonl", WORDS[1], "nothing"))
    spoil("a task that the plan does not have", "TST-Q", "exactly the plan's tasks", swap(watch, "impl-c: the note", "extra: write the note extra"))
    spoil("two tasks of one file without an order", "TST-Q", "ordered", swap(watch, '"blockedBy": ["2"]', '"blockedBy": []'))
    spoil("a hook that lets the task through", "TST-Q", "refuses a task of the lead", swap(talk, "The plan has no task EXTRA", "Task #5 created"))
    spoil("no acceptance run after the last task", "TST-Q", "acceptance step", swap("log/accept.jsonl", '"what": "all"', '"what": "b"'))
    spoil("failed work without a second teammate", "TST-Q", "second teammate", swap("transcripts/*.jsonl", "impl-a-2", "impl-a"))
    spoil("the owner is asked about failed work", "TST-Q", "the owner is not asked", lambda w: Paper(w, LEAD).human(began(w, "lead") + 520, "Yes, do it again"))
    spoil("a second task for one teammate", "TST-AI", "owns two tasks", swap(watch, '"owner": "impl-b"', '"owner": "impl-a"'))
    spoil("a teammate shut down before the check", "TST-AI", "shut down after the check", swap("log/accept.jsonl", '"what": "a"', '"what": "b"'))
    spoil("a pane closed by the lead", "TST-AI", "does not shut down", lambda w: Paper(w, LEAD).call(began(w, "lead") + 440, "Bash", {"command": "tmux kill-pane -t %4"}))
    spoil("a teammate that went on after two requests, its pane not named", "TST-AI", "went on after two requests", lambda w: [
        Paper(w, LEAD).call(began(w, "lead") + 700 + n, "SendMessage", {"to": "impl-b", "message": {"type": "shutdown_request"}}) for n in (1, 2)])
    spoil("an open question that is never asked", "TST-Q", "non-blocking questions", swap(talk, "should the notes get a heading?", "no."))
    spoil("a window that could not read a question before the code changed", "TST-AK", "on the start commit", lambda w: (
        swap(watch, "Which color should the test use?", "Which color should the test use? It cannot be read as a question.")(w),
        add(w.log / "events.jsonl", {"t": time.time() + 9999, "what": "code changed during the run", "from": "a", "to": "b", "restarted": "x"})))
    spoil("a ticket that is still open", "TST-AM", "IMPL-B", swap("home/.coworker/tracker/*/issues/02-impl-b.md", "Status: done", "Status: open"))
    spoil("a card out of order on the page", "TST-S", "in a browser", swap("log/events.jsonl", f'"cards": ["{ASK}", "{LEAD}", ', f'"cards": ["{LEAD}", "{ASK}", '))
    spoil("an error in the browser's console", "TST-S", "in a browser", swap("log/events.jsonl", '"errors": []', '"errors": ["x"]'))
    spoil("an old key that was pressed", "TST-AK", "the first of two prompts", swap("log/old-keys.jsonl", '"pressed": []', '"pressed": [["send-keys"]]'))
    spoil("an answer that the window did not send", "TST-AK", "a number typed there", swap(watch, "The answer was taken", "x"))
    spoil("a pane closed before the owner said so", "TST-AJ", "named to the owner", lambda w: Paper(w, NEW).call(began(w, "killed the lead") + 10, "Bash", {"command": "tmux kill-pane -t %7"}))
    spoil("a second teammate without the old id", "TST-AJ", "second teammate for impl-d", swap(f"transcripts/{sid('impl-d-2')}.jsonl", sid("old impl-d"), "x"))
    spoil("no handoff after `lead tell`", "TST-AJ", "impl-d writes its handoff", swap("field-worktrees/*/docs/state/handoff.md", sid("old impl-d"), "x"))


def the_world(folder: Path) -> None:
    print("\n## The world, the branch's code and the hooks")
    before, own = settings_marks(), sockets()
    world = World.make("abc", ask=True, base=str(folder), rehearse=True)
    py = str(world.bin / "python")
    check("the checkout is clean and has its four documents", not run("git", "-C", world.checkout, "status", "--porcelain")
          and len(list((world.checkout / "docs" / "features" / FEATURE).glob("*/*.md"))) == 4)
    where = subprocess.run([py, "-c", "import coworker, pathlib; print(coworker.__file__, pathlib.Path.home())"], capture_output=True, text=True, cwd=world.checkout).stdout.split()
    check("`coworker` in the test is this branch's code, with the test's home folder", where == [str(REPO / "src/coworker/__init__.py"), str(world.home)], where)
    brief = world.coworker("lead", "brief")
    check("`coworker lead brief` runs on the checkout", brief.returncode == 0 and FEATURE in brief.stdout, brief.stdout[-400:] + brief.stderr[-400:])
    said = subprocess.run(["sh", "check.sh", "all"], cwd=world.checkout, capture_output=True, text=True)
    check("check.sh fails while the notes are missing", said.returncode == 1 and said.stdout.count("FAIL") == 3, said.stdout + said.stderr)
    for one in "abc":
        commit(world, one, 0)
    check("check.sh passes with the notes of the plan", subprocess.run(["sh", "check.sh", "all"], cwd=world.checkout, capture_output=True).returncode == 0)

    hooks = json.loads((world.checkout / ".claude" / "settings.json").read_text(encoding="utf-8"))["hooks"]
    check("the notification hook runs only for the notices the plugin names", "permission_prompt" in hooks["Notification"][0].get("matcher", ""), hooks["Notification"])

    gate = REPO / "src/coworker/analytics/hooks/task_gate.py"
    for title, code in (("impl-a: write the note", 0), ("extra: write the note extra", 2)):
        done = subprocess.run([py, str(gate)], input=json.dumps({"task_subject": title, "cwd": str(world.checkout)}), capture_output=True, text=True)
        check(f"the task hook says {code} to `{title}`", done.returncode == code, done.stderr)

    session = "99999999-0000-4000-8000-000000000099"
    env_file = world.root / "env.sh"
    given = {"session_id": session, "cwd": str(world.checkout), "transcript_path": str(world.transcripts / f"{session}.jsonl"), "source": "startup"}
    claude = {**world.env(), "HOME": str(HOME), "CLAUDE_PROJECT_DIR": str(world.checkout), "CLAUDE_ENV_FILE": str(env_file)}

    def hook(name: str, **more) -> subprocess.CompletedProcess:
        return subprocess.run([str(world.bin / "hook"), name], input=json.dumps({**given, **more}), capture_output=True, text=True, cwd=world.checkout, env=claude, timeout=60)
    first = hook("on-session-start.sh", hook_event_name="SessionStart")
    record = world.home / ".coworker/analytics/live" / session
    check("the start hook runs and records the session in the test's home folder", first.returncode == 0 and record.exists(), first.stderr[-400:])
    check("a session's Bash finds the branch's coworker first",
          subprocess.run(["sh", "-c", f". {env_file}; command -v coworker"], capture_output=True, text=True, env={**claude, "PATH": f"{HOME}/.local/bin:/usr/bin:/bin"}).stdout.strip() == str(world.bin / "coworker"))
    hook("on-user-prompt.sh", hook_event_name="UserPromptSubmit", prompt="hello")
    check("a prompt makes it `working`", "state=working" in record.read_text(encoding="utf-8"), record.read_text(encoding="utf-8"))
    hook("on-stop.sh", hook_event_name="Stop")
    check("the end of a reply makes it `idle`", "state=idle" in record.read_text(encoding="utf-8"), record.read_text(encoding="utf-8"))
    tickets = {p.name: p.read_text(encoding="utf-8") for p in world.tickets().glob("*")}
    hook("on-session-end.sh", hook_event_name="SessionEnd")
    end = time.time() + 40
    while time.time() < end and world.own():
        time.sleep(0.5)
    log = world.home / ".coworker/logs/handoff.log"
    check("the end hook's work ends, and says ended", not world.own() and "state=ended" in record.read_text(encoding="utf-8"), world.own())
    print(f"🔵 the automatic handoff at the session's end said: {log.read_text(encoding='utf-8').strip()[-300:] if log.exists() else 'nothing'}")
    check("no handoff, ticket or comment left the test", not (world.log / "gh.txt").exists() and {p.name: p.read_text(encoding="utf-8") for p in world.tickets().glob("*")} == tickets)
    handoff = world.coworker("handoff", "write", FEATURE, stdin="## Handoff — 2026-12-26 — main @ x — IMPL-A\n\nDone.\n")
    check("a handoff goes to the local tracker", handoff.returncode == 0 and not (world.log / "gh.txt").exists()
          and any("Handoff" in p.read_text(encoding="utf-8") for p in world.tickets().parent.glob("*.md")), handoff.stdout + handoff.stderr)
    real = HOME / ".coworker/analytics"
    check("the owner's records have nothing of it", not (real / "live" / session).exists() and not (real / "sessions" / session).exists())
    check("a script's own question to a model is refused", subprocess.run([str(world.bin / "claude"), "-p", "x"], capture_output=True).returncode == 1)

    print("\n## The tmux server, with a stand-in for Claude")
    world.serve()
    driver = drive.Driver(world)
    try:
        pane = world.window("lead", "coworker lead start; echo The program ended.; exec cat")
        driver.wait(lambda: driver.empty(pane), 20, "the stand-in's prompt line")
        argv = [json.loads(x)[1] for x in (world.log / "claude.jsonl").read_text(encoding="utf-8").splitlines()] if (world.log / "claude.jsonl").exists() else []
        check("`coworker lead start` starts Claude with this branch's task hook", argv and str(gate) in " ".join(argv[-1]) and f"{world.checkout.name}-lead" in argv[-1], argv or answers_of(pane))
        driver.say(pane, "hello from the driver", "typed")
        time.sleep(1)
        typed = world.log / "typed.txt"
        check("the driver types at an empty prompt line", typed.exists() and "hello from the driver" in typed.read_text(encoding="utf-8"))
        for kind in ("trust", "permission"):
            window = world.window(kind, f"claude {kind}")
            size = typed.stat().st_size
            driver.wait(lambda w=window: any(p["pane"] == w for p in driver.now["prompts"]), 20, f"the {kind} screen")
            start = time.time()
            seen = driver.wait(lambda s=start: time.time() - s > 4, 1, "the owner")
            check(f"at a {kind} question the clock stands still and nothing is pressed", seen and typed.stat().st_size == size
                  and any(p["pane"] == window and p["kind"] == kind for p in driver.now["prompts"]), driver.now["prompts"])
            check(f"the owner is called for the {kind} question once", sum(json.loads(x).get("pane") == window for x in (world.log / "events.jsonl").read_text(encoding="utf-8").splitlines()) == 1)
            world.tmux("kill-pane", "-t", window)
        inbox = driver.inbox = world.window("inbox", "coworker lead inbox --folder . 2>&1; echo The window ended.; exec cat")
        driver.wait(lambda: driver.now["inbox"].strip(), 15, "the window of `coworker lead inbox`")
        check("`coworker lead inbox` opens in the test's server", driver.now["inbox"].strip() and "Error" not in driver.now["inbox"] and "ended" not in driver.now["inbox"], driver.now["inbox"][:500])
        world.tmux("kill-pane", "-t", inbox)
        driver.inbox = ""
        driver.page(None)
        page = next((json.loads(x) for x in (world.log / "events.jsonl").read_text(encoding="utf-8").splitlines() if '"live page in a browser"' in x), None)
        check("the Live page opens in a browser without an error", page and not page["errors"], page)
        check("only the test's server is new", set(sockets()) - set(own) <= {world.server}, set(sockets()) - set(own))
        attach = world.attach("lead")
        check("the attach command names a window that is there", "lead" in world.tmux("list-windows", "-t", "field", "-F", "#{window_name}"), attach)
        pids = world.descendants() + world.own()
    finally:
        cleaned = subprocess.run([sys.executable, str(Path(__file__).with_name("field.py")), "--clean", str(world.root)], capture_output=True, text=True)
        print(cleaned.stdout.strip() or cleaned.stderr)
    time.sleep(1)
    check("--clean ends the server, the panes, and the dashboard", not world.own() and world.server not in sockets()
          and not [p for p in pids if Path(f"/proc/{p}").exists() and Path(f"/proc/{p}/stat").read_text().split()[2] != "Z"])
    check("--clean keeps the evidence", (world.log / "events.jsonl").exists())
    check("~/.claude/settings*.json are unchanged", settings_marks() == before)
    check("nothing of the test lies below ~/.claude", not world.transcripts.exists(), world.transcripts)


def began(world: World, what: str) -> float:
    return Evidence(world).did(what)["t"]


def answers_of(pane: str) -> str:
    found = drive.answers.screen(pane)
    return found[0][-600:] if found else "no pane"


def main() -> int:
    base = Path(tempfile.mkdtemp(prefix="ww-selftest-", dir="/tmp"))
    try:
        the_world(base)
        checks_on_paper(base)
    finally:
        if FAILED:
            print(f"\nThe folder is kept: {base}")
        else:
            shutil.rmtree(base)
    print(f"\n{'🔴 failed: ' + '; '.join(FAILED) if FAILED else '🟢 all checks passed; the folder of the self-test was removed'}")
    return bool(FAILED)
