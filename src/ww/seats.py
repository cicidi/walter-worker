"""Seats: a tool, a model and a level under a short name, and what may not be asked (walter-worker-swarm PRD-AM, PRD-AX).

A seat is written <tool>:<model>[@<level>], as in codex:gpt-6.3-astra@high. The model of OpenCode is <provider>/<model>.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from . import settings
from .settings import Refused, Remark

#: The provider of a tool's models. OpenCode's stands in the name of the model.
PROVIDERS = {"claude": "anthropic", "codex": "openai", "opencode": ""}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
#: A date that stands after a model's name (PRD-AP).
DATE = re.compile(r"-(\d{4}-\d{2}-\d{2}|\d{8})$")
_ANY_DATE = re.compile(r"-(\d{4}-\d{2}-\d{2}|\d{8}|\d{4})$")


@dataclass(frozen=True)
class Seat:
    name: str  # as it was typed
    tool: str
    provider: str
    model: str
    level: str | None = None

    @property
    def full(self) -> str:
        return f"{self.provider}/{self.model}"


def _part(text: str, what: str, whole: str) -> str:
    if not text or text.startswith("-") or not text.isprintable() or any(c.isspace() for c in text):
        raise Refused(f"{whole!r}: {what} is empty, holds a space or begins with -")
    return text


def read(text: str, name: str = "") -> Seat:
    """<tool>:<model>[@<level>] as a seat. Raises Refused for another form."""
    tool, colon, rest = text.partition(":")
    if not colon or tool not in PROVIDERS:
        raise Refused(f"{text!r} is not <tool>:<model>[@<level>] with the tool claude, codex or opencode")
    provider = PROVIDERS[tool]
    if not provider:
        provider, slash, rest = rest.partition("/")
        if not slash:
            raise Refused(f"{text!r}: a model of OpenCode is written <provider>/<model>")
        _part(provider, "the provider", text)
    model, at, level = rest.rpartition("@") if "@" in rest else (rest, "", "")
    if at:
        _part(level, "the level", text)
    return Seat(name or text, tool, provider, _part(model, "the model", text), level or None)


def settle(seat: Seat, listed: Callable[[str, str], bool]) -> Seat:
    """The seat once the list of models is known: a model whose whole name holds the @ is meant without a level."""
    whole = f"{seat.model}@{seat.level}"
    return replace(seat, model=whole, level=None) if seat.level and listed(seat.provider, whole) else seat


def check_seats(raw: dict) -> None:
    """Raises Refused for the first entry of ask.seats that is none."""
    for name, text in raw.items():
        if not NAME.fullmatch(str(name)):
            raise Refused("one of the names is none for a seat: letters, digits, _ and -, and a letter or a digit first")
        if not isinstance(text, str):
            raise Refused(f"the seat {name} is not a text such as codex:gpt-6.3-astra@high")
        try:
            read(text)
        except Refused:  # its reason repeats the text, and that can be a key
            raise Refused(f"the seat {name} is not <tool>:<model>[@<level>] with the tool claude, codex or opencode, as in codex:gpt-6.3-astra@high; "
                          "a model of OpenCode is written <provider>/<model>") from None


def is_about(remark: str, *keys: str) -> bool:
    """Whether a remark of the settings means that the user's own value of one of `keys`, or their whole file, is not used."""
    return isinstance(remark, Remark) and remark.file == str(settings.user_file()) and remark.key in ("", *keys)


def usable(key: str) -> object:
    """The value of a setting. Raises Refused when what the user wrote cannot be used, where the settings go on with a default."""
    values, problems = settings.explain(only=key)
    if wrong := [p for p in problems if is_about(p, key)]:
        raise Refused(wrong[0])
    return values[0].value


def file_problem() -> str:
    """Why the user's whole settings file cannot be read, or ""."""
    return next((p for p in settings.explain(only="ask.off")[1] if is_about(p)), "")


def configured() -> dict[str, Seat]:
    """Every seat by its name: the user's, and those that come with walter-worker."""
    return {name: read(text, name) for name, text in usable("ask.seats").items()}


def named(name: str, seats: dict[str, Seat]) -> Seat:
    """The seat or the model that a name of the command line means. Raises Refused when it is neither."""
    if name in seats:
        return seats[name]
    if name.partition(":")[0] in PROVIDERS and ":" in name:
        return read(name, name)
    for begins, tool in (("claude-", "claude"), ("gpt-", "codex")):
        if name.startswith(begins) and "/" not in name:
            return read(f"{tool}:{name}", name)
    if "/" in name:
        return read(f"opencode:{name}", name)
    raise Refused(f"{name!r} is neither a seat nor a model. The seats are: {', '.join(seats)}")


# ── what is switched off ────────────────────────────────────────────────────


def _dated(model: str) -> tuple[str, str]:
    """A model's name without the date after it, and the date in digits ("" when there is none)."""
    found = _ANY_DATE.search(model)
    return (model[:found.start()], found[1].replace("-", "")) if found else (model, "")


def _names(model: str) -> set[str]:
    """The names a model goes by: its own, and without what stands after @ or :."""
    return {model, model.partition("@")[0], model.partition(":")[0], re.split("[@:]", model)[0]} - {""}


def _same_model(entry: str, model: str) -> bool:
    """Whether a name in ask.off holds for this model, also under a longer name of it (PRD-AX)."""
    entry_name, entry_date = _dated(entry)
    for name in _names(model):
        bare, date = _dated(name)
        if name == entry or bare == entry or entry_date and bare == entry_name and date in ("", entry_date):
            return True
    return False


def switched_off(seat: Seat, entries: Iterable[str]) -> str:
    """The entry of ask.off that holds for the seat, or ""."""
    provider, model = seat.provider.lower(), seat.model.lower()
    for entry in entries:
        name = entry.lower()
        at, slash, rest = name.partition("/")
        if slash and at == provider and _same_model(rest, model):
            return entry
        if not slash and (name == provider or _same_model(name, model) or _same_model(name, model.rpartition("/")[2])):
            return entry
    return ""


def is_one_model(one: str, other: str) -> bool:
    """Whether switching off one by its name alone would switch off the other; `.` and `-` between digits are the same (PRD-BN)."""
    one, other = (re.sub(r"(?<=\d)\.(?=\d)", "-", model) for model in (one, other))
    return any(switched_off(Seat("", "", "", a), [_dated(b.rpartition("/")[2])[0]]) for a, b in ((one, other), (other, one)))


def fits_nothing(entry: str, listed: Iterable[tuple[str, str]]) -> bool:
    """Whether an entry of ask.off holds for no model of the list, which may be a typing error."""
    return not any(switched_off(Seat("", "", provider, model), [entry]) for provider, model in listed)
