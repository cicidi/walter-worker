"""`ww task` — the tasks of the tracker, taken by whichever agent is free (walter-worker-swarm DSGN-Q).

A task is an issue. Who works on it stands in its comments, in the words of the
skill spec-ticket: `claimed-by:`, `released:`, `handed-off:` and `done:`. All
sessions write with one GitHub account, so the comment names the agent, the
branch and the checkout. `run` starts Codex or Claude Code for one task.
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import time
import uuid
from contextlib import closing, suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import asks, identity, watch
from .lead import _checkout, _git, feature_of

FRESH = timedelta(hours=24)  # an older claim is given up (skill spec-ticket)
SHOWN = 6000  # characters of an agent's last message that go into the issue
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}  # what GitHub calls those who work on a repository; a CONTRIBUTOR once had a commit merged
AGENTS = {"codex": ["codex", "exec"], "claude": ["claude", "-p"]}
FIELDS = """number title url body state author{login} viewerDidAuthor labels(first:50){nodes{name}}
blockedBy(first:20){nodes{number state}} comments(last:50){totalCount nodes{id body createdAt author{login} viewerDidAuthor authorAssociation}}"""
OPEN = f"""query($owner:String!,$name:String!,$endCursor:String){{repository(owner:$owner,name:$name){{
issues(first:50,after:$endCursor,states:OPEN,orderBy:{{field:CREATED_AT,direction:ASC}}){{pageInfo{{hasNextPage endCursor}}
nodes{{{FIELDS}}}}}}}}}"""
ONE = f"""query($owner:String!,$name:String!,$number:Int!){{repository(owner:$owner,name:$name){{issue(number:$number){{{FIELDS}}}}}}}"""
CLAIM = re.compile(r"\s*(claimed-by|released):\s*(\S+) @ (\S+)(?:[^\n(]*\((codex|claude|opencode|cursor|person)(?: (\w+))?\))?")
WORKER = re.compile(r"Issue worker · (codex|claude|opencode|cursor) · (session|subagent of) ([A-Za-z0-9_-]{1,80}) · model (\S+)")
LOOK_S, TELL_S = 1, 60  # how often a started agent is looked for, and after how long it is named without its model
GIVEN_BACK = re.compile(r"\s*handed-off:")
STEP = re.compile(r"\[([a-z0-9][a-z0-9-]*)\] (IMPL-[A-Z]+(?:-[A-Z]+)?)\b")  # the title spec-ticket gives a step of a plan


class Refused(Exception):
    """Why nothing was done, for the person or agent who asked."""


def me(env=None) -> tuple[str, str]:
    """The agent that runs this command, and a short form of its session's id. identity.py knows the rest."""
    agent, sid = asks.marks(env)
    if agent == "claude-code":
        return "claude", (sid or "")[:8]
    return agent or "person", (sid or "").replace("-", "")[-8:]  # their ids begin with the time, so two of one hour begin alike


# ── reading ─────────────────────────────────────────────────────────────────


def open_tasks(repo: str, labels: tuple[str, ...] = ()) -> list[dict]:
    """The open issues that carry all `labels`, the oldest first. The map of a feature is no task."""
    asked = {label.casefold() for label in labels}
    found = [watch.whole(repo, i) for page in watch._ask(repo, OPEN, "--paginate", "--slurp") for i in page["data"]["repository"]["issues"]["nodes"]]
    return [i for i in found if asked <= (has := _labels(i)) and "wayfinder:map" not in has]


def one(repo: str, number: int) -> dict:
    issue = watch._ask(repo, ONE, "-F", f"number={number}")["data"]["repository"]["issue"]
    if not issue:
        raise Refused(f"{repo} has no issue #{number}.")
    return watch.whole(repo, issue)


def _labels(issue: dict) -> set[str]:
    return {label["name"].casefold() for label in issue["labels"]["nodes"]}


def counts(comment: dict) -> bool:
    """Whether its words can claim an issue or give it back: on a public repository anybody can write them."""
    return comment["viewerDidAuthor"] or comment["authorAssociation"] in TRUSTED


def at(comment: dict) -> datetime:
    return datetime.fromisoformat(comment["createdAt"].replace("Z", "+00:00"))


def _account(comment: dict) -> str:
    """Who wrote it, "" for the user's own account."""
    return "" if comment["viewerDidAuthor"] else (comment["author"] or {}).get("login", "")


def _claimant(comment: dict, said: re.Match) -> dict:
    return {"account": _account(comment), "branch": said[2], "checkout": said[3], "agent": said[4] or "", "session": said[5] or ""}


def claims(issue: dict, now: datetime | None = None) -> list[dict]:
    """The claims that hold, the oldest first: made in the last 24 hours, and not given back since.

    `ww task` and `ww lead watch` both ask here. The user's own account counts and those who work on the
    repository, each for its own claims.
    """
    now, held = now or datetime.now(timezone.utc), []
    for comment in issue["comments"]["nodes"]:
        if not counts(comment):
            continue
        said = CLAIM.match(comment["body"])
        if GIVEN_BACK.match(comment["body"]):
            held = [c for c in held if c["account"] != _account(comment)]
        elif said:
            who = _claimant(comment, said)
            held = [c for c in held if {k: c[k] for k in who} != who]
            if said[1] == "claimed-by" and now - at(comment) < FRESH:
                held.append({**who, "id": comment["id"], "at": comment["createdAt"]})
    return held if "claimed" in _labels(issue) else []


def workers(issue: dict) -> list[tuple[str, identity.Who]]:
    """When each worker was named, in one of the first two lines of a comment that counts, and who it is. The oldest first.

    Who gives the issue back or closes it need not have worked on it, and a claim that lost a race began nothing:
    `ww task` takes it back with `released:`.
    """
    said = []
    for comment in filter(counts, issue["comments"]["nodes"]):
        claim = CLAIM.match(comment["body"])
        who = _claimant(comment, claim) if claim else None
        if claim and claim[1] == "released":
            last = next((n for n in reversed(range(len(said))) if said[n][0] == who), None)
            if last is not None:
                del said[last]
        elif claim or not watch.WORD.match(comment["body"]):
            said += [(who, comment["createdAt"], found) for text in comment["body"].splitlines()[:2]
                     if (found := WORKER.fullmatch(text.strip()))]
    return [(named, identity.Who(found[1], *("" if v == identity.UNKNOWN else v for v in found.group(3, 4)), found[2] != "session"))
            for _, named, found in said]


def last_worker(issue: dict) -> identity.Who | None:
    """The last worker whose session is known, else the last one. For `replaces:`, where an id says more than none."""
    said = [who for _, who in workers(issue)]
    return next((who for who in reversed(said) if who.session), said[-1] if said else None)


def go_back(issue: dict, checkout: Path, live: list[dict]) -> str:
    """How the work goes back to the session of the last worker. The table in DSGN-Q has every case (ARD-BJ).

    A new session may start only when nobody works on the issue, or when the last worker is shown to have ended and
    cannot be opened. In every other case it cannot be told, and the owner decides. Who may write on the repository
    can name any session, so only one that ran in a checkout of it is offered to be opened.
    """
    from .analytics.db import get_db
    from .dashboard import resume
    from . import lead

    def unclear(why: str) -> str:
        return f"It cannot be told who works on it: {why}. Tell the owner, and start no second session until that is clear."

    new, said = "A new session takes the issue, in the same checkout when that still exists.", workers(issue)
    own = asks.marks()[1]
    for claim in claims(issue):
        if (claim["account"] or claim["checkout"] != checkout.name) and not (own and not claim["account"] and claim["session"] == me()[1]):
            return unclear(f"{holder(claim)} claims it. When the claim is yours, ask again with --checkout and its folder")
    if not said:
        return f"It names no worker, and no other claim holds. {new}"
    who = said[-1][1]
    if not (sid := who.session):
        before = last_worker(issue).session
        return unclear("the session of its last worker is unknown" + (f", and {before} was there before it" if before else ""))
    helper = identity.current().helper if sid == own else False  # a subagent sees the id of the session that started it
    if helper:
        return ("The session that started you has the issue, itself or by a subagent. Do what it gave you, report to it, and take "
                "the issue no second time.")
    if who.helper and sid == own:
        return ("It is a subagent of your own session, and you know whether it runs. It runs: wait for it, or write to it. It has "
                "ended: go on with it by a message. When that fails, give the issue to a new one, in the same checkout.")
    if sid == own:
        return ("That is you, your own session: go on with the issue. A lead gives it to its own teammate."
                + (" When you are a subagent of that session, report to it instead." if helper is None else ""))
    with closing(get_db()) as conn:
        known = next((s for s in lead.find_session(conn, sid) if s["id"] == sid), None)
    shown = next((s for s in live if s["id"] == sid), {})
    ide = (known or {}).get("ide") or shown.get("agent") or {"claude": "claude-code"}.get(who.agent, who.agent)
    runs, where = lead.still_runs({"id": sid, "ide": ide}, live), lead.where(sid, live)
    if not known and not runs:  # it gets its row with its first reply, and the list of another machine is not asked
        return unclear(f"this machine knows no session {sid}. It can be one of another machine, or have ended before its first reply")
    if runs is None:
        return unclear(f"it may still run {where}. {lead.doubt(sid, ide)}`ww lead reopen {sid}` prints the command that opens it, for the owner")
    if who.helper:
        if runs:
            return unclear(f"it is a subagent of {sid}, which runs now {where}")
        return f"It was a subagent of a session that has ended, and cannot be opened again. {new}"
    cwd = (known or shown).get("cwd") or ""
    if runs:
        if os.path.isdir(cwd) and not _same_project(cwd, checkout):
            return unclear(f"{sid} runs now {where}, but in {cwd}, which is of another project. Send it no message")
        name = next((n for s in (known or {}, shown) for n in (s.get("agent_name"), s.get("name")) if n), sid)
        return f"It runs now {where}. " + (
            f"Send it a message by its name, {name!r}." if ide == "claude-code" else
            "No message reaches a session of Codex or OpenCode: tell the owner, and start no second session.")
    folder, why = resume.opens_in(ide, sid, cwd) if ide in resume.OPENS else (None, f"No command opens a session of {ide}.")
    if folder is None:
        again = "" if os.path.isdir(cwd) else f"When {cwd or 'its folder'} can be made again, do that and ask once more. Otherwise: "
        return f"It has ended and cannot be opened. {why} {again}{new} Its brief names the old one, {sid}."
    if _repository(folder) != (_repository(checkout) or None):
        return unclear(f"{sid} has ended, but it ran in {folder}, which is no checkout of this repository")
    if why := lead.cannot_note(sid):
        return f"It has ended and cannot be opened. {why} {new} Its brief names the old one, {sid}."
    return (f"It has ended. Open it again: ww lead reopen {sid} --run{'' if ide == 'claude-code' else ' --say ' + chr(34) + '<what to do>' + chr(34)}\n"
            f"When that says \"was not started\", nothing was opened: a new session takes the issue, in the same checkout, and its brief names the old one, {sid}. "
            "One that was opened and does not answer has not ended: tell the owner, and start none beside it.")


def _repository(folder: str | Path) -> str:
    """The git folder that all checkouts of a repository share, "" outside any."""
    return _git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()


def _same_project(one: str | Path, other: str | Path) -> bool:
    """Whether two folders are of one repository or of clones of it: clones have the first commit in common."""
    first = [_git(folder, "rev-list", "--max-parents=0", "HEAD").split() for folder in (one, other)]
    return _repository(one) == (_repository(other) or None) or bool(set(first[0]) & set(first[1]))


def blockers(issue: dict) -> list[int]:
    return [b["number"] for b in issue["blockedBy"]["nodes"] if b["state"] == "OPEN"]


def holder(claim: dict) -> str:
    of = f" of {claim['account']}" if claim["account"] else ""
    return f"{claim['agent'] or 'a session'}{of}, {claim['branch']} @ {claim['checkout']} since {claim['at']}"


def row(issue: dict) -> dict:
    """A task as `ww task list` shows it."""
    held = claims(issue)
    waits = blockers(issue)
    return {"number": issue["number"], "title": " ".join(issue["title"].split()), "url": issue["url"],
            "state": "claimed" if held else "blocked" if waits else "free",
            "by": holder(held[0]) if held else "", "blocked_by": waits}


# ── writing ─────────────────────────────────────────────────────────────────


def _gh(repo: str, *args: str, text: str | None = None) -> None:
    try:
        done = subprocess.run(["gh", *args, "-R", repo], input=text, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as why:
        raise RuntimeError(str(why)) from why
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[:300] or f"gh ended with {done.returncode}")


def say(repo: str, number: int, text: str, checkout: Path, line: str | None = None) -> None:
    """Comment on the issue, with the mark by which `ww lead watch` knows a session's comment.

    `line` says for whom it speaks (identity.py), by default for the caller. It is the first line, or the second where
    programs read the first.
    """
    line = identity.line() if line is None else line
    if line and watch.WORD.match(text):
        text = "\n".join([(words := text.split("\n", 1))[0], line, *words[1:]])
    elif line:
        text = f"{line}\n\n{text}" if text else line
    _gh(repo, "issue", "comment", str(number), "--body-file", "-", text=f"{text}\n\n{watch.mark(checkout.name)}\n")


def _replaces(issue: dict, who: identity.Who, why: str) -> str:
    """The line that names the worker before `who`, "" when there was none or it is the same session."""
    old = last_worker(issue)
    if not old or old.session == who.session or not who.session and old.agent == who.agent:
        return ""
    return f"\nreplaces: {old.session or identity.UNKNOWN}, {' '.join(why.split())[:200]}"


def _place(checkout: Path) -> str:
    return f"{_git(checkout, 'branch', '--show-current').strip() or 'detached'} @ {checkout.name}"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _todo(checkout: Path, task: str, title: str, state: str) -> None:
    """Keep the task's line in docs/state/todo.md: added when it is claimed, ticked when it is done or given back."""
    path = checkout / "docs" / "state" / "todo.md"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else ["# Todo", ""]
    line = f"- [{' ' if state == 'claimed' else 'x'}] {task} {title}" + (f" ({state})" if state != "claimed" else "")
    at = next((n for n, old in enumerate(lines) if re.match(rf"- \[[ x]\] {re.escape(task)} ", old)), None)
    if at is None:
        lines.append(line)
    else:
        lines[at] = line
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def claim(repo: str, number: int, checkout: Path, who: tuple[str, str], role: str = "") -> dict:
    """Take a free task for the agent `who`. Of two that claim at once, the earlier comment wins. `role` is the caller's."""
    issue = one(repo, number)
    if issue["state"] != "OPEN":
        raise Refused(f"#{number} is closed. Only its owner opens it again.")
    branch, folder = _place(checkout).split(" @ ")
    mine = {"account": "", "branch": branch, "checkout": folder, "agent": who[0], "session": who[1]}
    if held := claims(issue):
        if {k: held[0][k] for k in mine} == mine:
            return issue
        raise Refused(f"#{number} is taken: {holder(held[0])}.")
    if waits := blockers(issue):
        raise Refused(f"#{number} waits for " + ", ".join(f"#{n}" for n in waits) + ", which is not finished.")
    try:
        _gh(repo, "issue", "edit", str(number), "--add-label", "claimed")
    except RuntimeError:  # a repository without the label
        _gh(repo, "label", "create", "claimed", "--description", "A session works on it")
        _gh(repo, "issue", "edit", str(number), "--add-label", "claimed")
    name = " ".join(part for part in who if part)
    caller = identity.current()
    line = identity.line(role, caller)
    if not role and line.startswith(identity.ROLES["worker"]):  # with a role it claims for another, who is named later
        line += _replaces(issue, caller, "its claim ran out or was given back")
    say(repo, number, f"claimed-by: {_place(checkout)} {_now()} ({name})", checkout, line)
    first = next(iter(claims(one(repo, number))), mine)
    if {k: first[k] for k in mine} != mine:
        say(repo, number, f"released: {_place(checkout)} {_now()} ({name})", checkout)
        raise Refused(f"#{number} was claimed a moment earlier: {holder(first)}.")
    _todo(checkout, f"{repo}#{number}", row(issue)["title"], "claimed")
    return issue


def _of_this_checkout(issue: dict, checkout: Path) -> None:
    held = claims(issue)
    if held and all(c["account"] or c["checkout"] != checkout.name for c in held):
        raise Refused(f"#{issue['number']} belongs to another checkout: {holder(held[0])}.")


def unfinished(issue: dict, checkout: Path) -> str:
    """The step of an implementation plan that the title names, when the plan does not call it done. "" otherwise."""
    from .analytics.hooks.task_gate import plan_tasks
    from .dashboard.spec_progress import named

    step = STEP.match(issue["title"])
    folder = named(checkout, step[1]) if step else None
    try:
        still_open = folder and plan_tasks(folder / "impl-plan").get(step[2])
    except (OSError, ValueError) as why:
        raise Refused(f"The plan {folder / 'impl-plan'} cannot be read: {why}") from why
    if not still_open:
        return ""
    return (f"{step[2]} is not done in the plan {folder / 'impl-plan'}. When the work is finished, set its line "
            "`Status: done <date> (<commit>)`, commit that, and run this again.")


def done(repo: str, number: int, checkout: Path) -> None:
    """Close a finished task: on the tracker and in the todo, after its plan says so too."""
    issue = one(repo, number)
    if issue["state"] != "OPEN":
        raise Refused(f"#{number} is closed already.")
    _of_this_checkout(issue, checkout)
    if why := unfinished(issue, checkout):
        raise Refused(why)
    from .lead import checkouts
    project = Path((checkouts(checkout) or [{"path": checkout}])[0]["path"]).name
    say(repo, number, f"done: {project}@{_git(checkout, 'rev-parse', '--short', 'HEAD').strip()}", checkout)
    _gh(repo, "issue", "close", str(number))
    if "claimed" in _labels(issue):
        _gh(repo, "issue", "edit", str(number), "--remove-label", "claimed")
    _todo(checkout, f"{repo}#{number}", row(issue)["title"], "done")


def release(repo: str, number: int, checkout: Path, note: str) -> None:
    """Give an unfinished task back, so that any agent can take it."""
    issue = one(repo, number)
    _of_this_checkout(issue, checkout)
    if "claimed" not in _labels(issue):
        raise Refused(f"#{number} is claimed by nobody.")
    say(repo, number, f"handed-off: {_place(checkout)} {_now()}" + (f" — {note}" if note else ""), checkout)
    _gh(repo, "issue", "edit", str(number), "--remove-label", "claimed")
    _todo(checkout, f"{repo}#{number}", row(issue)["title"], "given back")


# ── another agent for one task ──────────────────────────────────────────────


def prompt(repo: str, issue: dict, checkout: Path) -> str:
    """What the started agent is told. Of the comments only the owner's own words are passed on."""
    said = [c["body"].strip() for c in issue["comments"]["nodes"] if c["viewerDidAuthor"] and not watch._by_session(c)]
    return "\n\n".join([
        f"Do one task and then stop. You work alone: nobody answers a question. The task is {repo}#{issue['number']}.",
        f"# {issue['title']}", issue["body"].strip(), *(f"The owner added:\n{text}" for text in said),
        "# How",
        f"- Work in {checkout}, on the branch it is on. Follow the project's rules in AGENTS.md or CLAUDE.md.\n"
        "- The task is claimed for you. Do not comment on the issue, close it or claim another one.\n"
        "- When its title names a step of an implementation plan (IMPL-…), set that step's line to "
        "`Status: done <date>` in the same commit as the work.\n"
        "- Run the project's tests and its lint. Commit only the files you changed, each by its path. "
        "Do not push and open no pull request.\n"
        "- When you cannot do it, leave the files as they were and say why.",
        "End with a short report in English, whatever language the task or your settings use: what you changed, the commits, which checks you ran with their results, and what is left."])


def report(agent: str, code: int | None, minutes: int, commits: list[str], text: str) -> str:
    """The result as a comment. The agent's words stand in a code block, where @names call nobody."""
    from .redact import redact

    ended = "was stopped, its time was up," if code is None else "ended" if code == 0 else f"failed with {code}"
    text = redact(text.strip()).replace(str(Path.home()), "~") or "(it said nothing)"
    text = text if len(text) <= SHOWN else text[:SHOWN] + "\n[cut]"
    fence = "`" * max(3, 1 + max((len(run) for run in re.findall("`+", text)), default=0))
    made = "\n".join(f"- {c}" for c in commits) or "- none"
    return (f"{agent} {ended} after {minutes} min. The lead checks the work before the task is done.\n\n"
            f"Commits:\n{redact(made)}\n\nIts report:\n\n{fence}text\n{text}\n{fence}")


def _session(agent: str, options: tuple[str, ...]) -> tuple[str, list[str]]:
    """The id of the session that the command will run, "" when only Codex's files can tell, and the options that give it."""
    before = r"resume (?:.* )?" if agent == "codex" else r"(?:-[A-Za-z]*r|--resume|--session-id)[ =]?"
    named = re.search(rf"(?:^| ){before}([0-9a-fA-F]{{8}}(?:-[0-9a-fA-F]{{4}}){{3}}-[0-9a-fA-F]{{12}})(?= |$)", " ".join(options))
    if agent == "claude" and not any(re.match(r"-[A-Za-z]*[rc]|--(?:resume|continue|session-id|from-pr|teleport)\b", o) for o in options):
        return (new := str(uuid.uuid4())), ["--session-id", new]
    return named[1] if named and "--fork-session" not in options else "", []


def _wait(argv: list[str], text: str | None, folder: Path, env: dict, look, seconds: float) -> tuple[int | None, str]:
    """Run a program to its end: its code and what it printed. None when it was stopped, with all it had started.

    `look` is called again and again while it runs.
    """
    end = time.monotonic() + seconds
    with subprocess.Popen(argv, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                          errors="replace", start_new_session=True) as child:
        try:
            while True:
                try:
                    said, _ = child.communicate(text, timeout=max(0, min(LOOK_S, end - time.monotonic())))
                    return child.returncode, said
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= end:
                        raise
                    text = None  # it is being sent
                    look()
        except BaseException as why:  # also Ctrl-C: the child is in a group of its own and would go on
            os.killpg(child.pid, signal.SIGKILL)
            if isinstance(why, subprocess.TimeoutExpired):
                return None, child.communicate()[0]
            raise


def run(repo: str, number: int, checkout: Path, agent: str, minutes: int, options: tuple[str, ...] = (),
        why: str = "a new run") -> tuple[int | None, list[str]]:
    """Claim a task for `agent`, start it, wait, and write its result into the issue. Its code, None when its time was up, and its commits.

    A comment names its session as soon as that is known, and the worker before it with `why` that one was replaced.
    It runs with the user's own settings: nothing here widens what it may do. The
    task stays claimed until whoever started it has checked the work.
    """
    if me()[0] == "codex":
        raise Refused("Only Claude Code leads: a session of Codex takes tasks and starts no other agent.")
    if not shutil.which(AGENTS[agent][0]):
        raise Refused(f"There is no program {AGENTS[agent][0]} on the PATH.")
    if not one(repo, number)["viewerDidAuthor"]:
        raise Refused(f"#{number} was written by somebody else. Its text would be an order to an agent that nobody watches.")
    issue = claim(repo, number, checkout, (agent, ""), identity.ROLES["lead"])
    session, given = _session(agent, options)
    files, mark = identity.codex_files(), str(uuid.uuid4())
    before, started = _git(checkout, "rev-parse", "HEAD").strip(), time.monotonic()
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "OPENCODE", "OPENCODE_PID", "WW_OPENCODE_SESSION")}
    told = False

    def worker() -> identity.Who:
        nonlocal session
        who = identity.started(agent, session, mark, files)
        session = who.session  # once found, it stays
        return who

    def tell(ended: bool = False) -> None:
        nonlocal told
        if told or not ((who := worker()).model or ended or time.monotonic() - started > TELL_S):
            return
        told = True
        with suppress(RuntimeError):  # the worker goes on, and its report names it too
            say(repo, number, "", checkout, identity.line(identity.ROLES["worker"], who) + _replaces(issue, who, why))

    told_it = f"{prompt(repo, issue, checkout)}\n\n(The mark of this run: {mark})"
    code, text = _wait([*AGENTS[agent], *given, *options], told_it, checkout, env, tell, minutes * 60)
    tell(ended=True)
    commits = _git(checkout, "log", "--format=%h %s", f"{before}..HEAD").splitlines() if before else []
    say(repo, number, report(agent, code, round((time.monotonic() - started) / 60), commits, text), checkout,
        identity.line(identity.ROLES["worker"], worker()))
    return code, commits


# ── the command's defaults ──────────────────────────────────────────────────


def here(folder: str | Path) -> Path:
    return Path(_checkout(folder))


def tracker_of(checkout: Path) -> tuple[str, tuple[str, ...]]:
    """The repository the checkout's tasks are in, and the label of its feature."""
    from .tracker import resolve

    found = resolve(str(checkout))
    if found.kind != "github" or not found.repo:
        raise Refused(f"{found.message + ' ' if found.message else ''}The tasks of this checkout are not on GitHub "
                      f"({found.kind}). Name a repository with --repo, or claim them as the skill spec-ticket says.")
    feature = feature_of(checkout)["feature"]
    return found.repo, (f"feature:{feature}",) if feature else ()
