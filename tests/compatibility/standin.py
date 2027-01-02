"""Stands in for Claude Code and Codex in a tmux pane, and writes what a client writes itself.

    standin.py play <steps.json>     runs the steps of one session
    standin.py row <file.json>       one message in the database of OpenCode, which its driver cannot write

It fires the hooks as the client does: every command the plugin registers for the event, side by side, as children of
this process, with the payload on stdin. It draws the recorded approval on its screen and waits for a real key. What it
saw goes to <log>, one JSON line for each hook and key. clients.py makes the steps; only the standard library is used,
because this runs under the name of the client and so without an environment of its own.
"""
import fcntl
import json
import os
import re
import resource
import select
import sqlite3
import subprocess
import sys
import time
import tty
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def log(path, **row) -> None:
    with open(path, "a", encoding="utf-8") as out:
        out.write(json.dumps({"at": time.time(), **row}) + "\n")


def registered(client: str, event: str, payload) -> list[dict]:
    """The commands the plugin has for an event; Codex reads a second file (.codex-plugin/plugin.json)."""
    found = []
    for name in ("hooks.json", "codex.json") if client == "codex" else ("hooks.json",):
        for group in json.loads((ROOT / "hooks" / name).read_text(encoding="utf-8"))["hooks"].get(event, []):
            about = payload.get("notification_type", "") if isinstance(payload, dict) else ""
            if "matcher" not in group or re.fullmatch(group["matcher"], about):
                found += group["hooks"]
    return found


def meet(folder: str, name: str, sid: str) -> None:
    """Waits until the test lets everybody go on who came to this point."""
    Path(folder, f"{name}.{sid}").touch()
    while not Path(folder, f"{name}.go").exists():
        time.sleep(0.01)


def fire(plan: dict, event: str, text: str, held: str | None) -> None:
    """One event. `held`: half of the payload is written, and the rest when the test lets it go on."""
    try:
        payload = json.loads(text)
    except ValueError:
        payload = None

    def run(hook):
        start = time.monotonic()
        child = subprocess.Popen(["/bin/sh", "-c", hook["command"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, cwd=plan["cwd"], env={**os.environ, "CLAUDE_PLUGIN_ROOT": str(ROOT)})
        data = os.fsencode(text)
        if held:
            child.stdin.write(data[:len(data) // 2])
            child.stdin.flush()
            meet(plan["meet"], held, plan["sid"])
            data = data[len(data) // 2:]
        out, err = child.communicate(data)
        script = re.findall(r"/([\w-]+\.(?:sh|py))\"", hook["command"])[-1]
        log(plan["log"], hook=event, sent=text, script=script, ms=(time.monotonic() - start) * 1000, code=child.returncode,
            out=out.decode(errors="replace"), err=err.decode(errors="replace"), limit=hook.get("timeout"))

    hooks = registered(plan["client"], event, payload)
    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=max(1, len(hooks))) as pool:
        list(pool.map(run, hooks))
    if hooks:  # the client goes on when the last of them has ended
        log(plan["log"], event=event, ms=(time.monotonic() - start) * 1000)


def status(plan: dict, value: str) -> None:
    """Claude Code's own list of its running sessions, which the program `claude` of the test prints."""
    with open(plan["agents"] + ".lock", "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = Path(plan["agents"])
        rows = [row for row in json.loads(path.read_text()) if row["sessionId"] != plan["sid"]] if path.exists() else []
        if value != "gone":
            rows.append({"pid": os.getpid(), "cwd": plan["cwd"], "kind": "interactive", "startedAt": plan["started"],
                         "sessionId": plan["sid"], "name": plan["name"], "status": value,
                         **({"waitingFor": "permission prompt"} if value == "waiting" else {})})
        path.with_suffix(".new").write_text(json.dumps(rows))
        path.with_suffix(".new").replace(path)
    own = Path(os.environ["CLAUDE_CONFIG_DIR"], "sessions", f"{os.getpid()}.json")  # the client keeps one for itself too
    own.parent.mkdir(parents=True, exist_ok=True)
    if value == "gone":
        own.unlink(missing_ok=True)
    else:
        own.with_suffix(".new").write_text(json.dumps(rows[-1]))
        own.with_suffix(".new").replace(own)


def play(plan: dict) -> None:
    plan["started"] = int(time.time() * 1000)
    tty.setcbreak(0)  # a key arrives without Enter, as in the client
    if plan["client"] == "codex":
        print(f"\x1b]2;{plan['sid']}\x07", end="", flush=True)  # terminal_title = ["thread-id"]
    for what, *args in plan["steps"]:
        if what == "hook":
            fire(plan, *args)
        elif what == "hooks":  # of calls that run side by side
            with ThreadPoolExecutor(max_workers=len(args)) as pool:
                list(pool.map(lambda one: fire(plan, *one), args))
        elif what == "write":
            Path(args[0]).parent.mkdir(parents=True, exist_ok=True)
            with open(args[0], "a", encoding="utf-8") as out:
                out.write(args[1].replace("@AT@", now()))
        elif what == "screen":
            sys.stdout.write("\x1b[H\x1b[2J\x1b[3J" + args[0].replace("\n", "\r\n"))
            sys.stdout.flush()
        elif what == "key":
            key = os.read(0, 64).decode()
            log(plan["log"], key=key)
            if key not in args:
                raise SystemExit(f"the key {key!r} is none of {args}")
        elif what == "status":
            status(plan, *args)
        elif what == "meet":
            meet(plan["meet"], args[0], plan["sid"])
    # A key that came when nothing was asked reached the wrong session.
    late = os.read(0, 64).decode() if select.select([0], [], [], 0.05)[0] else ""
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    log(plan["log"], done=True, late=late, cpu=used.ru_utime + used.ru_stime, rss=used.ru_maxrss)


def row(plan: dict) -> None:
    """A message with its part, as OpenCode stores them; the session stands from the first one on. clients.py made the tables."""
    ms = int(time.time() * 1000)

    def timed(value):
        if isinstance(value, dict):
            return {key: timed(one) for key, one in value.items()}
        return ms if value == "@MS@" else value

    db = sqlite3.connect(plan["db"], timeout=30)
    with db:
        about = {**plan["session"], "time_created": ms, "time_updated": ms}
        db.execute(f"INSERT OR IGNORE INTO session ({','.join(about)}) VALUES ({','.join('?' * len(about))})", list(about.values()))
        db.execute("UPDATE session SET time_updated = ? WHERE id = ?", (ms, about["id"]))
        message, part = timed(plan["message"]), timed(plan["part"])
        db.execute("INSERT INTO message VALUES (?,?,?,?,?)", (plan["id"], about["id"], ms, ms, json.dumps(message)))
        db.execute("INSERT INTO part VALUES (?,?,?,?,?,?)", ("prt_" + plan["id"], plan["id"], about["id"], ms, ms, json.dumps(part)))
    db.close()


if __name__ == "__main__":
    mode, file = sys.argv[1:]
    plan = json.loads(Path(file).read_text(encoding="utf-8"))
    if mode == "row":
        row(plan)
    else:
        try:
            play(plan)
        except BaseException as error:
            log(plan["log"], failed=repr(error))
            raise
