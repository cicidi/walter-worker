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

# Lock the session directory: replacing session.yaml changes its inode.
# Release before curation and import, even if the timestamp cannot be written.
"$PY" - "$SESSIONS/$SESSION_ID" 2>/dev/null <<'PYTHON' || true
import fcntl, os, signal, sys, tempfile, time
from pathlib import Path

session = Path(sys.argv[1])
metadata = session / "session.yaml"
lock = os.open(session, os.O_RDONLY)
signal.signal(signal.SIGALRM, lambda *_: sys.exit(0))
signal.alarm(2)
fcntl.flock(lock, fcntl.LOCK_EX)
signal.alarm(0)
try:
    lines = metadata.read_bytes().splitlines(keepends=True)
except FileNotFoundError:
    lines = []
stamp = time.strftime('closed: "%Y-%m-%dT%H:%M:%S%z"\n').encode()
with tempfile.NamedTemporaryFile(dir=session, delete=False) as out:
    pending = Path(out.name)
    try:
        written = False
        for line in lines:
            if not line.startswith(b"closed:"):
                out.write(line)
            elif not written:
                out.write(stamp)
                written = True
        if not written:
            if lines and not lines[-1].endswith(b"\n"):
                out.write(b"\n")
            out.write(stamp)
        out.close()
        pending.replace(metadata)
    finally:
        pending.unlink(missing_ok=True)
PYTHON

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
