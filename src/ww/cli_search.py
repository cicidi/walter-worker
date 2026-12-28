"""`ww search`: find recorded sessions by words said in them (analytics-dashboard DSGN-DR).

`ww search` is the same command. It prints each session found with the
command that resumes it and runs none of those commands.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone

import click

from .analytics.normalize import without_container
from .analytics.search import MOST, NoDatabase, one_line, projects, search, since_utc
from .dashboard.resume import commands


def _day(ctx, param, value: str | None) -> date | None:
    if value is None:
        return None
    try:
        day = datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise click.BadParameter(f"{value!r} is not a date written as YYYY-MM-DD.")
    try:
        since_utc(day)
    except (ValueError, OverflowError):  # the first and the last day there is, in some time zones
        raise click.BadParameter(f"{value!r} is too far away to count from.")
    return day


def _utf8(ctx, param, value):
    """Refuse bytes that are no text: the database holds none, and asking for them ended in a Python error."""
    for text in value if isinstance(value, tuple) else (value or "",):
        try:
            text.encode()
        except UnicodeEncodeError:
            raise click.BadParameter(f"{text!r} is not text in UTF-8.")
    return value


def _local(ts: str | None) -> str:
    """A stored UTC time as local date and time; the stored text when it is not a time."""
    try:
        at = datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
    except ValueError:
        return one_line(ts) or "(no time)"
    if at.tzinfo is None:
        at = at.replace(tzinfo=timezone.utc)
    return at.astimezone().strftime("%Y-%m-%d %H:%M")


def _as_text(sessions: list[dict]) -> list[str]:
    out: list[str] = []
    for s in sessions:
        if out:
            out.append("")
        out.append("  ".join([one_line(s["id"][:8]), _local(s["matched_at"]), one_line(s["project"]) or "(no project)",
                              one_line(s["ide"]) or "(unknown tool)"]))
        named = [f"{label}: {one_line(s[key])}" for label, key in (("feature", "feature"), ("name", "name")) if s[key]]
        if named:
            out.append("  " + "  ".join(named))
        out.append(f"  {s['matches']} message{'' if s['matches'] == 1 else 's'} found")
        out.append(f"  {s['snippet']}")
        resume = s["resume"]
        if resume["command"]:
            out.append(f"  resume: {resume['command']}")
            if resume["reason"]:
                out.append(f"  note: {resume['reason']}")
        elif resume["reason"]:
            out.append(f"  cannot resume: {resume['reason']}")
    return out


def register_search(main_group: click.Group) -> None:
    @main_group.command("search")
    @click.argument("terms", nargs=-1, callback=_utf8)
    @click.option("--project", metavar="NAME", callback=_utf8, help="Only sessions of this project.")
    @click.option("--since", metavar="YYYY-MM-DD", callback=_day,
                  help="Only messages of this day and later, in local time.")
    @click.option("--limit", type=click.IntRange(1, MOST), default=10, show_default=True,
                  help="The most sessions to list.")
    @click.option("--json", "as_json", is_flag=True, help="Print one JSON object for a program to read.")
    def search_cmd(terms: tuple[str, ...], project: str | None, since: date | None,
                   limit: int, as_json: bool):
        """Find recorded sessions by words said in them, newest first, each with the command that resumes it.

        Each TERM is searched as plain text, and a message must hold every TERM.
        Put a phrase in quotes: ww search "session search" orca. A TERM that
        begins with - goes after --: ww search -- --resume.
        """
        words = [t for t in terms if t.strip()]
        if not words:
            raise click.UsageError("Give at least one word to search for.")
        if project is not None:
            project = without_container(project)  # app-worktrees holds the checkouts of app
        try:
            found = search(words, project=project, since=since, limit=limit + 1)
            more, found = len(found) > limit, found[:limit]
            known = [] if found or project is None else projects()
        except NoDatabase as exc:
            click.echo(f"There is no analytics database at {exc.path}. Nothing was created.", err=True)
            raise click.exceptions.Exit(1)
        except sqlite3.Error as exc:
            click.echo(f"The analytics database cannot be read: {exc}.", err=True)
            raise click.exceptions.Exit(1)
        resume = commands(found)
        for s in found:
            s["resume"] = resume.get(s["id"]) or {"command": None, "reason": None}
        if known and project not in known:
            names = ", ".join(one_line(name) for name in known[:12])
            click.echo(f"No sessions are recorded under the project {one_line(project)}, so this says nothing about "
                       f"the words. Search again without --project, or with one of: {names}", err=True)
            if not as_json:
                return
        if as_json:
            keys = ("id", "ide", "project", "feature", "name", "created_at", "matched_at",
                    "matches", "snippet", "resume")
            click.echo(json.dumps({"query": words, "sessions": [{k: s[k] for k in keys} for s in found],
                                   "more": more},
                                  ensure_ascii=False, indent=2))
            return
        if not found:
            where = (f" in the project {one_line(project)}" if project is not None else "") + (
                f" since {since.isoformat()}" if since is not None else "")
            click.echo("No recorded message holds "
                       + " and ".join(one_line(json.dumps(w, ensure_ascii=False)) for w in words) + where + ".")
            return
        for line in _as_text(found):
            click.echo(line)
        if more:
            narrow = "add a word or --since" if limit == MOST else "add a word, or raise --limit"
            click.echo(f"\nThere are more sessions than the {limit} listed. To see others, {narrow}.")
