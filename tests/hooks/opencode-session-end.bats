#!/usr/bin/env bats

# The OpenCode plugin's session end: the same summary as on-session-end.sh,
# memory capture then close, once per session, detached.
#
# Drives .opencode/coworker-analytics/index.ts under bun (OpenCode's runtime)
# with OpenCode-shaped events, then calls dispose as OpenCode does on quit.

setup() {
  command -v bun >/dev/null || skip "bun is not installed"
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  export TMPDIR="$TEST_TMP/tmp"
  mkdir "$HOME"
  # OpenCode's plugin calls our program by the old name of the folder, on every machine (walter-worker DSGN-L):
  # here it is the link that a new machine has.
  . "$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/src/ww/analytics/hooks/places.sh"
  ww_make_folder
  LINK="$_ww_old"
  [ -L "$LINK" ]
  mkdir -p "$LINK/bin" "$TMPDIR" "$TEST_TMP/bin"
  # opencode export prints the session; coworker records each call, and for
  # capture and for import-session also what its payload said. The coworker is
  # the built one in ~/.ww/bin, the only one the plugin calls.
  CW="$LINK/bin/coworker"
  cat > "$TEST_TMP/bin/opencode" <<MOCK
#!/usr/bin/env bash
echo "opencode \$*" >> "$TEST_TMP/calls"
echo "{\"exported\":\"\$2\"}"
MOCK
  cat > "$CW" <<MOCK
#!/usr/bin/env bash
sleep \${MOCK_SLEEP:-0}
case "\$2" in
  capture)
    p=\$(cat)
    echo "memory capture \$p" >> "$TEST_TMP/calls"
    tp=\$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["transcript_path"])' "\$p")
    echo "transcript \$(cat "\$tp")" >> "$TEST_TMP/calls"
    ;;
  import-session) echo "\$1 \$2 \$(cat)" >> "$TEST_TMP/calls" ;;
  *) echo "\$*" >> "$TEST_TMP/calls" ;;
esac
MOCK
  chmod +x "$TEST_TMP/bin/opencode" "$CW"
  export PATH="$TEST_TMP/bin:$PATH"
  PLUGIN="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/.opencode/coworker-analytics/index.ts"
  cat > "$TEST_TMP/drive.ts" <<'DRIVE'
const plugin = (await import(process.argv[2])).default
const hooks = await plugin.server({ directory: "/p/my-app", $: null } as any)
for (const event of JSON.parse(process.argv[3])) await hooks.event({ event })
const start = Date.now()
for (let i = 0; i < Number(process.argv[4] || 1); i++) await hooks.dispose()
console.log(`dispose_ms=${Date.now() - start}`)
DRIVE
}

teardown() {
  # The detached summary can still be writing under $TEST_TMP when a test ends;
  # rm -rf then fails with "Directory not empty" (macOS CI, 2026-12-26).
  for _ in 1 2 3 4 5; do rm -rf "$TEST_TMP" 2>/dev/null && return 0; sleep 0.5; done
  rm -rf "$TEST_TMP"
}

_drive() {
  bun "$TEST_TMP/drive.ts" "$PLUGIN" "$1" "${2:-1}"
}

_wait_calls() {
  for _ in $(seq 50); do
    [[ -f "$TEST_TMP/calls" ]] && [[ $(wc -l < "$TEST_TMP/calls") -ge $1 ]] && return 0
    sleep 0.1
  done
  return 1
}

_wait_for() {
  for _ in $(seq 50); do
    grep -q "$1" "$TEST_TMP/calls" 2>/dev/null && return 0
    sleep 0.1
  done
  return 1
}

# What the summary ran, without the import that a turn starts: that one comes first and in a process of its own.
_summary() { grep -v '^analytics import-session' "$TEST_TMP/calls"; }

IDLE='{"type":"session.idle","properties":{"sessionID":"ses_1"}}'

@test "on quit, exports the session, runs capture on it, then close" {
  run _drive "[$IDLE]"
  [ "$status" -eq 0 ]
  _wait_calls 5
  run _summary
  [ "${lines[0]}" = "opencode export ses_1" ]
  [[ "${lines[1]}" == "memory capture "* ]]
  [ "${lines[2]}" = 'transcript {"exported":"ses_1"}' ]
  [ "${lines[3]}" = "memory close" ]
  payload="${lines[1]#memory capture }"
  run python3 -c 'import json,sys; p=json.loads(sys.argv[1]); print(p["session_id"], p["cwd"])' "$payload"
  [ "$output" = "ses_1 /p/my-app" ]
}

@test "a turn that ended is imported into analytics.db at once, as the Stop hook does for Claude Code" {
  run _drive "[$IDLE]"
  [ "$status" -eq 0 ]
  _wait_for '^analytics import-session'
  run grep '^analytics import-session' "$TEST_TMP/calls"
  [ "$status" -eq 0 ]
  [ "${#lines[@]}" -eq 1 ]
  run python3 -c 'import json,sys; p=json.loads(sys.argv[1]); print(p["agent"], p["session_id"])' "${lines[0]#analytics import-session }"
  [ "$output" = "opencode ses_1" ]
}

# OpenCode ends the process moments after dispose and the summary takes 15-20 s,
# so dispose must return at once and leave the work running.
@test "returns before the summary finishes" {
  export MOCK_SLEEP=3
  run _drive "[$IDLE]"
  [ "$status" -eq 0 ]
  ms="${output##*dispose_ms=}"
  [ "$ms" -lt 1000 ]
  # Count from stdin: grep -c on a calls file that does not exist yet prints
  # nothing, not 0, and the detached export may not have written it so far.
  [ "$(cat "$TEST_TMP/calls" 2>/dev/null | grep -c '^memory')" = 0 ]
}

@test "summarises each session once" {
  run _drive "[$IDLE,$IDLE,{\"type\":\"session.idle\",\"properties\":{\"sessionID\":\"ses_2\"}}]" 2
  [ "$status" -eq 0 ]
  _wait_calls 9
  sleep 0.5
  [ "$(grep -c '^opencode export' "$TEST_TMP/calls")" = 2 ]
  grep -q '^opencode export ses_1$' "$TEST_TMP/calls"
  grep -q '^opencode export ses_2$' "$TEST_TMP/calls"
}

@test "skips subagent, deleted and never-used sessions" {
  events='[
    {"type":"session.created","properties":{"info":{"id":"ses_sub","parentID":"ses_1"}}},
    {"type":"session.idle","properties":{"sessionID":"ses_sub"}},
    {"type":"session.idle","properties":{"sessionID":"ses_gone"}},
    {"type":"session.deleted","properties":{"info":{"id":"ses_gone"}}},
    {"type":"session.created","properties":{"info":{"id":"ses_unused"}}}
  ]'
  run _drive "$events"
  [ "$status" -eq 0 ]
  sleep 1
  [ -z "$(_summary)" ]
}

@test "a subagent that finished a turn imports nothing, and turns that end together share one import" {
  # Three sessions end a turn at once: one import starts, and quit starts one more for the two that waited
  # (after-turn.ts), so each is imported and none twice.
  events='[
    {"type":"session.created","properties":{"info":{"id":"ses_sub","parentID":"ses_1"}}},
    {"type":"session.idle","properties":{"sessionID":"ses_sub"}},
    {"type":"session.idle","properties":{"sessionID":"ses_1"}},
    {"type":"session.idle","properties":{"sessionID":"ses_2"}},
    {"type":"session.idle","properties":{"sessionID":"ses_3"}}
  ]'
  run _drive "$events"
  [ "$status" -eq 0 ]
  _wait_calls 1
  sleep 1
  run grep -c '^analytics import-session' "$TEST_TMP/calls"
  [ "$output" -eq 2 ]
  # Two detached processes write these lines, so their order is not known: compare them sorted.
  ids=()
  while IFS= read -r line; do ids+=("$line"); done < <(grep -o '^analytics import-session .*"session_id":"ses_[0-9]*"' "$TEST_TMP/calls" | sort)
  [ "${#ids[@]}" -eq 2 ]
  [ "${ids[0]}" = 'analytics import-session {"agent":"opencode","session_id":"ses_1"' ]
  [ "${ids[1]}" = 'analytics import-session {"agent":"opencode","session_id":"ses_3"' ]
}

@test "leaves no temporary files behind" {
  run _drive "[$IDLE]"
  _wait_calls 5
  sleep 0.3
  [ -z "$(ls "$TMPDIR")" ]
}

@test "with no coworker built, does nothing, and never calls one on the PATH" {
  mv "$CW" "$TEST_TMP/bin/coworker"
  run _drive "[$IDLE]"
  [ "$status" -eq 0 ]
  sleep 1
  [ ! -f "$TEST_TMP/calls" ]
  [ -z "$(ls "$TMPDIR")" ]
}

@test "a failing start of an import never leaves the plugin" {
  root="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"
  mkdir -p "$TEST_TMP/copy/.opencode"
  cp -r "$root/.opencode/coworker-analytics" "$TEST_TMP/copy/.opencode/"
  PLUGIN="$TEST_TMP/copy/.opencode/coworker-analytics/index.ts"
  python3 - "$(dirname "$PLUGIN")/after-turn.ts" <<'PY'
import sys
path = sys.argv[1]
text = open(path, encoding="utf-8").read()
needle = "  const child = spawn("
assert needle in text
open(path, "w", encoding="utf-8").write(text.replace(needle, '  throw new Error("the import could not start")\n' + needle, 1))
PY
  # Two turns inside the gap: the first starts an import, the second is owed when OpenCode quits.
  run _drive "[$IDLE,$IDLE]"
  [ "$status" -eq 0 ]
  _wait_calls 4
  run _summary
  [ "${lines[0]}" = "opencode export ses_1" ]
  [ "${lines[3]}" = "memory close" ]
}
