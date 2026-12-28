#!/usr/bin/env bats

# on-user-prompt.sh — records the prompt, and carries out /pr-mode without a turn of Claude's.

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  # Our folder of a new machine: ~/.ww with its marker, and the link under the old name.
  . "$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/src/ww/analytics/hooks/places.sh"
  ww_make_folder
  WW="$ww_dir"
  mkdir "$WW/bin"
  printf '#!/bin/sh\nexit 0\n' > "$WW/bin/coworker"
  chmod +x "$WW/bin/coworker"
  HOOK="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)/src/ww/analytics/hooks/on-user-prompt.sh"
}

teardown() { rm -rf "$TEST_TMP"; }

_type() {
  run bash -c "printf '%s' '{\"session_id\":\"s1\",\"cwd\":\"$HOME\",\"prompt\":\"$1\"}' | bash '$HOOK'"
}

@test "/pr-mode is carried out and starts no turn" {
  _type "/pr-mode auto"
  [ "$status" -eq 0 ]
  [[ "$output" == *'"block"'* && "$output" == *'PR mode: auto (session)'* ]]
  [ "$(cat "$WW/analytics/sessions/s1/pr-mode")" = auto ]
  [ ! -e "$WW/analytics/live/s1" ]
}

@test "a prompt that only mentions it is recorded as any other" {
  _type "what does /pr-mode do"
  [ "$status" -eq 0 ] && [ -z "$output" ]
  grep -q '^state=working' "$WW/analytics/live/s1"
}

@test "a session in which the user calls a skill of a lead is marked as one" {
  _type "what does /lead-watch do"
  _type "/lead-watcher"
  [ ! -e "$WW/analytics/sessions/s1/lead" ]
  _type "/walter-worker:lead-watch the issues"
  [ -e "$WW/analytics/sessions/s1/lead" ]
}
