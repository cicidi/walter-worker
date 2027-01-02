#!/usr/bin/env bash
# Notification hook: a desktop notification when Claude is waiting for the
# user (a permission prompt, or idle at the prompt). Codex has no such event and calls this
# hook at PermissionRequest (hooks/codex.json); nothing printed leaves the question to the user. The user often runs several
# sessions at once, and nothing said which one was waiting, so the title names
# the session's folder.
#
# Off switches: hooks.notify false in ~/.ww/walter-worker.json, set
# WW_NOTIFY=off, or (the older way) touch ~/.ww/notify-off.
# Never fails and never prints: a hook must not get in the way. No display or
# no notifier (SSH, headless, cron) means nothing happens.

source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0

# Session id on the first line, title on the second, message on the rest.
# The values reach the notifier as arguments, never through the shell, so
# quotes or $( ) in a message stay text.
parsed=$("$PY" -c '
import json, os, sys
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(1)
folder = os.path.basename((d.get("cwd") or "").rstrip("/")) or "session"
codex = d.get("hook_event_name") == "PermissionRequest"
asks = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
said = asks.get("description") or "Codex asks before it uses {}".format(d.get("tool_name")) if codex else d.get("message")
msg = " ".join(str(said or "Waiting for you").split())
print(d.get("session_id") or "unknown")
print(("Codex · " if codex else "Claude · ") + folder)
print(msg)
' 2>/dev/null) || exit 0

sid=${parsed%%$'\n'*}
rest=${parsed#*$'\n'}
title=${rest%%$'\n'*}
message=${rest#*$'\n'}

# The live state record is kept whether or not an alert is shown, so the
# payload is read before the off switches below.
if [[ "$sid" != unknown ]]; then
  # shellcheck disable=SC2034  # record_state, in common.sh, reads it
  SESSION_ID="$sid"
  record_state notify
fi

# The setting hooks.notify (ww/settings.py), read without the package: the
# variable, then the file, then the older marker file.
ww_env WW_NOTIFY
# shellcheck disable=SC2154  # places.sh sets ww_value
said=$ww_value
if [[ -z "$said" ]]; then
  said=$(PYTHONPATH="${0%/*}" "$PY" -c 'import feature_gate as g; print(g.hooks_of(g.SETTINGS).get("notify", ""))' 2>/dev/null)
fi
case "$(tr '[:upper:]' '[:lower:]' <<<"$said" | tr -d '[:space:]')" in
  0|false|off|no) exit 0 ;;
  "") [[ -e "$OURS/notify-off" ]] && exit 0 ;;
esac
# These terminals raise their own alert for Claude Code; a second one is noise.
case "${TERM_PROGRAM:-}" in ghostty|kitty|iTerm.app) exit 0 ;; esac
if command -v notify-send >/dev/null 2>&1; then notifier=notify-send
elif command -v osascript >/dev/null 2>&1; then notifier=osascript
else exit 0
fi

# One alert per session per 30 s: a permission prompt followed by the idle
# reminder, or a burst from one session, would otherwise stack up.
stamp_dir="$BASE/notify"
stamp="$stamp_dir/${sid//[^A-Za-z0-9_-]/_}"
mkdir -p "$stamp_dir" 2>/dev/null || exit 0
# Lock the stamp itself. A competing hook can leave immediately.
"$PY" - "$stamp" 2>/dev/null <<'PYTHON' || exit 0
import fcntl, sys, time

with open(sys.argv[1], "a+", encoding="ascii") as stamp:
    fcntl.flock(stamp, fcntl.LOCK_EX | fcntl.LOCK_NB)
    stamp.seek(0)
    previous = stamp.read().strip()
    now = int(time.time())
    if previous.isdigit() and now - int(previous) < 30:
        sys.exit(1)
    stamp.truncate(0)
    stamp.write(f"{now}\n")
PYTHON

# Inside tmux, the session name says which of many panes is waiting.
if [[ -n "${TMUX:-}" ]]; then
  tname=$(tmux display-message -p '#S' 2>/dev/null)
  [[ -n "$tname" ]] && title="$title ($tname)"
fi

if [[ $notifier == notify-send ]]; then
  app="Claude Code"; [[ "$title" == Codex* ]] && app=Codex
  notify-send --app-name="$app" "$title" "$message" >/dev/null 2>&1 || true
else
  # osascript gets the strings as argv, not spliced into the script text.
  osascript -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv)' \
    -e 'end run' "$title" "$message" >/dev/null 2>&1 || true
fi
exit 0
