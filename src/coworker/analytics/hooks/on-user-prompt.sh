#!/usr/bin/env bash
source "${0%/*}/common.sh"
raw=$(cat)
ensure_session "$raw"

# record.py builds the line with json.dumps and numbers it under a lock;
# see its docstring for the two ways the old field-by-field version broke.
# It prints the prompt on one line, which the state record keeps.
said=$(echo "$raw" | python3 "${0%/*}/record.py" prompt "$SEQ_FILE" "$SESSIONS/$SESSION_ID/messages.jsonl" 2>/dev/null) || true
record_state prompt "$said"
