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


def project_graph() -> dict:
    """The catalog's projects and who is upstream of whom.

    A project that an entry names and the catalog does not hold is drawn too,
    marked as not listed: the user wrote the name.
    """
    try:
        projects = load_project_catalog().projects
    except Exception:  # noqa: BLE001 - a catalog that cannot be read draws nothing
        projects = []
    pairs = [(up.name, p.name) for p in projects for up in p.upstream]
    pairs += [(p.name, down.name) for p in projects for down in p.downstream]
    graph = _graph(pairs, known=[p.name for p in projects])
    listed = {p.name: p for p in projects}
    graph["nodes"] = [{"name": n, "listed": n in listed, "team": listed[n].team if n in listed else ""}
                      for n in graph["nodes"]]
    return graph


def skill_order() -> dict:
    """The skill-order file (skills.rules_file): for each skill, the skills that must have run before it.

    `file` is the file the setting names, "" when it names none; `problem`
    says why a named file could not be used.
    """
    name = settings.get("skills.rules_file")
    if not name or not isinstance(name, str):
        return {"file": "", "problem": "", "nodes": [], "edges": []}
    path = Path(os.path.expanduser(name))
    try:
        text = path.read_text(encoding="utf-8")
        rules = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    except OSError:
        return {"file": name, "problem": "the file cannot be read", "nodes": [], "edges": []}
    except (ValueError, yaml.YAMLError) as error:
        return {"file": name, "problem": f"the file cannot be parsed: {str(error).splitlines()[0][:120]}", "nodes": [], "edges": []}
    rules = rules.get("rules", rules) if isinstance(rules, dict) else {}
    pairs = []
    for skill, rule in rules.items() if isinstance(rules, dict) else ():
        needs = rule.get("requires") if isinstance(rule, dict) else rule
        pairs += [(_bare(n), _bare(skill)) for n in needs if isinstance(n, str)] if isinstance(needs, list) else []
    graph = _graph(pairs)
    return {"file": name, "problem": "", "nodes": [{"name": n} for n in graph["nodes"]], "edges": graph["edges"]}


def _bare(name) -> str:
    """A skill's name as the skill gate compares it: no leading slash, and without its plugin."""
    return str(name).strip().lstrip("/").rsplit(":", 1)[-1]
