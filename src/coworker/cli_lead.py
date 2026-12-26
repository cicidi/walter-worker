"""`coworker lead` — the tech lead's brief and the commands that open sessions (walter-worker-swarm design)."""

from __future__ import annotations

import json
import os
import shlex
from pathlib import Path

import click

from .inbox import inbox_cmd


def _catalog() -> list[dict]:
    from .config import load_project_catalog
    return [{"name": p.name, "local_path": p.local_path} for p in load_project_catalog().projects]


def _live() -> list[dict]:
    from . import lead
    return lead.live_now()


def _choose(inside: list[Path]) -> Path:
    """Ask which checkout of a folder that only holds checkouts the lead works in: a lead has one (PRD-H)."""
    from . import lead

    click.echo("This folder holds checkouts and is none itself. A lead works in one checkout: "
               "type its number, or pass --checkout <folder>.", err=True)
    for number, at in enumerate(inside, 1):
        state = "ready" if not lead.missing(at) else "not ready"
        click.echo(f"  {number}. {at.name}  [{lead.feature_of(at)['feature'] or 'no feature'}]  {state}", err=True)
    return inside[click.prompt("Which one", type=click.IntRange(1, len(inside)), err=True) - 1]


def register_lead(main_group: click.Group) -> None:
    @main_group.group("lead")
    def lead_group():
        """The tech lead's brief, and the commands that start a worktree lead or reopen a session."""

    @lead_group.command("brief")
    @click.option("--json", "as_json", is_flag=True, help="The same data as JSON")
    @click.option("--days", type=click.IntRange(min=1), default=None, help="Sessions of the last N days (default 10)")
    @click.option("--all", "everything", is_flag=True, help="Sessions of all time")
    @click.option("--project", "name", default=None, help="A project of the catalog (default: the one of this folder)")
    def brief_cmd(as_json, days, everything, name):
        """One project: its checkouts and features, and its recent sessions, the newest first. Reads only.

        In a folder of no catalog project it prints the names of the catalog's projects.
        """
        from . import lead
        from .analytics.db import get_db

        catalog = _catalog()
        names = [entry["name"] for entry in catalog]
        if name and name not in names:
            raise click.ClickException(f"No project of the catalog is named {name!r}. It has: {', '.join(names) or 'none'}")
        name = name or lead.project_at(Path.cwd(), catalog)
        if not name:
            click.echo(json.dumps({"projects": names}, ensure_ascii=False, indent=1) if as_json else "\n".join(
                ["This folder belongs to no project of the catalog. Name one with --project:", *(f"- {n}" for n in names)]))
            return
        conn = get_db()
        data = lead.brief(conn, catalog, _live(), name, None if everything else (days or lead.DAYS))
        conn.close()
        click.echo(json.dumps(data, ensure_ascii=False, indent=1) if as_json else lead.render(data), nl=as_json)

    @lead_group.command("reopen")
    @click.argument("session")
    def reopen_cmd(session):
        """Print the command that resumes SESSION (an id, its start, or a name) in a tmux pane of its checkout. Runs nothing.

        A name means a session of the checkout this is run in, when that has one; the others are listed.
        """
        from . import lead
        from .analytics.db import get_db

        conn = get_db()
        found = lead.find_session(conn, session, Path.cwd())
        conn.close()
        if not found:
            raise click.ClickException(f"No session has the id or the name {session!r}.")
        live = _live()
        now = next((s for s in live if s["id"] == found[0]["id"] and s.get("state") != "ended"), None)
        if now:
            raise click.ClickException(
                f"{found[0]['name'] or found[0]['id']} runs now ({now.get('state')}, tmux {now.get('tmux') or 'unknown'}). "
                "Send it a message instead of opening it a second time.")
        if found[0]["ide"] != "claude-code":
            raise click.ClickException(f"{found[0]['id']} is a session of {found[0]['ide']}, which this command cannot reopen.")
        if len({s["id"] for s in found}) > 1 and found[0]["id"] != session:
            click.echo(f"{len(found)} sessions match; this is the newest, those of this checkout first. The others:", err=True)
            for other in found[1:6]:
                click.echo(f"  {other['id']}  {other['name'] or ''}  {other['cwd'] or ''}", err=True)
        click.echo(lead.reopen_command(found[0], live))

    @lead_group.command("tell")
    @click.argument("session")
    @click.argument("text")
    def tell_cmd(session, text):
        """Type TEXT, one line, into the pane of the running SESSION as its user's message, and press Enter.

        SESSION is an id, its first 8 signs or more, or the name of a session of this checkout. Only an empty
        prompt line is typed into: with a question or a permission prompt on the screen nothing is sent.
        """
        from . import lead
        from .analytics.db import get_db

        conn = get_db()
        found, why = lead.addressee(conn, _live(), session, Path.cwd())
        conn.close()
        if not found:
            raise click.ClickException(f"Nothing was sent: {why}")
        if why := lead.tell(found["id"], text):
            raise click.ClickException(why)
        click.echo(lead.told(found))

    @lead_group.command("start")
    @click.option("--no-panes", is_flag=True, help="Start outside tmux: teammates then run inside the lead, without panes")
    @click.option("--print", "only_print", is_flag=True, help="Print the command and do not run it; for another folder, the tmux step that goes there first")
    @click.option("--checkout", default=".", type=click.Path(exists=True, file_okay=False), help="The checkout (default: current)")
    @click.option("--replace", is_flag=True, help="Start although a lead is recorded as running in the checkout, for one that died")
    @click.option("--no-task-hook", is_flag=True, help="Leave out the hook that refuses a task the plan does not have, for when the hook itself is at fault")
    def start_cmd(no_panes, only_print, checkout, replace, no_task_hook):
        """Start a worktree lead in a checkout: agent teams on, the task tools on, named <folder>-lead."""
        from . import lead

        root = Path(checkout).resolve()
        inside = lead.held(root)
        if inside:
            root = _choose(inside)
        lacks = lead.missing(root)
        if lacks:
            raise click.ClickException(f"A lead cannot hand out work in {root}:\n  - " + "\n  - ".join(lacks))
        if shut := lead.gate(root, lead.feature_of(root)["feature"]):
            raise click.ClickException(shut)
        if not replace and (other := lead.running_lead(_live(), root, os.environ.get("CLAUDE_CODE_SESSION_ID", ""))):
            raise click.ClickException(
                f"A lead runs now in {root}: {other.get('name') or 'no name'} (id {other['id'][:8]}, {other['state']}, "
                f"tmux {other.get('tmux') or 'unknown'}). A checkout has one lead. If that one died, pass --replace.")
        elsewhere = root != Path.cwd()
        if not lead.in_tmux() and not no_panes and not (only_print and elsewhere):
            raise click.ClickException(
                "This shell is not inside tmux, so the teammates would get no panes of their own. "
                "Run it in a tmux window, or pass --no-panes to keep the teammates inside the lead.")
        argv = lead.start_argv(root, panes=not no_panes, checked=not no_task_hook)
        click.echo("A wider pane for the lead (optional, not installed; it changes every split of every "
                   "tmux session of this server): " + lead.LAYOUT_HOOK, err=True)
        if only_print:
            if elsewhere and not no_panes:
                click.echo("1. Go to the checkout's tmux session; it is made when there is none:", err=True)
                click.echo(lead.enter_command(root))
                click.echo("2. There, at a shell prompt (open a new window when the pane is in use), start the lead:", err=True)
            click.echo((f"cd {shlex.quote(str(root))} && " if elsewhere else "") + shlex.join(argv))
            return
        os.chdir(root)
        os.execvp(argv[0], argv)

    lead_group.add_command(inbox_cmd)

    @lead_group.command("greet", hidden=True)
    @click.argument("folder")
    def greet_cmd(folder):
        """What the session-start hook tells a session started in FOLDER, when that makes it a tech lead; else nothing."""
        from .facts import tech_lead

        if line := tech_lead(folder):
            click.echo(line)
