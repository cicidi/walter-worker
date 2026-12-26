"""Standing rules: one file the user curates, switched on and off one by one.

The rules live in ~/.coworker/rules.yaml. Activating a feature writes the
enabled ones into the project's CLAUDE.local.md, between RULES markers, so the
agent reads them at the start of every session in that folder. The dashboard
flips the `enabled` flag; the next activation picks the change up.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import yaml
from pydantic import BaseModel

from . import settings

RULES_START = "<!-- COWORKER:RULES START -->"
RULES_END = "<!-- COWORKER:RULES END -->"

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


class NotSwitched(ValueError):
    """The rule cannot be switched without changing something else in the file."""


def _switched(text: str, index: int, enabled: bool) -> str:
    """The text of the rules file with only the `enabled` of rule number `index` changed.

    The parser gives the place of each value, so comments, other keys and the
    layout stay. The result is read again: it has to differ in that one flag.
    """
    root = yaml.compose(text, yaml.SafeLoader)
    items = next(value for key, value in reversed(root.value) if key.value == "rules")
    rule = items.value[index]
    word = "true" if enabled else "false"
    if place := next((value for key, value in reversed(rule.value) if key.value == "enabled"), None):
        new = text[:place.start_mark.index] + word + text[place.end_mark.index:]
    else:
        at = rule.value[1][0].start_mark
        apart = ", " if rule.flow_style else ("\r\n" if "\r\n" in text else "\n") + " " * at.column
        new = f"{text[:at.index]}enabled: {word}{apart}{text[at.index:]}"
    wanted = yaml.safe_load(text)
    wanted["rules"][index] = {**wanted["rules"][index], "enabled": enabled}
    if yaml.safe_load(new) != wanted:
        raise ValueError("more than one value would change")
    return new


def set_enabled(rule_id: str, enabled: bool, path: Path | None = None) -> Rule:
    from . import backup

    path = path or rules_path()
    rules = load_rules(path)
    index = next((i for i, rule in enumerate(rules) if rule.id == rule_id), None)
    if index is None:
        raise KeyError(rule_id)
    rule = rules[index]
    if rule.enabled == enabled:
        return rule
    try:
        text = _switched(path.read_bytes().decode("utf-8"), index, enabled)
    except (ValueError, yaml.YAMLError, IndexError, StopIteration) as error:
        raise NotSwitched(f"The rule {rule_id!r} cannot be switched without changing something else in {path}. "
                          "Change its `enabled` there by hand.") from error
    path = path.resolve()  # a link to the file stays a link
    backup.snapshot([path], "rules")
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    shutil.copymode(path, tmp)
    tmp.replace(path)
    rule.enabled = enabled
    return rule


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
