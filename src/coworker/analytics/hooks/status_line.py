#!/usr/bin/env python3
"""Keeps what the status line shows, for the dashboard (analytics-dashboard DSGN-CX).

Claude Code hands the status line a JSON document each time it draws it. The
owner's status line script passes that document on here, on standard input, with
the figures it works out itself as arguments: cost=12.5 window=1048576.

One file per session, replaced each time. Like every hook this never fails and
never prints: what the script prints is the status line.
"""
import json
import os
import re
import sys
import time
from importlib.util import module_from_spec, spec_from_file_location


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if 0 <= value < float("inf") else None


def fields(data, extra):
    def at(*keys):
        value = data
        for key in keys:
            value = value.get(key) if isinstance(value, dict) else None
        return value

    own = number(at("cost", "total_cost_usd"))
    cost = number(extra.get("cost"))
    return {
        "at": int(time.time()),
        "model": at("model", "display_name"),
        "effort": at("effort", "level"),
        "cost": own if cost is None else cost,
        # The script adds up the whole transcript where Claude Code cannot price the model.
        "whole": cost is not None and cost != own,
        "tokens": number(at("context_window", "total_input_tokens")),
        "window": number(extra.get("window")) or number(at("context_window", "context_window_size")),
        "added": number(at("cost", "total_lines_added")),
        "removed": number(at("cost", "total_lines_removed")),
        # How long the session has run, and how much of that went to waiting on the model; both in milliseconds.
        "elapsed": number(at("cost", "total_duration_ms")),
        "api": number(at("cost", "total_api_duration_ms")),
    }


COUNTERS = ("cost", "added", "removed", "elapsed", "api")


def add_earlier_runs(new, old, run):
    """Claude Code counts cost, lines and times for one run; a resumed session can start again from zero.

    `counted` is what this run says, `earlier` the sum of the runs before it. A run is told by
    the process its SessionStart hook recorded. Each counter is judged alone: one that went on
    after a resume counts no run twice, also when another started again.
    """
    counted = {key: new[key] for key in COUNTERS}
    before, earlier = old.get("counted") or {}, old.get("earlier") or {}

    def fell(key):
        return (counted[key] or 0) < (before.get(key) or 0)

    if run != old.get("run"):
        earlier = {key: (earlier.get(key) or 0) + ((before.get(key) or 0) if fell(key) else 0) for key in COUNTERS}
    elif run == old.get("run"):
        # Within a run it only grows. A lower figure is an older drawing that finished late, or a
        # new run whose process is not recorded yet.
        counted = {key: before.get(key) if fell(key) else counted[key] for key in COUNTERS}
    if new["whole"]:
        counted["cost"], earlier = new["cost"], {**earlier, "cost": 0}
    for key in COUNTERS:
        new[key] = counted[key] if not earlier.get(key) else (counted[key] or 0) + earlier[key]
    # What was shown first: a session that goes on from another under a new id starts with the cost of that one.
    first = old.get("first") if old else new["cost"]
    return {**new, "run": run, "counted": counted, "earlier": earlier, "first": first}


def text(path):
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except OSError:
        return ""


def places():
    """coworker/places.py, by its path: the Python that runs this can have no package or an older one."""
    here = os.path.dirname(os.path.realpath(__file__))
    spec = spec_from_file_location("places", os.path.join(here, "..", "..", "places.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    data = json.load(sys.stdin)
    sid = str(data.get("session_id") or "")
    if not re.fullmatch(r"[\w-]{1,100}", sid):
        return
    base = places().make_folder() / "analytics"
    folder = os.path.join(base, "status")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{sid}.json")
    try:
        old = json.loads(text(path))
    except ValueError:
        old = {}
    new = fields(data, dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a))
    new = add_earlier_runs(new, old, text(os.path.join(base, "sessions", sid, "process")).strip())
    mid = os.path.join(folder, f".{sid}.{os.getpid()}")
    with open(mid, "w", encoding="utf-8") as file:
        json.dump(new, file)
    os.replace(mid, path)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
