#!/usr/bin/env bash
source "${0%/*}/common.sh"
raw=$(cat)
ensure_session "$raw"

# record.py builds the line with json.dumps and numbers it under a lock;
# see its docstring for the two ways the old field-by-field version broke.
# It prints the tool's name and what the call is for, which the state record keeps.
doing=$(echo "$raw" | python3 "${0%/*}/record.py" before "$SEQ_FILE" "$SESSIONS/$SESSION_ID/tools.jsonl" 2>/dev/null) || true
tool=${doing%%$'\n'*}
detail=""
[[ "$doing" == *$'\n'* ]] && detail=${doing#*$'\n'}
record_state tool-start "$tool" "$detail"
