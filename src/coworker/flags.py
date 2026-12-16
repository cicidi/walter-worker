"""Feature flags: new behaviours and skills, each switched on or off by the user.

The state is one flat JSON object in ~/.coworker/flags.json, `{"<name>": true}`.
A name the file does not mention has its default. There are two kinds:

- features: the behaviours declared in FEATURES, each with a default and the
  place that reads it;
- skills: every skill folder under ~/.claude/skills, named `skill:<folder>`,
  on unless switched off. The PreToolUse hook (analytics/hooks/skill_gate.py)
  refuses an off skill, so Claude cannot run it.

The hook and the-super-lab's tools read the file with the standard library, so
it stays a flat JSON object. The dashboard's Flags page and `coworker flag`
write it.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

# name: (on by default, what it does, where it is read)
FEATURES: dict[str, tuple[bool, str, str]] = {
    "handoff-skeleton": (
        True,
        "When the LLM twice fails to write an automatic handoff, post one built from git alone, "
        "saying which parts are missing.",
        "walter-worker src/coworker/handoff.py",
    ),
    "gold-eval-repair": (
        True,
        "The gold eval sends what the checkers found back to the model, up to two rounds, before scoring.",
        "the-super-lab tools/run_gold_eval.py",
    ),
    "judge-strict": (
        False,
        "The DeepSeek judge passes a MUST rule only when a skill step, checker or test applies it, "
        "not when it is only written down. Off until the 11 rules that fail it get a checker (2026-12-16).",
        "the-super-lab tools/judge_deepseek.py",
    ),
}


def flags_path() -> Path:
    override = os.environ.get("COWORKER_FLAGS_FILE")
    if override:
        return Path(override)
    from .config import GLOBAL_DIR

    return GLOBAL_DIR / "flags.json"


def skills_dir() -> Path:
    return Path(os.environ.get("COWORKER_SKILLS_DIR") or Path.home() / ".claude" / "skills")


def skills() -> list[str]:
    """The installed skills, as flag names."""
    root = skills_dir()
    if not root.is_dir():
        return []
    return sorted(f"skill:{p.name}" for p in root.iterdir() if (p / "SKILL.md").is_file())


def load() -> dict[str, bool]:
    try:
        data = json.loads(flags_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, bool)} if isinstance(data, dict) else {}


def default(name: str) -> bool:
    return FEATURES[name][0] if name in FEATURES else True


def is_on(name: str) -> bool:
    return load().get(name, default(name))


def known(name: str) -> bool:
    return name in FEATURES or name in skills()


def set_flag(name: str, on: bool) -> bool:
    """Switch one flag and save at once. Raises KeyError for a name nobody reads."""
    if not known(name):
        raise KeyError(name)
    state = load()
    state[name] = on
    path = flags_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write and rename, so a hook never reads half a file.
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".flags-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp, path)
    return on


def listing() -> list[dict]:
    state = load()
    rows = [
        {"name": n, "kind": "feature", "on": state.get(n, d), "default": d, "what": what, "where": where}
        for n, (d, what, where) in FEATURES.items()
    ]
    rows += [
        {"name": n, "kind": "skill", "on": state.get(n, True), "default": True,
         "what": "", "where": str(skills_dir() / n.split(":", 1)[1] / "SKILL.md")}
        for n in skills()
    ]
    return rows
