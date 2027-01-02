"""`ww ask`: one text to one or more models, each answer in a file (walter-worker-swarm PRD-AL to PRD-AR, DSGN-R)."""
from __future__ import annotations

import errno
import json
import os
import re
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import asks, seats, teams
from .ask_check import SANDBOX, Checked, Checker, about_list, list_for
from .ask_run import Ended, Programs, Stopped, held_back
from .ask_tool import Failed, count, reason
from .redact import redact_for_review
from .seats import Seat
from .settings import Refused

FACTS = "facts.json"
ENDED = 130
STOPPED = "it was stopped, because the call was ended from outside"

Say = Callable[[str], None]


# ── stage 1: the call is read ───────────────────────────────────────────────


def text_of(raw: bytes, name: str) -> str:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Refused(f"{name} is not UTF-8: {exc.reason} at byte {exc.start}") from exc
    if not text.strip() or not text.strip("\ufeff\x00 \t\r\n"):
        raise Refused(f"{name} is empty")
    return text


def file_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "-", name)


def answer_file(name: str) -> str:
    return file_name(name) + ".md"


def check_folder(folder: Path, names: list[str]) -> None:
    """Raises Refused when the answers of these seats cannot be written there. Makes nothing."""
    files: dict[str, str] = {}
    for name in names:
        other = files.setdefault(answer_file(name).lower(), name)
        if other is not name or names.count(name) > 1:
            raise Refused(f"{other} and {name} lead to the same file {answer_file(name)}")
    there = folder
    while not os.path.lexists(there) and there != there.parent:
        there = there.parent
    if not there.is_dir() or not os.access(there, os.W_OK | os.X_OK):
        raise Refused(f"{folder} cannot be written: {there} is {'read-only' if there.is_dir() else 'no folder'}")
    for file in [FACTS, *map(answer_file, names)]:
        if os.path.lexists(folder / file):
            raise Refused(f"{folder / file} is there already; name another folder")


# ── the files ───────────────────────────────────────────────────────────────


def save_answer(folder: Path, name: str, text: str) -> None:
    """Write an answer in one step, and never over a file or a link that is there. Raises OSError."""
    draft, data = folder / f".{name}.{os.getpid()}", text.encode("utf-8", "replace")
    try:
        draft.write_bytes(data)
        try:
            os.link(draft, folder / name)
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EMLINK):
                raise
            with open(folder / name, "xb") as file:  # a file system without links
                file.write(data)
    finally:
        draft.unlink(missing_ok=True)


def _json(facts: dict) -> bytes:
    return (json.dumps(facts, indent=2, ensure_ascii=False) + "\n").encode("utf-8", "replace")


def take_folder(folder: Path, facts: dict) -> None:
    """Make the folder and the first facts.json in it. Raises Refused when another call was faster."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        draft = folder / f".{FACTS}.{os.getpid()}"
        try:
            draft.write_bytes(_json(facts))
            try:
                os.link(draft, folder / FACTS)
            except FileExistsError:
                raise Refused(f"another call has the folder {folder}") from None
            except OSError:
                with open(folder / FACTS, "xb") as file:
                    file.write(_json(facts))
        finally:
            draft.unlink(missing_ok=True)
    except FileExistsError:
        raise Refused(f"another call has the folder {folder}") from None
    except OSError as exc:
        raise Refused(f"{folder} cannot be written: {exc}") from exc


def replace_facts(folder: Path, facts: dict) -> None:
    draft = folder / f".{FACTS}.{os.getpid()}"
    try:
        draft.write_bytes(_json(facts))
        os.replace(draft, folder / FACTS)
    finally:
        draft.unlink(missing_ok=True)


def _first_facts(checked: Checked) -> dict:
    """What is known of a seat before it is asked."""
    seat, failed = checked.seat, bool(checked.reason)
    return {"seat": seat.name, "tool": seat.tool, "provider": seat.provider, "model_asked": seat.model, "model_answered": None,
            "level_asked": seat.level, "ok": False if failed else None, "reason": checked.reason, "seconds": None,
            "tokens_in": None, "tokens_out": None, "file": None, "limits": checked.limits}


# ── the call ────────────────────────────────────────────────────────────────


class Call:
    """One `ww ask`, from the names of the command line to its exit code."""

    def __init__(self, names: list[str], out: Say, err: Say) -> None:
        configured = seats.configured()
        self.off, self.provider = seats.usable("ask.off"), seats.usable("llm.provider")
        self.seats: list[Seat] = [seats.named(name, configured) for name in names]
        self.configured = list(configured.values())
        self.out, self.err, self.programs = out, err, Programs()
        self.sandboxed = False
        self.id = asks.new_id()
        #: For each seat that has ended the phrase of its failure, or None, and the time.
        self.ends: dict[str, tuple[str | None, str]] = {}
        #: Once it has ended: what facts.json holds, and whether there is a record.
        self.facts: dict = {}
        self.recorded = False

    def check(self, scratch: Path) -> tuple[Checker, list[Checked]]:
        """Stage 2: every seat in a thread of its own."""
        models = list_for(self.configured)
        for line in about_list(models):
            self.err(line)
        checker = Checker(self.off, self.provider, models, self.programs, scratch)
        self.sandboxed = checker.sandboxed
        with ThreadPoolExecutor(len(self.seats)) as pool:
            return checker, self.programs.results(pool, [pool.submit(checker.check, seat) for seat in self.seats])

    def say_places(self, places: list[dict], say: Say) -> None:
        if places:
            say(f"{len(places)} place{'s' * (len(places) != 1)} of the text replaced, because of a key or a password: "
                + "; ".join((f"{p['part']}, " if "part" in p else "") + f"line {p['line']} ({p['kind']})" for p in places))

    def only_check(self, text: str | None, as_json: bool) -> tuple[int, list[dict]]:
        """`ww ask --check`: writes nothing and sends nothing."""
        with tempfile.TemporaryDirectory(prefix="ww-ask-", ignore_cleanup_errors=True) as scratch:
            checked = self.check(Path(scratch))[1]
        if text is not None:
            self.say_places(redact_for_review(text)[1], self.err if as_json else self.out)
        rows = [{"seat": c.seat.name, **teams.facts(c.seat), "ok": not c.reason, "reason": c.reason, "limits": c.limits, "notes": c.notes}
                for c in checked]
        for c in checked:
            self._say_checked(c, self.err if as_json else self.out, bad_only=as_json)
        return (2 if any(c.reason for c in checked) else 0), rows

    def _say_checked(self, c: Checked, say: Say, bad_only: bool = False) -> None:
        seat = c.seat
        if c.reason and not bad_only:
            say(f"{seat.name}: {c.reason}")
        elif not bad_only:
            say(f"{seat.name}: good, {seat.tool}, {seat.provider}, {seat.model}, {f'level {seat.level}' if seat.level else 'no level'}")
        for line in ([] if bad_only else c.limits) + c.notes:
            say(f"  {seat.name}: {line}" if bad_only else f"  {line}")

    def ask(self, text: str, folder: Path, minutes: int, role: str = "", team: str = "", about: str = "",
            replaced: list[dict] | None = None, begin: Callable[[], None] | None = None) -> int:
        """Send the text to every seat that passes the check, and write the files. The exit code.

        The call leaves a record under `self.id`, with the three labels (PRD-BD). `replaced` says that the caller has
        taken the keys out of the text already, and where. `begin` runs once, when the folder is taken and no program has
        the text yet; when it raises an OSError, nothing is sent.
        """
        check_folder(folder, [seat.name for seat in self.seats])
        with tempfile.TemporaryDirectory(prefix="ww-ask-", ignore_cleanup_errors=True) as scratch:
            checker, checked = self.check(Path(scratch))
            good = [c for c in checked if not c.reason]
            text, places = redact_for_review(text) if replaced is None else (text, replaced)
            self.facts = facts = {"call": self.id, "started": asks.now(), "ended": None, "pid": os.getpid(), "replaced": places, "seats": [_first_facts(c) for c in checked]}
            record = asks.Record(self.id, len(text), facts["started"], {"role": role, "team": team, "about": about})
            self.ends = {c.seat.name: (c.phrase, facts["started"]) for c in checked if c.reason}
            if not good:
                self._say_not_asked(checked)
                if not self.sandboxed:
                    record.write(facts["seats"], self.ends)
                    self.recorded = record.finish(self.err)
                return 2
            taken = False
            try:
                with held_back():
                    take_folder(folder, facts)
                    taken = True
                record.write(facts["seats"], self.ends)
                begun = self._begin(begin, facts, record) if begin else True
                self._say_not_asked(checked)
                self.say_places(places, self.err)
                if begun:
                    self._send(checker, checked, facts, text, folder, minutes, record)
                code = self._finish(folder, facts)
            except BaseException as exc:
                # Whatever ends the call: from the moment that facts.json is there it gets its end.
                if taken:
                    self._finish(folder, facts)
                    record.write(facts["seats"], self.ends)
                    self.recorded = record.finish(self.err)
                if not taken or not isinstance(exc, Ended):
                    raise
                return ENDED
            self.recorded = record.finish(self.err)
            return code

    def _begin(self, begin: Callable[[], None], facts: dict, record: asks.Record) -> bool:
        """What the caller does before the text is sent. When it cannot, every seat has failed with this reason."""
        try:
            begin()
            return True
        except OSError as exc:
            for f in facts["seats"]:
                if f["ok"] is None:
                    self.ends[f["seat"]] = asks.NOT_SAVED, asks.now()
                    f |= {"ok": False, "reason": reason(str(exc))}
                    self.out(f"{f['seat']}: failed, {f['reason']}")
            record.write(facts["seats"], self.ends)
            return False

    def _say_not_asked(self, checked: list[Checked]) -> None:
        for c in checked:
            if c.reason:
                self.out(f"{c.seat.name}: not asked, {c.reason}")
            for line in c.limits + c.notes:
                self.err(f"{c.seat.name}: {line}")

    def _finish(self, folder: Path, facts: dict) -> int:
        """Write the last facts.json. The exit code."""
        for f in facts["seats"]:
            if f["ok"] is None:
                self.ends[f["seat"]] = asks.STOPPED, asks.now()
                f |= {"ok": False, "reason": STOPPED}
        facts["ended"] = asks.now()
        try:
            replace_facts(folder, facts)
        except OSError as exc:
            self.err(f"{folder / FACTS} could not be saved: {exc}")
            return 1
        return 0 if all(f["ok"] for f in facts["seats"]) else 1

    def _send(self, checker: Checker, checked: list[Checked], facts: dict, text: str, folder: Path, minutes: int,
              record: asks.Record) -> None:
        """Stage 3: every good seat in a thread of its own; each answer is written when it arrives."""
        writing = threading.Lock()

        def one(c: Checked, seat_facts: dict) -> dict:
            tool, name = checker.tools[c.seat.tool], answer_file(c.seat.name)
            seat_facts |= {"model_answered": "unknown", "tokens_in": "unknown", "tokens_out": "unknown"}
            try:
                answer, seat_facts["seconds"] = tool.ask(c.seat, text, minutes)
                seat_facts |= {"model_answered": answer.model or "unknown", "tokens_in": _known(count(answer.tokens_in)), "tokens_out": _known(count(answer.tokens_out))}
                if answer.model and not is_same_model(c.seat.model, answer.model):
                    raise Failed(f"{answer.model} answered, and {c.seat.model} was asked", asks.ANOTHER_MODEL)
                with writing:
                    save_answer(folder, name, answer.text)
                self.ends[c.seat.name] = None, asks.now()
                seat_facts |= {"ok": True, "file": name}
            except Stopped:
                self.ends[c.seat.name] = asks.STOPPED, asks.now()
                seat_facts |= {"ok": False, "reason": STOPPED}
            except (Failed, OSError) as exc:
                self.ends[c.seat.name] = getattr(exc, "phrase", asks.NOT_SAVED), asks.now()
                seat_facts |= {"ok": False, "reason": reason(str(exc)), "seconds": getattr(exc, "seconds", seat_facts["seconds"])}
            return seat_facts

        def say(done: dict) -> None:
            took = f" after {done['seconds']} s" if done["seconds"] is not None else ""
            self.out(f"{done['seat']}: answered{took}, {folder / done['file']}" if done["ok"] else f"{done['seat']}: failed{took}, {done['reason']}")

        todo = [(c, f) for c, f in zip(checked, facts["seats"]) if not c.reason]
        with ThreadPoolExecutor(len(todo)) as pool:
            try:
                for future in as_completed([pool.submit(one, c, f) for c, f in todo]):
                    done = future.result()
                    record.write(facts["seats"], self.ends)
                    say(done)
            except BaseException:
                self.programs.stop()  # then every thread comes to its end, and the pool can be left
                raise


def _known(value: int | None) -> int | str:
    return "unknown" if value is None else value


def is_same_model(asked: str, answered: str) -> bool:
    """The same name, or this name with a date after it (PRD-AP)."""
    return answered == asked or bool(seats.DATE.search(answered)) and seats.DATE.sub("", answered) == asked


def outside_the_sandbox(command: str) -> str:
    return f"{SANDBOX[0].upper()}{SANDBOX[1:]}. Run this there:\n  {command}"
