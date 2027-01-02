"""`ww self-install`: build ~/.ww/bin/ww from a checkout (DSGN-B)."""
from __future__ import annotations

import sys
from pathlib import Path

import click

from . import codex_rule, installer, places


def register_self_install(main_group: click.Group) -> None:
    @main_group.command("self-install")
    @click.option("--editable", is_flag=True,
                  help="Run the checkout's code in place; session starts never rebuild over it.")
    @click.argument("checkout", type=click.Path(exists=True, file_okay=False, path_type=Path))
    def self_install(editable: bool, checkout: Path):
        """Build ~/.ww/bin/ww from a walter-worker CHECKOUT, through the same installer the plugin uses."""
        if editable and (rule := next(iter(codex_rule.standing()), None)):
            click.echo(f"{rule} lets sessions of Codex run ww outside their sandbox, and they could change an editable build. "
                       "Take the rule out first: ww setup --remove", err=True)
            sys.exit(1)
        result = installer.run("editable" if editable else "install", Path.home(),
                               source=checkout.resolve())
        if result.status == "built":
            click.echo(f"Built {places.folder() / 'bin' / 'ww'} from {checkout.resolve()}"
                       + (" (editable)." if editable else "."))
        elif result.status == "unchanged" and not result.message:
            click.echo("ww is already built from this checkout.")
        if result.message:
            click.echo(result.message, err=result.code != 0)
        sys.exit(result.code)
