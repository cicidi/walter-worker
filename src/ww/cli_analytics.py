"""Analytics commands for the Coworker CLI."""

from __future__ import annotations

import click
from rich.console import Console
from rich.markup import escape

from . import places

console = Console()


def register_analytics(main_group: click.Group) -> None:
    """Register analytics subcommands on the main CLI group."""

    @main_group.group()
    def analytics():
        """Analytics database and dashboard commands."""
        pass

    @analytics.command("create-db")
    def analytics_create_db():
        """Initialize analytics SQLite database."""
        from .analytics.db import init_db
        init_db()
        console.print("[green]Analytics database initialized.[/green]")

    @analytics.command("import")
    def analytics_import():
        """Import every session source (Claude JSONL, hooks, OpenCode) into SQLite.

        This ran only the hook importer, so Claude transcripts and OpenCode were
        never read by the command the docs point to.
        """
        from .analytics.auto_import import run_once
        stats = run_once(verbose=True)
        console.print(f"[green]Imported:[/green] {stats}")

    @analytics.command("repair")
    @click.option("--db", default=None, help="Path to analytics database")
    def analytics_repair(db):
        """Back up analytics.db, remove seed/duplicate rows, normalize and re-import."""
        from .analytics.repair import repair
        repair(db)

    @analytics.command("daemon")
    def analytics_daemon():
        """Run auto-import daemon — polls every 30 minutes for new sessions."""
        from .analytics.auto_import import run_daemon
        run_daemon()

    @analytics.command("once")
    def analytics_once():
        """Import new sessions once (no daemon)."""
        from .analytics.auto_import import run_once
        stats = run_once(verbose=True)
        console.print(
            f"[green]Imported:[/green] claude_jsonl={stats['claude_jsonl']} "
            f"claude_hooks={stats['claude_hooks']} codex={stats['codex']} opencode={stats['opencode']} "
            f"skipped={stats['skipped']}"
        )

    @analytics.command("import-session")
    def analytics_import_session():
        """Import one session of Claude Code or Codex from a hook payload on stdin.

        The Stop hook runs this after every reply, so the database follows the
        chat as it happens instead of waiting for a daemon nobody started. The
        SessionEnd hook runs it for a turn that had no reply, and for what
        other sessions left behind. A
        re-import adds only new lines. Quiet and exit 0 on a payload without a
        transcript, so a hook never nags.

        The plugin of OpenCode runs it when a turn ended, with `agent` set to
        opencode and no transcript, for OpenCode keeps none: then the sessions
        of opencode.db that changed since the last import are read (DSGN-N).
        """
        import json
        import sys
        from pathlib import Path
        from . import asks
        from .analytics import auto_import, codex

        try:
            payload = json.loads(sys.stdin.read() or "{}")
            transcript = payload.get("transcript_path")
        except (ValueError, AttributeError):
            return
        if payload.get("agent") == "opencode":
            from .config import opencode_enabled
            try:
                on = opencode_enabled()
            except Exception:  # noqa: BLE001 - a damaged coworker.yaml does not say whether the support is on
                return
            if not on:
                return
            conn = auto_import.get_db()
            try:
                auto_import.import_opencode(conn)
                asks.take_in(conn)
            finally:
                conn.close()
            return
        if not isinstance(transcript, str) or not transcript:
            return
        path = Path(transcript)
        if not path.is_file():
            return
        conn = auto_import.get_db()
        try:
            if codex.is_rollout(path):
                codex.import_file(path, conn)
            else:
                auto_import.import_claude_jsonl(path, conn)
            if payload.get("hook_event_name") == "SessionEnd":
                auto_import.catch_up(conn)
            asks.take_in(conn)
        finally:
            conn.close()

    @analytics.command("summarize-session")
    def analytics_summarize_session():
        """Write the summary of a session that ended, from a hook payload on stdin.

        The SessionEnd hook runs this in the background. It asks Claude Haiku, and
        says in one line what came of it. Sessions that were killed before
        they could run the hook get theirs here too, a few at a time.
        """
        import json
        import sys
        import time
        from pathlib import Path
        from .analytics import outcome

        try:
            payload = json.loads(sys.stdin.read() or "{}")
            session, transcript = payload.get("session_id"), payload.get("transcript_path")
        except (ValueError, AttributeError):
            return
        if session and isinstance(transcript, str) and transcript:
            for line in outcome.after_end(session, Path(transcript)):
                click.echo(f"{time.strftime('%Y-%m-%d %H:%M')} {line}")

    @analytics.command("dashboard")
    @click.option("--port", default=8099, show_default=True, help="Port to listen on")
    @click.option(
        "--host",
        default="127.0.0.1",
        show_default=True,
        help="Interface to bind. Loopback by default; use 0.0.0.0 to expose it.",
    )
    @click.option("--db", default=None, help="Path to analytics database")
    def analytics_dashboard(port, host, db):
        """Start the analytics dashboard."""
        import os
        from . import settings
        # Beyond loopback, a password is mandatory: the dashboard serves
        # sessions and memories and can change memory state.
        password, why = settings.secret_or_why("dashboard.password")
        if why:  # it starts all the same: every request is refused until the password can be read
            console.print(f"[red]The dashboard is closed: its password cannot be read: {escape(why)}[/red]")
        elif host not in ("127.0.0.1", "::1", "localhost") and not password:
            console.print(
                f"[red]Refusing to listen on {host} without a password. Set "
                f"WW_DASHBOARD_PASSWORD (and optionally WW_DASHBOARD_USER, "
                f"default 'coworker'), or keep --host 127.0.0.1.[/red]"
            )
            raise SystemExit(2)
        # WW_ANALYTICS_DB is process-global and _default_db_path() reads it,
        # so leaving it set would silently redirect every later analytics call in
        # this process — and every subprocess it spawns — at this database.
        chosen = places.both_names({"WW_ANALYTICS_DB": db}) if db else {}
        previous = {name: os.environ.get(name) for name in chosen}
        os.environ.update(chosen)
        try:
            import uvicorn
            from .dashboard.app import app
            # Loopback unless asked otherwise. This bound 0.0.0.0 and announced
            # itself as localhost, so it was listening on every interface while
            # saying it was not — reachable from the local network, with no
            # auth, serving session prompts, file paths and tool arguments, and
            # offering endpoints that rewrite ~/CLAUDE.local.md and skill state.
            shown = "localhost" if host in ("127.0.0.1", "::1") else host
            console.print(f"[green]Dashboard: http://{shown}:{port}[/green]")
            if password and host not in ("127.0.0.1", "::1"):
                console.print(
                    f"[yellow]Listening on {host} with a password (HTTP Basic Auth). "
                    f"Over plain HTTP the password is visible on untrusted networks.[/yellow]"
                )
            uvicorn.run(app, host=host, port=port, log_level="info")
        finally:
            for name, value in previous.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
