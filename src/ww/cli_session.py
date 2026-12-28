"""`ww session` — what is known about single sessions (web-dashboard DSGN-EF)."""

from __future__ import annotations

import sqlite3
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


def register_session(main_group: click.Group) -> None:
    @main_group.group("session")
    def session():
        """How one session relates to another."""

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
