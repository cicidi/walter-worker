#!/usr/bin/env bats

# The plugin's SessionStart hook (hooks/session-start.sh) on a machine where
# coworker is not built. The installer builds only on a fresh session, so a
# resumed, cleared or compacted session has no coworker and every hook does nothing.

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  mkdir -p "$HOME" "$TEST_TMP/bin"
  REPO="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"
  # A copy of the plugin with the real installer: it returns at once unless the
  # session source is startup.
  ROOT="$TEST_TMP/plugin"
  mkdir -p "$ROOT/hooks" "$ROOT/setup" "$ROOT/src/coworker/analytics/hooks"
  cp "$REPO/hooks/session-start.sh" "$ROOT/hooks/"
  cp "$REPO/setup/coworker-installer.sh" "$ROOT/setup/"
  cp "$REPO/src/coworker/places.py" "$ROOT/src/coworker/"
  cp "$REPO"/src/coworker/analytics/hooks/*.* "$ROOT/src/coworker/analytics/hooks/"
  HOOK="$ROOT/hooks/session-start.sh"
}

teardown() {
  rm -rf "$TEST_TMP"
}

_start() {
  printf '{"session_id":"%s","cwd":"%s","source":"%s"}' "$2" "$HOME" "$1" | bash "$HOOK"
}

_message() {
  python3 -c 'import json,sys; print(json.loads(sys.argv[1])["systemMessage"])' "$1"
}

@test "a session that is not fresh says the program is not built" {
  for source in resume clear compact; do
    run _start "$source" "s-$source"
    [ "$status" -eq 0 ]
    run _message "$output"
    [[ "$output" == *"its program is not built on this machine"* ]]
    [[ "$output" == *"new session"* ]]
  done
}

@test "a coworker on the PATH is never called" {
  printf '#!/bin/sh\necho "$*" >> "%s/calls"\n' "$TEST_TMP" > "$TEST_TMP/bin/coworker"
  chmod +x "$TEST_TMP/bin/coworker"
  PATH="$TEST_TMP/bin:$PATH" run _start resume s1
  [ "$status" -eq 0 ]
  [[ "$output" == *"not built"* ]]
  [ ! -f "$TEST_TMP/calls" ]
}
