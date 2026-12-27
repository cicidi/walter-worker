"""`ww purge`: delete all walter-worker data, only after the user types yes (DSGN-G, PRD-G)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import NoReturn

import click

from . import purge


def _stdin_is_tty() -> bool:
    return sys.stdin.isatty()


def _confirmed() -> bool:
    """True only when a person at a terminal types yes. Any other answer, EOF or no terminal: False."""
    if not _stdin_is_tty():
        click.echo("purge needs a terminal to ask on; piped or redirected input is not an answer.", err=True)
        return False
    click.echo("Type yes to delete all of this: ", nl=False)
    try:
        answer = sys.stdin.readline()
    except (OSError, KeyboardInterrupt):
        answer = ""
    return answer.strip().lower() == "yes"


def _refuse(exc: Exception) -> NoReturn:
    said = str(exc)
    click.echo(said if isinstance(exc, purge.PurgeError) else f"{said}. Nothing was deleted.", err=True)
    sys.exit(1)


def register_purge(main_group: click.Group) -> None:
    @main_group.command("purge")
    @click.option("--dry-run", is_flag=True, help="Only list what purge would delete.")
    def purge_cmd(dry_run: bool):
        """Delete all walter-worker data on this machine: ~/.ww/ with the link to it, the links to the program, the services and the blocks in CLAUDE.local.md files. Asks first."""
        home = Path.home()
        try:
            blocking = purge.blockers(home)
        except (purge.PurgeError, OSError, subprocess.SubprocessError) as exc:
            _refuse(exc)
        if blocking:
            click.echo("walter-worker is still in use on this machine. Run this first, in this order. Purge "
                       "would delete what these commands need, or the next session start would rebuild it:", err=True)
            for cmd in blocking:
                click.echo(f"  {cmd}", err=True)
            if not dry_run:
                click.echo("Nothing was deleted.", err=True)
                sys.exit(1)
            click.echo("", err=True)
        try:
            plan = purge.plan(home)
        except (purge.PurgeError, OSError, subprocess.SubprocessError) as exc:
            _refuse(exc)
        if plan.empty():
            click.echo("Nothing to purge: no walter-worker data on this machine.")
            return
        for line in purge.describe(plan):
            click.echo(line)
        if dry_run:
            return
        click.echo("")
        if not _confirmed():
            click.echo("Nothing was deleted.")
            sys.exit(1)
        # Worked out before our folder goes: nothing below may import a module.
        notes = purge.closing_notes(home)
        problems = purge.execute(plan, home)
        out = ["", "Purged." if not problems else "Purged, except:"]
        out += [f"  {p}" for p in problems] + notes
        sys.stdout.write("\n".join(out) + "\n")
        sys.stdout.flush()
        if problems:
            sys.exit(1)
