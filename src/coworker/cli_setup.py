"""`coworker setup`: tmux, its plugins and configuration, and the Claude status bar (install-and-uninstall DSGN-S)."""
from __future__ import annotations

import sys
from pathlib import Path

import click

from . import setup_steps


def _stdin_is_tty() -> bool:
    return sys.stdin.isatty()


def register_setup(main_group: click.Group) -> None:
    @main_group.command("setup")
    @click.option("--dry-run", is_flag=True, help="Print the steps and change nothing.")
    @click.option("--yes", is_flag=True, help="Do not ask whether to go on. What needs sudo is then printed and not "
                                              "run, and what you made yourself is kept.")
    @click.option("--remove", is_flag=True, help="Take setup's work out again.")
    def setup_cmd(dry_run: bool, yes: bool, remove: bool):
        """Set up the terminal: tmux, its two plugins, walter-worker's tmux configuration, claude-tmux and the
        Claude status bar.

        Shows what is there and what it would do, and asks once. It asks again
        before it uses sudo and before it changes something you made. Files of
        yours are backed up first. It can be run again at any time.
        """
        home = Path.home()
        steps = setup_steps.remove_steps(home) if remove else setup_steps.setup_steps(home)
        for step in steps:
            click.echo(f"{step.name + ':':15}{step.says}")
            for note in step.notes:
                click.echo(f"{'':15}{note}")
        click.echo()
        if dry_run:
            click.echo("Nothing was changed.")
            return
        failed = any(step.failed for step in steps)
        work = any(step.act and not step.choice for step in steps)
        if not work and (yes or not any(step.choice for step in steps)):
            click.echo("Nothing to do.")
            sys.exit(int(failed))
        if not yes:
            if not _stdin_is_tty():
                click.echo("Nothing was changed: there is no terminal to ask on. Run it in a terminal, or with --yes.")
                return
            if work and not click.confirm("Do this?"):
                click.echo("Nothing was changed.")
                return

        def ask(question: str) -> bool:
            return not yes and click.confirm(question)

        for step in steps:
            if step.act and not (step.choice and yes) and not step.act(ask):
                failed = True
                if remove:
                    click.echo("Stopped here, so that nothing is lost. Put it right and run it again.")
                    break
        sys.exit(int(failed))
