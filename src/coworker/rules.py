"""Standing rules: one file the user curates, switched on and off one by one.

The rules live in ~/.ww/rules.yaml. Activating a feature writes the
enabled ones into the project's CLAUDE.local.md, between RULES markers, so the
agent reads them at the start of every session in that folder. The dashboard
flips the `enabled` flag and writes the change into every folder that takes the
rules; an edit made by hand waits for the next activation or switch.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import click
import yaml
from pydantic import BaseModel, ValidationError

from . import places, settings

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


class RulesError(click.ClickException):
    """The rules file cannot be used as it is; the message names the file and the rule."""


def load_rules(path: Path | None = None) -> list[Rule]:
    path = path or rules_path()
    if not path.exists():
        return []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        raise RulesError(f"The rules file {path} is no valid YAML{f', line {mark.line + 1}' if mark else ''}") from None
    except (OSError, UnicodeDecodeError) as error:
        raise RulesError(f"The rules file {path} cannot be read as UTF-8 text: {error}") from None
    items = data.get("rules") if isinstance(data, dict) else data
    if not isinstance(items or [], list) or (items and items is data):
        raise RulesError(f"The rules file {path} has no list under the key `rules`")
    rules: list[Rule] = []
    for number, item in enumerate(items or [], 1):
        rules.append(_rule(item, number, path))
        if rules[-1].id in [r.id for r in rules[:-1]]:
            raise RulesError(f"{path}: rule {number} has the id {rules[-1].id!r} of a rule above it")
    return rules


def _rule(item: object, number: int, path: Path) -> Rule:
    name = item.get("id") if isinstance(item, dict) else None
    where = f"{path}: rule {repr(name) if isinstance(name, str) and name else number}"
    if not isinstance(item, dict):
        raise RulesError(f"{where} is no mapping with an id and a text")
    for key in ("id", "text"):
        if not str(item.get(key) or "").strip():
            raise RulesError(f"{where} has no `{key}`")
    try:
        return Rule.model_validate(item)
    except ValidationError as error:
        key = error.errors()[0]["loc"][0]
        need = "true or false" if key == "enabled" else "text; put it in quotes"
        raise RulesError(f"{where}: `{key}` has to be {need}") from None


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


def set_enabled(rule_id: str, enabled: bool) -> tuple[Rule, list[str], list[str]]:
    """Switch a rule in the file and in every folder that takes the rules.

    Everything is read before anything is written, and one backup holds all the
    files that change. Returns the rule, the folders' files that changed, and
    those left as they are because the end marker of the rules block is missing.
    """
    from . import backup
    from .adapters.claude import rules_blocks

    path = rules_path()
    rules = load_rules(path)
    index = next((i for i, rule in enumerate(rules) if rule.id == rule_id), None)
    if index is None:
        raise KeyError(rule_id)
    rule = rules[index]
    texts: dict[Path, str] = {}
    if rule.enabled != enabled:
        try:
            texts[path] = _switched(path.read_bytes().decode("utf-8"), index, enabled)
        except (ValueError, yaml.YAMLError, IndexError, StopIteration) as error:
            raise NotSwitched(f"The rule {rule_id!r} cannot be switched without changing something else in {path}. "
                              "Change its `enabled` there by hand.") from error
        rule.enabled = enabled
    changed, skipped = rules_blocks(rules)
    texts |= changed
    if texts:
        backup.snapshot(texts, "rules")
    for file, text in texts.items():
        try:
            _replace(file, text)
        except OSError as error:
            raise RulesError(f"{file} cannot be written: {error.strerror}. What was written before it "
                             "goes back with: ww restore rules") from None
    return rule, [str(file) for file in changed], skipped


def _replace(path: Path, text: str) -> None:
    """Write through a temporary file, so that nobody reads half of it. Access rights and a link stay."""
    path = path.resolve()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
        shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def build_rules_block(rules: list[Rule]) -> str | None:
    """The CLAUDE.local.md block for the enabled rules, or None when none is on."""
    active = [r for r in rules if r.enabled]
    if not active:
        return None
    lines = [
        RULES_START,
        "## Standing Rules",
        "",
        f"> Curated by the user in ~/{places.folder().name}/rules.yaml. Follow each one.",
        "",
    ]
    lines += [f"- **[{r.category}]** {r.text.strip()}" for r in active]
    lines.append(RULES_END)
    return "\n".join(lines)
