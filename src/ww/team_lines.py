"""What `ww team start` tells a person before the first text (walter-worker-swarm PRD-BO)."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from . import ask_places, seats, team_run
from .ask_check import TOOLS
from .ask_models import price

#: The most bytes that one text can have.
LONGEST = 500_000
#: Providers that pass a text on to a company that they do not name here.
PASSING_ON = ("openrouter", "opencode")


def _seat(row: dict, session: dict) -> Iterator[str]:
    """A seat that is asked, and below it what holds for this one."""
    cost = price(row)
    level = f"level {row['level']}" if row["level"] else "no level"
    yield f"{row['seat']}: {row['tool']}, {row['provider']}, {row['model']}, {level}, price {cost}" + (" for a million tokens read / written" if "$" in cost else "")
    if row["tool"] == session["tool"]:
        yield "      it runs on the login of this session and can use up the same plan"
    if row["provider"] in PASSING_ON:
        yield f"      {row['provider']} passes the text on to a company that is not named here"
    yield from (f"      {line}" for line in row["limits"] + row["notes"])


def _compared(session: dict, roles: dict) -> str:
    pairs = ["the model of the session with main" + (" and critic" if "critic" in roles else "")] if session["tool"] else []
    pairs += ["main with critic"] if "critic" in roles else []
    left_out = [*([] if session["tool"] else ["This is a plain terminal, so no session was compared."]),
                *([] if "critic" in roles else ["The team has no role critic to compare with."])]
    return " ".join([f"Compared: {', and '.join(pairs) or 'nothing'}.", *left_out])


def lines(run: Path, table: dict, rows: list[dict]) -> Iterator[str]:
    session, roles, by_name = table["session"], table["roles"], {row["seat"]: row for row in rows}
    changed = lambda value, usual: "" if value == usual else " (changed for this run)"  # noqa: E731
    if session["tool"]:
        how = "found in its own file" if session["model_from"] == "found" else "named by the session, not found"
        yield f"Session: {TOOLS[session['tool']].title}, {session['model']}, {how}"
    yield f"Team: {table['team']}" + (f", named by {table['chosen_by']}" if table["chosen_by"] not in ("command line", "walter-worker") else "")
    wide = max(map(len, roles))
    for role, held in roles.items():
        for seat in held:
            if role == "main":
                yield f"  {role:{wide}}  {seat['seat']}: this session; no text goes to it"
            else:
                first, *more = _seat(by_name[seat["seat"]], session)
                yield f"  {role:{wide}}  {first}"
                yield from more
    yield from (f"The role {role} was changed for this run." for role in table["changed"])
    yield _compared(session, roles)
    services = list(dict.fromkeys(row["provider"] for row in rows))
    if services:
        yield f"The texts of this run go to these services: {', '.join(services)}." + (
            " The answer of one can be handed to the others, so nothing belongs in this run that one of them must not get." if len(services) > 1 else "")
    for role, held in roles.items():
        own = [seat["seat"] for seat in held if role != "main" and seats.is_one_model(seat["model"], roles["main"][0]["model"])]
        if own and len(held) > 1:
            yield f"`ww team blind` will refuse the answers of {role} to a session with the author's model, because {', '.join(own)} writes there too."
    yield (f"At most {table['texts']} texts{changed(table['texts'], team_run.TEXTS)}, each with at most {LONGEST:,} bytes "
           f"and {table['minutes']} minutes{changed(table['minutes'], team_run.MINUTES)}.")
    full = run.resolve()
    yield f"The run is {full}. It holds every text of this run. Nobody deletes it" + (
        ", and it goes with the checkout that it lies in." if ask_places._checkout(full) else ".")
    if session["tool"] in ("claude", "opencode"):
        yield "Start `ww team ask` in the background, because an answer takes minutes."
