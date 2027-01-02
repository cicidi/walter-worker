#!/usr/bin/env bash
# SessionStart and SubagentStart hook: hands over the user's private files, which Claude Code does not read under
# their new name (walter-worker DSGN-R). $1 is the part: own or above. Each part is an entry of its own in
# hooks.json, because Claude Code allows 10,000 characters for each hook. private_context.py makes the text.
source "${0%/*}/common.sh"
raw=$(cat)
# A helper has no record of its own.
[[ "$raw" == *'"SubagentStart"'* ]] || ensure_session "$raw"
if text=$(printf '%s' "$raw" | "$PY" "${0%/*}/private_context.py" "$1" 2>/dev/null); then
  [[ -n "$text" ]] && printf '%s\n' "$text"
else
  printf '{"systemMessage": "walter-worker: your private files (%s) were not given to this session. ww check may say why."}\n' "$1"
fi
exit 0
