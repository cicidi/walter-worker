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

# Keep the duplicate check and append together. Never hold the index lock
# during curation or import, which must run even for a repeated Stop.
"$PY" - "$BASE/index.jsonl" "$SESSIONS/$SESSION_ID" "$SESSION_ID" "$AGENT" 2>/dev/null <<'PYTHON' || exit 0
import fcntl, json, signal, sys
from pathlib import Path

path, folder, sid, agent = sys.argv[1:]
session = Path(folder)


def count(name):
    try:
        with (session / name).open("rb") as lines:
            return sum(1 for line in lines if line.endswith(b"\n"))
    except FileNotFoundError:
        return 0


with open(path, "a+", encoding="utf-8", errors="replace") as index:
    signal.signal(signal.SIGALRM, lambda *_: sys.exit(0))
    signal.alarm(2)
    fcntl.flock(index, fcntl.LOCK_EX)
    signal.alarm(0)
    index.seek(0)
    for line in index:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("session_id") == sid:
            sys.exit(0)
    created = ""
    with (session / "session.yaml").open(encoding="utf-8") as metadata:
        for line in metadata:
            if line.startswith("created:"):
                created = line.partition(":")[2].strip().strip('"')
                break
    entry = {"session_id": sid, "created": created, "ide": agent,
             "message_count": count("messages.jsonl"), "tool_count": count("tools.jsonl")}
    index.write(json.dumps(entry, separators=(",", ":")) + "\n")
PYTHON
