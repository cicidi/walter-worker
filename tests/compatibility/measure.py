"""How long the parts of walter-worker take, each client alone and all three at once. Run it from the repository root:

    python tests/compatibility/measure.py [--cold 5] [--rounds 15] [--json results.json]

It is a command and no test: the numbers depend on the machine and on what else runs there, so the load is printed with
them, and nothing here passes or fails on a time. The sessions, their hooks, the importer and the dashboard are those of
test_clients_together.py; no model, no network and nothing of your own home is touched.

cold   a new home each time: no database, no compiled Python, the first session, the first question to the dashboard.
       The files themselves can still be in the memory of the system, which only root can empty.
warm   one home in which every session has had a turn before. Two sessions of each client work without a pause for
       thought, which is more than people do. The dashboard and the status line are asked at least 30 times meanwhile;
       sessions that are done sooner leave the last of these questions to an idle machine.

What the client waits for is a hook; an import is late by the time from the start of the Stop hook until the reply is in
the database; a card is late by the time from the start of the prompt's hook until the Live page's address answers with
that prompt. A page asks for it every three seconds, which comes on top. A prompt that the next one overtook before
it was seen is counted apart. Hooks of OpenCode are those that it waits for; it waits for no event.
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import threading
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from clients import CLIENTS, FIXTURE, ROOT, missing, world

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


def turn(one, number: int) -> None:
    one.prompt(f"prompt {number} of {one.name}")
    one.call(f"echo {number}-{one.name}")
    one.reply(f"Reply {number} of {one.name}.")


def took(one, name: str) -> list[tuple[float, float]]:
    """When each call of a hook of OpenCode's plugin was started, and its milliseconds."""
    rows = [line.split(" ") for line in one.lines(f"took: {name} ")]
    return [((float(end) - float(ms)) / 1000, float(ms)) for ms, end in rows]


def began(one, event: str, number: int) -> float:
    """When the hook for the prompt or the reply of a turn was started, on this machine's clock."""
    if one.client == "opencode":
        return took(one, "chat.message")[number][0]
    rows = [row for row in one.rows() if row.get("event") == event]
    return rows[number]["at"] - rows[number]["ms"] / 1000


class Watch(threading.Thread):
    """Looks at the database and at the Live page while the sessions work, and keeps when each text was seen first."""

    def __init__(self, here, look, pause: float):
        super().__init__(daemon=True)
        self.here, self.look, self.pause, self.seen, self.over = here, look, pause, {}, threading.Event()
        self.start()

    def run(self):
        while not self.over.is_set():
            for text in self.look(self.here):
                self.seen.setdefault(text, time.time())
            time.sleep(self.pause)

    def stop(self) -> dict:
        self.over.set()
        self.join()
        for text in self.look(self.here):
            self.seen.setdefault(text, time.time())
        return self.seen


def stored(here) -> list[str]:
    return [row[0] for row in here.query("SELECT content FROM messages WHERE type = 'assistant'")]


def shown(here) -> list[str]:
    return [card["prompt"] for card in here.cards().values() if card["prompt"]]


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


def hook_times(here, samples: dict, skip: int) -> None:
    """`skip`: how many turns belong to the warming up."""
    for one in here.sessions:
        if one.client == "opencode":
            for name in ("chat.message", "tool.execute.before", "tool.execute.after"):  # it does not wait for an event
                samples[f"hook: {name}"] += [ms for _, ms in took(one, name)[skip:]]
            continue
        times = defaultdict(list)
        for row in one.rows():
            if "event" in row:
                times[row["event"]].append(row["ms"])
        for event, values in times.items():
            once = event in ("SessionStart", "SessionEnd")
            samples[f"hook: {event}"] += values if once else values[skip:]


def run(clients, rounds: int, warm: bool, samples: dict, used: dict) -> None:
    with world() as here:
        folders = here.checkouts("same checkout", len(clients))
        for client, folder in zip(clients, folders):
            one = here.add(client, folder)
            one.start()
            if warm:
                turn(one, 0)
                one.meet("warm")
            for number in range(1, rounds + 1):
                turn(one, number)
            one.meet("worked")
            one.end()
        here.serve()
        if not warm:
            asked(here, samples)
            samples["status line"].append(status_line(here, here.sessions[0]))
        here.start()
        if warm:
            here.meet("warm")
            here.import_all().wait()
            asked(here, defaultdict(list))
            status_line(here, here.sessions[0])
        before = process(here.dashboard.pid)[0]
        start = time.monotonic()
        rows, cards = Watch(here, stored, 0.01), Watch(here, shown, 0.1)
        if warm:
            here.go("warm")
            for _ in range(max(30, rounds)):
                asked(here, samples)
                samples["status line"].append(status_line(here, here.sessions[0]))
        here.meet("worked")
        took = time.monotonic() - start
        in_database, on_page = rows.stop(), cards.stop()
        start = time.monotonic()
        here.import_all().wait()
        samples["import: ww analytics once"].append((time.monotonic() - start) * 1000)
        for one in here.sessions:
            for number in range(1, rounds + 1):
                at, prompt = number - (not warm), f"prompt {number} of {one.name}"
                if one.client != "opencode":  # which only `ww analytics once` imports, every 30 minutes
                    samples["import: Stop to database"].append((in_database[f"Reply {number} of {one.name}."] - began(one, "Stop", at)) * 1000)
                if prompt in on_page:
                    samples["display: prompt to Live"].append((on_page[prompt] - began(one, "UserPromptSubmit", at)) * 1000)
                used["prompts overtaken by the next"] += prompt not in on_page
        seconds, memory = process(here.dashboard.pid)
        here.go("worked")
        here.done()
        hook_times(here, samples, int(warm))
        errors = here.errors.read_text() if here.errors.exists() else ""
        used["lock errors"] += errors.count("locked")
        used["other errors"] += errors.count(" ended with ") - min(errors.count(" ended with "), errors.count("locked"))
        used["turns"] += rounds * len(here.sessions)
        used["seconds"] += took
        used["dashboard cpu s"] += seconds - before
        used["dashboard MB"] = max(used["dashboard MB"], memory)
        for one in here.sessions:
            for row in one.rows():
                if row.get("done"):
                    used["hooks cpu s"] += row["cpu"]
                    used["largest hook MB"] = max(used["largest hook MB"], row["rss"] / (1024 if sys.platform == "linux" else 1024 ** 2))
        lost = [text for one in here.sessions for who, text in one.said if who == "assistant" and text not in stored(here)]
        used["lost replies"] += len(lost)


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
    for name, clients in [*[(client, (client,)) for client in CLIENTS], ("all three", CLIENTS)]:
        for how in ("cold", "warm"):
            samples, used, load = defaultdict(list), defaultdict(float), os.getloadavg()[0]
            if how == "cold":
                for _ in range(args.cold):
                    run(clients, 1, False, samples, used)
            else:
                run(clients * 2, args.rounds, True, samples, used)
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
