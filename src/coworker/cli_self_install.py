"""`coworker self-install`: build ~/.coworker/bin/coworker from a checkout (DSGN-B)."""
from __future__ import annotations

import sys
from pathlib import Path

import click

from . import installer


def register_self_install(main_group: click.Group) -> None:
    @main_group.command("self-install")
    @click.option("--editable", is_flag=True,
                  help="Run the checkout's code in place; session starts never rebuild over it.")
    @click.argument("checkout", type=click.Path(exists=True, file_okay=False, path_type=Path))
    def self_install(editable: bool, checkout: Path):
        """Build ~/.coworker/bin/coworker from a walter-worker CHECKOUT, through the same installer the plugin uses."""
        result = installer.run("editable" if editable else "install", Path.home(),
                               source=checkout.resolve())
        if result.status == "built":
            click.echo(f"Built {Path.home() / '.coworker' / 'bin' / 'coworker'} from {checkout.resolve()}"
                       + (" (editable)." if editable else "."))
        elif result.status == "unchanged" and not result.message:
            click.echo("coworker is already built from this checkout.")
        if result.message:
            click.echo(result.message, err=result.code != 0)
        if result.code == 0:
            from . import cli_lead

            folder, done = cli_lead.ensure_folder()
            for line in done:
                click.echo(f"tech-lead folder {folder}: {line}")
        sys.exit(result.code)
