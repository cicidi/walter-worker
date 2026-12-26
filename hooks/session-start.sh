#!/usr/bin/env bash
# SessionStart hook of the walter-worker plugin (install-and-uninstall DSGN-B, DSGN-C, DSGN-H).
#
# 1. The installer (setup/coworker-installer.sh) runs first. On a fresh session
#    (source startup) it builds or rebuilds ~/.coworker/bin/coworker, so nothing
#    below, and no other hook, runs against a half-built tool. Its output is empty
#    or one JSON line whose "message" is for the user.
# 2. With no coworker at all (no uv, or the first build failed), the hook shows that
#    message and does nothing else. A session that is not fresh has no such message;
#    the hook then says that coworker is not built.
# 3. The old-install check (DSGN-H) goes at the call point marked below.
# 4. on-session-start.sh does the rest: plugin options and the first-session message
#    (ww options sync), the feature, the tracker message, handoff and notes.
#
# Claude Code reads one JSON object from stdout, so the installer's message is put in
# front of the systemMessage of on-session-start.sh's reply and one object is printed.
root=$(cd "${0%/*}/.." && pwd -P)
raw=$(cat)

installed=$(printf '%s' "$raw" | sh "$root/setup/coworker-installer.sh" plugin 2>/dev/null)

# Only the program the plugin built is called, never one on the PATH (as common.sh).
CW=
for name in ww coworker; do
  [[ -x "$HOME/.coworker/bin/$name" ]] && { CW="$HOME/.coworker/bin/$name"; break; }
done
if [[ -z "$CW" ]]; then
  # The message is copied as it stands, still a JSON string, so no Python is needed.
  message=$(printf '%s' "$installed" | sed -E -n 's/.*"message": *("([^"\\]|\\.)*").*/\1/p')
  source=$(printf '%s' "$raw" | tr -d '\n' | sed -n 's/.*"source"[[:space:]]*:[[:space:]]*"\([a-z]*\)".*/\1/p')
  if [[ -z "$message" && "$source" != startup ]]; then
    # A resumed, cleared or compacted session: the installer did not run, so every
    # hook does nothing. The user is told.
    message='"walter-worker: its program is not built on this machine, so its hooks do nothing. Start a new session to build it."'
  fi
  [[ -n "$message" ]] && printf '{"systemMessage": %s}\n' "$message"
  exit 0
fi

PY="$HOME/.coworker/bin/python"; [[ -x "$PY" ]] || PY=python3

# The old-install check (DSGN-H; IMPL-G of cicidi/agent-job-tracker#62). While the old
# install is on this machine its hooks in settings.json keep running, so the plugin's
# do nothing: the flag below makes the other hooks exit at once (common.sh), and this
# one only shows the moving message, at each fresh session, with a failed build's
# message in front. A build too old to know `migrate check` gives no answer; the
# manifest or an old hook path in settings.json then counts as the old install.
flag="$HOME/.coworker/old-install-present"
finding=$("$CW" migrate check --plugin-root "$root" 2>/dev/null)
if [[ "$finding" != *'"old": '* ]]; then
  finding=
  settings="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json"
  [[ -f "$HOME/.coworker/install-manifest.json" ]] || grep -qF '/.coworker/analytics/hooks/' "$settings" 2>/dev/null || finding='{"old": false}'
fi
if [[ "$finding" == *'"old": false'* ]]; then
  rm -f "$flag"
else
  mkdir -p "${flag%/*}" && : > "$flag"
  source=$(printf '%s' "$raw" | tr -d '\n' | sed -n 's/.*"source"[[:space:]]*:[[:space:]]*"\([a-z]*\)".*/\1/p')
  [[ "$source" == startup ]] || exit 0
  INSTALLED="$installed" FINDING="$finding" ROOT="$root" "$PY" -c '
import json, os
try:
    message = json.loads(os.environ["FINDING"])["message"]
except (ValueError, KeyError, TypeError):
    message = ("walter-worker: the old install (setup/install.sh) is still on this machine, so the "
               "plugin hooks are off. Remove it with: bash " + os.environ["ROOT"] + "/setup/uninstall.sh"
               ", then start a new session.")
try:
    built = json.loads(os.environ["INSTALLED"] or "{}")
except ValueError:
    built = {}
if isinstance(built, dict) and built.get("status") == "failed" and built.get("message"):
    message = built["message"] + "\n" + message
print(json.dumps({"systemMessage": message}))
'
  exit 0
fi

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
