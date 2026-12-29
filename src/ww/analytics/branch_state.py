"""What GitHub knows of a branch, for the status bar (claude-status-bar DSGN-E).

The bar only reads a file. `start` runs this module as a process of its own, at most once a minute for one branch
whatever number of sessions show it; that process asks `gh`, writes the file and ends.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from pathlib import Path

from .. import places

ASK_AGAIN = 60  # seconds between two questions for one branch
OLD = 600  # seconds after which an answer is no longer shown as a fresh one
ANSWER_SECONDS = 20  # for `gh`; less than ASK_AGAIN, so two questions for one branch never run side by side
LIMIT = 30  # pull requests in one answer
FORGET = 7 * 86400  # seconds after which the files of a branch that no session shows are removed

#: The call of git that says where the branches are pushed to. `remotes` reads what it says.
REMOTES = ("config", "-z", "--get-regexp",
           r"^(remote\..*\.(url|gh-resolved)|remote\.pushdefault|branch\..*\.(remote|merge|pushremote))$")
ADDRESS = re.compile(r"(?:(?:https?|ssh|git)://)?(?:[^@/\s]+@)?(?:www\.|ssh\.)?github\.com(?::\d+/|[:/])/*"
                     r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/*", re.I)
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
WAITS = {"QUEUED", "IN_PROGRESS", "WAITING", "PENDING", "REQUESTED", "EXPECTED"}
STATES, CHECKS = ("open", "draft", "merged", "closed"), ("passed", "running", "failed", "")

Question = tuple[str, str, str]  # the repository asked, the owner of the branch when that is another one, the branch


def remotes(said: str) -> dict[str, str]:
    return dict(entry.partition("\n")[::2] for entry in said.split("\0") if entry)


def repository(address: str) -> str:
    """owner/name of an address on github.com, else "". A password in the address stays behind."""
    found = ADDRESS.fullmatch(address)
    return f"{found[1]}/{found[2]}".lower() if found else ""


def question(held: dict[str, str], remote: str, branch: str) -> Question | None:
    """What to ask for a branch that is on this remote, a name or an address; None when that is not on GitHub.

    The repository is the one `gh` takes when nobody can be asked: the one it was told, then the remotes in its order.
    """
    head = repository(held.get(f"remote.{remote}.url", remote))
    if not head:
        return None
    known = {key[len("remote."):-len(".url")]: at for key, url in held.items()
             if key.startswith("remote.") and key.endswith(".url") and (at := repository(url))}
    base = next((known[name] for name in ("upstream", "github", "origin") if name in known), next(iter(known.values()), head))
    for name, at in known.items():
        if told := held.get(f"remote.{name}.gh-resolved"):
            base = at if told == "base" else repository(f"github.com/{told}") or base
    return base, "" if base == head else head.partition("/")[0], branch


def _file(asked: Question, suffix: str) -> Path:
    name = hashlib.sha256("\0".join(asked).encode("utf-8", "replace")).hexdigest()[:32]
    return places.folder() / "analytics" / "github" / (name + suffix)


def read(asked: Question) -> dict:
    """The last answer; {} when there is none, or when the file does not hold what `ask` writes."""
    try:
        kept = json.loads(_file(asked, ".json").read_text(encoding="utf-8"))
        times = [kept[key] for key in ("tried", "answered") if key in kept]
        pull = "answered" not in kept or kept["number"] is None or type(kept["number"]) is int and kept["state"] in STATES \
            and kept["checks"] in CHECKS and COMMIT.fullmatch(kept["commit"])
        return kept if pull and "tried" in kept and all(type(t) in (int, float) and abs(t) < 1e12 for t in times) else {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def start(asked: Question) -> None:
    """Ask GitHub beside the bar when the last question began a minute ago or more. Never waits and never fails."""
    path = _file(asked, ".lock")
    try:
        places.mkdir(path.parent.parent)
        path.parent.mkdir(mode=0o700, exist_ok=True)
        with open(os.open(path, os.O_RDWR | os.O_CREAT, 0o600), "r+", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # held by another drawing: that one asks
            try:
                began = float(lock.read())
            except ValueError:  # new, or damaged
                began = 0.0
            if 0 <= time.time() - began < ASK_AGAIN:
                return
            lock.seek(0)
            lock.truncate()
            lock.write(str(time.time()))
            lock.flush()
            # -P: the session's folder is not a place to import from. The bar's own output is not handed on:
            # Claude Code would wait until this process closes it.
            subprocess.Popen([sys.executable, "-P", "-m", __name__, *asked], cwd=path.parent, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except (OSError, ValueError):
        pass


def checks(runs) -> str:
    """One word for all checks of a pull request, "" when it has none.

    Of the runs of one check the newest counts, as for `gh pr checks`. That also tells apart the runs of a push and of its
    pull request, by an event it does not hand on: so a run is replaced only by one that began after its end.
    """
    said = []
    for run in runs or ():
        word = str(run.get("state") or run.get("conclusion") or run.get("status")).upper()
        began = str(run.get("startedAt") or "")
        ended = str(run.get("completedAt") or began)
        if word in WAITS:  # GitHub writes the year 1 for a time that is still to come
            began, ended = "9" if began.startswith("0001") else began, "9"
        said.append(((run.get("workflowName"), run.get("name") or run.get("context")), word, began, ended))

    def replaced(check, word, began, ended) -> bool:
        # A workflow that starts twice for one commit cancels its first run, also when both began in the same second.
        return any(name == check and (then > began and (word == "CANCELLED" or ended <= then)
                                      or then == began and word == "CANCELLED" != other) for name, other, then, _ in said)
    left = {run[1] for run in said if not replaced(*run)}
    if left - WAITS - {"SUCCESS", "NEUTRAL", "SKIPPED"}:
        return "failed"
    return "running" if left & WAITS else "passed" if left else ""


@contextmanager
def _ends_with_this(group: int):
    """While this lasts, a second process waits for the end of this one. When it is killed, that one stops `gh`."""
    ended, held = os.pipe()
    watcher = os.fork()
    if not watcher:
        try:
            os.close(held)
            os.setsid()
            if not os.read(ended, 1):
                os.killpg(group, signal.SIGKILL)
        finally:
            os._exit(0)
    os.close(ended)
    try:
        yield
        os.write(held, b"x")
    finally:
        os.close(held)
        os.waitpid(watcher, 0)


def _gh(asked: Question) -> str | None:
    """What `gh` says of the pull requests of the branch; None when it fails or takes too long."""
    env = {name: value for name, value in os.environ.items() if name not in ("GH_FORCE_TTY", "CLICOLOR_FORCE", "GH_DEBUG")}
    env |= {"GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1", "NO_COLOR": "1"}
    call = ["gh", "pr", "list", "-R", f"github.com/{asked[0]}", f"--head={asked[2]}", "--state", "all", "--limit", str(LIMIT),
            "--json", "number,state,isDraft,isCrossRepository,headRepositoryOwner,headRefOid,statusCheckRollup"]
    try:
        with subprocess.Popen(call, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              encoding="utf-8", errors="replace", start_new_session=True) as child, _ends_with_this(child.pid):
            try:
                said = child.communicate(timeout=ANSWER_SECONDS)[0]
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)  # with what it started: that can hold the output open
                return None
    except OSError:
        return None
    return said if child.returncode == 0 else None


def _pull_request(asked: Question, said: str | None) -> dict | None:
    """The pull request that counts, an open one before the newest; None when the answer cannot be used."""
    try:
        pulls = json.loads(said or "")
        mine = [pull for pull in pulls if pull["isCrossRepository"] == bool(asked[1])
                and (not asked[1] or pull["headRepositoryOwner"]["login"].lower() == asked[1])]
        if not mine:
            return {"number": None, "full": len(pulls) >= LIMIT}  # strangers can have filled it
        pull = max(mine, key=lambda one: (one["state"] == "OPEN", one["number"]))
        state = "draft" if pull["isDraft"] and pull["state"] == "OPEN" else pull["state"].lower()
        if type(pull["number"]) is not int or state not in STATES or not COMMIT.fullmatch(pull["headRefOid"]):
            return None
        return {"number": pull["number"], "state": state, "commit": pull["headRefOid"], "checks": checks(pull["statusCheckRollup"])}
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def ask(asked: Question) -> None:
    """Ask GitHub and write the file. After a failure the last answer stays, with a note that it is no longer fresh."""
    now = time.time()
    found = _pull_request(asked, _gh(asked))
    kept = {"answered": now, **found} if found else read(asked)
    path = _file(asked, ".json")
    from ..config import write_whole  # here, because the bar reads this module and does without it

    write_whole(path, json.dumps(kept | {"tried": now, "failed": found is None}), new_mode=0o600)
    for file in path.parent.iterdir():
        with suppress(OSError):
            if now - file.stat().st_mtime > FORGET:
                file.unlink()


if __name__ == "__main__":
    ask((sys.argv[1], sys.argv[2], sys.argv[3]))
