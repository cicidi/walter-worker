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
# (see pr_mode.py). One reply is printed for a call: a refusal, else the question, which takes
# the edit gate's note along. These words only save starting a program for most calls: a form
# that pr_mode.py finds has to pass here too (tests/hooks/on-pre-tool.bats lists them).
# Our folder is looked for under both its names.
# `runs` is a program named by its path, or source, where a command can begin; in JSON a new line is \n.
runs='("command": ?"|[;&|({`!]|\\n|(^|[^[:alnum:]_])(if|elif|while|until|then|do|else|sudo|doas|env|nohup|exec|time|timeout|xargs|nice|ionice|stdbuf|setsid|command|caffeinate|watch|flock|-exec|-execdir|-x) ([^;&|]* )?)[[:space:]]*([A-Za-z_][A-Za-z_0-9]*=[^[:space:]]* +)*(source |\. |(\\")?[^[:space:]="]*/)'
looks=
# shellcheck disable=SC2154  # places.sh sets them
new=${_ww_new##*/} old=${_ww_old##*/}
call=${raw#*\"tool_input\"}
if [[ "$call" == *pr-mode* || "$call" == *pr_mode* || "$tool" == mcp__*pull_request* ]]; then
  looks=1
elif [[ "$tool" =~ ^(Bash|Monitor)?$ ]]; then  # no name: the call could not be read
  if [[ "$call" == *gh*pr* || "$call" == *"gh "* || "$call" == *gh*api* || "$call" == *"sh "* || "$call" == *.sh* || "$call" == *"$new"* || "$call" == *"$old"* \
        || "$call" == *sessions* || "$call" =~ $runs ]]; then looks=1; fi
fi
if [[ -n "$looks" && "$said" != *'"deny"'* ]]; then
  asks=$(printf '%s' "$raw" | "$PY" "${0%/*}/pr_mode.py" gate "$said" 2>/dev/null) ||
    asks='{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": "The PR mode could not be checked, so this call needs the user'"'"'s yes. If nobody can answer here, stop and report it."}}'
  [[ -n "$asks" ]] && said=$asks
fi
[[ -n "$said" ]] && printf '%s\n' "$said"

# A skill switched off on the dashboard's Flags page is refused (coworker/flags.py).
if [[ "$tool" == Skill ]]; then
  printf '%s' "$raw" | "$PY" "${0%/*}/skill_gate.py" 2>/dev/null || true
fi
