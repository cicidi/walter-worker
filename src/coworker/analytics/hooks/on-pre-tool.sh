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
said=""
if [[ "$tool" =~ ^(Edit|Write|MultiEdit|NotebookEdit)$ || ( "$tool" == Bash && "$raw" == *commit* ) ]]; then
  said=$(printf '%s' "$raw" | "$PY" "${0%/*}/feature_gate.py" 2>/dev/null) || true
fi

# A call that opens or merges a pull request waits for the user while the PR mode is ask
# (see pr_mode.py). One reply is printed for a call: a refusal, else the question.
if [[ "$raw" == *pr-mode* || "$raw" == *pr_mode* || "$tool" == mcp__*pull_request* \
      || ( "$tool" =~ ^(Bash|Monitor)$ && ( "$raw" == *gh*pr* || "$raw" == *gh*api* || "$raw" == *"sh "* || "$raw" == *.sh* ) ) ]]; then
  if [[ "$said" != *'"deny"'* ]]; then
    asks=$(printf '%s' "$raw" | "$PY" "${0%/*}/pr_mode.py" gate 2>/dev/null) || true
    [[ -n "$asks" ]] && said=$asks
  fi
fi
[[ -n "$said" ]] && printf '%s\n' "$said"

# A skill switched off on the dashboard's Flags page is refused (coworker/flags.py).
if [[ "$tool" == Skill ]]; then
  printf '%s' "$raw" | "$PY" "${0%/*}/skill_gate.py" 2>/dev/null || true
fi
