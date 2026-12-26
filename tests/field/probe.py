"""Runs with the home folder and the code of the field test (`bin/python`): what the Live records say, as JSON lines.

    probe.py once <checkout>        the sessions of the checkout, each with the id of its pane, once
    probe.py follow <session> <s>   follows what one session asks. Each time it asks something else, an answer with the mark
                                    of the question before is given to the page's entry. No key can reach the pane: what the
                                    entry would press is written down here instead.
"""
import json
import subprocess
import sys
import time

from coworker.dashboard import answers, live

FIELDS = ("id", "name", "state", "agent_name", "team", "lead", "lead_session", "task", "project", "checkout", "tmux", "question", "ask")


def sessions(checkout: str) -> list[dict]:
    found = live.live_sessions()["sessions"]
    alive = live.running(time.time())[0] or {}
    return [{**{k: s.get(k) for k in FIELDS}, "pane": (alive.get(s["id"]) or {}).get("pane")} for s in found if s["checkout"] == checkout]


def follow(sid: str, seconds: float) -> None:
    pressed: list[list[str]] = []
    real = answers._tmux

    def watched(*args: str, data: bytes | None = None):
        if args[0] in ("send-keys", "load-buffer", "paste-buffer"):
            pressed.append(list(args))
            return subprocess.CompletedProcess(args, 0, b"", b"")
        return real(*args, data=data)
    answers._tmux = watched
    before, now_asks, end = None, None, time.time() + seconds
    while time.time() < end:
        now = next((s for s in live.live_sessions()["sessions"] if s["id"] == sid), None)
        if now is None or now["state"] == "ended":
            break
        ask = now["ask"] if now["ask"] and now["ask"]["kind"] in ("choice", "permission") else None
        mark = (ask or {}).get("mark")
        # Tried when the question goes, and again when the next one stands there.
        if before and mark != before["mark"] and mark != now_asks:
            pressed.clear()
            status, said = live.answer(sid, before["mark"], "1", None)
            print(json.dumps({"t": time.time(), "before": before, "now": ask, "status": status, "said": said, "pressed": list(pressed)}), flush=True)
        before, now_asks = ask or before, mark
        time.sleep(0.3)


if __name__ == "__main__":
    if sys.argv[1] == "once":
        print(json.dumps({"t": time.time(), "sessions": sessions(sys.argv[2])}))
    else:
        follow(sys.argv[2], float(sys.argv[3]))
