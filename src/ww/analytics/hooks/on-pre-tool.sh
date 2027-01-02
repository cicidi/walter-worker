#!/usr/bin/env bash
source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0
raw=$(cat)
ensure_session "$raw"

# record.py builds the line with json.dumps and numbers it under a lock;
# see its docstring for the two ways the old field-by-field version broke.
# It prints the tool's name, what the call is for, and the spec folder it writes to,
# one a line, which the state record keeps.
tool="" detail="" spec=""
if [[ "$AGENT" == opencode ]]; then  # nothing is recorded (common.sh)
  tool=$TOOL
else
  doing=$(echo "$raw" | "$PY" "${0%/*}/record.py" before "$SEQ_FILE" "$SESSIONS/$SESSION_ID/tools.jsonl" 2>/dev/null) || true
  { IFS= read -r tool; IFS= read -r detail; IFS= read -r spec; } <<< "$doing" || true
  record_state tool-start "$tool" "$detail" "$spec"
fi
# A session that uses a skill of a lead is one: the status bar and the Live page say so (roster.py). A subagent is not.
if [[ "$tool" == Skill && "$detail" =~ ^$LEAD_SKILL$ && "$raw" != *'"agent_id"'* ]]; then : > "$SESSIONS/$SESSION_ID/lead"; fi

# The calls that change files: refused in a checkout with no feature. What it
# prints is the reply to Claude Code (see feature_gate.py).
said=""
if [[ "$tool" =~ ^(Edit|Write|MultiEdit|NotebookEdit|apply_patch)$ || ( "$tool" == Bash && ( "$raw" == *commit* || "$raw" == *apply_patch* ) ) ]]; then
  said=$(printf '%s' "$raw" | "$PY" "${0%/*}/feature_gate.py" 2>/dev/null) || true
fi

# A call that opens or merges a pull request waits for the user while the PR mode is ask
# (see pr_mode.py). One reply is printed for a call: a refusal, else the question, which takes
# the edit gate's note along. These words only save starting a program for most calls: a form
# that pr_mode.py finds has to pass here too (tests/hooks/on-pre-tool.bats lists them).
# `runs` is a program named by its path, or source, where a command can begin; in JSON a new line is \n.
runs='("command": ?"|[;&|({`!]|\\n|(^|[^[:alnum:]_])(if|elif|while|until|then|do|else|sudo|doas|env|nohup|exec|time|timeout|xargs|nice|ionice|stdbuf|setsid|command|caffeinate|watch|flock|-exec|-execdir|-x) ([^;&|]* )?)[[:space:]]*([A-Za-z_][A-Za-z_0-9]*=[^[:space:]]* +)*(source |\. |(\\")?[^[:space:]="]*/)'
looks=
call=${raw#*\"tool_input\"}
if [[ "$tool" == mcp__*pull_request* ]]; then
  looks=1
elif [[ "$tool" =~ ^(Bash|Monitor)?$ ]]; then  # no name: the call could not be read
  if [[ "$call" == *gh*pr* || "$call" == *"gh "* || "$call" == *gh*api* || "$call" == *"sh "* || "$call" == *.sh* \
        || "$call" =~ $runs ]]; then looks=1; fi
fi
if [[ -n "$looks" && "$said" != *'"deny"'* ]]; then
  asks=$(printf '%s' "$raw" | "$PY" "${0%/*}/pr_mode.py" gate "$said" 2>/dev/null) ||
    asks='{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": "The PR mode could not be checked, so this call needs the user'"'"'s yes. If nobody can answer here, stop and report it."}}'
  # Codex names the turn. It cannot ask and would let the call go on. Nor can OpenCode.
  if [[ "$raw" == *'"turn_id"'* || "$AGENT" == opencode ]]; then asks=${asks/'"ask"'/'"deny"'}; fi
  [[ -n "$asks" ]] && said=$asks
fi

# A private file below the folder the session started in: Claude Code reads the old name when a file beside it is touched,
# and the new one never (walter-worker DSGN-R). It waits for the next call when this one has a reply already.
# A program is started only for a file that this agent was not asked about before.
if [[ -z "$said" && "$AGENT" == claude-code && "$call" =~ \"(file_path|notebook_path|path)\":\ ?\"(/[^\"\\]*)\" ]]; then
  at=${BASH_REMATCH[2]}
  helper=
  if [[ "$raw" =~ \"agent_id\":\ ?\"([^\"/]+)\" ]]; then helper=-${BASH_REMATCH[1]}; fi
  new=
  while [[ "$at" == */* && "$at" != "$HOME" ]]; do
    if [[ -f "$at/AGENTS.local.md" ]]; then
      new+="$at/AGENTS.local.md"$'\n'
    fi
    if [[ -f "$at/AGENTS.md" ]]; then  # the user's own is a private file too (ARD-AL); the script asks git whose it is
      new+="$at/AGENTS.md"$'\n'
    fi
    at=${at%/*}
  done
  if [[ -n "$new" ]]; then
    given=$'\n'$(cat "$SESSIONS/$SESSION_ID"/private-{own,above,"below$helper"} 2>/dev/null)$'\n' || true
    while IFS= read -r at; do
      if [[ -n "$at" && "$given" != *[$'\n'?]"$at"$'\n'* ]]; then
        # The names as this call has them are kept too: a folder of the path can be a link.
        said=$(printf '%s' "$raw" | "$PY" "${0%/*}/private_context.py" below 2>/dev/null) &&
          printf '%s' "$new" >> "$SESSIONS/$SESSION_ID/private-below$helper" || true
        break
      fi
    done <<< "$new"
  fi
fi
[[ -n "$said" ]] && printf '%s\n' "$said"

# A skill switched off on the dashboard's Settings page is refused (ww/flags.py).
if [[ "$tool" == Skill ]]; then
  printf '%s' "$raw" | "$PY" "${0%/*}/skill_gate.py" 2>/dev/null || true
fi
