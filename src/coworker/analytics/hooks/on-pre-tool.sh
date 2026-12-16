#!/usr/bin/env bash
source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0
raw=$(cat)
ensure_session "$raw"

# record.py builds the line with json.dumps and numbers it under a lock;
# see its docstring for the two ways the old field-by-field version broke.
# It prints the tool's name, what the call is for, and the spec folder it writes to,
# one a line, which the state record keeps.
doing=$(echo "$raw" | "$PY" "${0%/*}/record.py" before "$SEQ_FILE" "$SESSIONS/$SESSION_ID/tools.jsonl" 2>/dev/null) || true
tool="" detail="" spec=""
{ IFS= read -r tool; IFS= read -r detail; IFS= read -r spec; } <<< "$doing" || true
record_state tool-start "$tool" "$detail" "$spec"

# The calls that change files: refused in a checkout with no feature. What it
# prints is the reply to Claude Code (see feature_gate.py).
if [[ "$tool" =~ ^(Edit|Write|MultiEdit|NotebookEdit)$ || ( "$tool" == Bash && "$raw" == *commit* ) ]]; then
  printf '%s' "$raw" | "$PY" "${0%/*}/feature_gate.py" 2>/dev/null || true
fi

# A skill switched off on the dashboard's Flags page is refused (coworker/flags.py).
if [[ "$tool" == Skill ]]; then
  printf '%s' "$raw" | python3 "${0%/*}/skill_gate.py" 2>/dev/null || true
fi
