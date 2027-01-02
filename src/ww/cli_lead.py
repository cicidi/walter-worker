"""`ww lead` — the brief of a feature's lead and the commands that open sessions (walter-worker-swarm design)."""

from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path

import click

from .inbox import inbox_cmd
from .watch import watch_cmd


def _catalog() -> list[dict]:
    from .config import load_project_catalog
    return [{"name": p.name, "local_path": p.local_path} for p in load_project_catalog().projects]


def _live() -> list[dict]:
    from . import lead
    return lead.live_now()


def _in_terminal() -> bool:
    return sys.stdin.isatty()


def _choose(inside: list[Path]) -> Path:
    """Ask which checkout of a folder that only holds checkouts the lead works in: a lead has one (PRD-H)."""
    from . import lead

    click.echo("This folder holds checkouts and is none itself. A lead works in one checkout: "
               "type its number, or pass --checkout <folder>.", err=True)
    for number, at in enumerate(inside, 1):
        feature = lead.feature_of(at)["feature"]
        state = "not ready" if lead.missing(at) else "ready, spec not complete" if lead.unwritten(at, feature) else "ready"
        click.echo(f"  {number}. {at.name}  [{feature or 'no feature'}]  {state}", err=True)
    return inside[click.prompt("Which one", type=click.IntRange(1, len(inside)), err=True) - 1]


def _only_here(wanted: str, found: list[dict]) -> None:
    """`--run` starts a session by a name only when exactly one of this checkout has it: a teammate name such as issue-170
    can be in every checkout. A whole id counts everywhere (review of cicidi/walter-worker#435)."""
    from . import lead

    here = lead._checkout(Path.cwd())
    ours = list(dict.fromkeys(s["id"] for s in found if s["cwd"] and lead._checkout(s["cwd"]) == here))
    if not ours:
        raise click.ClickException(
            f"{wanted!r} is no session of this checkout, {here}; the newest of that name, {found[0]['id']}, is one of another "
            f"checkout ({found[0]['cwd'] or 'an unknown folder'}). By a name --run starts only a session of this checkout: give its whole id.")
    if len(ours) > 1:
        raise click.ClickException(f"{len(ours)} sessions of this checkout are called {wanted!r}. Give the whole id of one:\n  "
                                   + "\n  ".join(ours))


def register_lead(main_group: click.Group) -> None:
    @main_group.group("lead")
    def lead_group():
        """The brief of one feature, and the commands that start its lead or reopen a session."""

    @lead_group.command("brief")
    @click.option("--json", "as_json", is_flag=True, help="The same data as JSON")
    @click.option("--days", type=click.IntRange(min=1), default=None, help="Sessions of the last N days (default 10)")
    @click.option("--all", "everything", is_flag=True, help="Sessions of all time")
    def brief_cmd(as_json, days, everything):
        """The feature of this checkout: where it stands, and its recent sessions, the newest first. Reads only."""
        from . import lead
        from .analytics.db import get_db

        root = Path(lead._checkout(Path.cwd()))
        if not (root / ".git").exists():
            inside = [f"  {at}  [{lead.feature_of(at)['feature'] or 'no feature'}]" for at in lead.held(root)]
            raise click.ClickException(f"{root} is no checkout. A lead manages one feature: run this in the feature's checkout."
                                       + ("".join("\n" + line for line in ["This folder holds:", *inside]) if inside else ""))
        conn = get_db()
        data = lead.brief(conn, _live(), root, None if everything else (days or lead.DAYS))
        conn.close()
        click.echo(json.dumps(data, ensure_ascii=False, indent=1) if as_json else lead.render(data), nl=as_json)

    @lead_group.command("reopen")
    @click.argument("session")
    @click.option("--run", "run_it", is_flag=True,
                  help="Start it in a new window of the tmux session of the checkout's teammates, and print its name")
    @click.option("--say", default="", metavar="TEXT", help="With --run: the session's first message. No other way reaches Codex or OpenCode")
    def reopen_cmd(session, run_it, say):
        """Print the command that resumes SESSION (an id, its start, or a name) in tmux, in its checkout. Runs nothing.

        It can be a session of Claude Code, Codex or OpenCode. A name means a session of the checkout this is run in,
        when that has one; the others are listed. With --run
        it starts the session itself, in the tmux session <project>-<folder>-swarm, and types into no pane.
        """
        from . import lead
        from .analytics.db import get_db
        from .dashboard import resume

        if say and not run_it:
            raise click.UsageError("--say gives a text to a session that --run starts.")
        if say and (why := lead.unfit(say)):
            raise click.ClickException(f"Nothing was started: {why}.")
        conn = get_db()
        found = lead.find_session(conn, session, Path.cwd())
        conn.close()
        if not found:
            raise click.ClickException(f"No session has the id or the name {session!r}.")
        if run_it and found[0]["id"] != session:
            _only_here(session, found)
        live = _live()
        runs = lead.still_runs(found[0], live)
        if runs:
            raise click.ClickException(f"{found[0]['name'] or found[0]['id']} runs now {lead.where(found[0]['id'], live)}. "
                                       "Send it a message, or look at its window, instead of opening it a second time.")
        if found[0]["ide"] not in resume.OPENS:
            raise click.ClickException(f"{found[0]['id']} is a session of {found[0]['ide']}, which this command cannot reopen.")
        folder, why = resume.opens_in(found[0]["ide"], found[0]["id"], found[0]["cwd"] or "")
        if runs is None:
            said = (f"It cannot be told whether {found[0]['id']} still runs {lead.where(found[0]['id'], live)}, and two would change "
                    "the same files. " + lead.doubt(found[0]["id"], found[0]["ide"]))
            if folder is None:
                raise click.ClickException(f"{said}Nor can it be opened: {why}")
            if run_it:
                raise click.ClickException(f"{said}When the owner has made sure that it does not work on, this opens it:\n"
                                           + lead.reopen_command({**found[0], "cwd": folder}, live))
            click.echo(f"{said}Make sure first that it does not work on.", err=True)
        if len({s["id"] for s in found}) > 1 and found[0]["id"] != session:
            click.echo(f"{len(found)} sessions match; this is the newest, those of this checkout first. The others:", err=True)
            for other in found[1:6]:
                click.echo(f"  {other['id']}  {other['name'] or ''}  {other['cwd'] or ''}", err=True)
        if folder is None:
            raise click.ClickException(f"{found[0]['id']}, of {found[0]['cwd'] or 'an unknown folder'}: {why}")
        if run_it and found[0]["id"] != session and lead._checkout(folder) != lead._checkout(Path.cwd()):
            # The transcript can have moved: what counts is the folder it is really started in (review of #435).
            raise click.ClickException(
                f"{session!r} would start in {folder}, of another checkout than this one, {lead._checkout(Path.cwd())}. "
                f"By a name --run starts only a session of this checkout: give its whole id, {found[0]['id']}.")
        if not run_it:
            click.echo(lead.reopen_command({**found[0], "cwd": folder}, live))
            return
        root = lead._checkout(folder)
        team = lead.team_session(root, lead.project_at(root, _catalog()))
        if (why := lead.reopen_in({**found[0], "cwd": folder}, team, say)) in lead.MAYBE_OPEN:
            raise click.ClickException(f"It cannot be told whether {found[0]['id']} runs: {why}. Start no second one.")
        if why:  # nothing was opened: with these words a new session may take its work (skill lead-watch)
            raise click.ClickException(f"{found[0]['id']} was not started: {why}")
        # Claude Code lists a teammate under its name in the team, not under its title (tried 2027-01-02).
        name = found[0]["agent_name"] or found[0]["name"] or found[0]["id"]
        given = "It was given your text. " if say else ""
        by = ("Send it a message by that name." if found[0]["ide"] == "claude-code" else
              "No message of yours reaches it: look at its window." if say else
              "It waits at its prompt, and no message of yours reaches it: --say gives it a text as it opens.")
        click.echo(f"{name!r} (id {found[0]['id']}) runs again in {folder}, in a new window of the tmux session {team}. {given}{by}")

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
        feature = lead.feature_of(root)["feature"]
        if shut := lead.gate(root, feature):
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
        if absent := lead.unwritten(root, feature):
            click.echo(f"The spec of {feature} is not complete: docs/features/{feature}/ lacks {', '.join(absent)}. "
                       "Better talk the spec through before a lead hands out work. This is a hint: a lead can start without it.", err=True)
            if not only_print and _in_terminal():
                click.confirm("Start the lead now", default=True, abort=True, err=True)
        project = lead.project_at(root, _catalog())
        argv = lead.start_argv(root, panes=not no_panes, checked=not no_task_hook, project=project)
        if not no_panes:
            click.echo("The teammates' panes go to a tmux session of their own. To see them: "
                       f"tmux switch-client -t {shlex.quote(lead.team_session(root, project))}", err=True)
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
    lead_group.add_command(watch_cmd)
