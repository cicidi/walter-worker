#!/usr/bin/env bash
# Notification hook: a desktop notification when Claude is waiting for the
# user (a permission prompt, or idle at the prompt). The user often runs several
# sessions at once, and nothing said which one was waiting, so the title names
# the session's folder.
#
# Off switches: hooks.notify false in ~/.ww/walter-worker.json, set
# WW_NOTIFY=0, or (the older way) touch ~/.ww/notify-off.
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
msg = " ".join(str(d.get("message") or "Waiting for you").split())
print(d.get("session_id") or "unknown")
print("Claude · " + folder)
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

ww_env WW_NOTIFY
# shellcheck disable=SC2154  # places.sh sets ww_value
switch=$ww_value
[[ "$switch" == "0" ]] && exit 0
# The setting hooks.notify (coworker/settings.py), read without the package. A
# variable that is set was asked first, above.
ww_env WW_CONFIG "$OURS/walter-worker.json"
settings=$ww_value
if [[ -z "$switch" && -f "$settings" ]]; then
  said=$("$PY" -c 'import json, sys; print(json.load(open(sys.argv[1])).get("hooks", {}).get("notify"))' "$settings" 2>/dev/null)
  [[ "$said" == False ]] && exit 0
  [[ "$said" == True ]] && said_on=1
fi
[[ -z "${said_on:-}" && -e "$OURS/notify-off" ]] && exit 0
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
now=$(date +%s)
if [[ -f "$stamp" ]] && (( now - $(cat "$stamp" 2>/dev/null || echo 0) < 30 )); then
  exit 0
fi
mkdir -p "$stamp_dir" 2>/dev/null && echo "$now" > "$stamp" 2>/dev/null

# Inside tmux, the session name says which of many panes is waiting.
if [[ -n "${TMUX:-}" ]]; then
  tname=$(tmux display-message -p '#S' 2>/dev/null)
  [[ -n "$tname" ]] && title="$title ($tname)"
fi

if [[ $notifier == notify-send ]]; then
  notify-send --app-name="Claude Code" "$title" "$message" >/dev/null 2>&1 || true
else
  # osascript gets the strings as argv, not spliced into the script text.
  osascript -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv)' \
    -e 'end run' "$title" "$message" >/dev/null 2>&1 || true
fi
exit 0
