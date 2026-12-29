"""A run of `ww team`: a folder with the table of who has which role (walter-worker-swarm PRD-BM, DSGN-AJ)."""
from __future__ import annotations

import contextlib
import json
import os
import re
from pathlib import Path

from . import asks, model_list, team_session, teams
from .ask import Call, Say, save_answer
from .settings import Refused

TABLE, IGNORE = "team.json", ".gitignore"
#: What a run has when nobody says otherwise, and the most texts and minutes that can be asked for.
MINUTES, TEXTS = 20, 12
MOST_MINUTES, MOST_TEXTS = 1440, 100


class InSandbox(Refused):
    """The command has to run outside Codex's sandbox."""


def as_json(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _changed(given: tuple[str, ...]) -> dict[str, list[str]]:
    """The roles of --role ROLE=SEAT[,SEAT...]. Raises Refused."""
    changed: dict[str, list[str]] = {}
    for text in given:
        role, equals, named = text.rpartition("=")
        if not equals:
            raise Refused(f"--role {text!r} is not ROLE=SEAT[,SEAT...]")
        if role in changed:
            raise Refused(f"the role {role!r} is given twice; several seats are separated by commas")
        changed[role] = named.split(",")
    return changed


def _is_left_by_a_start(run: Path) -> bool:
    """Whether this is what a killed start leaves: a folder closed to others, with nothing but what is written before the table."""
    about = run.lstat()
    if run.is_symlink() or not run.is_dir() or about.st_mode & 0o777 != 0o700 or about.st_uid != os.getuid():
        return False
    return all(file.is_file() and not file.is_symlink() and (re.fullmatch(rf"\.({re.escape(IGNORE)}|{re.escape(TABLE)})\.\d+", file.name)
               or file.name == IGNORE and file.read_bytes() == b"*\n") for file in run.iterdir())


def _is_new(run: Path) -> bool:
    """Whether the folder has to be made; not when a killed start left it. Raises Refused when no run can be there."""
    if os.path.lexists(run / TABLE):
        raise Refused(f"{run} is a run already; it goes on with `ww team ask ROLE --run RUN --input FILE`")
    if os.path.lexists(run):
        if _is_left_by_a_start(run):
            return False
        raise Refused(f"{run} is there already; name a folder that does not exist")
    if not run.parent.is_dir() or not os.access(run.parent, os.W_OK | os.X_OK):
        raise Refused(f"{run} cannot be made: {run.parent} is {'read-only' if run.parent.is_dir() else 'no folder'}")
    return True


def _make(run: Path, table: dict) -> None:
    new = _is_new(run)  # looked at again, because the check took a while
    try:
        if new:
            run.mkdir(mode=0o700)
        with contextlib.suppress(FileExistsError):
            save_answer(run, IGNORE, "*\n")
        save_answer(run, TABLE, as_json(table))
    except FileExistsError:
        raise Refused(f"another start has just made {run}") from None
    except OSError as exc:
        if new:
            with contextlib.suppress(OSError):
                (run / IGNORE).unlink(missing_ok=True)
                run.rmdir()
        raise Refused(f"{run} cannot be written: {exc}") from exc


def _check(names: list[str], err: Say) -> list[dict]:
    """The asked seats as the check found them, each with its price. Raises Refused when one of them is bad."""
    if not names:
        return []
    call = Call(names, lambda line: None, err)
    _, rows = call.only_check(None, as_json=False)
    if bad := [f"{row['seat']}: {row['reason']}" for row in rows if not row["ok"]]:
        raise (InSandbox if call.sandboxed else Refused)("no run was made, because these seats cannot be asked:\n  " + "\n  ".join(bad))
    listed = model_list.load()
    for row in rows:
        price = listed.row(row["provider"], row["model"]) or {}
        row |= {"price_in": price.get("price_in"), "price_out": price.get("price_out")}
    return rows


def start(run: Path, team: str | None, given: tuple[str, ...], minutes: int, texts: int, named: str | None, began: float, err: Say) -> tuple[dict, list[dict]]:
    """Make a run after the check of PRD-BN, in its order. The table, and the asked seats with prices, limits and notes. Raises Refused."""
    _is_new(run)
    changed = _changed(given)
    table = teams.show(team, changed)
    team_session.check_author(table["team"], table["roles"])
    session = team_session.session_now(began, named)
    team_session.compare(session, table["roles"], team_session.AT_START)
    rows = _check(list(dict.fromkeys(seat["seat"] for role, held in table["roles"].items() if role != "main" for seat in held)), err)
    table |= {"changed": list(changed), "minutes": minutes, "texts": texts, "started": asks.now(), "session": session}
    _make(run, table)
    return table, rows
