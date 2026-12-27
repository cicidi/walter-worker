"""Refuse a skill the user switched off, or one whose required skills have not run yet.

Reads a PreToolUse payload on stdin. Prints nothing when the call may go on, or
the JSON that refuses it. on-pre-tool.sh calls it for the Skill tool.

The flag of a skill is `skill:<name>` in ~/.coworker/flags.json (coworker/flags.py);
a plugin skill `plugin:name` is also matched by its bare name.

The order of skills comes from the file that skills.rules_file names in
~/.coworker/walter-worker.json (coworker/settings.py). It says, for a skill, which
skills must have run earlier in the same session:

    implement:
      requires: [spec-write, spec-review]
    commit: [code-review]

YAML or JSON, with the skills at the top level or under `rules:`. A skill has run
when it was called and not refused, or when the user typed it as /name. With no
such file nothing is checked.

Only the standard library (and PyYAML, for a YAML rules file), and any error lets
the call through: a broken script must not stop all work.
"""
import json
import os
import re
import sys

HOME = os.path.expanduser("~")
SETTINGS = os.environ.get("COWORKER_CONFIG") or os.path.join(HOME, ".coworker", "walter-worker.json")


def bare(name):
    """`plugin:name` or `/name` as `name`."""
    return str(name or "").strip().lstrip("/").split(":")[-1]


def skills_setting(name):
    from feature_gate import section_of

    value = section_of(SETTINGS, "skills").get(name)
    return value.strip() if isinstance(value, str) else ""  # as coworker/settings.py reads it


def off_flag(skill):
    """The flag that switches the skill off, or ""."""
    path = (os.environ.get("COWORKER_FLAGS_FILE") or skills_setting("flags_file")
            or os.path.join(HOME, ".coworker", "flags.json"))
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            flags = json.load(f)
    except (OSError, ValueError):
        return ""
    return next((n for n in (f"skill:{skill}", f"skill:{bare(skill)}") if flags.get(n) is False), "")


def switched_off(skill):
    """Why the skill is refused by its flag, or ""."""
    flag = off_flag(skill)
    if not flag:
        return ""
    return (f"The skill {skill} is switched off by the user (ww dashboard, Flags page; "
            f"or `ww flag on {flag}`). Do the work without it, "
            "or ask the user to switch it on.")


def required(skill, path):
    """The skills the rules file asks for before `skill`."""
    with open(path, encoding="utf-8") as f:
        if path.endswith(".json"):
            rules = json.load(f)
        else:
            import yaml

            rules = yaml.safe_load(f)
    rules = rules.get("rules", rules) if isinstance(rules, dict) else {}
    for name, rule in rules.items() if isinstance(rules, dict) else ():
        if bare(name) == bare(skill):
            needs = rule.get("requires") if isinstance(rule, dict) else rule
            return [bare(n) for n in needs if isinstance(n, str)] if isinstance(needs, list) else []
    return []


def lines(path):
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row
    except OSError:
        return


def ran(session):
    """The skills that ran in the session: called and not refused, or typed by the user as /name."""
    folder = os.path.join(HOME, ".coworker", "analytics", "sessions", session)
    called, finished, found = {}, set(), set()
    for row in lines(os.path.join(folder, "tools.jsonl")):
        if row.get("tool") != "Skill":
            continue
        if row.get("phase") == "before" and isinstance(row.get("args"), dict):
            called[row.get("call_id")] = bare(row["args"].get("skill"))
        elif row.get("phase") == "after":  # a refused call has no "after"
            finished.add(row.get("call_id"))
    found.update(called[c] for c in finished if called.get(c))
    for row in lines(os.path.join(folder, "messages.jsonl")):
        text = row.get("content")
        if row.get("type") == "user" and isinstance(text, str) and re.match(r"/[\w:-]+", text):
            found.add(bare(text.split()[0]))
    return found


def out_of_order(skill, session):
    """Why the skill is refused by the rules file, or ""."""
    path = skills_setting("rules_file")
    if not path or not re.fullmatch(r"[\w.-]+", session or ""):
        return ""
    path = os.path.expanduser(path)
    missing = [n for n in required(skill, path) if n not in ran(session)]
    if not missing:
        return ""
    said = f"The skill {skill} needs {', '.join(missing)} to have run first in this session (the user's rules in {path}). "
    off = [n for n in missing if off_flag(n)]
    if off:  # calling it is refused too
        return said + (f"The user has switched off {', '.join(off)}, so do not call {skill} again now: ask the user to "
                       f"switch {'it' if len(off) == 1 else 'them'} on or to type {', '.join('/' + n for n in off)}.")
    return said + f"Run {'it' if len(missing) == 1 else 'them'}, then call {skill} again."


def main():
    payload = json.load(sys.stdin)
    if payload.get("tool_name") != "Skill":
        return
    skill = str((payload.get("tool_input") or {}).get("skill") or "").strip().lstrip("/")
    if not skill:
        return
    reason = switched_off(skill) or out_of_order(skill, str(payload.get("session_id") or ""))
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - see the docstring
        pass
