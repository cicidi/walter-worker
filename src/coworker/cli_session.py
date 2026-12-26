"""`coworker session` — what is known about single sessions (web-dashboard DSGN-EF)."""

from __future__ import annotations

import sqlite3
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


def register_session(main_group: click.Group) -> None:
    @main_group.group("session")
    def session():
        """How one session relates to another."""

    @session.command("relate")
    @click.argument("session_id", metavar="SESSION")
    @click.option("--against", "other", required=True, metavar="SESSION", help="The session whose work it argues against")
    def relate_cmd(session_id, other):
        """Store that SESSION was started to argue against another one, as a review or a debate is.

        Whoever starts the review runs this; it is never guessed. SESSION is an id, or its first 8 signs or more.
        """
        from .analytics import relations
        from .analytics.db import get_db

        conn = get_db()
        try:
            one, other = _session(conn, session_id), _session(conn, other)
            if one == other:
                raise click.ClickException("A session cannot argue against itself.")
            relations.against(conn, one, other)
        finally:
            conn.close()
        click.echo(f"{one} argues against {other}.")
