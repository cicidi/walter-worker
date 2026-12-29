#!/usr/bin/env bats

# on-session-end.sh — the SessionEnd hook: one summary per session.

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  mkdir -p "$HOME" "$TEST_TMP/bin"
  # Our folder of a new machine: ~/.ww with its marker, and the link under the old name.
  . "$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/src/ww/analytics/hooks/places.sh"
  ww_make_folder
  WW="$ww_dir"
  # The mock records each call with what it read on stdin.
  cat > "$TEST_TMP/bin/coworker" <<MOCK
#!/usr/bin/env bash
sleep \${MOCK_SLEEP:-0}
echo "\$* \$(cat)" >> "$TEST_TMP/calls"
MOCK
  chmod +x "$TEST_TMP/bin/coworker"
  mkdir -p "$WW/bin" && ln -sf "$TEST_TMP/bin/coworker" "$WW/bin/coworker"  # the only coworker the hooks call
  export PATH="$TEST_TMP/bin:$PATH"
  HOOK="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)/src/ww/analytics/hooks/on-session-end.sh"
}

teardown() {
  # The hook works in the background and can still be writing under $HOME when a
  # test ends; rm -rf then fails with "Directory not empty" (macOS CI, 2026-12-25).
  for _ in 1 2 3 4 5; do rm -rf "$TEST_TMP" 2>/dev/null && return 0; sleep 0.5; done
  rm -rf "$TEST_TMP"
}

_wait_calls() {
  for _ in $(seq 50); do
    [[ -f "$TEST_TMP/calls" ]] && [[ $(wc -l < "$TEST_TMP/calls") -ge $1 ]] && return 0
    sleep 0.1
  done
  return 1
}

@test "imports the chat, then runs capture with the payload, then close" {
  run bash -c "echo '{\"session_id\":\"s1\"}' | bash '$HOOK'"
  [ "$status" -eq 0 ]
  _wait_calls 3
  run cat "$TEST_TMP/calls"
  [ "${lines[0]}" = 'analytics import-session {"session_id":"s1"}' ]
  [ "${lines[1]}" = 'memory capture {"session_id":"s1"}' ]
  [[ "${lines[2]}" == "memory close"* ]]
}

# Claude Code gives SessionEnd hooks 1.5 s and the summary takes 15-20 s, so the
# hook must return at once and leave the work running.
@test "returns before the summary finishes" {
  export MOCK_SLEEP=3
  start=$(date +%s)
  run bash -c "echo '{}' | bash '$HOOK'"
  [ "$status" -eq 0 ]
  [ $(( $(date +%s) - start )) -lt 2 ]
  [ ! -f "$TEST_TMP/calls" ]
}

@test "leaves no payload file behind" {
  export TMPDIR="$TEST_TMP/tmp"
  mkdir -p "$TMPDIR"
  run bash -c "echo '{}' | bash '$HOOK'"
  _wait_calls 5
  sleep 0.2
  [ -z "$(ls "$TMPDIR")" ]
}

@test "writes the summary of the dashboard and then the owed handoff, with the same payload" {
  run bash -c "echo '{\"session_id\":\"s1\"}' | bash '$HOOK'"
  _wait_calls 2
  for _ in $(seq 50); do [[ -s "$WW/logs/handoff.log" || $(wc -l < "$TEST_TMP/calls") -ge 5 ]] && break; sleep 0.1; done
  run cat "$TEST_TMP/calls"
  [ "${lines[3]}" = 'analytics summarize-session {"session_id":"s1"}' ]
  [ "${lines[4]}" = 'handoff auto {"session_id":"s1"}' ]
}

# macOS has no setsid command (DSGN-I, QUES-A): with coworker's python present
# the work starts through ww.detach, in a session of its own.
@test "starts the work through coworker's python, in a session of its own, without the setsid command" {
  src="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)/src"
  mkdir -p "$WW/bin"
  printf '#!/bin/sh\nPYTHONPATH="%s" exec python3 "$@"\n' "$src" > "$WW/bin/python"
  chmod +x "$WW/bin/python"
  printf '#!/bin/sh\ntouch "%s/setsid-used"\nexit 1\n' "$TEST_TMP" > "$TEST_TMP/bin/setsid"
  chmod +x "$TEST_TMP/bin/setsid"
  cat > "$TEST_TMP/bin/coworker" <<MOCK
#!/usr/bin/env bash
cat >/dev/null
echo "\$1 \$(python3 -c 'import os; print(os.getsid(0))')" >> "$TEST_TMP/calls"
MOCK
  run bash -c "echo '{\"session_id\":\"s1\"}' | bash '$HOOK'"
  [ "$status" -eq 0 ]
  _wait_calls 5
  [ ! -e "$TEST_TMP/setsid-used" ]
  own=$(python3 -c 'import os; print(os.getsid(0))')  # not ps: its session field differs on BSD
  run cut -d' ' -f2 "$TEST_TMP/calls"
  [ -n "${lines[0]}" ]
  [ "${lines[0]}" != "$own" ]
}

# Model jobs that wait because Haiku failed and cloud_llm is off (install-and-uninstall DSGN-D): redone
# last, because a training run can leave hundreds, and the session that ended waited for them.
@test "retries the waiting model jobs after this session's own work, and only when some wait" {
  mkdir -p "$WW/llm-queue"
  echo '{}' > "$WW/llm-queue/summary-s0.json"
  sleep 0.05
  run bash -c "echo '{\"session_id\":\"s1\"}' | bash '$HOOK'"
  [ "$status" -eq 0 ]
  _wait_calls 6
  run cat "$TEST_TMP/calls"
  [ "${lines[0]}" = 'analytics import-session {"session_id":"s1"}' ]
  [ "${lines[4]}" = 'handoff auto {"session_id":"s1"}' ]
  [[ "${lines[5]}" == "llm-queue retry"* ]]
}

@test "a job this session queues itself waits for a later session event" {
  cat > "$TEST_TMP/bin/coworker" <<MOCK
#!/usr/bin/env bash
cat >/dev/null
echo "\$*" >> "$TEST_TMP/calls"
[ "\$1 \$2" != "memory capture" ] || { mkdir -p "$WW/llm-queue"; echo '{}' > "$WW/llm-queue/capture-s1.json"; }
MOCK
  run bash -c "echo '{\"session_id\":\"s1\"}' | bash '$HOOK'"
  _wait_calls 5
  sleep 0.5
  [ -e "$WW/llm-queue/capture-s1.json" ]
  ! grep -q "llm-queue" "$TEST_TMP/calls"
}
