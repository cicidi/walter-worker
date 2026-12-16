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
# changed files and left none (coworker/handoff.py, SDD PIPE-H-L).
# Before all that it redoes the model jobs that wait in ~/.coworker/llm-queue/
# because Haiku failed and cloud_llm is off (coworker/llm_queue.py, DSGN-D);
# with an empty queue it costs one directory listing.
source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0
payload=$(mktemp "${TMPDIR:-/tmp}/coworker-session-end.XXXXXX") || exit 0
cat > "$payload"

# The live state record says the session is over (common.sh, record_state).
ensure_session "$(cat "$payload")"
record_state end
run='mkdir -p "$HOME/.coworker/logs"
ls "$HOME"/.coworker/llm-queue/*.json >/dev/null 2>&1 && "$CW" llm-queue retry >> "$HOME/.coworker/logs/llm-queue.log" 2>&1
"$CW" analytics import-session < "$1" >/dev/null 2>&1; "$CW" memory capture < "$1"; "$CW" memory close
"$CW" analytics summarize-session < "$1" >> "$HOME/.coworker/logs/summaries.log" 2>&1
"$CW" handoff auto < "$1" >> "$HOME/.coworker/logs/handoff.log" 2>&1
rm -f "$1"'
# coworker.detach calls os.setsid(), which macOS has without the command.
py="$HOME/.coworker/bin/python"
if [ -x "$py" ] && "$py" -m coworker.detach -- sh -c "$run" sh "$payload" </dev/null >/dev/null 2>&1; then
  :
elif command -v setsid >/dev/null 2>&1; then
  setsid sh -c "$run" sh "$payload" </dev/null >/dev/null 2>&1 &
else
  nohup sh -c "$run" sh "$payload" </dev/null >/dev/null 2>&1 &
fi
exit 0
