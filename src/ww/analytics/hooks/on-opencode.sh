#!/usr/bin/env bash
# One event of a session in OpenCode, for its card on the Live page (web dashboard DSGN-EH). The plugin there
# (.opencode/coworker-analytics/live.ts) knows what the event means; here it goes into the state record that the
# sessions of the other agents have too.
#
# Nothing else is recorded: what was said comes from OpenCode's own database (analytics-listener QUES-S). The
# session's folder gets the process, and no session.yaml, so the importer passes it over.
source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0
raw=$(cat)
# shellcheck disable=SC2034  # record_state reads DOOR and AGENT
{ IFS= read -r SESSION_ID; IFS= read -r event; IFS= read -r one; IFS= read -r two; IFS= read -r pid
  IFS= read -r in_tmux; IFS= read -r DOOR; IFS= read -r cwd; } < <(printf '%s' "$raw" | "$PY" -c '
import json, sys
d = json.load(sys.stdin)
for name in ("session_id", "event", "tool" if "tool" in d else "text", "detail", "pid", "tmux", "door", "cwd"):
    print(str(d.get(name) or "").replace("\n", " "))' 2>/dev/null) || true
[[ "$SESSION_ID" =~ ^[A-Za-z0-9_-]+$ ]] || exit 0
# shellcheck disable=SC2034
AGENT=opencode
cd "$cwd" 2>/dev/null || true
[[ -n "$in_tmux" ]] || unset TMUX TMUX_PANE
make_ours

# The process tells when the session has ended, as for Codex: no event comes when it is killed.
if [[ -n "$pid" ]]; then
  mkdir -p "$SESSIONS/$SESSION_ID"
  printf '%s %s\n' "$pid" "$(LC_ALL=C ps -o lstart= -p "$pid")" > "$SESSIONS/$SESSION_ID/process"
fi
if [[ "$event" == stop ]]; then
  { IFS= read -r one; IFS= read -r two; IFS= read -r ready; } < <(printf '%s' "$raw" | "$PY" "${0%/*}/question.py" 2>/dev/null) || true
fi
record_state "$event" "$one" "$two" "${ready:-}"
exit 0
