"""How long the parts of walter-worker take, each client alone and all three at once. Run it from the repository root:

    python tests/compatibility/measure.py [--cold 5] [--rounds 15] [--json results.json]

It is a command and no test: the numbers depend on the machine and on what else runs there, so the load is printed with
them, and nothing here passes or fails on a time. The sessions, their hooks, the importer and the dashboard are those of
test_clients_together.py; no model, no network and nothing of your own home is touched.

cold   new homes each time, without a database and without compiled Python: one for the first session of each client, one
       for the dashboard and its first answers, one for the status line, as each of them would warm up the others.
       The files themselves can still be in the memory of the system, which only root can empty.
warm   one home in which every session has had a turn before. Two sessions of each client work without a pause for
       thought, which is more than people do. The dashboard and the status line are asked at least 30 times meanwhile;
       sessions that are done sooner leave the last of these questions to an idle machine.

What the client waits for is a hook; an import is late by the time from the start of the Stop hook until the reply is in
the database. A prompt is late on Live by the time from the start of its hook until the address that the page asks
answers with it; one that the next one overtook before it was seen is counted apart. Where playwright has a Chromium,
15 more turns of each session tell when a prompt stands on the card of the page, which asks every three seconds: there
all sessions are asked at once, at any moment between two of those questions, and wait until their prompts are drawn.
Hooks of OpenCode are those that it waits for; it waits for no event. Its plugin imports when a turn has ended, and turns
that end within IMPORT_GAP of the last import share the next one (after-turn.ts), so that wait is a part of the time until
the reply is in the database; the gap is printed for itself. What is missing is counted and is in no time.
"""
import argparse
import json
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

from clients import CLIENTS, FIXTURE, ROOT, missing, missing_browser, wait_for, world

GAP = int(re.search(r"^const IMPORT_GAP = ([\d_]+)", (ROOT / ".opencode/coworker-analytics/after-turn.ts").read_text(), re.M)[1]) / 1000
QUERIES = {"query: sessions": "/api/v2/sessions", "query: live": "/api/v2/sessions/live", "query: pulse": "/api/v2/pulse"}


def figures(values: list[float]) -> dict:
    """The nearest rank, as tests/compatibility/test_concurrency.py counts it."""
    values = sorted(values)
    return {"n": len(values), "p50": values[(len(values) - 1) // 2], "p95": values[(95 * len(values) - 1) // 100], "max": values[-1]}


def process(pid: int) -> tuple[float, float]:
    """The seconds of processor time and the MB of memory of a process. Without /proc, as on macOS, whole seconds."""
    used, memory = subprocess.run(["ps", "-o", "time=,rss=", "-p", str(pid)], capture_output=True, text=True, check=True).stdout.split()
    stat = Path(f"/proc/{pid}/stat")
    if stat.exists():
        seconds = sum(map(int, stat.read_text().rpartition(")")[2].split()[11:13])) / os.sysconf("SC_CLK_TCK")
    else:
        seconds = sum(float(part) * 60 ** n for n, part in enumerate(reversed(used.replace("-", ":").split(":"))))
    return seconds, int(memory) / 1024


def turn(one, number: int, until: str = "") -> None:
    """`until`: where the session waits when it has been asked."""
    one.prompt(f"prompt {number} of {one.name}")
    if until:
        one.meet(until)
    one.call(f"echo {number}-{one.name}")
    one.reply(f"Reply {number} of {one.name}.")


def took(one, name: str) -> list[tuple[float, float]]:
    """When each call of a hook of OpenCode's plugin was started, and its milliseconds."""
    rows = [line.split(" ") for line in one.lines(f"took: {name} ")]
    return [((float(end) - float(ms)) / 1000, float(ms)) for ms, end in rows]


def began(one, event: str) -> list[float]:
    """When the hook for the prompt or the reply of each turn was started, on this machine's clock."""
    if one.client == "opencode":
        return one.turns_ended() if event == "Stop" else [at for at, _ in took(one, "chat.message")]
    return [row["at"] - row["ms"] / 1000 for row in one.rows() if row.get("event") == event]


def late(one, event: str, number: int, seen: dict, text: str) -> list[float]:
    """The milliseconds from the hook of a turn until its text was seen, or nothing when one of the two is missing."""
    starts = began(one, event)
    # Another session's import can find a reply in OpenCode's database just before its turn is over.
    return [max(0.0, seen[text] - starts[number]) * 1000] if text in seen and number < len(starts) else []


def imported(here, samples: dict, used: dict, seen: dict, clients: tuple, numbers) -> None:
    for one in here.sessions:
        if one.client in clients:
            what = "import: OpenCode, turn end to database" if one.client == "opencode" else "import: Stop to database"
            for number in numbers:
                found = late(one, "Stop", number, seen, f"Reply {number} of {one.name}.")
                samples[what] += found
                used["replies missing before the last import"] += not found


class Watch(threading.Thread):
    """Looks at the database and at the Live page while the sessions work, and keeps when each text was seen first."""

    def __init__(self, here, look, pause: float):
        super().__init__(daemon=True)
        self.here, self.look, self.pause, self.seen, self.over = here, look, pause, {}, threading.Event()
        self.failed = None
        self.start()

    def run(self):
        try:
            while not self.over.is_set():
                self._again()
                time.sleep(self.pause)
        except Exception as error:  # noqa: BLE001 - told by `found`: what was seen after it would have a wrong time
            self.failed = error

    def _again(self):
        for text in self.look(self.here):
            self.seen.setdefault(text, time.time())

    def found(self) -> dict:
        if self.failed:
            raise self.failed
        self._again()
        return dict(self.seen)

    def wait(self, texts: set, seconds: float) -> None:
        """Until all of them are seen, or that long: one that does not come is counted by who asks for it."""
        end = time.monotonic() + seconds
        while not self.failed and not texts <= self.seen.keys() and time.monotonic() < end:
            time.sleep(0.05)

    def stop(self) -> dict:
        self.over.set()
        self.join()
        return self.found()


def stored(here) -> list[str]:
    if not here.query("SELECT 1 FROM sqlite_master WHERE name = 'messages'"):  # the first hook is making the database
        return []
    return [row[0] for row in here.query("SELECT content FROM messages WHERE type = 'assistant'")]


def shown(here) -> list[str]:
    return [card["prompt"] for card in here.cards().values() if card["prompt"]]


# Runs in the page: when each prompt stood on a card for the first time, looked at twenty times a second.
SEEN = """window.seen = {}; setInterval(() => {
    for (const at of document.querySelectorAll('.live-item [data-live=prompt]')) {
        const text = at.innerText.replace(/^you: /, '');
        if (text && at.checkVisibility()) window.seen[text] ??= Date.now();
    }
}, 50)"""


def status_line(here, one) -> float:
    """What the status line of Claude Code starts at every change."""
    about = {"session_id": one.sid, "session_name": one.name, "workspace": {"current_dir": str(one.folder)}, "cost": {"total_cost_usd": 1},
             "context_window": {"total_input_tokens": 42}, "model": {"display_name": "fixture"}}
    start = time.monotonic()
    here.run(here.ww / "bin/ww", "statusline", "draw", input=json.dumps(about), cwd=one.folder)
    return (time.monotonic() - start) * 1000


def asked(here, samples: dict) -> None:
    for name, path in QUERIES.items():
        start = time.monotonic()
        status, body = here.ask(path)
        assert status == 200, (path, body)
        samples[name].append((time.monotonic() - start) * 1000)


def hook_times(here, samples: dict, skip: int, rounds: int) -> None:
    """`skip`: how many turns belong to the warming up. Those after the next `rounds` were made for the page."""
    for one in here.sessions:
        if one.client == "opencode":
            for name in ("chat.message", "tool.execute.before", "tool.execute.after"):  # it does not wait for an event
                samples[f"hook: {name}"] += [ms for _, ms in took(one, name)[skip:skip + rounds]]
            continue
        times = defaultdict(list)
        for row in one.rows():
            if "event" in row:
                times[row["event"]].append(row["ms"])
        for event, values in times.items():
            once = event in ("SessionStart", "SessionEnd")
            samples[f"hook: {event}"] += values if once else values[skip:skip + rounds]


def finish(here, used: dict) -> None:
    """What is counted and not timed, when every session has ended."""
    here.done()
    here.import_all().wait()
    troubles = here.troubles()
    used["lock errors"] += sum("locked" in one for one in troubles)
    used["other errors"] += sum("locked" not in one for one in troubles) + ("Traceback" in (here.root / "log/dashboard").read_text() if here.dashboard else 0)
    used["hooks that failed"] += sum(len(one.faults()) for one in here.sessions)
    used["lost replies"] += len(Counter(text for one in here.sessions for who, text in one.said if who == "assistant") - Counter(stored(here)))
    for one in here.sessions:
        for row in one.rows():
            if row.get("done"):
                used["hooks cpu s"] += row["cpu"]
                used["largest hook MB"] = max(used["largest hook MB"], row["rss"] / (1024 if sys.platform == "linux" else 1024 ** 2))


def as_new(here) -> None:
    """Making the folders already ran a hook, which compiled some of the Python."""
    shutil.rmtree(here.root / "pycache", ignore_errors=True)
    assert not here.database.exists()


def cold(clients, samples: dict, used: dict) -> None:
    """Three homes, as each part would warm up the others: the sessions, the dashboard, the status line."""
    for part in ("sessions", "dashboard", "status line"):
        with world() as here:
            for client, folder in zip(clients, here.checkouts("same checkout", len(clients))):
                one = here.add(client, folder)
                if part == "sessions":
                    one.start()
                    turn(one, 0)
                    one.meet("worked")
                    one.end()
            as_new(here)
            if part == "dashboard":
                start = time.monotonic()
                here.serve()
                samples["dashboard: start"].append((time.monotonic() - start) * 1000)
                asked(here, samples)
            elif part == "status line":
                samples["status line"].append(status_line(here, here.sessions[0]))
            else:
                here.start()
                rows = Watch(here, stored, 0.01)
                here.meet("worked")
                rows.wait({f"Reply 0 of {one.name}." for one in here.sessions if one.client == "opencode"}, 30)
                imported(here, samples, used, rows.stop(), clients, [0])
                here.go("worked")
                finish(here, used)
                hook_times(here, samples, 0, 1)
                used["turns"] += len(here.sessions)


def warm(clients, rounds: int, samples: dict, used: dict) -> None:
    with world() as here:
        pages = not missing_browser()
        apart = range(rounds + 1, rounds + 16)
        for client, folder in zip(clients, here.checkouts("same checkout", len(clients))):
            one = here.add(client, folder)
            one.start()
            turn(one, 0)
            one.meet("warm")
            for number in range(1, rounds + 1):
                turn(one, number)
            one.meet("worked")
            for number in apart:
                turn(one, number, f"drawn-{number}" if pages else "")
                one.meet(f"done-{number}")
            one.end()
        here.serve()
        here.start()
        here.meet("warm")
        here.import_all().wait()
        asked(here, defaultdict(list))
        status_line(here, here.sessions[0])
        before = process(here.dashboard.pid)[0]
        start = time.monotonic()
        rows, cards = Watch(here, stored, 0.01), Watch(here, shown, 0.1)
        here.go("warm")
        for _ in range(max(30, rounds)):
            asked(here, samples)
            samples["status line"].append(status_line(here, here.sessions[0]))
        here.meet("worked")
        used["seconds"] += time.monotonic() - start
        imported(here, samples, used, rows.found(), ("claude-code", "codex"), range(1, rounds + 1))
        answered = cards.stop()
        seconds, memory = process(here.dashboard.pid)
        used["dashboard cpu s"] += seconds - before
        used["dashboard MB"] = max(used["dashboard MB"], memory)
        for one in here.sessions:
            for number in range(1, rounds + 1):
                found = late(one, "UserPromptSubmit", number, answered, f"prompt {number} of {one.name}")
                samples["display: prompt to Live API"] += found
                used["prompts overtaken by the next"] += not found
        with here.browser() if pages else nullcontext() as browser:
            if browser:
                browser("evaluate", SEEN)
            here.go("worked")
            for number in apart:
                if pages:  # all of them have asked at the same moment, and wait until the page shows it
                    asks = {f"prompt {number} of {one.name}": one for one in here.sessions}
                    here.meet(f"drawn-{number}")
                    seen = wait_for(lambda: (seen := browser("evaluate", "window.seen")).keys() >= asks.keys() and seen, "the prompts on the page")
                    at = {text: ms / 1000 for text, ms in seen.items()}
                    here.go(f"drawn-{number}")
                here.meet(f"done-{number}")
                if pages:  # by now the hook of the prompt has ended and told when it began
                    for text, one in asks.items():
                        found = late(one, "UserPromptSubmit", number, at, text)
                        samples["display: prompt to Live page"] += found
                        used["prompts drawn whose hook is not known"] += not found
                time.sleep(random.uniform(0, 3))  # a prompt comes at any moment between two questions of the page
                if number == apart[-1]:  # the end of OpenCode would start the import that waits for the gap
                    rows.wait({f"Reply {n} of {one.name}." for n in range(1, number + 1) for one in here.sessions if one.client == "opencode"}, GAP + 30)
                here.go(f"done-{number}")
        imported(here, samples, used, rows.stop(), ("opencode",), range(1, apart[-1] + 1))
        finish(here, used)
        hook_times(here, samples, 1, rounds)
        used["turns"] += (rounds + len(apart)) * len(here.sessions)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cold", type=int, default=5, help="new homes for each row (default: 5)")
    parser.add_argument("--rounds", type=int, default=15, help="turns of each of the two sessions of a client (default: 15)")
    parser.add_argument("--json", type=Path, help="write every figure to this file too")
    args = parser.parse_args()
    if missing():
        print(f"Blocked: not installed: {', '.join(missing())}", file=sys.stderr)
        return 2
    revision = subprocess.run(["git", "describe", "--always", "--dirty", "--abbrev=12"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    result = {"revision": revision, "date": f"{datetime.now():%Y-%m-%d %H:%M}", "system": platform.platform(), "processors": os.cpu_count(),
              "python": platform.python_version(), "fixture": FIXTURE["recorded"], "cold": args.cold, "rounds": args.rounds, "runs": []}
    print(f"revision {revision}, {result['date']}, {result['system']}, {os.cpu_count()} processors, Python {result['python']}")
    print(f"fixture {FIXTURE['version']}: " + ", ".join(f"{name} {version}" for name, version in FIXTURE["recorded"].items()))
    result["import gap s"] = GAP
    print(f"the plugin of OpenCode leaves {GAP:g} s between two imports")
    if missing_browser():
        print(f"the page in a browser is not measured; not installed: {', '.join(missing_browser())}")
    for name, clients in [*[(client, (client,)) for client in CLIENTS], ("all three", CLIENTS)]:
        for how in ("cold", "warm"):
            samples, used, load = defaultdict(list), defaultdict(float), os.getloadavg()[0]
            if how == "cold":
                for _ in range(args.cold):
                    cold(clients, samples, used)
            else:
                warm(clients * 2, args.rounds, samples, used)
            row = {"clients": name, "how": how, "load": [round(load, 1), round(os.getloadavg()[0], 1)],
                   "ms": {what: figures(values) for what, values in sorted(samples.items()) if values}, "used": {k: round(v, 1) for k, v in used.items()}}
            result["runs"].append(row)
            print(f"\n{name}, {how}; load {row['load'][0]} to {row['load'][1]}\n{'':30}{'n':>5}{'p50':>9}{'p95':>9}{'max':>9}  ms")
            for what, one in row["ms"].items():
                print(f"{what:30}{one['n']:5}{one['p50']:9.0f}{one['p95']:9.0f}{one['max']:9.0f}")
            print("; ".join(f"{what} {value:g}" for what, value in row["used"].items()), flush=True)
            if args.json:
                args.json.write_text(json.dumps(result, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
