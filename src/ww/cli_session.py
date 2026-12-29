"""`ww session` — what is known about single sessions (web-dashboard DSGN-EF)."""

from __future__ import annotations

import contextlib
import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import click


def _session(conn: sqlite3.Connection, wanted: str) -> str:
    """The id `wanted` means: a whole id, or the first 8 signs or more of a stored one."""
    try:
        return str(UUID(wanted))  # may start only now and not be stored yet
    except ValueError:
        pass
    found = [row[0] for row in conn.execute("SELECT id FROM sessions WHERE SUBSTR(id, 1, ?) = ?", (len(wanted), wanted))]
    if wanted in found:
        return wanted
    if len(wanted) < 8 or len(found) != 1:
        raise click.ClickException(f"{len(found)} sessions have an id that starts with {wanted!r}. "
                                   "Give the whole id, or enough of its start, 8 signs at least.")
    return found[0]


def _writer(conn: sqlite3.Connection, file: str) -> str | None:
    """The session that wrote or edited a file last, of those that are stored."""
    row = conn.execute("SELECT session_id FROM file_ops WHERE op IN ('write', 'edit') AND path IN (?, ?) ORDER BY ts DESC LIMIT 1",
                       (str(Path(file).absolute()), str(Path(file).resolve()))).fetchone()
    return row[0] if row else None


@contextlib.contextmanager
def _asks() -> Iterator[sqlite3.Connection]:
    """The database with the records of asked models taken in. A refusal ends with 2, a database that cannot be used with 1."""
    from . import asks, settings
    from .analytics.db import get_db

    try:
        with contextlib.closing(get_db()) as conn:
            asks.take_in(conn)
            yield conn
    except settings.Refused as exc:
        refusal = click.ClickException(str(exc))
        refusal.exit_code = 2
        raise refusal from exc
    except (sqlite3.Error, OSError) as exc:
        raise click.ClickException(f"The analytics database cannot be read or written: {exc}") from exc


def _line(row: dict) -> str:
    """An asked seat as one line of text."""
    from .tui import fmt

    how = {"running": "running", "done": f"done in {fmt.age(row['seconds'] or 0)}", "failed": f"failed: {row['reason']}"}[row["state"]]
    noted = [f"{row[name]} {name}" for name in ("points", "accepted") if row[name] is not None]
    if row["chosen"] is not None:
        noted.append("chosen" if row["chosen"] else "not chosen")
    model = f"{row['tool']} {row['model_asked']}" + (f"@{row['level']}" if row["level"] else "")
    tokens = f"{fmt.n(row['tokens_in'])} tokens read, {fmt.n(row['tokens_out'])} written" if row["state"] == "done" else ""
    parts = [row["started"], row["call"], row["seat"], model, row["role"], how, f"found on {row['found']}" if row["found"] else "", tokens, ", ".join(noted),
             row["about"]]
    return " · ".join(part for part in parts if part)


def register_session(main_group: click.Group) -> None:
    @main_group.group("session")
    def session():
        """How one session relates to another, and the models that it asked."""

    @session.command("relate")
    @click.argument("session_id", metavar="SESSION")
    @click.option("--against", "other", metavar="SESSION", help="The session whose work it argues against")
    @click.option("--against-writer", "file", metavar="FILE", help="The file it argues against: the session that wrote it last is looked up")
    def relate_cmd(session_id, other, file):
        """Store that SESSION was started to argue against another one, as a review or a debate is.

        Whoever starts the review runs this; it is never guessed. SESSION is an id, or its first 8 signs or more.
        With --against-writer nothing is stored, and that is no error, when no other session is known to have written the file.
        """
        if bool(other) == bool(file):
            raise click.UsageError("Give one of --against and --against-writer.")
        from .analytics import relations
        from .analytics.db import get_db

        conn = get_db()
        try:
            one = _session(conn, session_id)
            if file and (_writer(conn, file) or one) == one:
                click.echo(f"No other session is known to have written {file} last. Nothing is stored.")
                return
            other = _writer(conn, file) if file else _session(conn, other)
            if one == other:
                raise click.ClickException("A session cannot argue against itself.")
            relations.against(conn, one, other)
        finally:
            conn.close()
        click.echo(f"{one} argues against {other}.")

    @session.command("asked")
    @click.argument("session_id", metavar="[SESSION]", default="")
    @click.option("--json", "as_json", is_flag=True, help="Print JSON for a program to read.")
    def asked_cmd(session_id, as_json):
        """Print the models that were asked with `ww ask`, one line for each, the newest call first.

        SESSION is an id, or its first 8 characters or more. Without it all calls are printed, also those that no session made.
        """
        from . import asks

        with _asks() as conn:
            rows = asks.rows(conn, session_id)
        if as_json:
            click.echo(json.dumps(rows, indent=2, ensure_ascii=False))
        else:
            click.echo("\n".join(map(_line, rows)) or "No model was asked with `ww ask`.")

    @session.command("asked-note")
    @click.argument("call")
    @click.argument("seat")
    @click.option("--points", type=int, help="How many points the answer raised.")
    @click.option("--accepted", type=int, help="How many of them were accepted.")
    @click.option("--chosen/--not-chosen", default=None, help="Whether its work, such as a test plan, was the one chosen.")
    def asked_note_cmd(call, seat, points, accepted, chosen):
        """Add to an asked model what came of its answer.

        CALL is the whole id of the call, as facts.json has it, and SEAT the name that was asked. A value that is given
        replaces the one from before, and the others stay. `ww session asked` prints them.
        """
        from . import asks

        with _asks() as conn:
            asks.note(conn, call, seat, points, accepted, chosen)
        click.echo(f"Noted for {seat} of {call}.")
