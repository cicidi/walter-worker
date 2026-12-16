#!/usr/bin/env bash
# SessionStart hook of the walter-worker plugin (install-and-uninstall DSGN-B, DSGN-C, DSGN-H).
#
# 1. The installer (setup/coworker-installer.sh) runs first. On a fresh session
#    (source startup) it builds or rebuilds ~/.coworker/bin/coworker, so nothing
#    below, and no other hook, runs against a half-built tool. Its output is empty
#    or one JSON line whose "message" is for the user.
# 2. With no coworker at all (no uv, or the first build failed), the hook shows that
#    message and does nothing else.
# 3. The old-install check (DSGN-H) goes at the call point marked below.
# 4. on-session-start.sh does the rest: plugin options and the first-session message
#    (coworker options sync), the feature, the tracker message, handoff and notes.
#
# Claude Code reads one JSON object from stdout, so the installer's message is put in
# front of the systemMessage of on-session-start.sh's reply and one object is printed.
root=$(cd "${0%/*}/.." && pwd -P)
raw=$(cat)

installed=$(printf '%s' "$raw" | sh "$root/setup/coworker-installer.sh" plugin 2>/dev/null)

CW="$HOME/.coworker/bin/coworker"; [[ -x "$CW" ]] || CW=$(command -v coworker 2>/dev/null)
if [[ -z "$CW" ]]; then
  # The message is copied as it stands, still a JSON string, so no Python is needed.
  message=$(printf '%s' "$installed" | sed -E -n 's/.*"message": *("([^"\\]|\\.)*").*/\1/p')
  [[ -n "$message" ]] && printf '{"systemMessage": %s}\n' "$message"
  exit 0
fi

# Call point of the old-install check (DSGN-H; IMPL-G of cicidi/agent-job-tracker#62).
# While the old install is on this machine, it prints its moving message here, merged
# with the installer's, and the hook stops.

PY="$HOME/.coworker/bin/python"; [[ -x "$PY" ]] || PY=python3
reply=$(printf '%s' "$raw" | bash "$root/src/coworker/analytics/hooks/on-session-start.sh")
INSTALLED="$installed" REPLY="$reply" "$PY" -c '
import json, os
try:
    out = json.loads(os.environ["REPLY"] or "{}")
except ValueError:
    out = {}
if not isinstance(out, dict):
    out = {}
try:
    message = json.loads(os.environ["INSTALLED"] or "{}").get("message")
except (ValueError, AttributeError):
    message = None
if message:
    out["systemMessage"] = message + "\n" + out["systemMessage"] if out.get("systemMessage") else message
print(json.dumps(out))
'
exit 0
