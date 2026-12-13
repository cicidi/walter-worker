#!/usr/bin/env bash
source "${0%/*}/common.sh"
raw=$(cat)
ensure_session "$raw"

# record.py builds the line with json.dumps and numbers it under a lock;
# see its docstring for the two ways the old field-by-field version broke.
# It prints the tool's name, what the call is for and the answers of a choice,
# one to a line, which the state record keeps.
doing=$(echo "$raw" | python3 "${0%/*}/record.py" before "$SEQ_FILE" "$SESSIONS/$SESSION_ID/tools.jsonl" 2>/dev/null) || true
tool="" detail="" choices=""
{ IFS= read -r tool; IFS= read -r detail; IFS= read -r choices; } <<< "$doing" || true
record_state tool-start "$tool" "$detail" "$choices"
