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

    cost = number(extra.get("cost"))
    return {
        "at": int(time.time()),
        "model": at("model", "display_name"),
        "effort": at("effort", "level"),
        "cost": number(at("cost", "total_cost_usd")) if cost is None else cost,
        "tokens": number(at("context_window", "total_input_tokens")),
        "window": number(extra.get("window")) or number(at("context_window", "context_window_size")),
        "added": number(at("cost", "total_lines_added")),
        "removed": number(at("cost", "total_lines_removed")),
    }


def main():
    data = json.load(sys.stdin)
    sid = str(data.get("session_id") or "")
    if not re.fullmatch(r"[\w-]{1,100}", sid):
        return
    folder = os.path.expanduser("~/.coworker/analytics/status")
    os.makedirs(folder, exist_ok=True)
    mid = os.path.join(folder, f".{sid}.{os.getpid()}")
    with open(mid, "w", encoding="utf-8") as file:
        json.dump(fields(data, dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)), file)
    os.replace(mid, os.path.join(folder, f"{sid}.json"))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
