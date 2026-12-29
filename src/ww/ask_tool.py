"""What the three tools of `ww ask` have in common: the questions of the check, the call, and its end (DSGN-R, DSGN-T)."""
from __future__ import annotations

import contextlib
import json
import os
import re
import threading
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from . import ask_places, asks
from .ask_run import Done, Programs
from .model_list import Models
from .redact import redact_for_review
from .seats import Seat
from .settings import Refused

INSTRUCTION = "Answer the text you are given. You have no tools and see no files."
#: How long a tool may take for a question of the check, and what a minute of --minutes is.
CHECK_SECONDS = 60
MINUTE = 60
LONGEST_REASON = 300
LONGEST_NAME = 100


class Failed(Exception):
    """The seat has no answer; the message is the reason, and `phrase` the words that the record keeps (PRD-BH)."""

    def __init__(self, why: str, phrase: str = asks.NO_ANSWER) -> None:
        super().__init__(why)
        self.phrase = phrase


def words(text: str) -> str:
    """What a tool said, as one line without keys and without the control characters of a terminal."""
    text = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", redact_for_review(text)[0])
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def reason(text: str) -> str:
    said = words(text)
    return said if len(said) <= LONGEST_REASON else said[:LONGEST_REASON - 3] + "..."


@dataclass
class Answer:
    text: str
    model: str = ""  # "": the tool does not say which model answered
    tokens_in: int | None = None
    tokens_out: int | None = None

    def __post_init__(self) -> None:
        """The name is a word of the service, and it is printed and kept: one short line, or nothing when it is no text."""
        said = words(self.model) if isinstance(self.model, str) else ""
        self.model = said if len(said) <= LONGEST_NAME else said[:LONGEST_NAME - 3] + "..."


def as_text(text: str) -> str:
    """A first line with / would be carried out as a command of the tool; after an empty line it is text."""
    return "\n" + text if text.startswith("/") else text


def count(*said: object) -> int | None:
    """The sum of these numbers of tokens, or None when the service said none, or something that is no such number."""
    held = [n for n in said if n is not None]
    if not held or not all(type(n) is int and 0 <= n < 10 ** 12 for n in held):
        return None
    return sum(held)


def events(done: Done) -> Iterator[dict]:
    """The JSON objects of the output, one in a line; other lines are left out."""
    for line in done.out.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def on_this_machine(service: str) -> str:
    """The address of a test service. Raises ValueError for one that is not on the machine itself."""
    at = urlsplit(service)
    if at.scheme != "http" or at.hostname not in ("127.0.0.1", "localhost", "::1") or "@" in at.netloc:
        raise ValueError(f"{service} is not on this machine")
    return service


class Tool:
    """One of the three programs, for the time of one call. It is asked each question once."""

    name = title = login_with = ""
    #: More variables of the caller that the tool gets.
    also: tuple[str, ...] = ()
    #: What the tool calls a level and a seat cannot have, with the reason.
    no_levels: dict[str, str] = {}

    def __init__(self, programs: Programs, scratch: Path, models: Models, cwd: Path, fixed: dict[str, str] | None = None) -> None:
        self.programs, self.scratch, self.models, self.fixed = programs, scratch, models, fixed
        self.program, self.missing = ask_places.find(self.name, cwd) if fixed is None else ask_places.fixed(self.name, fixed.get(self.name), cwd)
        self._said: dict[tuple[str, ...], Done] = {}
        self._lock = threading.Lock()

    # ── the questions of the check ──────────────────────────────────────────

    def folder(self) -> Path:
        """The empty folder that the tool runs in."""
        folder = self.scratch / "work"
        folder.mkdir(exist_ok=True)
        return folder

    def environment(self, seat: Seat | None = None) -> dict[str, str]:
        env = ask_places.environment(self.program, self.folder(), self.also)
        if self.fixed is not None:  # what the tool itself keeps for a moment may not lie where a session of Codex can change it
            for name in ("tmp", "bin"):
                (self.scratch / name).mkdir(exist_ok=True)
            env |= {"TMPDIR": str(self.scratch / "tmp"), "PATH": os.pathsep.join([str(self._runners()), *ask_places.SYSTEM_PATH])}
        return env

    def _runners(self) -> Path:
        """A folder with what runs a script of the tool's, and nothing else of the program's own folder: a link there can lead anywhere."""
        for name in ("node", "bun"):
            at = self.program.parent / name
            if at.is_file() and not ask_places.session_can_write(at, Path.cwd()):
                with contextlib.suppress(FileExistsError):
                    (self.scratch / "bin" / name).symlink_to(at)
        return self.scratch / "bin"

    def question(self, *args: str, env: dict[str, str] | None = None) -> Done:
        """Ask the program itself. Raises Refused when it does not answer in time or cannot be started."""
        with self._lock:
            if args not in self._said:
                self._said[args] = self._ask([str(self.program), *args], env or self.environment())
        return self._said[args]

    def _ask(self, argv: list[str], env: dict[str, str]) -> Done:
        try:
            done = self.programs.run(argv, env, self.folder(), CHECK_SECONDS)
        except OSError as exc:
            raise Refused(f"{self.title} could not be started: {exc}", asks.TOOL_MISSING) from exc
        if done.code is None:
            raise Refused(f"{self.title} did not answer within {CHECK_SECONDS} seconds and was stopped")
        return done

    def unexpected(self, done: Done, *args: str) -> Refused:
        said = words(done.err or done.out)
        return Refused(f"`{self.name} {' '.join(args)}` ended with code {done.code}" + (f": {said}" if said else ""))

    @staticmethod
    def first_of(folders: Iterable[Path], names: Iterable[str]) -> Path | None:
        """The first of these files that is there, in any of the folders."""
        return next((folder / name for folder in folders for name in names if (folder / name).exists()), None)

    def login(self, provider: str) -> None:
        """Raises Refused when there is no login at this provider, or when settings are in force that a call cannot keep out."""
        raise NotImplementedError

    def offers(self, provider: str) -> dict[str, list[str]] | None:
        """The models that the program itself knows, with their levels; None when it cannot say."""
        raise NotImplementedError

    def ready(self, seat: Seat) -> None:
        """The last point of the check. Raises Refused."""

    def limits(self) -> list[str]:
        """What comes along with a text although it should not, each as a sentence (PRD-AO)."""
        return []

    # ── the call ────────────────────────────────────────────────────────────

    def command(self, seat: Seat, service: str = "") -> tuple[list[str], dict[str, str]]:
        """The command line and the environment that send a text to the seat.

        `service` is the address of a test service on this machine. `ww ask` never names one, and nothing leads to it
        from outside; only scripts/try_ask_tools.py does (PRD-AO).
        """
        raise NotImplementedError

    def answer(self, done: Done) -> Answer:
        """What the finished program said. Raises Failed when there is no complete answer."""
        raise NotImplementedError

    def ask(self, seat: Seat, text: str, minutes: int) -> tuple[Answer, int]:
        """Send the text once. Raises Failed with the reason; the seconds are in its attribute `seconds`."""
        started = time.monotonic()
        try:
            argv, env = self.command(seat)
            done = self.programs.run(argv, env, self.folder(), minutes * MINUTE, as_text(text))
            if done.code is None:
                raise Failed(f"no answer within {minutes} minute{'s' * (minutes != 1)}, so it was stopped", asks.TIME_WAS_UP)
            try:
                answer = self.answer(done)
            except (AttributeError, KeyError, TypeError) as exc:
                raise Failed(f"the output of {self.title} is not in the form that is known: {type(exc).__name__}") from exc
            if done.code:
                raise Failed(f"{self.title} ended with code {done.code} after an answer{self._error_output(done)}")
            if not answer.text.strip():
                raise Failed(f"{self.title} gave an empty answer and ended with code 0")
            return answer, done.seconds
        except OSError as exc:
            exc = Failed(f"{self.title} could not be started: {exc}", asks.TOOL_MISSING)
            exc.seconds = round(time.monotonic() - started)
            raise exc from None
        except Failed as exc:
            exc.seconds = round(time.monotonic() - started)
            raise

    @staticmethod
    def _error_output(done: Done) -> str:
        return f": {words(done.err)}" if done.err.strip() else ""

    def no_end(self, done: Done) -> Failed:
        """The tool ended without saying that the answer is there."""
        return Failed(f"{self.title} ended with code {done.code} without reporting a complete answer{self._error_output(done)}")
