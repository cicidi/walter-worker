"""`ww tmux` — enter a checkout's tmux session, and bring Claude Code sessions back after a restore (tmux DSGN-G)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import click


def session_name(text: str) -> str:
    """A name as tmux keeps it: it allows no dot and no colon, and puts _ in their place."""
    return text.replace(".", "_").replace(":", "_")


def literal(text: str) -> str:
    """A name or a folder for tmux to make something with: it reads #P in one as a format, and ## as a plain #."""
    return text.replace("#", "##")


def _tmux(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["tmux", "-u", *args], capture_output=True, text=True, check=False)
    except FileNotFoundError:
        raise click.ClickException("tmux is not installed.") from None


def _stands_in(name: str, checkout: Path) -> bool:
    """Whether the session was made in the checkout, or one of its panes is there now."""
    said = _tmux("list-panes", "-s", "-t", f"={name}:", "-F", "#{session_path}\n#{pane_current_path}").stdout
    return any(Path(line).resolve().is_relative_to(checkout) for line in said.splitlines() if line)


def _quietly(what: str, work) -> None:
    """Run what tmux calls by itself. It never fails towards tmux: an error goes to the log."""
    from . import tmux_sessions

    try:
        work()
    except Exception as error:  # noqa: BLE001
        said = (getattr(error, "stderr", "") or "").strip()
        try:
            tmux_sessions.log(f"{what}: {type(error).__name__}: {error} {said}".rstrip())
        except OSError:
            pass


def register_tmux(main_group: click.Group) -> None:
    @main_group.group("tmux")
    def tmux_group():
        """The tmux session of a checkout, and the Claude Code sessions in its panes."""

    @tmux_group.command("open")
    @click.argument("folder", default=".", type=click.Path(exists=True, file_okay=False))
    @click.option("--name", help="Another name than the checkout's folder")
    def open_cmd(folder, name):
        """Make or enter the tmux session of the checkout FOLDER is in (default: the current folder)."""
        from .dashboard.spec_progress import checkout_of

        checkout = checkout_of(Path(folder).resolve())
        name = session_name(name or checkout.name)
        if _tmux("has-session", "-t", f"={name}:").returncode:
            made = _tmux("new-session", "-d", "-s", literal(name), "-c", literal(str(checkout)))
            if made.returncode:
                raise click.ClickException(f"tmux made no session {name}: {made.stderr.strip()}")
        elif not _stands_in(name, checkout):
            raise click.ClickException(f"The tmux session {name} stands in another folder than {checkout}. "
                                       "Give this one a name of its own: --name <name>")
        enter = "switch-client" if os.environ.get("TMUX") else "attach-session"
        os.execvp("tmux", ["tmux", enter, "-t", f"={name}:"])

    @tmux_group.command("note")
    def note_cmd():
        """Write beside the last save which Claude Code session runs in which pane. tmux-resurrect calls it."""
        from . import tmux_sessions

        _quietly("note", tmux_sessions.note)

    @tmux_group.command("resume")
    @click.option("--list", "only_list", is_flag=True, help="Print what it would type, and type nothing")
    def resume_cmd(only_list):
        """Type the command that resumes each noted session into its pane, without Enter. Called after a restore."""
        from . import tmux_sessions

        _quietly("resume", lambda: tmux_sessions.resume(only_list, click.echo))
