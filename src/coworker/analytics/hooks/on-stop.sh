#!/usr/bin/env bash
source "${0%/*}/common.sh"
[[ -n "$CW" ]] || exit 0
raw=$(cat)
ensure_session "$raw"
# A reply that ends with a question leaves the session waiting for the user,
# though Claude Code calls it idle. The Sessions page shows the question, or
# for any other reply the paragraph it ends with, and whether the work is ready.
asked="" said="" ready=""
{ IFS= read -r asked; IFS= read -r said; IFS= read -r ready; } < <(printf '%s' "$raw" | "$PY" "${0%/*}/question.py" 2>/dev/null) || true
record_state stop "$asked" "$said" "$ready"

# Idempotently write the closed: line (replace if present, don't append per turn).
#
# -i takes its suffix attached because BSD sed — the one macOS ships, and this
# project supports macOS — reads a bare `-i` as "the next argument is my
# backup suffix". `sed -i "s/…/" file` therefore hands it the script as a
# suffix and fails. The hooks set no -e, so it failed silently and the session
# kept its original timestamp: every duration derived from it was wrong.
if grep -q "^closed:" "$SESSIONS/$SESSION_ID/session.yaml" 2>/dev/null; then
  ts=$(date '+%Y-%m-%dT%H:%M:%S%z')
  yaml="$SESSIONS/$SESSION_ID/session.yaml"
  sed -i.bak "s/^closed:.*/closed: \"$ts\"/" "$yaml" && rm -f "$yaml.bak"
else
  echo "closed: \"$(date '+%Y-%m-%dT%H:%M:%S%z')\"" >> "$SESSIONS/$SESSION_ID/session.yaml"
fi

# Curator (spec §4.3, "every 7 days"). Lazy check: the interval lives in
# curator.py, and --if-due answers from a stamp file without loading mem0, so
# the usual cost is one short-lived process (~0.1s) that does nothing. It must
# sit before the dedupe exit below, which skips every turn after the first.
# Deliberately not backgrounded: a child can be reaped when the hook exits,
# which would make this silently never run — the failure it exists to fix.
# The real run happens at most once per 7 days, and not before the model that
# finds notes by meaning is there: the SessionStart hook has it downloaded.
"$CW" memory curate --if-due >/dev/null 2>&1 || true

# Record the chat in analytics.db after every reply, so the database follows
# the session as it happens. Nothing else imported it: the daemon was never
# started, so the database stopped at the last manual import. A re-import adds
# only new lines, and a 30 MB transcript takes about 0.4 s, so this runs
# inline. It sits before the dedupe exit below, which skips every turn after
# the first. Never fails or prints: a hook must not get in the way.
printf '%s' "$raw" | "$CW" analytics import-session >/dev/null 2>&1 || true

# Dedupe index entry — skip if this session is already indexed
INDEX="$BASE/index.jsonl"
if [[ -f "$INDEX" ]] && grep -qF "\"$SESSION_ID\"" "$INDEX" 2>/dev/null; then
  exit 0
fi

# Counted only when the file exists. `wc -l < missing 2>/dev/null` suppresses
# nothing: the shell opens the file for the redirection before wc runs, so the
# "No such file or directory" came from bash itself and reached stderr anyway,
# twice, for every session that had no messages or no tools.
msg_file="$SESSIONS/$SESSION_ID/messages.jsonl"
tool_file="$SESSIONS/$SESSION_ID/tools.jsonl"
msg_count=0
tool_count=0
[[ -f "$msg_file" ]] && msg_count=$(wc -l < "$msg_file")
[[ -f "$tool_file" ]] && tool_count=$(wc -l < "$tool_file")
created=$(grep "created:" "$SESSIONS/$SESSION_ID/session.yaml" 2>/dev/null | head -1 | cut -d'"' -f2)

printf '{"session_id":"%s","created":"%s","ide":"claude-code","message_count":%s,"tool_count":%s}\n' \
  "$(escape_json "$SESSION_ID")" "$(escape_json "$created")" "$msg_count" "$tool_count" >> "$INDEX"
