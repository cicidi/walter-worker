"""The question before a change that opens or sends something (core-cli DSGN-W).

`settings.set_user` and `to_default` ask here while they hold the file, so no
page and no command can forget it. Each rule gets what every setting of this
machine was and what it would be, whichever way the change came about.
"""
from __future__ import annotations

from . import settings

#: Who gets a text, by the name of the provider. A provider that is not here is named as it is.
COMPANIES = {"anthropic": "Anthropic", "openai": "OpenAI", "deepseek": "DeepSeek", "gemini": "Google", "google": "Google", "zai-coding-plan": "Z.ai"}
#: A model that gets fewer seconds than this is given up early.
SOON = 30


def _company(provider: str) -> str:
    return COMPANIES.get(provider, provider)


def _provider(text) -> str | None:
    """The provider of a seat, or None for a seat that cannot be read: it is asked nowhere, and its text may be a key."""
    from .seats import read

    try:
        return read(text).provider if isinstance(text, str) else None
    except settings.Refused:
        return None


def _of_seats(names, seats: dict) -> str:
    found = (_provider(seats[name]) for name in names if isinstance(name, str) and name in seats)
    return ", ".join(dict.fromkeys(_company(provider) for provider in found if provider))


def _of_teams(teams: list, seats: dict) -> str:
    held = [one for team in teams if isinstance(team, dict) for one in team.values()]
    return _of_seats([name for one in held for name in ([one] if isinstance(one, str) else one if isinstance(one, list) else [])], seats)


def _new(before: dict, after: dict) -> list:
    return [name for name, held in after.items() if held != before.get(name)]


def _switched(name: str, on: bool):
    return lambda before, after: after[name] is on and before[name] is not on


def _fallback(before, after):
    company, soon = after["llm.fallback"], after["llm.timeout"]
    if company == "off" or company == before["llm.fallback"]:
        return False
    early = f" Claude is given up after {soon} seconds." if soon < SOON else ""
    return f"What your sessions say is sent to {_company(company)} when Claude does not answer.{early}"


def _tracker(before, after):
    def where(held):
        return held["tracker.type"], held["tracker.project"] if held["tracker.type"] == "github" else ""

    kind, repo = where(after)
    if kind == "local" or where(before) == (kind, repo):
        return False
    place = repo or {"github": "the repository of each checkout on GitHub"}.get(kind, "Jira")
    return f"Handoffs and tickets go to {place}." + (" walter-worker checks that it is private, not whose it is." if repo else "")


def _names(asks: str, companies: str) -> str | bool:
    return companies and f"{asks.rstrip('.')}: {companies}."


def _asks(name: str) -> str:
    return settings.BY_NAME[name].asks


#: The setting: whether the change asks, or the sentence itself; and the name of the button that does it, or what makes it.
RULES = {
    "hooks.feature_gate": (_switched("hooks.feature_gate", False), "Switch the rule off"),
    "hooks.feature_gate_skip": (lambda b, a: bool(set(a["hooks.feature_gate_skip"]) - set(b["hooks.feature_gate_skip"])), "Leave this folder out"),
    "llm.fallback": (_fallback, lambda after: f"Send content to {_company(after['llm.fallback'])}"),
    "llm.provider": (lambda b, a: b["llm.provider"] == "off" != a["llm.provider"], "Allow cloud models"),
    "llm.timeout": (lambda b, a: a["llm.fallback"] != "off" and a["llm.timeout"] < min(SOON, b["llm.timeout"]), "Give Claude up early"),
    "llm.keep_claude_env": (lambda b, a: a["llm.keep_claude_env"] != b["llm.keep_claude_env"], "Change how Claude is reached"),
    "llm.base_url": (lambda b, a: a["llm.base_url"] not in ("", b["llm.base_url"]), "Send content there"),
    "memory.qdrant_url": (lambda b, a: a["memory.qdrant_url"] not in ("", b["memory.qdrant_url"]), "Send content there"),
    "memory.capture": (_switched("memory.capture", True), "Send sessions to the model"),
    "memory.telemetry": (_switched("memory.telemetry", True), "Report the use"),
    "hooks.auto_handoff": (_switched("hooks.auto_handoff", True), "Have handoffs written"),
    "tracker.type": (_tracker, "Send them there"),
    "tracker.project": (_tracker, "Send them there"),
    "ask.seats": (lambda b, a: _names(_asks("ask.seats"), _of_seats(_new(b["ask.seats"], a["ask.seats"]), a["ask.seats"])), "Let them be asked"),
    "ask.teams": (lambda b, a: _names(_asks("ask.teams"), _of_teams([a["ask.teams"][n] for n in _new(b["ask.teams"], a["ask.teams"])], a["ask.seats"])),
                  "Let them be asked"),
    "ask.team": (lambda b, a: a["ask.team"] != b["ask.team"] and _names(_asks("ask.team"), _of_teams(
        [a["ask.teams"].get(a["ask.team"], {})], a["ask.seats"])), "Let them be asked"),
    "ask.off": (lambda b, a: _names(_asks("ask.off"), ", ".join(n for n in b["ask.off"] if n not in a["ask.off"])), "Let them be asked again"),
}


def question(name: str, before: dict, after: dict) -> tuple[str, str] | None:
    """The sentence and the name of the button, when changing `name` from `before` to `after` asks; else None."""
    if name not in RULES:
        return None
    rule, button = RULES[name]
    said = rule(before, after)
    return (said if isinstance(said, str) else _asks(name), button(after) if callable(button) else button) if said else None
