"""`ww team start`: several models work on one task in named roles (walter-worker-swarm PRD-BM to PRD-BV)."""
from __future__ import annotations

import shlex
import sys
import time
from collections.abc import Callable
from pathlib import Path

import click

from .settings import Refused


def _to_its_end(work: Callable[[], int]) -> None:
    """Carry a command out and leave with its code. A refusal is said, and a command that was ended from outside gives 130."""
    from . import ask
    from .ask_run import Ended, ended_from_outside
    from .cli_ask import _own_program, _refuse, _say_aside
    from .team_run import InSandbox

    try:
        with ended_from_outside():
            code = work()
    except Ended:
        sys.exit(ask.ENDED)
    except InSandbox as exc:
        _say_aside(f"ww: {exc}")
        _say_aside(ask.outside_the_sandbox(shlex.join([_own_program(), *sys.argv[1:]])))
        sys.exit(2)
    except Refused as exc:
        _refuse(exc)
    sys.exit(code)


session_model = click.option("--session-model", metavar="MODEL", help="The model of this session, for when it cannot be found: the name of a seat, or its full name.")


def register_team(team: click.Group) -> None:
    from .team_run import MINUTES, MOST_MINUTES, MOST_TEXTS, TEXTS

    @team.command("start")
    @click.argument("run", metavar="RUN")
    @click.option("--team", "name", metavar="NAME", help="The team; without it the one the setting ask.team names.")
    @click.option("--role", "roles", multiple=True, metavar="ROLE=SEAT[,SEAT...]", help="Give a role to other seats, for this run only. Can be given for several roles.")
    @click.option("--minutes", type=click.IntRange(1, MOST_MINUTES), default=MINUTES, show_default=True, help="The time limit of each seat in each step.")
    @click.option("--texts", type=click.IntRange(1, MOST_TEXTS), default=TEXTS, show_default=True, help="The most texts of the whole run. One text to three seats counts three.")
    @session_model
    @click.option("--json", "as_json", is_flag=True, help="Print the table for a program to read. A person is shown the form without --json, which says where the texts go.")
    def start(run: str, name: str | None, roles: tuple[str, ...], minutes: int, texts: int, session_model: str | None, as_json: bool):
        """Begin a piece of work with a team: make the folder RUN with the table of who has which role.

        This session is the author, the role main. It has to run the model of that seat, and the critic has to be another
        model. All seats are checked. Nothing is sent. What is printed says which services will get the texts, what they
        cost and how many there can be: show it to the user before the first text.
        """
        began = time.monotonic()
        from . import team_lines, team_run
        from .cli_ask import _json, _say, _say_aside

        def work() -> int:
            table, rows = team_run.start(Path(run), name, roles, minutes, texts, session_model, began, _say_aside)
            if as_json:
                _json({**table, "seats": [{key: row[key] for key in ("seat", "price_in", "price_out", "limits", "notes")} for row in rows]})
            else:
                for line in team_lines.lines(Path(run), table, rows):
                    _say(line)
            return 0

        _to_its_end(work)
