#!/usr/bin/env bash
source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0
raw=$(cat)

# /pr-mode is carried out here and never reaches Claude (see pr_mode.py). No turn
# begins, so nothing is recorded: the session would stay "working" for ever.
if [[ "$raw" == *pr-mode* ]]; then
  reply=$(printf '%s' "$raw" | "$PY" "${0%/*}/pr_mode.py" prompt 2>/dev/null) || true
  if [[ -n "$reply" ]]; then printf '%s\n' "$reply"; exit 0; fi
fi
ensure_session "$raw"

# record.py builds the line with json.dumps and numbers it under a lock;
# see its docstring for the two ways the old field-by-field version broke.
# It prints the prompt on one line, which the state record keeps.
said=$(echo "$raw" | "$PY" "${0%/*}/record.py" prompt "$SEQ_FILE" "$SESSIONS/$SESSION_ID/messages.jsonl" 2>/dev/null) || true
# Nothing printed: the message was put in by Claude Code, not typed by the user.
# The session works again, and its count of prompts and its last prompt stay.
if [[ -n "$said" ]]; then record_state prompt "$said"; else record_state wake; fi
