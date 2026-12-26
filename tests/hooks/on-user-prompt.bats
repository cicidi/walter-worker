#!/usr/bin/env bats

# on-user-prompt.sh — records the prompt, and carries out /pr-mode without a turn of Claude's.

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  mkdir -p "$HOME/.coworker/bin"
  printf '#!/bin/sh\nexit 0\n' > "$HOME/.coworker/bin/coworker"
  chmod +x "$HOME/.coworker/bin/coworker"
  HOOK="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)/src/coworker/analytics/hooks/on-user-prompt.sh"
}

teardown() { rm -rf "$TEST_TMP"; }

_type() {
  run bash -c "printf '%s' '{\"session_id\":\"s1\",\"cwd\":\"$HOME\",\"prompt\":\"$1\"}' | bash '$HOOK'"
}

@test "/pr-mode is carried out and starts no turn" {
  _type "/pr-mode auto"
  [ "$status" -eq 0 ]
  [[ "$output" == *'"block"'* && "$output" == *'PR mode: auto (session)'* ]]
  [ "$(cat "$HOME/.coworker/analytics/sessions/s1/pr-mode")" = auto ]
  [ ! -e "$HOME/.coworker/analytics/live/s1" ]
}

@test "a prompt that only mentions it is recorded as any other" {
  _type "what does /pr-mode do"
  [ "$status" -eq 0 ] && [ -z "$output" ]
  grep -q '^state=working' "$HOME/.coworker/analytics/live/s1"
}
