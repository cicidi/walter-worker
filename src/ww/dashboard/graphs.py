"""Two graphs the dashboard draws from the user's own files (PRD 2026-12-23 P2-4).

Which project is upstream of which, from the project catalog, and which skill
has to run before which, from the skill-order file. Neither is in the
database. An edge goes from what comes first to what needs it.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import yaml

from .. import settings
from ..config import load_project_catalog


def _graph(pairs, known=()) -> dict:
    """Nodes in the order they were first named, and each edge once; a thing never points at itself."""
    names: dict[str, None] = dict.fromkeys(known)
    edges: dict[tuple[str, str], None] = {}
    for first, then in pairs:
        if first and then and first != then:
            names.setdefault(first)
            names.setdefault(then)
            edges.setdefault((first, then))
    return {"nodes": list(names), "edges": [{"from": a, "to": b} for a, b in edges]}


def _text(value) -> str:
    """The value as text that can be sent: half of a surrogate pair, which YAML and JSON let through, cannot."""
    return str(value).encode("utf-8", "replace").decode("utf-8")


def project_graph() -> dict:
    """The catalog's projects and who is upstream of whom.

    A project that an entry names and the catalog does not hold is drawn too,
    marked as not listed: the user wrote the name. `problem` says that the
    catalog could not be read, which is not the same as having no dependency.
    `left_out` names the entries that are written wrongly, which cost only themselves.
    """
    try:
        catalog = load_project_catalog()
    except Exception:  # noqa: BLE001 - whatever is wrong with the user's file, the page says so and stays up
        return {"problem": "the project catalog cannot be read", "left_out": [], "nodes": [], "edges": []}
    projects = catalog.projects
    left_out = [_text(e["name"]) if isinstance(e, dict) and e.get("name") else "an entry without a name" for e in catalog.wrong]
    listed = {_text(p.name): _text(p.team or "") for p in projects}
    pairs = [(_text(up.name), _text(p.name)) for p in projects for up in p.upstream]
    pairs += [(_text(p.name), _text(down.name)) for p in projects for down in p.downstream]
    graph = _graph(pairs, known=listed)
    graph["nodes"] = [{"name": n, "listed": n in listed, "team": listed.get(n, "")} for n in graph["nodes"]]
    return {"problem": "", "left_out": left_out, **graph}


def skill_order() -> dict:
    """The skill-order file (skills.rules_file): for each skill, the skills that must have run before it.

    It reads the file as the skill gate does (analytics/hooks/skill_gate.py `required`): of two
    rules for one skill, the first counts. `file` is the file the setting names, "" when it names
    none; `problem` says why a named file could not be used; `ignored` are the skills whose rule is
    not a list, which the gate passes over; `waits_for_itself` are the skills that need themselves.
    """
    name = settings.get("skills.rules_file")
    answer = {"file": "", "problem": "", "nodes": [], "edges": [], "ignored": [], "waits_for_itself": []}
    if not name or not isinstance(name, str):
        return answer
    answer["file"] = _text(name)
    path = Path(os.path.expanduser(name))
    try:
        text = path.read_text(encoding="utf-8")
        rules = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    except OSError:
        return {**answer, "problem": "the file cannot be read"}
    except Exception as error:  # noqa: BLE001 - the parsers raise more than their own errors, such as RecursionError
        said = (str(error).splitlines() or [""])[0][:120]
        return {**answer, "problem": _text(f"the file cannot be parsed: {said or type(error).__name__}")}
    rules = rules.get("rules", rules) if isinstance(rules, dict) else rules
    if rules is not None and not isinstance(rules, dict):
        return {**answer, "problem": "the file does not name a list of skills for each skill"}
    pairs, seen = [], set()
    for skill, rule in (rules or {}).items():
        skill = _bare(skill)
        if skill in seen:
            continue
        seen.add(skill)
        needs = rule.get("requires") if isinstance(rule, dict) else rule
        if isinstance(needs, list):
            pairs += [(_bare(n), skill) for n in needs if isinstance(n, str)]
        else:
            answer["ignored"].append(skill)
    graph = _graph(pairs)
    return {**answer, "nodes": [{"name": n} for n in graph["nodes"]], "edges": graph["edges"],
            "waits_for_itself": sorted({a for a, b in pairs if a == b})}


def _bare(name) -> str:
    """A skill's name as the skill gate compares it: no leading slash, and without its plugin."""
    return _text(name).strip().lstrip("/").rsplit(":", 1)[-1]
