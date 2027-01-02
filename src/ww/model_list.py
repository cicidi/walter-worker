"""Which models exist: the list of models.dev, kept in ~/.ww/models.json (walter-worker-swarm PRD-AT, PRD-AU, DSGN-X)."""
from __future__ import annotations

import contextlib
import fcntl
import json
import math
import re
import threading
import time
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from . import places
from .seats import Seat

URL = "https://models.dev/api.json"
#: The greatest age of the list, and how long fetching it may take.
MAX_AGE = 7 * 86400
SECONDS = 30
#: Without these two what was fetched is no list.
NEEDED = ("anthropic", "openai")
now = time.time

Rows = dict[str, dict[str, dict]]  # provider, model, its facts


@dataclass
class Models:
    """The list as it is kept, and what the last look at the service brought."""

    fetched: float | None = None
    rows: Rows = field(default_factory=dict)
    login: dict[str, list[str]] = field(default_factory=dict)  # the variables that hold a provider's key
    compared: float | None = None
    new: list[str] = field(default_factory=list)
    gone: list[str] = field(default_factory=list)
    problem: str = ""
    refreshed: bool = False

    def row(self, provider: str, model: str) -> dict | None:
        return self.rows.get(provider, {}).get(model)

    def has(self, provider: str, model: str) -> bool:
        row = self.row(provider, model)
        return bool(row) and not row["gone"]

    def state(self, seat: Seat) -> str:
        """"gone", "going away" or ""."""
        row = self.row(seat.provider, seat.model) or {}
        return "gone" if row.get("gone") else "going away" if row.get("going_away") else ""

    def newest(self, seat: Seat) -> str:
        """The newest model of the seat's family at the same provider, or "" when none is known (PRD-AU)."""
        of_provider = self.rows.get(seat.provider, {})
        family = (of_provider.get(seat.model) or {}).get("family")
        if not family:
            return ""
        members = {name: row for name, row in of_provider.items() if row["family"] == family}
        # gpt-6-luna-healthcare is a special form of gpt-6-luna; claude-opus-5-6 is none of claude-opus-5.
        special = {name for name in members for other in members if re.match(re.escape(other) + r"-[^\W\d]", name)}
        left = [name for name, row in members.items()
                if name != seat.model and name not in special and not row["gone"] and not row["going_away"]]
        left.sort(key=lambda name: (len(name), name))
        return max(left, key=lambda name: members[name]["released"] or "", default="")

    @property
    def days(self) -> int:
        return int((now() - (self.fetched or 0)) // 86400)


# ── reading ─────────────────────────────────────────────────────────────────


def _is_name(text: object) -> bool:
    return isinstance(text, str) and bool(text) and text.isprintable() and " " not in text


def _price(cost: object, side: str) -> float | None:
    value = cost.get(side) if isinstance(cost, dict) else None
    return value if type(value) in (int, float) and math.isfinite(value) else None


def _row(entry: dict, maker: object = "") -> dict:
    """A model of the list. `maker` is the name of its provider there, such as "Z.AI Coding Plan"; both names are for blind copies (PRD-BR)."""
    options = entry.get("reasoning_options")
    levels = [level for option in options if isinstance(option, dict) and option.get("type") == "effort"
              and isinstance(option.get("values"), list) for level in option["values"]] if isinstance(options, list) else []
    family, released, name = entry.get("family"), entry.get("release_date"), entry.get("name")
    return {"family": family if _is_name(family) else "", "name": name if isinstance(name, str) and name.isprintable() else "",
            "maker": maker if isinstance(maker, str) and maker.isprintable() else "",
            "released": released if isinstance(released, str) and re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", released) else None,
            "price_in": _price(entry.get("cost"), "input"), "price_out": _price(entry.get("cost"), "output"),
            "levels": [level for level in levels if _is_name(level)],
            "going_away": entry.get("status") == "deprecated", "gone": False}


def read_raw(text: bytes) -> tuple[Rows, dict[str, list[str]]]:
    """What the service gave, as rows and login variables. Raises ValueError when it is no list (PRD-AT)."""
    try:
        data = json.loads(text)
    except RecursionError as exc:
        raise ValueError("it is nested too deeply") from exc
    if not isinstance(data, dict):
        raise ValueError("it is no JSON object")
    rows: Rows = {}
    login: dict[str, list[str]] = {}
    for provider, held in data.items():
        models = held.get("models") if isinstance(held, dict) else None
        if not _is_name(provider) or not isinstance(models, dict):
            continue
        rows[provider] = {name: _row(entry, held.get("name")) for name, entry in models.items() if _is_name(name) and isinstance(entry, dict)}
        env = held.get("env")
        login[provider] = [n for n in env if isinstance(n, str) and re.fullmatch(r"\w+", n)] if isinstance(env, list) else []
    if missing := [name for name in NEEDED if not rows.get(name)]:
        raise ValueError(f"it has no model of {' and '.join(missing)}")
    return rows, login


def _file():
    return places.folder() / "models.json"


def load() -> Models:
    """The kept list; an empty one when there is none or the file is damaged."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        rows = {provider: {name: {key: row.get(key, empty) if key in ("name", "maker") else row[key] for key, empty in _row({}).items()}
                          for name, row in held.items() if _is_name(name)}
                for provider, held in data["rows"].items() if _is_name(provider)}
        return Models(float(data["fetched"]), rows, dict(data["login"]), data["compared"],
                      [n for n in data["new"] if _is_name(n)], [n for n in data["gone"] if _is_name(n)])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return Models()


# ── fetching ────────────────────────────────────────────────────────────────


def _fetch() -> bytes:
    """The list from the service. Raises OSError with the reason. A thread, because looking up a name knows no time limit."""
    box: dict = {}

    def work() -> None:
        try:
            request = urllib.request.Request(URL, headers={"User-Agent": "walter-worker", "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=SECONDS) as answer:
                box["data"] = answer.read()
        except Exception as exc:  # noqa: BLE001 - whatever went wrong is the reason that is shown
            box["why"] = str(getattr(exc, "reason", "") or exc) or type(exc).__name__

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(SECONDS)
    if "data" in box:
        return box["data"]
    raise OSError(box.get("why") or f"no answer within {SECONDS} seconds")


@contextlib.contextmanager
def _alone() -> Iterator[None]:
    """One refresh at a time; a second caller waits for the first."""
    places.make_folder()
    with open(places.folder() / "models.lock", "w") as lock:
        until = time.monotonic() + SECONDS + 5
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > until:
                    raise OSError("another refresh does not come to its end") from None
                time.sleep(0.05)
        yield


def keep(fetched: tuple[Rows, dict[str, list[str]]], when: float, seats: Iterable[Seat] | None = ()) -> None:
    """Put a new list in the place of the kept one, with what changed.

    The row of a seat's model that is no longer there is carried over as gone, so that its family stays known. With
    `seats` as None nobody knows which models have a seat, so every row that is missing is carried over until next time.
    """
    from .config import write_whole

    old, (rows, login) = load(), fetched
    was = {f"{p}/{m}" for p, held in old.rows.items() for m, row in held.items() if not row["gone"]}
    is_there = {f"{p}/{m}" for p, held in rows.items() for m in held}
    wanted = None if seats is None else {seat.full for seat in seats}
    for provider, held in old.rows.items():
        for name, row in held.items():
            full = f"{provider}/{name}"
            if full not in is_there and (wanted is None or full in wanted):
                rows.setdefault(provider, {})[name] = {**row, "gone": True}
    first = old.fetched is None
    places.mkdir(_file().parent)
    write_whole(_file(), json.dumps({
        "fetched": when, "compared": None if first else when, "new": [] if first else sorted(is_there - was),
        "gone": [] if first else sorted(was - is_there), "login": login, "rows": rows}), new_mode=0o600)


def get(seats: Iterable[Seat] | None, now_please: bool = False, without: str = "") -> Models:
    """The list, fetched anew when it is missing or older than seven days. `without` says why it must not be fetched."""
    asked, kept = now(), load()
    if not now_please and kept.fetched is not None and now() - kept.fetched <= MAX_AGE:
        return kept
    if without:
        kept.problem = without
        return kept
    try:
        with _alone():
            kept = load()
            if kept.fetched is not None and kept.fetched > asked - (0 if now_please else MAX_AGE):
                return kept  # another command has just fetched it
            keep(read_raw(_fetch()), now(), seats)
    except (OSError, ValueError) as exc:
        kept = load()
        kept.problem = str(exc)
        return kept
    kept = load()
    kept.refreshed = True
    return kept
