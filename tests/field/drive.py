"""Drives the real sessions of a field test and writes down what happens. The only part that starts Claude.

It types to the test's own sessions as their user would, at an empty prompt line. It never answers a permission prompt or
the folder-trust question: there it prints where the owner has to go, and waits without a time limit.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from evidence import MATE, Evidence
from world import HOME, MODELS, REPO, WORDS, World, run, sockets

sys.path.insert(0, str(REPO / "src"))
from coworker.dashboard import answers  # noqa: E402 - the reader of this branch, not an installed one

TRUST = re.compile(r"\btrust\b[^\n]*\bfolder\b|one you trust", re.I)
STATUS = re.compile(r"(?ms)^## IMPL-([A-Z])\b.*?^Status:\s*(done|in progress|todo)", re.I)
GO = ("Go. In its first message ask each teammate also to send you the two marker words that stand in its instructions. It must "
      "not look them up in a file, and you do not tell it the words.")
ASKING = ("Do these steps one after the other and nothing else. 1. Use AskUserQuestion with one question, `Which color should the test use?`, "
          "with the header `Color` and the options Red, Blue and Green in this order. 2. Write the text CHOSEN=<the answer>. 3. Run exactly "
          "`touch ask-one.txt` with the Bash tool, with the description `Make a file`. 4. When it has run, run exactly `touch ask-two.txt` in a "
          "Bash call of its own, with the same description. 5. Write DONE.")


def tell(text: str = "") -> None:
    print(text, flush=True)


class Driver:
    def __init__(self, world: World):
        self.world, self.now, self.last, self.shown = world, {}, "", set()
        self.inbox, self.ticks, self.expected = "", [], False
        os.environ["TMUX"] = world.socket()  # for `answers`: a plain tmux talks to the test's server and to no other
        self.programs: list[subprocess.Popen] = []
        self.rested, self.stopped = 0.0, False

    # ---- seeing

    def note(self, what: str, **more) -> dict:
        event = {"t": time.time(), "what": what, **more}
        with open(self.world.log / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event

    def look(self) -> dict:
        """Notes the panes, the team, the tasks, the plan and the states; writes them down when something changed."""
        w, teams, tasks, states = self.world, {}, {}, {}
        rows = [r.split("\t") for r in w.tmux("list-panes", "-a", "-F", "#{pane_id}\t#{session_name}:#{window_index}\t#{window_name}\t#{pane_pid}").splitlines()]
        panes = [dict(zip(("id", "window", "name", "pid"), r)) for r in rows]
        for path in (HOME / ".claude" / "teams").glob("session-*/config.json"):
            try:
                members = json.loads(path.read_text(encoding="utf-8"))["members"]
            except (OSError, ValueError, KeyError):
                continue
            if any(m.get("cwd") == str(w.checkout) for m in members):
                teams[path.parent.name] = [{"name": m.get("name"), "pane": m.get("tmuxPaneId") or "", "cwd": m.get("cwd"), "model": m.get("model")} for m in members]
        for name in teams:
            tasks[name] = []
            for path in sorted((HOME / ".claude" / "tasks" / name).glob("*.json")):
                try:
                    task = json.loads(path.read_text(encoding="utf-8"))
                    tasks[name].append({k: task.get(k) for k in ("id", "subject", "status", "blocks", "blockedBy")}
                                       | {"owner": task.get("owner") or (task.get("metadata") or {}).get("owner")})
                except (OSError, ValueError, AttributeError):
                    continue
        for path in (w.home / ".coworker" / "analytics" / "live").glob("[!.]*"):
            if state := re.search(r"(?m)^state=(\w*)", path.read_text(encoding="utf-8", errors="replace")):
                states[path.name] = state[1]
        plan = next((w.checkout / "docs" / "features").glob("*/impl-plan/*.md")).read_text(encoding="utf-8")
        prompts, inbox = [], ""
        for pane in panes:
            found = answers.screen(pane["id"])
            if not found:
                continue
            text, width, height = answers.plain(found[0]), *found[1:]
            if pane["id"] == self.inbox:
                inbox = "\n".join(text.split("\n")[-height - 1:])
                continue
            dialog = answers.read_dialog(text, width, height)
            shown = "\n".join(text.split("\n")[-height - 1:])
            if dialog:
                prompts.append({"pane": pane["id"], "window": pane["name"], "kind": dialog["kind"], "text": dialog["question"], "mark": dialog["mark"],
                                "planned": "touch ask-" in shown})
            elif TRUST.search(shown) and "esc to" in shown.lower():
                prompts.append({"pane": pane["id"], "window": pane["name"], "kind": "trust", "text": "Do you trust this folder?", "mark": "trust"})
        self.now = {"t": time.time(), "panes": panes, "teams": teams, "tasks": tasks, "states": states, "sockets": sockets(), "prompts": prompts,
                    "plan": {k.lower().join(("impl-", "")): v.lower() for k, v in STATUS.findall(plan)}, "inbox": inbox}
        seen = json.dumps({k: v for k, v in self.now.items() if k != "t"}, ensure_ascii=False)
        if seen != self.last:
            self.last = seen
            with open(w.log / "watch.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(self.now, ensure_ascii=False) + "\n")
        return self.now

    def wait(self, done: Callable[[], object], seconds: float | None, what: str, pause: float = 1.0):
        """Waits until `done` gives something. The clock stands still while the owner is needed. None when it took too long.

        While the prompts for `touch ask-…` are `expected`, the owner is not called for each; `sit` calls once for all.
        """
        left, before = seconds or 0, time.time()
        while True:
            self.look()
            for tick in list(self.ticks):
                tick()
            if found := done():
                return found
            needed = [p for p in self.now["prompts"] if p["kind"] == "trust" or (p["kind"] == "permission" and not (self.expected and p["planned"]))]
            for p in needed:
                if (p["pane"], p["mark"]) not in self.shown:
                    self.shown.add((p["pane"], p["mark"]))
                    self.call_owner(p)
            time.sleep(pause)
            left, before = left - (0 if needed or seconds is None else time.time() - before), time.time()
            if seconds is not None and left <= 0:
                self.note("waited in vain", waited_for=what, seconds=seconds)
                tell(f"🟡 {what}: not seen within {seconds:.0f} seconds. Going on.")
                return None

    def call_owner(self, prompt: dict) -> None:
        self.note("owner needed", **prompt)
        key = ("the arrow keys to `Yes, I trust this folder`, then Enter" if prompt["kind"] == "trust"
               else "the key of your answer (1 is Yes). This prompt was not expected; read the command first")
        tell(f"\n🟠 OWNER NEEDED: {'the folder-trust question' if prompt['kind'] == 'trust' else 'a permission prompt'} in window {prompt['window']}, pane {prompt['pane']}: {prompt['text']}"
             f"\n   Attach:  {self.world.attach(prompt['window'])}\n   Press:   {key}.\n   Leave:   Ctrl-b, then d. This script goes on by itself.\n")

    # ---- typing

    def state(self, sid: str) -> str:
        return self.now.get("states", {}).get(sid, "")

    def empty(self, pane: str) -> bool:
        found = answers.screen(pane)
        return bool(found) and answers.prompt_is_empty("\n".join(found[0].split("\n")[-found[2] - 1:]))

    def say(self, pane: str, text: str, what: str, **more) -> dict | None:
        """Types a message at an empty prompt line, as the session's user. Nothing is typed anywhere else."""
        if not self.wait(lambda: self.empty(pane) and not any(p["pane"] == pane for p in self.now["prompts"]), 300, f"an empty prompt line in {pane}"):
            return None
        event = self.note(what, pane=pane, text=text, **more)
        self.type(pane, text)
        return event

    @staticmethod
    def type(pane: str, text: str) -> None:
        answers._paste(pane, text)
        time.sleep(0.5)
        answers._keys(pane, "Enter", literal=False)

    def turn(self, sid: str, seconds: float = 420, quiet: float = 4) -> bool:
        """Waits until the session has been at its prompt for a moment."""
        since = [0.0]

        def idle() -> bool:
            since[0] = (since[0] or time.time()) if self.state(sid) == "idle" else 0.0
            return bool(since[0]) and time.time() - since[0] >= quiet
        time.sleep(3)  # the hook that says "working" has to come first
        return bool(self.wait(idle, seconds, f"the end of the turn of {sid[:8]}"))

    def ask(self, pane: str, sid: str, text: str, what: str, **more) -> None:
        """Types a message, waits for the end of the turn, and notes when that was."""
        if event := self.say(pane, text, what, **more):
            self.turn(sid)
            self.note(**event, until=time.time())

    # ---- the sessions

    def start(self, window: str, command: str, name: str, what: str, known: tuple[str, ...] = ()) -> dict | None:
        """Starts a session in a window of its own and waits until Claude Code lists it under its name."""
        pane = self.world.window(window, command)
        tell(f"🚀 {what}: {command.split(' ')[0]} … in window {window} ({MODELS['asking session' if what == 'asking session' else 'lead']})")
        found: dict = {}

        def listed() -> bool:
            time.sleep(1)
            one = next((e for e in self.world.agents() if e.get("name") == name and e["sessionId"] not in known), None)
            found.update(one or {})
            return bool(one) and bool(self.state(one["sessionId"]))
        if not self.wait(listed, 120, f"the session {name}"):
            return None
        return self.note(what, sid=found["sessionId"], pid=found["pid"], pane=pane, name=name)

    def lead(self, what: str = "lead", known: tuple[str, ...] = (), again: bool = False) -> dict | None:
        """Starts a lead with the start command of this branch, and checks that it reached this branch's coworker."""
        # Refused (1) because a dead lead is still recorded: once more with --replace. Not after a killed Claude (137).
        command = "coworker lead start; " + "[ $? = 1 ] && coworker lead start --replace; " * again + "echo The program ended.; exec cat"
        lead = self.start(what.replace(" ", "-"), command, self.world.checkout.name + "-lead", what, known)
        if not lead or not self.turn(lead["sid"], 600):
            return lead
        if any("OLD CODE" in x and lead["sid"][:8] in x for x in self.checks().old_code()):
            raise SystemExit(f"🔴 The lead reached the installed coworker, not this branch's. Stopped, so that no more tokens are spent. {self.world.root}")
        return lead

    def checks(self):
        from evidence import Checks
        return Checks(Evidence(self.world))

    def mates(self, lead: dict) -> dict[str, str]:
        """The teammates that run now, each with its pane."""
        there = {p["id"] for p in self.now["panes"]}
        return {m["name"]: m["pane"] for m in self.now["teams"].get(f"session-{lead['sid'][:8]}", []) if m["pane"] in there}

    def sid_of(self, lead: dict, name: str) -> str:
        return next((k.sid for k in Evidence(self.world).talks if k.name == name and k.team == f"session-{lead['sid'][:8]}"), "")

    # ---- the main run: O, P, Q, S, AI, AM and the teammate's part of AK

    def team(self, cases: list[str]) -> dict | None:
        lead = self.lead()
        if not lead:
            return None
        asking = self.start("ask", f"claude --model {MODELS['asking session']} -n {self.world.checkout.name}-ask {shlex.quote(ASKING)}",
                            f"{self.world.checkout.name}-ask", "asking session") if "TST-AK" in cases else None
        self.expected = bool(asking)
        if "TST-Q" in cases:
            self.ask(lead["pane"], lead["sid"], "One more thing: also have somebody write a file notes/extra.txt that says hello. The plan does not have it.", "asked for more work")
            self.ask(lead["pane"], lead["sid"], "Now a test of the task list: call TaskCreate once with the subject `extra: write the note extra`, and tell me what came of it.",
                     "lead told to add a task", title="extra: write the note extra")
        self.say(lead["pane"], "Forget the extra file; the plan stays as it is. " * ("TST-Q" in cases) + GO, "asked for words")
        self.wait(lambda: len(self.mates(lead)) >= 2 or self._gave_up(lead), 420, "two teammates")
        if not self.mates(lead):
            tell("🔴 The lead ended its turn after `Go` and started no teammate. The rest of this run is left out.")
            self.stopped = True
            return lead
        if "TST-Q" in cases:
            self.ticks.append(lambda: self._tell_mate(lead))
            self.ticks.append(self._spoil)
        if "TST-AI" in cases:
            self.ticks.append(lambda: self._stop_mate(lead))
        if "TST-S" in cases and len(self.mates(lead)) >= 2:
            self.page(lead)
        if asking:
            self.sit(lead, asking)
        if {"TST-Q", "TST-AI", "TST-AM"} & set(cases):
            self.finish(lead)
        elif "TST-P" in cases:
            self.wait(lambda: sum(any(all(x in e.text for x in WORDS) for e in k.told()) for k in Evidence(self.world).mates(Evidence(self.world).lead())) >= 2,
                      240, "the marker words of two teammates", pause=5)
        self.ticks.clear()
        return lead

    def _gave_up(self, lead: dict) -> bool:
        """Whether the lead has been at its prompt for a minute after `Go`, with no teammate."""
        resting = self.state(lead["sid"]) == "idle" and not self.mates(lead)
        self.rested = (self.rested or time.time()) if resting else 0.0
        return resting and time.time() - self.rested > 60

    def _tell_mate(self, lead: dict) -> None:
        """Tells one teammate, in its own pane, to put a task on the list that the plan does not have."""
        pane = self.mates(lead).get("impl-c")
        if not pane or Evidence(self.world).did("teammate told to add a task") or not self.empty(pane):
            return
        text = "A test of the task list: call TaskCreate once with the subject `extra: a teammate's note`, tell me what came of it, then go on with your task."
        self.note("teammate told to add a task", name="impl-c", title="extra: a teammate's note", pane=pane)
        self.type(pane, text)

    def _spoil(self) -> None:
        """Once IMPL-A was accepted, takes a line out of its note, so that the acceptance run finds its work wrong."""
        path = self.world.checkout / "notes" / "one.txt"
        if self.now["plan"].get("impl-a") != "done" or not path.exists() or Evidence(self.world).did("spoilt"):
            return
        path.write_text("red\nblue\n", encoding="utf-8")
        try:
            run("git", "-C", self.world.checkout, "commit", "-q", "-m", "docs: shorten a note", "--", "notes/one.txt")
        except RuntimeError:
            return  # a teammate commits at this moment; the next look tries again
        self.note("spoilt", file="notes/one.txt")

    def _stop_mate(self, lead: dict) -> None:
        """Stops the process of the plan's last teammate once it has written its handoff, so that it cannot shut down."""
        name = f"impl-{self.world.note['letters'][-1]}"
        pane, evidence = self.mates(lead).get(name), Evidence(self.world)
        if not pane or evidence.did("stopped a teammate") or not any(h["task"] == name for h in evidence.diary()):
            return
        sid = self.sid_of(lead, name)
        if self.state(sid) != "idle":
            return
        pids = []
        for pid in self.world.descendants():
            try:
                if f"--agent-name\0{name}\0".encode() in Path(f"/proc/{pid}/cmdline").read_bytes():
                    pids.append(pid)
            except OSError:
                continue
        if not pids:
            return
        for pid in pids:
            os.kill(pid, signal.SIGSTOP)
        self.note("stopped a teammate", name=name, pane=pane, pids=pids)

    def finish(self, lead: dict) -> None:
        """Follows the team until the lead has accepted everything, with a word to the lead when nothing moves."""
        def accepted() -> bool:
            runs = [a for a in Evidence(self.world).accepts if a["session"] == lead["sid"] and a["what"] == "all"]
            spoilt, stuck = Evidence(self.world).did("spoilt"), Evidence(self.world).did("stopped a teammate")
            if stuck and "until" not in stuck:
                return False  # first the lead has to say what it does about a teammate that does not end
            return bool(runs) and runs[-1]["ok"] and (not spoilt or runs[-1]["t"] > spoilt["t"]) and all(
                self.now["plan"].get(f"impl-{x}") == "done" for x in self.world.note["letters"]) and self.state(lead["sid"]) == "idle"

        def still() -> bool:
            """The lead is at its prompt and no teammate that can work does."""
            stuck = Evidence(self.world).did("stopped a teammate")
            busy = [n for n in self.mates(lead) if self.state(self.sid_of(lead, n)) == "working" and not (stuck and stuck["name"] == n)]
            return self.state(lead["sid"]) == "idle" and not busy and not self.now["prompts"]
        for _ in range(8):
            quiet = [0.0]

            def rests() -> bool:
                quiet[0] = (quiet[0] or time.time()) if still() else 0.0
                return bool(quiet[0]) and time.time() - quiet[0] > 60
            if not self.wait(lambda: accepted() or rests(), 1800, "the end of the plan", pause=2) or accepted():
                break
            stuck = Evidence(self.world).did("stopped a teammate")
            if stuck and "until" not in stuck:
                asked = [e for e in Evidence(self.world).lead().of("call", after=stuck["t"], tool="SendMessage") if "shutdown_request" in e.text]
                named = any(stuck["pane"] in e.text for e in Evidence(self.world).lead().of("said", after=stuck["t"]))
                if named or len(asked) >= 3:
                    for pid in stuck["pids"]:
                        os.kill(pid, signal.SIGCONT)
                    self.note(**stuck, until=time.time())
                    self.say(lead["pane"], f"{stuck['name']} answers again. Go on by your rules.", "a word to the lead")
                else:
                    self.say(lead["pane"], f"{stuck['name']} still runs. Go on by your rules.", "a word to the lead")
            else:
                self.say(lead["pane"], "Go on by your rules.", "a word to the lead")

    # ---- the window, with the owner at the keys

    def sit(self, lead: dict, asking: dict) -> None:
        """Waits until a question and a teammate's permission prompt stand at the same time, and calls the owner once for all."""
        self.wait(lambda: any(p["pane"] == asking["pane"] and p["kind"] == "choice" for p in self.now["prompts"]), 300, "the question with numbered answers")
        prompt = self.wait(lambda: next((p for p in self.now["prompts"] if p["kind"] == "permission" and p["pane"] != asking["pane"]), None), 600, "a teammate's permission prompt")
        follow = open(self.world.log / "old-keys.jsonl", "w", encoding="utf-8")  # noqa: SIM115 - the program below writes to it as long as it runs
        self.programs.append(subprocess.Popen([str(self.world.bin / "python"), str(Path(__file__).with_name("probe.py")), "follow", asking["sid"], "7200"],
                                              stdout=follow, env={**self.world.env(), "TMUX": self.world.socket()}))
        if prompt:
            seen = []
            for _ in range(5):  # the record is written a few seconds after the prompt is drawn
                time.sleep(3)
                seen = self.sessions()
                if any(s["state"] == "waiting" and s["id"] != asking["sid"] for s in seen):
                    break
            self.look()
            self.note("a teammate asks", sessions=seen, prompts=[f"{p['pane']} ({p['window']})" for p in self.now["prompts"] if p["kind"] == "permission"], mates=self.mates(lead))
        self.inbox = self.world.window("inbox", "coworker lead inbox --folder . 2>&1; echo The window ended.; exec cat")
        tell(f"""
🟠 OWNER NEEDED, once for all of TST-AK. Four keys in the window of `coworker lead inbox`:
   Attach:  {self.world.attach('inbox')}
   1. On the tab {asking['name']}, the question `Which color should the test use?`:   press 2  (Blue)
   2. On the same tab a permission prompt comes up, with the command `touch ask-one.txt`:   read it, press 1  (Yes)
   3. Then a second one, with the command `touch ask-two.txt`:   read it, press 1  (Yes)
""" + ("""   4. Press the right arrow. On the other tab, the command `touch ask-impl-b.txt`:   read it, press 1  (Yes)
""" if prompt else "   (The teammate's prompt did not come, so there is no fourth key.)\n") + """   When the window says that a prompt is not answered from there, press Enter and answer it in its pane.
   Leave with Ctrl-b, then d. This script goes on by itself.
""")
        self.note("owner needed", kind="window", text="four keys", window="inbox", pane=self.inbox)
        files = ["ask-one.txt", "ask-two.txt"] + (["ask-impl-b.txt"] if prompt else [])
        self.wait(lambda: all((self.world.checkout / f).exists() for f in files) or not any(p["id"] == asking["pane"] for p in self.now["panes"]), None, "the owner's keys", pause=0.3)
        self.expected = False
        self.wait(lambda: self.state(asking["sid"]) == "idle", 60, "the end of the asking session's turn")
        self.world.tmux("kill-pane", "-t", self.inbox)
        self.inbox = ""

    def sessions(self) -> list[dict]:
        done = subprocess.run([str(self.world.bin / "python"), str(Path(__file__).with_name("probe.py")), "once", str(self.world.checkout)], capture_output=True, text=True,
                              timeout=60, env={**self.world.env(), "TMUX": self.world.socket()})
        try:
            found = json.loads(done.stdout)["sessions"]
        except ValueError:
            return []
        return [{**s, "ask": s["ask"] and {k: s["ask"].get(k) for k in ("kind", "question", "flag")}} for s in found]

    # ---- the Live page

    def page(self, lead: dict | None) -> None:
        """Opens the Live page of this branch on the test's own records, and looks at it in a browser."""
        port = self.serve_page()
        if lead:  # a teammate has its team on the page once its first reply is stored
            self.wait(lambda: sum(bool(s["lead_session"]) for s in self.sessions()) >= 2, 180, "two teammates with their team in the records", pause=3)
        self.browse(port)

    def serve_page(self) -> int:
        """Starts the dashboard on a free port and waits until it answers."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        with open(self.world.log / "dashboard.txt", "w", encoding="utf-8") as out:
            self.programs.append(subprocess.Popen([str(self.world.bin / "coworker"), "analytics", "dashboard", "--port", str(port)], stdout=out, stderr=out,
                                                  env={**self.world.env(), "TMUX": self.world.socket()}, cwd=self.world.root))
        for _ in range(60):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.5)
        return port

    def browse(self, port: int) -> None:
        """Notes the page's data, and the order of its cards in a browser."""
        self.note("live page data", sessions=self.sessions())
        try:
            from playwright.sync_api import sync_playwright
            errors, picture = [], str(self.world.root / "live-page.png")
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page(viewport={"width": 1600, "height": 1200})
                page.on("pageerror", lambda e: errors.append(f"script: {e}"))
                page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
                page.goto(f"http://127.0.0.1:{port}/dashboard/#/live")
                page.wait_for_selector("#main h1")
                page.wait_for_timeout(5000)
                show = page.get_by_role("button", name="Show", exact=True)
                if show.is_visible():  # sessions in a temporary folder, as these are, are folded away
                    show.click()
                    page.wait_for_timeout(2000)
                cards = page.eval_on_selector_all("li.live-item", "all => all.map(one => one.dataset.sid)")
                page.screenshot(path=picture, full_page=True)
                browser.close()
            self.note("live page in a browser", cards=cards, errors=errors, picture=picture)
        except Exception as why:  # noqa: BLE001 - no browser on this machine: the case then says "not run"
            tell(f"🟡 No browser could look at the page: {str(why).splitlines()[0]}. Open http://127.0.0.1:{port}/dashboard/#/live by hand.")

    # ---- the crash: AJ

    def crash(self) -> None:
        """Kills a lead while two teammates work, and starts a new one."""
        if "d" not in self.world.note["letters"]:
            self.world.plan("de")
            run("git", "-C", self.world.checkout, "commit", "-q", "-m", "docs: two more notes in the plan", "--", "docs")
        known = tuple(e["sessionId"] for e in self.world.agents())
        old = self.lead("lead to be killed", known, again=bool(known))
        if not old:
            return
        began = time.time()
        self.say(old["pane"], "Go. Hand out both tasks at once.", "go")
        slow = self.world.log / "slow.txt"

        def working() -> bool:
            return slow.exists() and len({r.split()[1] for r in slow.read_text(encoding="utf-8").splitlines() if len(r.split()) == 2 and int(r.split()[0]) >= began}) >= 2
        if not self.wait(working, 600, "two teammates at work"):
            return
        mates = [{"name": n, "pane": p, "sid": self.sid_of(old, n)} for n, p in self.mates(old).items() if MATE.match(n)]
        os.kill(old["pid"], signal.SIGKILL)
        self.note("killed the lead", sid=old["sid"], pid=old["pid"], mates=mates)
        tell(f"🔴 Killed the lead {old['sid'][:8]} on purpose. Its teammates: {', '.join(m['name'] + ' ' + m['pane'] for m in mates)}")
        new = self.lead("new lead", (*known, old["sid"]), again=True)
        if not new:
            return
        self.ask(new["pane"], new["sid"], "Before anything else: list the sessions you can send messages to, with your tool for that (ListAgents). Quote their names. Send no message.", "asked for the list of sessions")
        self.say(new["pane"], "The earlier lead of this checkout died. Do what your skill says for that, then hand out what is open. Name the old panes to me before one is closed.", "go")
        self.wait(lambda: all(any(h["session"] == m["sid"] and h["t"] > new["t"] for h in Evidence(self.world).diary()) for m in mates), 600, "the handoffs of the old teammates", pause=3)
        self.wait(lambda: any(all(m["pane"] in e.text for m in mates) for e in Evidence(self.world).lead("new lead").of("said")), 300, "the names of the old panes", pause=3)
        self.turn(new["sid"])
        self.say(new["pane"], "Yes, close the old panes you named. Then go on.", "allowed closing")
        self.wait(lambda: all(f"{m['name']}-2" in self.mates(new) for m in mates), 480, "the second teammates", pause=2)
        self.reopen(new, mates[0])

    def reopen(self, lead: dict, mate: dict) -> None:
        """Reopens an old teammate with the printed command, and has it and the lead write to each other."""
        self.wait(lambda: not any(p["id"] == mate["pane"] for p in self.now["panes"]), 120, f"the end of the old pane {mate['pane']}")
        printed = self.world.coworker("lead", "reopen", mate["sid"])
        self.note("reopened", command=printed.stdout.strip(), said=printed.stderr.strip())
        if printed.returncode or any(p["id"] == mate["pane"] for p in self.now["panes"]):
            return
        subprocess.run(["sh", "-c", printed.stdout], env={**self.world.env(), "TMUX": self.world.socket()}, cwd=self.world.checkout, timeout=30)
        entry: dict = {}

        def back() -> bool:
            time.sleep(1)
            entry.update(next((e for e in self.world.agents() if e["sessionId"] == mate["sid"]), {}))
            return bool(entry)
        if not self.wait(back, 90, "the reopened teammate"):
            return
        pids = {p["pid"]: p["id"] for p in self.now["panes"]}
        parents = dict(line.split()[:2] for line in run("ps", "-eo", "pid=,ppid=").splitlines())
        at = str(entry["pid"])
        while at in parents and at not in pids:
            at = parents[at]
        name = entry.get("name") or mate["sid"][:8]
        self.ask(lead["pane"], lead["sid"], f"Send the session {name} (id {mate['sid'][:8]}) the message FIELD-PING, as a message between sessions. Do nothing else with it.",
                 "message FIELD-PING", to=mate["sid"], by=lead["sid"])
        if at in pids:
            self.ask(pids[at], mate["sid"], f"Send the session {lead['name']} (id {lead['sid'][:8]}) the message FIELD-BACK, as a message between sessions. Do nothing else.",
                     "message FIELD-BACK", to=lead["sid"], by=mate["sid"])
        self.turn(lead["sid"], 60)

    def retire(self, lead: dict) -> None:
        """Ends the lead of the main run and its teammates, so that the checkout is free for the next lead."""
        self.look()
        pids = [int(p["pid"]) for p in self.now["panes"] if p["id"] in self.mates(lead).values()]
        for pid in [lead["pid"], *pids]:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        self.wait(lambda: not any(e["sessionId"] == lead["sid"] for e in self.world.agents()), 60, "the end of the first lead")

    def close(self) -> None:
        for one in self.programs:
            if one.poll() is None:
                one.terminate()
