"""`ww ask`, `ww models` and `ww team show`: asking other models (walter-worker-swarm PRD-AL to PRD-AX)."""
from __future__ import annotations

import json
import sys
from typing import NoReturn

import click

from .settings import Refused


def _refuse(why: object) -> NoReturn:
    click.echo(f"ww: {why}", err=True)
    sys.exit(2)


def _json(data: object) -> None:
    click.echo(json.dumps(data, indent=2, ensure_ascii=False))


def register_ask(main_group: click.Group) -> None:
    @main_group.group("team")
    def team():
        """Which seats have which role."""

    @team.command("show")
    @click.argument("name", required=False)
    def show(name: str | None):
        """Print a team as JSON: the one named NAME, or the one the setting ask.team names."""
        from . import teams

        try:
            _json(teams.show(name))
        except Refused as exc:
            _refuse(exc)
