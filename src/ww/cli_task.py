"""`ww task` — take, finish and hand out the tasks of the tracker (walter-worker-swarm DSGN-Q)."""
from __future__ import annotations

import functools
import json
import sys
from pathlib import Path

import click

from . import identity, tasks
from .watch import _repo


def _at_the_tracker(command):
    """The options every command has, and its refusals as errors of the command line."""
    @click.option("--repo", default=None, callback=lambda c, p, v: v and _repo(c, p, v), help="owner/name (default: the tracker of the checkout)")
    @click.option("--checkout", "-p", default=".", type=click.Path(exists=True, file_okay=False), help="The checkout (default: current)")
    @functools.wraps(command)
    def wrapped(repo, checkout, **rest):
        checkout = tasks.here(checkout)
        try:
            return command(repo=repo or tasks.tracker_of(checkout)[0], checkout=checkout, own=not repo, **rest)
        except (tasks.Refused, RuntimeError) as why:
            raise click.ClickException(str(why)) from why
    return wrapped


def register_task(main_group: click.Group) -> None:
    @main_group.group("task")
    def task_group():
        """The tasks of the tracker, for whichever agent is free: Claude Code, Codex, OpenCode or a person."""

    @task_group.command("list")
    @_at_the_tracker
    @click.option("--label", "labels", multiple=True, help="Only tasks with this label (default: those of the checkout's feature)")
    @click.option("--json", "as_json", is_flag=True, help="The same as JSON")
    def list_cmd(repo, checkout, own, labels, as_json):
        """The open tasks: free, blocked by another one, or claimed and by whom. Reads only."""
        labels = labels or (tasks.tracker_of(checkout)[1] if own else ())
        rows = [tasks.row(i) for i in tasks.open_tasks(repo, labels)]
        if as_json:
            click.echo(json.dumps(rows, ensure_ascii=False, indent=1))
            return
        click.echo(f"{repo}{' ' + ' '.join(labels) if labels else ''}: {len(rows)} open, "
                   f"{sum(r['state'] == 'free' for r in rows)} free")
        for r in rows:
            why = f" by {r['by']}" if r["by"] else " by " + ", ".join(f"#{n}" for n in r["blocked_by"]) if r["blocked_by"] else ""
            click.echo(f"#{r['number']} {r['state']}{why}: {r['title']}")

    @task_group.command("claim")
    @click.argument("number", type=click.IntRange(min=1))
    @_at_the_tracker
    def claim_cmd(number, repo, checkout, own):
        """Take a free task for this session, and print it. It gets a line in docs/state/todo.md."""
        issue = tasks.claim(repo, number, checkout, tasks.me())
        click.echo(f"{repo}#{number} is yours. When it is finished: ww task done {number}. To give it back: ww task release {number}.\n")
        by = "you, the owner" if issue["viewerDidAuthor"] else f"{(issue['author'] or {}).get('login', 'a deleted account')}, NOT THE OWNER"
        click.echo(f"# {issue['title']}\n(written by {by})\n\n{issue['body']}")

    @task_group.command("done")
    @click.argument("number", type=click.IntRange(min=1))
    @_at_the_tracker
    def done_cmd(number, repo, checkout, own):
        """Close a finished and committed task. A step of a plan must be marked done there first."""
        tasks.done(repo, number, checkout)
        click.echo(f"{repo}#{number} is done.")

    @task_group.command("release")
    @click.argument("number", type=click.IntRange(min=1))
    @_at_the_tracker
    @click.option("--note", default="", help="What the next one has to know")
    def release_cmd(number, repo, checkout, own, note):
        """Give an unfinished task back."""
        tasks.release(repo, number, checkout, note)
        click.echo(f"{repo}#{number} is free again.")

    @task_group.command("run", context_settings={"ignore_unknown_options": True})
    @click.argument("number", type=click.IntRange(min=1))
    @click.argument("options", nargs=-1, type=click.UNPROCESSED)
    @_at_the_tracker
    @click.option("--with", "agent", required=True, type=click.Choice(sorted(tasks.AGENTS)), help="The agent that does it")
    @click.option("--minutes", type=click.IntRange(min=1), default=60, show_default=True, help="Stop it after this long")
    @click.option("--why", default="a new run", show_default=True, help="Why it replaces the worker that the issue names, when there is one")
    def run_cmd(number, options, repo, checkout, own, agent, minutes, why):
        """Start another agent for one task that the owner wrote, wait for it, and write its result into the issue.

        It works in the checkout with your own settings of that agent. OPTIONS after -- go to its command, such as
        `-- --sandbox workspace-write`. The task stays claimed: check the work, then `ww task done` or `ww task release`.
        """
        code, commits = tasks.run(repo, number, Path(checkout), agent, minutes, options, why)
        click.echo(f"{agent} {'was stopped, its time was up' if code is None else f'ended with {code}'} and made {len(commits) or 'no'} commit{'s' * (len(commits) != 1)}. Its report is in {repo}#{number}. "
                   f"Check the work, then: ww task done {number}, or ww task release {number}.")
        sys.exit(1 if code is None else code)

    @task_group.command("worker")
    @click.argument("number", type=click.IntRange(min=1))
    @_at_the_tracker
    def worker_cmd(number, repo, checkout, own):
        """Who worked on an issue last, and how the work goes back to that session. Reads only."""
        from .cli_lead import _live

        who = tasks.last_worker(tasks.one(repo, number))
        if who:
            click.echo(identity.line(identity.ROLES["worker"], who))
        click.echo(tasks.go_back(who, checkout, _live()) if who else f"{repo}#{number} names no worker. A new session can take it.")

    @task_group.command("whoami")
    @click.option("--as", "role", type=click.Choice(sorted(identity.ROLES)), help="The role (default: lead in a session with a lead's skill, else worker)")
    def whoami_cmd(role):
        """Print the line that a comment of this session on GitHub begins with: role, agent, session and model. Reads only."""
        line = identity.line(identity.ROLES.get(role, ""))
        if not line:
            raise click.ClickException("This is no session of an agent. A comment without the line is the owner's own.")
        click.echo(line)
