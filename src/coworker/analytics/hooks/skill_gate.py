"""Refuse a skill the user switched off (coworker/flags.py).

Reads a PreToolUse payload on stdin. Prints nothing when the call may go on, or
the JSON that refuses it. on-pre-tool.sh calls it for the Skill tool.

The flag of a skill is `skill:<name>` in ~/.coworker/flags.json; a plugin skill
`plugin:name` is also matched by its bare name. Only the standard library, and
any error lets the call through: a broken script must not stop all work.
"""
import json
import os
import sys


def main():
    payload = json.load(sys.stdin)
    if payload.get("tool_name") != "Skill":
        return
    skill = str((payload.get("tool_input") or {}).get("skill") or "").strip().lstrip("/")
    if not skill:
        return
    path = os.environ.get("COWORKER_FLAGS_FILE") or os.path.expanduser("~/.coworker/flags.json")
    with open(path, encoding="utf-8") as f:
        flags = json.load(f)
    names = {f"skill:{skill}", f"skill:{skill.split(':')[-1]}"}
    if not any(flags.get(n) is False for n in names):
        return
    reason = (f"The skill {skill} is switched off by the user (coworker dashboard, Flags page; "
              f"or `coworker flag on skill:{skill.split(':')[-1]}`). Do the work without it, "
              "or ask the user to switch it on.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - see the docstring
        pass
