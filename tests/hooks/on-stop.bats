#!/usr/bin/env bats

# on-stop.sh — the Stop hook, run at the end of every session.

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  # Our folder of a new machine: ~/.ww with its marker, and the link under the old name.
  . "$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/src/ww/analytics/hooks/places.sh"
  ww_make_folder
  WW="$ww_dir"
  SESS="$WW/analytics/sessions/sess1"
  mkdir -p "$SESS"
  cat > "$SESS/session.yaml" <<'YAML'
session_id: "sess1"
created: "2026-09-25T10:00:00+0000"
closed: "2026-09-25T10:00:00+0000"
ide: "claude-code"
YAML

  # Mock coworker so the curator call is a no-op.
  mkdir -p "$TEST_TMP/bin"
  printf '#!/usr/bin/env bash\nexit 0\n' > "$TEST_TMP/bin/coworker"
  chmod +x "$TEST_TMP/bin/coworker"
  mkdir -p "$WW/bin" && ln -sf "$TEST_TMP/bin/coworker" "$WW/bin/coworker"  # the only coworker the hooks call
  export PATH="$TEST_TMP/bin:$PATH"

  HOOK="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)/src/ww/analytics/hooks/on-stop.sh"
}

teardown() {
  rm -rf "$TEST_TMP"
}

# BSD sed, which macOS ships, requires a suffix after -i. `sed -i "s/…/" file`
# makes it read the script as the backup suffix and fail. The hooks set no -e,
# so that failure is silent: the session never gets its closed: stamp and
# every duration derived from it is wrong.
_bsd_sed_shim() {
  mkdir -p "$TEST_TMP/bsd"
  cat > "$TEST_TMP/bsd/sed" <<'SEDEOF'
#!/usr/bin/env bash
for arg in "$@"; do
  if [[ "$arg" == "-i" ]]; then
    echo "sed: -i: invalid option -- BSD sed requires a suffix" >&2
    exit 1
  fi
done
exec /usr/bin/sed "$@"
SEDEOF
  chmod +x "$TEST_TMP/bsd/sed"
  export PATH="$TEST_TMP/bsd:$PATH"
}

@test "refreshes the closed: stamp where sed requires a suffix" {
  _bsd_sed_shim

  run bash -c "echo '{\"session_id\":\"sess1\"}' | bash '$HOOK'"
  [ "$status" -eq 0 ]

  run grep '^closed:' "$SESS/session.yaml"
  [[ "$output" != *"2026-09-25T10:00:00+0000"* ]]
}

@test "leaves no backup file behind" {
  _bsd_sed_shim

  run bash -c "echo '{\"session_id\":\"sess1\"}' | bash '$HOOK'"
  [ "$status" -eq 0 ]

  run bash -c "ls '$SESS'"
  [[ "$output" != *".bak"* ]]
}

@test "still appends closed: when the session has none" {
  _bsd_sed_shim
  grep -v '^closed:' "$SESS/session.yaml" > "$SESS/tmp" && mv "$SESS/tmp" "$SESS/session.yaml"

  run bash -c "echo '{\"session_id\":\"sess1\"}' | bash '$HOOK'"
  [ "$status" -eq 0 ]

  run grep -c '^closed:' "$SESS/session.yaml"
  [ "$output" -eq 1 ]
}

@test "stays quiet when the session has no message files" {
  # `wc -l < missing 2>/dev/null` does not suppress anything: the shell opens
  # the file for the redirection before wc runs, so the "No such file" comes
  # from bash and goes to stderr regardless. Every session without messages or
  # tools printed two of them.
  run bash -c "echo '{\"session_id\":\"sess1\"}' | bash '$HOOK'"

  [ "$status" -eq 0 ]
  [[ "$output" != *"No such file"* ]]
}

# StopRecordOnly: every reply imports the session into analytics.db, even after
# the session is already in index.jsonl (the dedupe exit below the import).
@test "imports the session on every reply, with the hook payload on stdin" {
  printf '#!/usr/bin/env bash\necho "$* $(cat)" >> "%s/calls"\n' "$TEST_TMP" > "$TEST_TMP/bin/coworker"
  echo '{"session_id":"sess1"}' > "$WW/analytics/index.jsonl"

  run bash -c "echo '{\"session_id\":\"sess1\",\"transcript_path\":\"/t.jsonl\"}' | bash '$HOOK'"
  [ "$status" -eq 0 ]
  run grep -c 'analytics import-session {"session_id":"sess1","transcript_path":"/t.jsonl"}' "$TEST_TMP/calls"
  [ "$output" -eq 1 ]
}

@test "a failing import does not fail the hook or print" {
  printf '#!/usr/bin/env bash\necho boom >&2; exit 3\n' > "$TEST_TMP/bin/coworker"
  run bash -c "echo '{\"session_id\":\"sess1\"}' | bash '$HOOK' 2>&1"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

_pause_checks() {
  # Pause a standalone check after it reads, before either hook can append.
  cat > "$TEST_TMP/bin/grep" <<'SH'
#!/usr/bin/env bash
/usr/bin/grep "$@"
result=$?
if [[ "${!#}" == */"$CHECK_FILE" ]]; then
  touch "$HOME/checked-$$"
  for ((i=0; i<100; i++)); do
    files=("$HOME"/checked-*)
    (( ${#files[@]} >= 2 )) && break
    sleep 0.01
  done
fi
exit "$result"
SH
  chmod +x "$TEST_TMP/bin/grep"
  export CHECK_FILE="$1"
}

@test "concurrent Codex stops index a session once" {
  _pause_checks index.jsonl
  index="$WW/analytics/index.jsonl"
  touch "$index"
  payload='{"session_id":"sess1","turn_id":"t1"}'
  bash "$HOOK" <<< "$payload" &
  first=$!
  bash "$HOOK" <<< "$payload" &
  second=$!
  wait "$first"
  wait "$second"
  bash "$HOOK" <<< "$payload"
  [ "$(wc -l < "$index")" -eq 1 ]
  grep -q '"ide":"codex"' "$index"
}

@test "concurrent Codex stops write one closed timestamp and preserve metadata" {
  _pause_checks session.yaml
  yaml="$SESS/session.yaml"
  /usr/bin/grep -v '^closed:' "$yaml" > "$TEST_TMP/original"
  payload='{"session_id":"sess1","turn_id":"t1"}'
  for initial in absent existing; do
    if [[ "$initial" == absent ]]; then
      cp "$TEST_TMP/original" "$yaml"
    fi
    bash "$HOOK" <<< "$payload" &
    first=$!
    bash "$HOOK" <<< "$payload" &
    second=$!
    wait "$first"
    wait "$second"
    [ "$(/usr/bin/grep -c '^closed:' "$yaml")" -eq 1 ]
    /usr/bin/grep -Eq '^closed: "[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{4}"$' "$yaml"
    ! /usr/bin/grep -q '^closed: "2026-09-25' "$yaml"
    /usr/bin/grep -v '^closed:' "$yaml" | cmp - "$TEST_TMP/original"
  done
}

@test "a locked session does not delay another Codex stop" {
  python3 - "$SESS" "$HOOK" <<'PYTHON'
import fcntl, json, os, subprocess, sys
from pathlib import Path

session, hook = sys.argv[1:]
lock = os.open(session, os.O_RDONLY)
fcntl.flock(lock, fcntl.LOCK_EX)

first = subprocess.Popen(["bash", hook], stdin=subprocess.PIPE, text=True)
first.stdin.write(json.dumps({"session_id": "sess1", "turn_id": "a"}))
first.stdin.close()
try:
    subprocess.run(["bash", hook], input=json.dumps({"session_id": "sess2", "turn_id": "b"}),
                   text=True, check=True, timeout=5)
    assert "closed:" in Path(session).with_name("sess2").joinpath("session.yaml").read_text()
    assert first.poll() is None
    assert 'closed: "2026-09-25' in Path(session, "session.yaml").read_text()
finally:
    os.close(lock)
    first.wait(timeout=5)
assert 'closed: "2026-09-25' not in Path(session, "session.yaml").read_text()
PYTHON
}
