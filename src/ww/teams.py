"""Teams: which seat has which role (walter-worker-swarm PRD-AW). Reading them asks no tool."""
from __future__ import annotations

from . import settings
from .seats import Seat, configured
from .settings import Refused

OWN = "walter-worker"


def _roles(name: str, team: object, seats: dict[str, Seat] | None = None) -> dict[str, list[str]]:
    """The team as role to seat names. Raises Refused for another form, and for a seat that is not among `seats`.

    Without `seats` the settings are checked, and what is wrong is shown on a page: then what stands there is not repeated.
    """
    if not isinstance(team, dict) or not team:
        raise Refused(f"the team {name} is not an object with at least one role")
    roles = {}
    for label in (name, *team):
        if not 1 <= len(label) <= 40 or not label.isprintable() or label.isspace():
            raise Refused("one of the names is none for a team or a role: at most 40 characters, and none that cannot be seen")
    for role, held in team.items():
        names = [held] if isinstance(held, str) else held
        if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names) or len(set(names)) < len(names):
            raise Refused(f"the team {name}: the role {role} does not hold one seat or a list of different ones"
                          + (f": {held!r}" if seats is not None else ""))
        for seat in names if seats is not None else []:
            if seat not in seats:
                raise Refused(f"the team {name}: the role {role} names {seat!r}, which is no seat. The seats are: {', '.join(seats)}; a model gets a name in the setting ask.seats")
        roles[role] = names
    return roles


def check_teams(raw: dict) -> None:
    for name, team in raw.items():
        _roles(name, team)


def show(name: str | None = None, changed: dict[str, list[str]] | None = None) -> dict:
    """A team as `ww team show` prints it, with the roles that are changed for one run.

    Raises Refused when it cannot be used; a mistake in another team does not matter.
    """
    held, problems = settings.layers(("ask.team", "ask.teams"))
    unread = [p for p in problems if not p.key and not p.endswith("is not a project of the catalog")]
    if unread:
        raise Refused(unread[0])
    chosen_by = "command line"
    if name is None:
        name, chosen_by = held["ask.team"][0] if held["ask.team"] else (settings.BY_NAME["ask.team"].default, OWN)
        if not isinstance(name, str) or not name:
            raise Refused(f"{chosen_by}: ask.team is not the name of a team: {name!r}")
    places = [*held["ask.teams"], (settings.TEAMS, OWN)]
    for teams, source in places:
        if not isinstance(teams, dict):
            raise Refused(f"{source}: ask.teams is not an object of teams")
        if name in teams:
            seats = configured()
            roles = _roles(name, teams[name], seats) | (_roles(name, changed, seats) if changed else {})
            return {"team": name, "from": source, "chosen_by": chosen_by, "roles": {
                role: [{"seat": seat, **facts(seats[seat])} for seat in names] for role, names in roles.items()}}
    known = dict.fromkeys(n for teams, _ in places for n in teams)
    raise Refused(f"there is no team {name!r}. The teams are: {', '.join(known)}")


def facts(seat: Seat) -> dict:
    return {"tool": seat.tool, "provider": seat.provider, "model": seat.model, "level": seat.level}
