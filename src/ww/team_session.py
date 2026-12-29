"""The author, the critics and the session that runs `ww team`: they must fit together (walter-worker-swarm PRD-BN, DSGN-AK)."""
from __future__ import annotations

from . import asks, model_list, seats
from .analytics.model_now import Unknown, model_now
from .ask_check import TOOLS
from .ask_tool import words
from .settings import Refused

#: What a session can do that is not the author: at the start of a run, and in one that has begun.
AT_START = "Name a seat of this model with `--role main=SEAT`, or take another team"
LATER = "A run goes on only with the model of its author, so this session needs a new run: `ww team start`"


def check_author(team: str, roles: dict[str, list[dict]]) -> None:
    """Raises Refused when there is not one author, or when a critic is the same model."""
    authors = roles.get("main", [])
    if len(authors) != 1:
        held = f"has several seats in main: {', '.join(a['seat'] for a in authors)}" if authors else "has no main"
        raise Refused(f"the team {team} {held}. `--role main=SEAT` names the one that writes, which is this session")
    if same := [c for c in roles.get("critic", []) if seats.is_one_model(authors[0]["model"], c["model"])]:
        raise Refused(f"{authors[0]['seat']} in main and {', '.join(c['seat'] for c in same)} in critic are one model, {authors[0]['model']}; "
                      "nobody criticizes their own work, so name another seat for one of them")


def _full_name(named: str) -> str:
    """The model that --session-model means. Raises Refused."""
    configured = seats.configured()
    if named in configured:
        return configured[named].model
    known = {seat.model for seat in configured.values()}.union(*model_list.load().rows.values())
    for name in (named, seats.DATE.sub("", named)):
        if name in known:
            return name
    raise Refused(f"--session-model: {named!r} is a name that neither the list of models nor a seat has")


def session_now(began: float, named: str | None) -> dict:
    """The tool and the model of the session, and how the model is known; all None in a plain terminal. Raises Refused."""
    agent, sid = asks.marks()
    if not agent:
        if named is not None:
            raise Refused("--session-model: this is a plain terminal, so there is no session to name")
        return {"tool": None, "model": None, "model_from": None}
    tool = {"claude-code": "claude"}.get(agent, agent)
    model = None if named is None else _full_name(named)
    try:
        found = words(model_now(tool, sid, began))
    except Unknown as exc:
        if model:
            return {"tool": tool, "model": model, "model_from": "named"}
        raise Refused(f"the model of this session of {TOOLS[tool].title} is not known: {words(str(exc))}. `--session-model MODEL` names it, "
                      "such as `--session-model claude-opus-5-6`") from exc
    if model and not seats.is_one_model(model, found):
        raise Refused(f"--session-model names {model}, but {TOOLS[tool].title} itself says that this session runs {found}")
    return {"tool": tool, "model": found, "model_from": "found"}


def compare(session: dict, roles: dict[str, list[dict]], way_out: str) -> None:
    """Raises Refused when the session is not the author of the table, or is a critic. A plain terminal is compared with nothing."""
    if not session["tool"]:
        return
    author, model = roles["main"][0], session["model"]
    critics = [c["seat"] for c in roles.get("critic", []) if seats.is_one_model(model, c["model"])]
    if session["tool"] == author["tool"] and seats.is_one_model(model, author["model"]) and not critics:
        return
    raise Refused(f"this session runs {TOOLS[session['tool']].title} with {model}, and the table has {TOOLS[author['tool']].title} with {author['model']} "
                  f"({author['seat']}) in main. {way_out}"
                  + (f". The critic has to be another one then too, because {', '.join(critics)} is the model of this session" if critics else ""))
