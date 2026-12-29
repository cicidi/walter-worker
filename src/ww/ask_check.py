"""The check of a seat before anything is sent (walter-worker-swarm PRD-AP, PRD-AU to PRD-AX, DSGN-T)."""
from __future__ import annotations

import os
import socket
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from . import model_list, seats
from .ask_claude import Claude
from .ask_codex import Codex
from .ask_opencode import OpenCode
from .ask_run import Programs
from .ask_tool import Tool, reason
from .model_list import Models
from .seats import Seat
from .settings import Refused

TOOLS: dict[str, type[Tool]] = {tool.name: tool for tool in (Claude, Codex, OpenCode)}
SANDBOX = "the command runs in Codex's sandbox, which has no network; it has to run outside the sandbox"


def way_outside() -> bool:
    """Whether the system has a way to an address outside this machine. Connecting a UDP socket sends nothing."""
    for family, address in ((socket.AF_INET, "192.0.2.1"), (socket.AF_INET6, "2001:db8::1")):
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as probe:
                probe.connect((address, 9))
                return True
        except OSError:
            continue
    return False


def in_codex_sandbox() -> bool:
    """Codex sets the variable for a command outside its sandbox too, so both signs are needed (PRD-AV)."""
    return os.environ.get("CODEX_SANDBOX_NETWORK_DISABLED") == "1" and not way_outside()


@dataclass
class Checked:
    seat: Seat
    reason: str = ""  # "": the seat is good
    limits: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


class Checker:
    """Everything a call knows: the settings, the list of models, and the tools it has asked."""

    def __init__(self, off: list[str], provider: str, models: Models, programs: Programs, scratch: Path) -> None:
        self.off, self.provider, self.models = off, provider, models
        self.sandboxed = in_codex_sandbox()
        self.tools = {name: kind(programs, scratch, models, Path.cwd()) for name, kind in TOOLS.items()}
        listed = [(p, m) for p, held in models.rows.items() for m in held]
        self.no_model = [f"{entry!r} in ask.off fits no model of the list; it stays in force, but may be a typing error"
                         for entry in off if listed and seats.fits_nothing(entry, listed)]

    def let_opencode_refresh(self) -> None:
        """OpenCode keeps a list of its own; when ours is new, it gets the new models too (PRD-AT)."""
        tool = self.tools["opencode"]
        if self.models.refreshed and self.provider != "off" and tool.program:
            try:
                tool.refresh()
            except Refused:
                pass  # its result does not matter for our list

    def check(self, seat: Seat) -> Checked:
        """The first point that fails is the reason. The seat of the result has its level settled."""
        seat = seats.settle(seat, self.models.has)
        found = Checked(seat)
        try:
            self._points(seat)
            found.limits = self.tools[seat.tool].limits()
        except Refused as exc:
            found.reason = reason(str(exc))
        if not found.reason and self.models.state(seat):
            found.notes.append(self.about_state(seat))
        found.notes += self.no_model
        return found

    def _points(self, seat: Seat) -> None:
        tool = self.tools[seat.tool]
        self.usable(tool, seat)
        tool.login(seat.provider)
        levels = self.levels(tool, seat)
        if seat.level == "ultra" and seat.tool == "codex":
            raise Refused("the level ultra works with several agents, which a seat does not have")
        if seat.level and seat.level not in levels:
            raise Refused(f"{seat.model} has no level {seat.level!r}; " + (f"it has {', '.join(levels)}" if levels else "it has no levels"))
        tool.ready(seat)

    def usable(self, tool: Tool, seat: Seat) -> None:
        """The points that need no program. Raises Refused."""
        if self.provider == "off" and tool.name != "claude":
            raise Refused(f"llm.provider is off, which keeps texts from {tool.title}")
        if self.sandboxed:
            raise Refused(SANDBOX)
        if entry := seats.switched_off(seat, self.off):
            raise Refused(f"{seat.full} is switched off by the entry {entry!r} in ask.off")
        if not tool.program:
            raise Refused(f"{tool.title}: {tool.missing}")

    def levels(self, tool: Tool, seat: Seat) -> list[str]:
        """The levels of the model. Raises Refused when there is no such model for this tool (the table of PRD-AP)."""
        offered, state, row = tool.offers(seat.provider), self.models.state(seat), self.models.row(seat.provider, seat.model)
        if offered is not None and seat.model in offered:
            return offered[seat.model]
        if state == "gone" or state and offered is not None:
            raise Refused(self.about_state(seat))
        if offered is None and row:
            known = tool.levels()
            return [level for level in row["levels"] if level in known]
        if offered is None and not self.models.rows:
            raise Refused(f"{seat.model} cannot be checked: there is no list of models ({self.models.problem or 'it is missing'})")
        if row and tool.name == "codex":
            raise Refused(f"Codex {tool.version} does not know {seat.model}; update Codex")
        if row:
            raise Refused(f"OpenCode does not offer {seat.full}")
        raise Refused(f"there is no such model as {seat.full}")

    def about_state(self, seat: Seat) -> str:
        """That a model is gone or goes away, with the newest of its family (PRD-AU)."""
        state, newest = self.models.state(seat), self.models.newest(seat)
        said = f"{seat.full} is {'gone from the list of models' if state == 'gone' else 'going away'}; "
        if not newest:
            return said + "no newer model of its family was found"
        entry = seats.switched_off(Seat("", seat.tool, seat.provider, newest), self.off)
        return said + f"the newest of its family is {seat.provider}/{newest}" + (f", which is switched off by {entry!r} in ask.off" if entry else "")


def about_list(models: Models) -> Iterator[str]:
    """What `ww ask` says about the list itself."""
    if models.refreshed:
        yield "The list of models was refreshed; `ww models` tells what changed."
    yield from list_problem(models)


def list_problem(models: Models) -> Iterator[str]:
    if models.problem and models.fetched is None:
        yield f"There is no list of models, and it could not be fetched: {reason(models.problem)}"
    elif models.problem:
        yield f"The list of models is {models.days} days old and could not be fetched: {reason(models.problem)}"


def list_for(configured: list[Seat] | None, now_please: bool = False) -> Models:
    without = "Codex's sandbox has no network" if in_codex_sandbox() else ""
    return model_list.get(configured, now_please, without)
