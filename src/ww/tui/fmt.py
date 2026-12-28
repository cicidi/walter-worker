"""Figures written as the web pages write them (static/app/ui.js, `fmt`). "–" stands for "not recorded", never for 0."""
from __future__ import annotations

import json
import re
import math
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

DASH = "–"


def _round(v: float) -> int:
    return math.floor(v + 0.5)  # as JavaScript rounds: 2.5 is 3


def fixed(v: float, digits: int) -> str:
    """JavaScript's toFixed: an exact half goes up, where Python's own format goes to the even digit."""
    return str(Decimal(v).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP))


def raw(v) -> str:
    """A value as JavaScript writes it: 4.0 is 4."""
    return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


def n(v) -> str:
    return DASH if v is None else f"{_round(v):,}"


def compact(v) -> str:
    if v is None:
        return DASH
    a = abs(v)
    if a >= 1e9:
        return fixed(v / 1e9, 0 if a >= 1e10 else 1) + "B"
    if a >= 1e6:
        return fixed(v / 1e6, 0 if a >= 1e7 else 1) + "M"
    if a >= 1e4:
        return fixed(v / 1e3, 0) + "k"
    return n(v)


def pct(v, digits: int = 1) -> str:
    return DASH if v is None else fixed(v * 100, digits if 0 < v < 0.0995 else 0) + "%"


def money(v) -> str:
    return "$" + fixed(v, 2) if v else DASH


def ms(v) -> str:
    if v is None:
        return DASH
    return fixed(v / 60000, 1) + " min" if v >= 60000 else fixed(v / 1000, 1) + " s" if v >= 1000 else f"{_round(v)} ms"


def mins(v) -> str:
    if v is None:
        return DASH
    if v < 0.5:
        return "< 1 min"
    return f"{int(v // 60)} h {_round(v % 60)} m" if v >= 60 else f"{_round(v)} min"


def when(iso) -> datetime | None:
    """A stored time in this machine's time zone. One without a zone is in UTC, as the database writes them."""
    try:
        at = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).astimezone()


def _at(iso, how: str) -> str:
    if not iso:
        return DASH
    at = when(iso)
    return at.strftime(how) if at else str(iso)[:10]


def date(iso) -> str:
    return _at(iso, "%Y-%m-%d %H:%M")


def second(iso) -> str:
    return _at(iso, "%Y-%m-%d %H:%M:%S")


def day(iso) -> str:
    return _at(iso, "%Y-%m-%d")


def ago(iso) -> str:
    at = when(iso) if iso else None
    if at is None:
        return DASH
    s = (datetime.now(timezone.utc) - at).total_seconds()
    if s < 3600:
        return f"{max(1, _round(s / 60))} min ago"
    if s < 86400:
        return f"{_round(s / 3600)} h ago"
    if s < 86400 * 60:
        return f"{_round(s / 86400)} d ago"
    return f"{_round(s / 86400 / 30)} mo ago"


def age(seconds: float) -> str:
    """How long a state has lasted: 40s, 5m 07s, 2h 05m."""
    s = max(0, _round(seconds))
    if s < 60:
        return f"{s}s"
    return f"{s // 60}m {s % 60:02}s" if s < 3600 else f"{s // 3600}h {s % 3600 // 60:02}m"


def span(s: float) -> str:
    """A length as the status line writes it: 1h2m, 12m or 40s."""
    s = int(s)
    return f"{s // 3600}h{s % 3600 // 60}m" if s >= 3600 else f"{s // 60}m" if s >= 60 else f"{s}s"


def many(count, one: str, more: str | None = None) -> str:
    return f"{n(count)} {one if count == 1 else more or one + 's'}"


# Control characters but the new line, and the marks that turn the direction of text.
_UNSAFE = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def harmless(text: str) -> str:
    """The text without the characters a terminal obeys; each becomes a space, so the length stays."""
    return _UNSAFE.sub(" ", text)


def clean(value):
    if isinstance(value, str):
        return harmless(value.replace("\r\n", "\n").replace("\t", "    "))
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def pretty(text) -> str:
    """Tool arguments are stored as JSON text; indented when they parse. JSON can spell a control character in letters."""
    try:
        return harmless(json.dumps(json.loads(text), indent=2, ensure_ascii=False))
    except (TypeError, ValueError):
        return text or ""
