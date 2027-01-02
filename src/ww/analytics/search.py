"""Search the text of recorded sessions (analytics-dashboard DSGN-DN to DSGN-DQ).

The search reads the stored messages at the moment it runs and stores nothing:
the database is opened for reading only, so no table and no row is added, and a
file that is not there is not created. The terms reach SQLite as values of the
query; no sign in a term is read as an instruction.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from ..redact import redact
from .db import _default_db_path

SNIPPET = 160     # most characters of the piece of text shown for a session
MOST = 100        # most sessions one search gives
WAIT_SECONDS = 5  # how long a search waits for a database another program holds locked

# Only A to Z are folded, as SQLite's lower() folds them: both sides of the
# comparison must fold the same letters.
_FOLD = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
# White space, control characters, and the characters that turn the direction of
# text: printed as they are, they could move the cursor or draw a line that
# looks like the command the reader is asked to paste.
_UNSAFE = re.compile(r"[\s\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069]")


class NoDatabase(Exception):
    """The analytics database is not where it is looked for."""

    def __init__(self, path: Path):
        super().__init__(str(path))
        self.path = path


def _fold(text: str) -> str:
    return text.translate(_FOLD)


def one_line(text: str | None) -> str:
    """`text` with every new line, control character and direction mark turned into a space."""
    return _UNSAFE.sub(" ", text or "")


def terms_of(text: str) -> list[str]:
    """The terms of a query typed in one line: a phrase in double quotes is one term, as in the shell (DSGN-DY).

    A quote without its partner is searched as the character it is.
    """
    return [t for phrase, word in re.findall(r'"([^"]+)"|(\S+)', text) if (t := phrase or word).strip()]


def since_utc(day: date) -> str:
    """The first moment of `day` in this machine's local time, written as the database writes UTC times."""
    start = datetime(day.year, day.month, day.day).astimezone(timezone.utc)
    return start.strftime("%Y-%m-%dT%H:%M:%S")


def snippet(text: str, terms: list[str], size: int = SNIPPET) -> str:
    """At most `size` characters of `text` around the first place a term stands (DSGN-DQ).

    Secrets are replaced before anything is cut, so a key cut in two cannot slip
    past the patterns. The term is put in square brackets, and every new line
    and control character becomes a space. A term that stood inside a secret is
    gone with it; the piece then starts at the beginning of the text.
    """
    text = one_line(redact(text))
    low = _fold(text)
    places = [(at, -len(t)) for t in terms if (at := low.find(_fold(t))) >= 0]
    if not places:
        return text if len(text) <= size else text[:size - 1] + "…"
    at, length = min(places)
    length = -length
    room = size - 4  # two brackets, and a mark at each end where text is cut
    if length >= room:
        return f"[{text[at:at + room]}]"
    around = room - length
    after = len(text) - (at + length)
    lead = min(at, max(around // 3, around - after))
    start, end = at - lead, min(len(text), at + length + around - lead)
    return (("…" if start > 0 else "") + text[start:at] + "[" + text[at:at + length] + "]"
            + text[at + length:end] + ("…" if end < len(text) else "")).strip()


def projects(db_path: str | Path | None = None) -> list[str]:
    """The names of the projects that have recorded sessions, the one with most of them first."""
    path = Path(db_path) if db_path else _default_db_path()
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=WAIT_SECONDS)
    try:
        return [name for (name,) in conn.execute(
            "SELECT project FROM sessions WHERE project != '' GROUP BY project ORDER BY COUNT(*) DESC, project")]
    finally:
        conn.close()


def search(terms: list[str], project: str | None = None, since: date | None = None,
           limit: int = 10, db_path: str | Path | None = None,
           within: tuple[str, list] | None = None) -> list[dict]:
    """The sessions that have a message holding every term, newest find first (DSGN-DP).

    A caller that lists `limit` sessions asks for one more to learn whether there are more.

    Each session has id, ide, project, feature, name, cwd, created_at, the
    number of its messages found (`matches`), the time of the newest of them
    (`matched_at`) and a piece of its text (`snippet`). Secrets are replaced in
    the name and in the piece of text (DSGN-DO). `within` is a condition over
    `sessions s` with its values, by which a page's filters narrow the search;
    its SQL is the program's own. Raises NoDatabase when
    the database file is not there, and sqlite3.Error when it cannot be read.
    """
    terms = [_fold(t) for t in terms if t.strip()]
    if not terms:
        return []
    path = Path(db_path) if db_path else _default_db_path()
    if not path.is_file():
        raise NoDatabase(path)
    holds = " AND ".join(["m.content IS NOT NULL"] + ["instr(lower(m.content), ?) > 0"] * len(terms))
    values: list = list(terms)
    if since is not None:
        holds += " AND m.ts >= ?"
        values.append(since_utc(since))
    of_project, project_value = ("", [])
    if project is not None:
        of_project, project_value = " AND s.project = ?", [project]
    if within is not None:
        of_project += f" AND ({within[0]})"
        project_value = [*project_value, *within[1]]
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=WAIT_SECONDS)
    conn.row_factory = sqlite3.Row
    try:
        # Keep each session's best message in the snapshot used for its count and date.
        conn.execute("BEGIN")
        found = [dict(r) for r in conn.execute(f"""
            SELECT s.id, s.ide, s.project, s.feature, s.name, s.cwd, s.created_at,
                   COUNT(*) AS matches, MAX(m.ts) AS matched_at
            FROM messages m JOIN sessions s ON s.id = m.session_id
            WHERE {holds}{of_project}
            GROUP BY s.id ORDER BY matched_at DESC, s.id LIMIT ?""",
            [*values, *project_value, max(1, min(limit, MOST + 1))])]
        for session in found:
            best = conn.execute(f"""
                SELECT m.content FROM messages m WHERE m.session_id = ? AND {holds}
                ORDER BY m.ts DESC, m.seq DESC LIMIT 1""", [session["id"], *values]).fetchone()
            session["snippet"] = snippet(best["content"], terms)
            if session["name"]:
                session["name"] = redact(session["name"])
        return found
    finally:
        conn.close()
