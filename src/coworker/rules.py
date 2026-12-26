"""Standing rules: one file the user curates, switched on and off one by one.

The rules live in ~/.coworker/rules.yaml. Activating a feature writes the
enabled ones into the project's CLAUDE.local.md, between RULES markers, so the
agent reads them at the start of every session in that folder. The dashboard
flips the `enabled` flag; the next activation picks the change up.
"""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel

from . import settings

RULES_START = "<!-- COWORKER:RULES START -->"
RULES_END = "<!-- COWORKER:RULES END -->"

_HEADER = (
    "# Standing rules for coding agents.\n"
    "# `coworker feature start|activate` writes the enabled rules into the\n"
    "# project's CLAUDE.local.md. Switch them in the dashboard (Rules page) or\n"
    "# edit `enabled` here. Keep this list short: a rule belongs here only when\n"
    "# it is a real habit, a firm requirement, or a safety measure.\n"
)


class Rule(BaseModel):
    id: str
    text: str
    category: str = "habit"
    enabled: bool = False
    evidence: str = ""
    added: str = ""


def rules_path() -> Path:
    override = settings.chosen_path("hooks.rules_file")
    if override:
        return override
    from .config import GLOBAL_DIR

    return GLOBAL_DIR / "rules.yaml"


def load_rules(path: Path | None = None) -> list[Rule]:
    path = path or rules_path()
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [Rule(**item) for item in data.get("rules") or []]


def save_rules(rules: list[Rule], path: Path | None = None) -> None:
    path = path or rules_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    body = yaml.safe_dump(
        {"rules": [r.model_dump() for r in rules]},
        allow_unicode=True,
        sort_keys=False,
        width=100,
    )
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(_HEADER + body, encoding="utf-8")
    tmp.replace(path)


def set_enabled(rule_id: str, enabled: bool, path: Path | None = None) -> Rule:
    rules = load_rules(path)
    for rule in rules:
        if rule.id == rule_id:
            rule.enabled = enabled
            save_rules(rules, path)
            return rule
    raise KeyError(rule_id)


def build_rules_block(rules: list[Rule]) -> str | None:
    """The CLAUDE.local.md block for the enabled rules, or None when none is on."""
    active = [r for r in rules if r.enabled]
    if not active:
        return None
    lines = [
        RULES_START,
        "## Standing Rules",
        "",
        "> Curated by the user in ~/.coworker/rules.yaml. Follow each one.",
        "",
    ]
    lines += [f"- **[{r.category}]** {r.text.strip()}" for r in active]
    lines.append(RULES_END)
    return "\n".join(lines)
