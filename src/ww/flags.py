"""Feature flags: new behaviours and skills, each switched on or off by the user.

The state is one flat JSON object in ~/.ww/flags.json, `{"<name>": true}`.
A name the file does not mention has its default. There are two kinds:

- features: the behaviours declared in FEATURES, each with a default and the
  place that reads it;
- skills: every skill folder under ~/.claude/skills, named `skill:<folder>`,
  on unless switched off. The PreToolUse hook (analytics/hooks/skill_gate.py)
  refuses an off skill, so Claude cannot run it.

The hook and the-super-lab's tools read the file with the standard library, so
it stays a flat JSON object. The dashboard's Flags page and `ww flag`
write it. A file that cannot be read counts as empty for a reader, so that no
work stops, but it is never replaced: the switches in it can still be repaired.
"""
from __future__ import annotations

import fcntl
import json
from pathlib import Path

from . import places, settings

# name: (on by default, what it does, where it is read)
FEATURES: dict[str, tuple[bool, str, str]] = {
    "handoff-skeleton": (
        True,
        "When the LLM twice fails to write an automatic handoff, post one built from git alone, "
        "saying which parts are missing.",
        "walter-worker src/ww/handoff.py",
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
    override = settings.chosen_path("skills.flags_file")
    if override:
        return override
    from .config import GLOBAL_DIR

    return GLOBAL_DIR / "flags.json"


def skills_dir() -> Path:
    return settings.path("skills.dir")


def skills() -> list[str]:
    """The installed skills, as flag names."""
    root = skills_dir()
    if not root.is_dir():
        return []
    return sorted(f"skill:{p.name}" for p in root.iterdir() if (p / "SKILL.md").is_file())


def _read() -> dict:
    """Everything in the file. Raises settings.Refused when it is there and cannot be read."""
    path = flags_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise settings.Refused(f"{path} cannot be read: {exc}") from exc
    if not isinstance(data, dict):
        raise settings.Refused(f"{path} cannot be read: it does not hold a JSON object")
    return data


def problem() -> str:
    """What is wrong with the file, or ""."""
    try:
        _read()
    except settings.Refused as exc:
        return f"{exc}. Until it is repaired every flag has its default, so a skill you switched off runs."
    return ""


def load() -> dict[str, bool]:
    try:
        return {k: v for k, v in _read().items() if isinstance(v, bool)}
    except settings.Refused:
        return {}


def default(name: str) -> bool:
    return FEATURES[name][0] if name in FEATURES else True


def is_on(name: str) -> bool:
    return load().get(name, default(name))


def known(name: str) -> bool:
    # A name in the file is read by the hook, also when its folder is gone: a plugin's skill of that name is refused.
    return name in FEATURES or name in skills() or name in load()


def set_flag(name: str, on: bool) -> bool:
    """Switch one flag and save at once.

    Raises KeyError for a name nobody reads, and settings.Refused when the file cannot be read or written.
    """
    from .config import write_whole

    path = flags_path().resolve()  # it may be a link into the user's own dotfiles
    try:
        places.mkdir(flags_path().parent)  # by the path before the links: that one is known to be ours
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path.parent / f".{path.name}.lock", "w") as lock:  # two switches at once otherwise drop one
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = _read()
            if not known(name):
                raise KeyError(name)
            write_whole(path, json.dumps(state | {name: on}, indent=2, sort_keys=True) + "\n", new_mode=0o600)
    except OSError as exc:
        raise settings.Refused(f"{path} is not changed: {exc}") from exc
    return on


def listing() -> list[dict]:
    state, installed = load(), skills()
    rows = [
        {"name": n, "kind": "feature", "on": state.get(n, d), "default": d, "what": what, "where": where}
        for n, (d, what, where) in FEATURES.items()
    ]
    rows += [
        {"name": n, "kind": "skill", "on": state.get(n, True), "default": True,
         "what": "", "where": str(skills_dir() / n.split(":", 1)[1] / "SKILL.md")}
        for n in installed
    ]
    rows += [
        {"name": n, "kind": "skill", "on": state[n], "default": True, "where": str(flags_path()),
         "what": f"Not in {skills_dir()}. The switch also holds for a plugin's skill of this name."}
        for n in sorted(state) if n.startswith("skill:") and n not in installed
    ]
    return rows
