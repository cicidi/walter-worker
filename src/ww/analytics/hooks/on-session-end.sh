#!/usr/bin/env bash
# SessionEnd hook: the session summary, once per session.
#
# The summary (memory capture, one LLM call, then memory close to fold it into
# the graph) ran on the Stop hook, which fires after every reply, not once per
# session: one 15-20 s LLM call per reply. Stop now only records the chat; the
# summary moved here.
#
# Claude Code gives SessionEnd hooks 1.5 s before it cancels them, and the
# summary takes 15-20 s. So the hook saves its payload and starts the work in
# a session of its own, which outlives both the hook and the claude process,
# and returns at once: through coworker's python (os.setsid), else the setsid
# command, else nohup.
# First it imports the chat once more: the Stop hook does that after a finished
# reply only, so a turn the user interrupted was missing from the database.
# Then it has the summary the dashboard shows written (analytics/outcome.py).
# After that it writes the handoff in the tracker, when the session
# changed files and left none (ww/handoff.py, SDD PIPE-H-L).
# Last it redoes the model jobs that wait in ~/.ww/llm-queue/ because Haiku
# failed and cloud_llm is off (ww/llm_queue.py, DSGN-D), for some minutes at
# most. Only when a job is older than this end of a session: one that the
# steps above have just queued would ask the same silent model again.
source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0
payload=$(mktemp "${TMPDIR:-/tmp}/coworker-session-end.XXXXXX") || exit 0
cat > "$payload"

# The live state record says the session is over (common.sh, record_state).
ensure_session "$(cat "$payload")"
record_state end
run='mkdir "$2/logs" 2>/dev/null
"$CW" analytics import-session < "$1" >/dev/null 2>&1; "$CW" memory capture < "$1"; "$CW" memory close
"$CW" analytics summarize-session < "$1" >> "$2/logs/summaries.log" 2>&1
"$CW" handoff auto < "$1" >> "$2/logs/handoff.log" 2>&1
old=$(find "$2/llm-queue" -name "*.json" ! -newer "$1" 2>/dev/null); rm -f "$1"
[ -z "$old" ] || "$CW" llm-queue retry >> "$2/logs/llm-queue.log" 2>&1'
# detach.py calls os.setsid(), which macOS has without the command. By its path: an older build has no package ww.
py="$OURS/bin/python"
if [ -x "$py" ] && "$py" -I "${0%/*}/../../detach.py" -- sh -c "$run" sh "$payload" "$OURS" </dev/null >/dev/null 2>&1; then
  :
elif command -v setsid >/dev/null 2>&1; then
  setsid sh -c "$run" sh "$payload" "$OURS" </dev/null >/dev/null 2>&1 &
else
  nohup sh -c "$run" sh "$payload" "$OURS" </dev/null >/dev/null 2>&1 &
fi
exit 0
