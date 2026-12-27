"""Move the panes of a lead's teammates into a tmux session of their own (walter-worker-swarm DSGN-H, ARD-AG).

Claude Code splits a teammate's pane off the lead's window. It runs this in the lead
after each call of the tool that starts a teammate. The panes of the lead's team that
stand in the lead's window go to the tmux session named as the first argument, tiled;
the lead keeps its window. tmux ends that session with its last pane. Only `ww lead start` gives a session this hook (lead.start_argv).

Nothing here may disturb the lead: what cannot be moved stays where it is.
Only the standard library, like every hook.
"""
import fcntl
import json
import os
import re
import subprocess
import sys

MEMBER = re.compile(r"(?:\S*/)?claude(?:/versions/[^\s/]+)? --agent-id [^\s@]+@(\S+)(?: |$)")  # as in dashboard/live.py


def run(*command):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def team_of(given):
    """The team a teammate was started in, as Claude Code's own answer to the call names it.

    A lead that used /clear has a new session id and still its first team, so the id says it only when the answer does not.
    """
    answer = given.get("tool_response")
    return isinstance(answer, dict) and answer.get("team_name") or "session-" + given["session_id"][:8]


def mates(lead, team):
    """The panes beside the lead's in its window in which a teammate of `team` runs."""
    listed = run("tmux", "list-panes", "-t", lead, "-F", "#{pane_id} #{pane_pid}") or ""
    panes = {pid: pane for pane, pid in (line.split() for line in listed.splitlines()) if pane != lead}
    parents, members = {}, []
    for line in (run("ps", "-ww", "-eo", "pid=,ppid=,args=") or "").splitlines():
        pid, parent, args = (line.split(None, 2) + ["", ""])[:3]
        parents[pid] = parent
        found = MEMBER.match(args)
        if found and found[1] == team:
            members.append(pid)
    held = set()
    for pid in members:
        while pid in parents and pid not in panes:
            pid = parents[pid]
        held.add(panes.get(pid))
    return [pane for pane in panes.values() if pane in held]


def move(panes, lead, name, folder):
    """Put the panes into the session `name`, which is made when there is none."""
    at, first = f"={name}:", None
    if panes and run("tmux", "has-session", "-t", at) is None:
        width, height = (run("tmux", "display-message", "-p", "-t", lead, "#{window_width} #{window_height}") or "200 50").split()
        # A session cannot be made without a pane. This one goes when a teammate has come.
        first = run("tmux", "new-session", "-d", "-P", "-F", "#{pane_id}", "-s", name, "-x", width, "-y", height,
                    "-c", folder, "sleep 60")
    for pane in panes:
        if run("tmux", "join-pane", "-d", "-s", pane, "-t", at) is None:
            run("tmux", "break-pane", "-d", "-s", pane, "-t", at)  # no room beside the others: a window of its own
        if first:
            run("tmux", "kill-pane", "-t", first)
            first = None
        run("tmux", "select-layout", "-t", at, "tiled")


if __name__ == "__main__":
    try:
        given = json.load(sys.stdin)
        pane, folder = os.environ.get("TMUX_PANE"), os.environ.get("CLAUDE_PROJECT_DIR") or given["cwd"]
        if pane:
            with open(__file__, encoding="utf-8") as lock:  # teammates started in one step: one move at a time
                fcntl.flock(lock, fcntl.LOCK_EX)
                move(mates(pane, team_of(given)), pane, sys.argv[1], folder)
    except Exception:  # a lead whose teammates stay beside it works as before
        pass
