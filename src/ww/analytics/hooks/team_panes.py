"""Move the panes of a lead's teammates into a tmux session of their own (walter-worker-swarm DSGN-H, ARD-AG).

Claude Code splits a teammate's pane off the lead's window. It runs this in the lead
after each call of the tool that starts a teammate. The panes of the lead's team that
stand in the lead's window go to the tmux session named as the first argument, in even
tiles; the lead keeps its window. tmux ends that session with its last pane. tmux runs
this too, with `--even WINDOW`, when a pane of that window has come or gone. Only `ww lead start` gives a session this hook (lead.start_argv).

Nothing here may disturb the lead: what cannot be moved stays where it is.
Only the standard library, like every hook.
"""
import fcntl
import json
import math
import os
import re
import shlex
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


def layout(count, width, height):
    """tmux's description of `count` even panes, each near the shape of the window; None when they do not fit.

    tmux's own `tiled` puts two panes one above the other, each as wide as the window.
    """
    def cut(size, parts):  # one cell between two panes is the border
        sizes = [(size - parts + 1) // parts + (i < (size - parts + 1) % parts) for i in range(parts)]
        return [(sum(sizes[:i]) + i, sizes[i]) for i in range(parts)]

    wide = width >= 2 * height  # a character is about twice as high as it is wide
    lines = math.ceil(count / math.ceil(math.sqrt(count)))  # rows, or columns when the window is upright
    along, across = (width, height) if wide else (height, width)

    def cell(at, size, start, length):
        x, y, w, h = (start, at, length, size) if wide else (at, start, size, length)
        return f"{w}x{h},{x},{y}"

    done = []
    for i, (at, size) in enumerate(cut(across, lines)):
        held = cut(along, count // lines + (i < count % lines))
        if size < 2 or held[-1][1] < 2:
            return None
        inner = ",".join(cell(at, size, *one) for one in held)
        done.append(inner if len(held) == 1 else cell(at, size, 0, along) + ("{%s}" if wide else "[%s]") % inner)
    text = done[0] if lines == 1 else f"{width}x{height},0,0" + ("[%s]" if wide else "{%s}") % ",".join(done)
    check = 0
    for char in text:
        check = ((check >> 1) + ((check & 1) << 15) + ord(char)) & 0xFFFF
    return f"{check:04x},{text}"


def even(at, new=False):
    """Share the window out evenly, and have tmux ask for it again when its number of panes changes.

    With the same number as last time nothing is done, so a pane the owner made larger stays so;
    unless one is `new`: then another may have left in the same moment.
    """
    count, width, height, *last = map(int, run("tmux", "display-message", "-p", "-t", at,
                                               "#{window_panes} #{window_width} #{window_height} #{@ww_even}").split())
    if last == [count] and not new:
        return
    run("tmux", "set-option", "-w", "-t", at, "@ww_even", str(count))
    again = shlex.join([sys.executable, "-I", os.path.abspath(__file__), "--even"]) + " '#{hook_window}' >/dev/null 2>&1 || :"
    again = re.sub(r'([\\"$])', r"\\\1", again)
    run("tmux", "set-hook", "-w", "-t", at, "window-layout-changed",
        f'if-shell -F "#{{!=:#{{window_panes}},#{{@ww_even}}}}" {{ run-shell -b "{again}" }}')
    if count > 1:
        shape = layout(count, width, height)
        if not shape or run("tmux", "select-layout", "-t", at, shape) is None:
            run("tmux", "select-layout", "-t", at, "tiled")


def move(panes, lead, name, folder):
    """Put the panes into the session `name`, which is made when there is none."""
    at, first = f"={name}:", None
    if panes and run("tmux", "has-session", "-t", at) is None:
        width, height = (run("tmux", "display-message", "-p", "-t", lead, "#{window_width} #{window_height}") or "200 50").split()
        # A session cannot be made without a pane. This one goes when a teammate has come.
        # tmux reads #P in a name or a folder as a format, and ## as a plain #.
        first = run("tmux", "new-session", "-d", "-P", "-F", "#{pane_id}", "-s", name.replace("#", "##"), "-x", width, "-y", height,
                    "-c", folder.replace("#", "##"), "sleep 60")
    for pane in panes:
        if run("tmux", "join-pane", "-d", "-s", pane, "-t", at) is None:
            run("tmux", "break-pane", "-d", "-s", pane, "-t", at)  # no room beside the others: a window of its own
        if first:
            run("tmux", "kill-pane", "-t", first)
            first = None
        even(at, new=True)


if __name__ == "__main__":
    try:
        window = sys.argv[2] if sys.argv[1] == "--even" else None
        given = None if window else json.load(sys.stdin)
        with open(__file__, encoding="utf-8") as lock:  # teammates started in one step: one move at a time
            fcntl.flock(lock, fcntl.LOCK_EX)
            pane = os.environ.get("TMUX_PANE")
            if window:
                even(window)
            elif pane:
                folder = os.environ.get("CLAUDE_PROJECT_DIR") or given["cwd"]
                move(mates(pane, team_of(given)), pane, sys.argv[1], folder)
    except Exception:  # a lead whose teammates stay beside it works as before
        pass
