"""`ww migrate` and `ww statusline` (install-and-uninstall DSGN-H, DSGN-X)."""
from __future__ import annotations

import io
import json
import os
import re
import runpy
import sys
from pathlib import Path

import click

from . import folder_move, migrate, old_layout, places

#: The status-line helper the old install copied to analytics/hooks/ in our folder.
STATUS_LINE = Path(__file__).parent / "analytics" / "hooks" / "status_line.py"


def keep_figures(figures) -> None:
    argv = sys.argv
    sys.argv = [str(STATUS_LINE), *figures]
    try:
        runpy.run_path(str(STATUS_LINE), run_name="__main__")
    finally:
        sys.argv = argv


def draw_status_line() -> None:
    """Print the status line. Whatever goes wrong, it says so in one line and never fails: this runs under every prompt."""
    from .analytics import draw_status

    try:
        said = sys.stdin.read()
        data = json.loads(said)
        cost, size = draw_status.real_cost(data), draw_status.window(data)
        click.echo(draw_status.draw(data, Path.home(), cost, size).encode("utf-8", "replace"))
        sys.stdin = io.StringIO(said)
        keep_figures([f"cost={cost}", f"window={size}"])
    except Exception as error:  # noqa: BLE001
        click.echo(f"ww statusline: {type(error).__name__}")


def switch_status_line(home: Path, on: bool, replace: bool, dry_run: bool = False) -> str:
    """Set or remove statusLine in Claude Code's settings.json. Returns what was done, in a sentence."""
    from . import backup
    from .adapters.claude import _write_json_atomic

    path = migrate.settings_path(home)
    try:
        held = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        held = None
    if not isinstance(held, dict):
        raise click.ClickException(f"{path} cannot be read as JSON. Nothing was changed.")
    ours = migrate.draws_status_line(held)
    if on and ours and "refreshInterval" in held["statusLine"]:
        return "The status line is already walter-worker's."
    if on and held.get("statusLine") and not ours and not replace:
        raise click.ClickException("You have a status line of your own, and it is kept. "
                                   "To replace it: ww statusline on --replace")
    if not on and not ours:
        return "The status line is not walter-worker's. Nothing was changed."
    if on and not os.access(places.folder() / "bin" / "ww", os.X_OK):
        raise click.ClickException(f"~/{places.folder().name}/bin/ww is not there, and the status line runs it. Install the "
                                   "walter-worker plugin and start a new session, then try again. Nothing was changed.")
    if dry_run:
        return (f"The status line would be switched {'on' if on else 'off'}, in {path}"
                + (f", to run: {migrate.draw_command()}" if on and not ours else "") + ". Nothing was changed.")
    # A label for each way, so that on and off in one second do not share a backup.
    saved = backup.snapshot([path], f"statusline-{'on' if on else 'off'}") if path.exists() else None
    if on:
        # Claude Code draws the line after a turn; every 5 seconds shows a mode another session set.
        held["statusLine"] = {"type": "command", "command": migrate.draw_command(), "padding": 0, "refreshInterval": 5,
                              **(held["statusLine"] if ours else {})}
    else:
        del held["statusLine"]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_json_atomic(path, held)
    except OSError as error:
        raise click.ClickException(f"{path} cannot be written: {error}") from None
    return (f"The status line is {'on' if on else 'off'}, in {path}."
            + (f" The file as it was: {saved}" if saved else ""))


def tell(report: old_layout.Report, dry_run: bool) -> None:
    """What `ww migrate` did, or would do: a line for each old entry, and below it what to know about it."""
    says = {"new": "Would add" if dry_run else "Added", "same": "Already there", "left": "Not converted",
            "kept": "Stays as it is today", "note": "From the file", "empty": "Holds no projects"}
    for item in report.items:
        click.echo("\n    ".join([f"{says[item.kind]}: {item.what}", *item.notes]))
    if not report.items:
        click.echo("Nothing to convert.")
    elif dry_run:
        click.echo("Nothing was changed.")
    if report.saved:
        new = "".join(f"\n    {path}" for path in report.written)
        click.echo(f"The old files are in {report.saved}. To go back: ww restore {report.saved.name}"
                   + (f"\nThat leaves the files that are new; delete them by hand:{new}" if new else ""))


def register_migrate(main_group: click.Group) -> None:
    @main_group.group("migrate", invoke_without_command=True)
    @click.option("--dry-run", is_flag=True, help="Say what would be converted and write nothing.")
    @click.pass_context
    def migrate_group(ctx: click.Context, dry_run: bool):
        """Bring the projects and features of an older install into today's form.

        Reads project-registry.yaml and features/<name>/feature.yaml in walter-worker's
        folder. The old files are copied to its backups/ first. What today's files say is
        never overwritten, and an entry that cannot be converted stays where it is; then the
        exit status is 1. The commands below are for other parts of an older install.
        """
        if ctx.invoked_subcommand:
            if dry_run:
                raise click.UsageError(f"Write it behind the command: ww migrate {ctx.invoked_subcommand} --dry-run")
            return
        try:
            report = old_layout.migrate(dry_run)
        except old_layout.NoBackup as why:
            raise click.ClickException(f"The backup could not be written: {why}. Nothing was changed.") from None
        tell(report, dry_run)
        if any(item.kind == "left" for item in report.items):
            sys.exit(1)

    @migrate_group.command("check")
    @click.option("--plugin-root", type=click.Path(path_type=Path),
                  help="The walter-worker plugin's folder; default CLAUDE_PLUGIN_ROOT or installed_plugins.json.")
    def check(plugin_root: Path | None):
        """Print {"old": true|false, "message": "..."}: is the old install still here, and what to do."""
        click.echo(json.dumps(migrate.check(Path.home(), plugin_root)))

    @migrate_group.command("names")
    @click.option("--folder", is_flag=True,
                  help="First move walter-worker's folder from its older name to ~/.ww. A link stays at the older name, so "
                       "open sessions go on. Nothing else ever moves it.")
    @click.option("--dry-run", is_flag=True, help="Say what would be changed and change nothing.")
    def names(folder: bool, dry_run: bool):
        """Let what is installed use today's names: the status line, the services, the tmux files and the links in ~/.local/bin.

        Runs after each build, without --folder.
        """
        try:
            done = folder_move.move(dry_run) if folder else []
        except folder_move.MoveError as error:
            raise click.ClickException(str(error)) from None
        # A dry run has not moved the folder: it is told where that would be.
        after = Path.home() / places.FOLDER if done and dry_run else None
        done += migrate.to_the_new_name(Path.home(), after, dry_run)
        click.echo("\n".join(f"{'Would change' if dry_run else 'Now'}: {line}" for line in done) or "Nothing runs the old name.")
        if dry_run:
            click.echo("Nothing was changed.")

    @main_group.command("statusline", context_settings={"ignore_unknown_options": True})
    @click.argument("figures", nargs=-1, type=click.UNPROCESSED)
    def statusline(figures):
        """The text under the prompt of Claude Code. on: show walter-worker's, off: take it away again.

        on and off change statusLine in Claude Code's settings.json, after a
        backup; a status line of your own is only replaced with `on --replace`.
        With --dry-run they say what would be changed and change nothing.
        draw is what the setting runs: it prints the status line from the JSON
        on standard input and keeps the figures for the dashboard. A status line
        of your own can keep them too: hand the same JSON to `ww statusline`,
        or use `ww statusline codex [SESSION_ID]` for the Codex terminal view.
        Claude integrations that calculate their own cost and window can pass
        cost=... and window=... without printing anything.
        """
        words = {word for word in figures if "=" not in word}
        if words - {"--dry-run"} in ({"on"}, {"on", "--replace"}, {"off"}):
            click.echo(switch_status_line(Path.home(), "on" in words, "--replace" in words, "--dry-run" in words))
        elif words == {"draw"}:
            draw_status_line()
        elif figures and figures[0] == "codex" and len(figures) <= 2:
            from .analytics import draw_status

            session = figures[1] if len(figures) == 2 else os.environ.get("CODEX_THREAD_ID", "")
            if session and not re.fullmatch(r"[\w-]{1,100}", session):
                raise click.UsageError("Expected a Codex session ID")
            data = draw_status.codex_status(draw_status.here(), session)
            click.echo(draw_status.draw(data, Path.home(), None, None))
        elif words or sys.stdin.isatty():
            raise click.UsageError("Say one of: on, on --replace, off (each also with --dry-run), draw, codex [SESSION_ID]. See ww statusline --help.")
        else:
            keep_figures(figures)
