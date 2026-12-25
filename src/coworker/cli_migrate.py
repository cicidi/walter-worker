"""`coworker migrate check` and `coworker statusline` (install-and-uninstall DSGN-H)."""
from __future__ import annotations

import json
import runpy
import sys
from pathlib import Path

import click

from . import migrate

#: The status-line helper the old install copied to ~/.coworker/analytics/hooks/.
STATUS_LINE = Path(__file__).parent / "analytics" / "hooks" / "status_line.py"


def register_migrate(main_group: click.Group) -> None:
    @main_group.group("migrate")
    def migrate_group():
        """Moving this machine off the old install (setup/install.sh)."""

    @migrate_group.command("check")
    @click.option("--plugin-root", type=click.Path(path_type=Path),
                  help="The walter-worker plugin's folder; default CLAUDE_PLUGIN_ROOT or installed_plugins.json.")
    def check(plugin_root: Path | None):
        """Print {"old": true|false, "message": "..."}: is the old install still here, and what to do."""
        click.echo(json.dumps(migrate.check(Path.home(), plugin_root)))

    @main_group.command("statusline", context_settings={"ignore_unknown_options": True})
    @click.argument("figures", nargs=-1, type=click.UNPROCESSED)
    def statusline(figures):
        """Keep the status line's figures for the dashboard: the JSON Claude Code hands the status line on stdin, and cost=… window=… as arguments. Prints nothing."""
        argv = sys.argv
        sys.argv = [str(STATUS_LINE), *figures]
        try:
            runpy.run_path(str(STATUS_LINE), run_name="__main__")
        finally:
            sys.argv = argv
