"""Blind copies of the answers of a step, and their names after the choice: `ww team blind` and `ww team reveal`
(walter-worker-swarm PRD-BR, PRD-BS, DSGN-AN)."""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import random
import re
import sqlite3
import string
from collections.abc import Iterator
from pathlib import Path

from . import asks, seats, team_names, team_session
from .ask import FACTS, Say, answer_file, save_answer
from .settings import Refused
from .team_run import as_json, read_table
from .team_step import SENT

MOST = 26
SET = re.compile(r"blind-([0-9]+)")
NONE = "none"


# ── the sets of a run ───────────────────────────────────────────────────────


def key_of(folder: Path) -> dict | None:
    """The key of a set, or None when the folder is none: without a key, or with one that `ww team blind` did not write."""
    file = folder.with_name(f"{folder.name}.json")
    try:
        if not SET.fullmatch(folder.name) or file.is_symlink() or not folder.is_dir() or folder.is_symlink():
            return None
        key = json.loads(file.read_bytes())
        if not key["copies"] or not all(len(letter) == 1 and letter in string.ascii_uppercase and all(isinstance(copy[name], str) for name in ("step", "seat", "file", "call"))
                                        and all(copy[name] is None or isinstance(copy[name], str) and copy[name].strip() for name in ("model_asked", "model_answered"))
                                        for letter, copy in key["copies"].items()):
            return None
        return key
    except (OSError, ValueError, LookupError, TypeError, AttributeError, RecursionError):
        return None


def chosen_of(folder: Path) -> dict | None:
    """The choice kept for a set, or None when none is kept. A file that holds no choice gives {"chosen": None}: it counts as kept."""
    try:
        held = json.loads(folder.with_name(f"{folder.name}.chosen.json").read_bytes())
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):
        held = None
    return held if isinstance(held, dict) and isinstance(held.get("chosen"), str) else {"chosen": None}


def _sets(run: Path) -> Iterator[tuple[Path, dict]]:
    for entry in sorted(run.iterdir()):
        if key := key_of(entry):
            yield entry, key


def _in_run(file: str) -> str:
    """An answer by its place in the run, STEP/FILE, so that a run that was moved keeps its sets; a key of an earlier
    version has the whole path."""
    return "/".join(Path(file).parts[-2:])


def _files(key: dict) -> set[str]:
    return {_in_run(copy["file"]) for copy in key["copies"].values()}


def _known_elsewhere(run: Path, folder: Path | None, files: set[str]) -> None:
    """Raises Refused when one of these answers stands in another set that has a choice."""
    for other, key in _sets(run):
        if other != folder and _files(key) & files and chosen_of(other):
            raise Refused(f"one of these answers stands in {other}, which has a choice already, so the names are known by now")


@contextlib.contextmanager
def _alone(run: Path) -> Iterator[None]:
    """One command at a time makes a set or a choice in this run."""
    held = os.open(run, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(held, fcntl.LOCK_EX)
        yield
    finally:
        os.close(held)


def writers(key_or_answers: dict | list[dict]) -> list[dict]:
    return list(key_or_answers["copies"].values()) if isinstance(key_or_answers, dict) else key_or_answers


def check_judge(session: dict, answers: list[dict]) -> None:
    """Raises Refused when the session's model is that of a seat that wrote one of the answers (PRD-BN)."""
    if not session["tool"]:
        return
    for answer in answers:
        if any(model and seats.is_one_model(session["model"], model.split()[0]) for model in (answer["model_asked"], answer["model_answered"])):
            raise Refused(f"this session runs {session['model']}, the model of {answer['seat']}, which wrote one of the answers. Nobody judges their own "
                          "work: the owner can read the answers and choose")


# ── ww team blind ───────────────────────────────────────────────────────────


def _step(given: str) -> tuple[Path, Path, dict]:
    """A step that was given, its run and its facts. Raises Refused."""
    step = Path(given).resolve()
    if not re.match(r"[0-9]+-", step.name) or not (step / SENT).is_file():
        raise Refused(f"{given} is no step of a run that sent a text")
    read_table(step.parent)
    try:
        facts = json.loads((step / FACTS).read_bytes())
        seats = [seat for seat in facts["seats"] if isinstance(seat["seat"], str)]
        return step, step.parent, {"call": facts["call"], "ended": facts["ended"], "seats": seats}
    except (OSError, ValueError, LookupError, TypeError, RecursionError) as exc:
        raise Refused(f"{given} has no {FACTS} that can be read") from exc


def _answers(given: tuple[str, ...]) -> tuple[Path, list[dict]]:
    """The run and the answers of these steps. Raises Refused when they cannot be copied together."""
    if not given:
        raise Refused("name the steps whose answers are to be copied, such as RUN/02-test-plan")
    found = [_step(one) for one in given]
    run = found[0][1]
    if len({step for step, _, _ in found}) < len(found) or any(other != run for _, other, _ in found):
        raise Refused("each step can be named once, and all of them have to be of one run")
    if len({(step / SENT).read_bytes() for step, _, _ in found}) > 1:
        raise Refused("these steps did not send the same text, so their answers do not answer the same question")
    answers: list[dict] = []
    for step, _, facts in found:
        if facts["ended"] is None and (lives := asks.lives(facts["call"])) is not False:
            raise Refused(f"{step} still runs" if lives else f"it cannot be known whether {step} still runs, because its call is not recorded")
        recorded = asks.answered(facts["call"]) if facts["ended"] is None else {}  # after KILL facts.json has no answering model
        for seat in facts["seats"]:
            file = step / answer_file(seat["seat"])
            if file.is_file() and not file.is_symlink():
                if any(answer["seat"] == seat["seat"] for answer in answers):
                    raise Refused(f"{seat['seat']} has an answer in two of these steps; name one of them")
                answers.append({"step": step.name, "seat": seat["seat"], "file": _in_run(str(file)), "call": facts["call"],
                                "model_asked": seat.get("model_asked"), "model_answered": by if (by := seat.get("model_answered")) not in (None, "unknown") else recorded.get(seat["seat"])})
    if not 2 <= len(answers) <= MOST:
        raise Refused(f"there {'is 1 answer' if len(answers) == 1 else f'are {len(answers)} answers'}; a set has 2 to {MOST}, so there is nothing to choose from")
    return run, answers


def _make(run: Path, table: dict, answers: list[dict], session: dict) -> Path:
    """Write the copies under the first number that is free, and then the key. The folder of the set."""
    names = team_names.Names(team_names.of_seats([*(s for held in table["roles"].values() for s in held), *team_names.configured()],
                                                 [answer["model_answered"] for answer in answers]))
    random.SystemRandom().shuffle(answers)
    try:
        texts = [(run / answer["file"]).read_bytes().decode("utf-8", "replace") for answer in answers]
    except OSError as exc:
        raise Refused(f"an answer cannot be read: {exc}") from exc
    names.number(texts)
    number = 1
    while True:
        folder = run / f"blind-{number}"
        if not os.path.lexists(folder) and not os.path.lexists(f"{folder}.json"):
            with contextlib.suppress(FileExistsError):
                folder.mkdir(mode=0o700)
                break
        number += 1
    letters = string.ascii_uppercase
    for letter, text in zip(letters, texts):
        save_answer(folder, f"{letter}.md", names.replace(text))
    key = {"session": session, "made": asks.now(), "copies": dict(zip(letters, answers)), "places": names.places, "replaced": names.replaced}
    save_answer(run, f"{folder.name}.json", as_json(key))
    return folder


def blind(given: tuple[str, ...], named: str | None, began: float, out: Say) -> None:
    """`ww team blind STEP...`. Raises Refused, and then no set is made."""
    run, answers = _answers(given)
    table = read_table(run)
    session = team_session.session_now(began, named)
    team_session.compare(session, table["roles"], team_session.LATER)
    check_judge(session, answers)
    files = {answer["file"] for answer in answers}
    with _alone(run):
        there = [(folder, key) for folder, key in _sets(run) if _files(key) == files]
        _known_elsewhere(run, there[0][0] if there else None, files)
        try:
            folder = there[0][0] if there else _make(run, table, answers, session)
        except OSError as exc:
            raise Refused(f"the set cannot be written in {run}: {exc}") from exc
    if not (key := key_of(folder)):
        raise Refused(f"the key of {folder} cannot be read back")
    out(str(folder))
    out(f"Copies: {', '.join(f'{letter}.md' for letter in key['copies'])}" + (" (made before)" if there else ""))
    out(f"{key['places']} place{'s' * (key['places'] != 1)} replaced in all copies together"
        + (f": {', '.join(key['replaced'])}" if key["replaced"] else ""))
    out(f"After the choice the names come back with `ww team reveal {folder} --chosen LETTER`.")


# ── ww team reveal ──────────────────────────────────────────────────────────


def _record(answers: dict[str, dict], chosen: str, again: bool) -> list[str]:
    """Store the choice with each seat; what could not be stored. `again`: the choice was kept before, so only a seat without
    one gets it, and what the owner corrected with `ww session asked-note` stays."""
    from .analytics.db import get_db

    missing = []
    try:
        with contextlib.closing(get_db()) as conn:
            asks.take_in(conn)
            for letter, answer in answers.items():
                try:
                    asks.note(conn, answer["call"], answer["seat"], chosen=letter == chosen, keep=again)
                except Refused as exc:
                    missing.append(f"{answer['seat']}: {exc}")
    except (sqlite3.Error, OSError) as exc:
        return [f"the analytics database cannot be written: {exc}"]
    return missing


def reveal(given: str, chosen: str | None, named: str | None, began: float, out: Say, err: Say) -> int:
    """`ww team reveal BLIND --chosen LETTER`. The exit code. Raises Refused, and then no name was printed."""
    folder = Path(given).resolve()
    if not (key := key_of(folder)):
        raise Refused(f"{given} is no set: it has no key that `ww team blind` wrote")
    run, letters = folder.parent, list(key["copies"])
    table = read_table(run)
    if chosen not in [*letters, NONE]:
        raise Refused(("--chosen LETTER is missing" if chosen is None else f"{chosen!r} is no letter of this set")
                      + f". The letters are {', '.join(letters)}, or {NONE} when none was good enough")
    session = team_session.session_now(began, named)
    team_session.compare(session, table["roles"], team_session.LATER)
    check_judge(session, writers(key))
    with _alone(run):
        if was := chosen_of(folder):
            if was["chosen"] is None:
                raise Refused(f"{folder.name}.chosen.json holds no choice that can be read, so no name is shown")
            if was["chosen"] != chosen:
                raise Refused(f"the choice for {folder} is {was.get('chosen')!r} and final, because the names are known by now")
        else:
            _known_elsewhere(run, folder, _files(key))
            try:
                save_answer(run, f"{folder.name}.chosen.json", as_json({"chosen": chosen, "at": asks.now(), "session": session}))
            except OSError as exc:
                err(f"ww: the choice cannot be kept, so no name is shown: {exc.strerror or exc}")
                return 1
    out(f"Chosen: {chosen}. The choice is final.")
    for letter, answer in key["copies"].items():
        out(f"{letter}: {answer['seat']}, asked {answer['model_asked']}, answered by {answer['model_answered'] or 'unknown'}, {run / _in_run(answer['file'])}")
    missing = _record(key["copies"], chosen, again=bool(was))
    for line in missing:
        err(f"not stored: {line}")
    out("A choice that was typed wrong, or that the owner does not share, is corrected in the record with:")
    for answer in key["copies"].values():
        out(f"  ww session asked-note {answer['call']} {answer['seat']} --chosen   (or --not-chosen)")
    return 1 if missing else 0
