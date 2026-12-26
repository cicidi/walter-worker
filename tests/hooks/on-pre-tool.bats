#!/usr/bin/env bats

# on-pre-tool.sh — records the call, and refuses an edit in a checkout with no feature
# when the project is in the coworker catalog (install-and-uninstall DSGN-L).

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  PROJ="$HOME/project/demo"
  mkdir -p "$PROJ"
  git -C "$PROJ" init -q
  # The hooks do nothing until the plugin has built coworker (DSGN-B).
  mkdir -p "$HOME/.coworker/bin"
  printf '#!/bin/sh\nexit 0\n' > "$HOME/.coworker/bin/coworker"
  chmod +x "$HOME/.coworker/bin/coworker"
  printf 'projects:\n- name: demo\n  local_path: %s\n' "$PROJ" > "$HOME/.coworker/project.yaml"
  HOOK="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)/src/coworker/analytics/hooks/on-pre-tool.sh"
}

teardown() { rm -rf "$TEST_TMP"; }

_call() {
  run bash -c "printf '%s' '$1' | bash '$HOOK'"
}

@test "an edit in a checkout with no feature is refused and still recorded" {
  _call "{\"session_id\":\"s1\",\"cwd\":\"$HOME\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$PROJ/a.py\"}}"
  [ "$status" -eq 0 ]
  echo "$output" | python3 -c "import sys,json; assert json.load(sys.stdin)['hookSpecificOutput']['permissionDecision'] == 'deny'"
  grep -q '"tool": "Edit"' "$HOME/.coworker/analytics/sessions/s1/tools.jsonl"
  grep -q '^state=working' "$HOME/.coworker/analytics/live/s1"
}

@test "a commit there is refused" {
  _call "{\"session_id\":\"s1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"git commit -m x\"}}"
  [[ "$output" == *'"deny"'* ]]
}

@test "reading, and a command that does not commit, print nothing" {
  _call "{\"session_id\":\"s1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Read\",\"tool_input\":{\"file_path\":\"$PROJ/a.py\"}}"
  [ "$status" -eq 0 ] && [ -z "$output" ]
  _call "{\"session_id\":\"s1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"ls\"}}"
  [ "$status" -eq 0 ] && [ -z "$output" ]
}

@test "an edit in a repo outside the catalog prints nothing and is still recorded" {
  other="$HOME/project/theirs"
  mkdir -p "$other" && git -C "$other" init -q
  _call "{\"session_id\":\"s1\",\"cwd\":\"$other\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$other/a.py\"}}"
  [ "$status" -eq 0 ] && [ -z "$output" ]
  grep -q '"tool": "Edit"' "$HOME/.coworker/analytics/sessions/s1/tools.jsonl"
  [ ! -e "$other/CLAUDE.local.md" ]
}

@test "with no coworker built and none on the PATH, does nothing" {
  rm "$HOME/.coworker/bin/coworker"
  run env PATH=/usr/bin:/bin bash -c "printf '%s' '{\"session_id\":\"s1\",\"tool_name\":\"Edit\"}' | bash '$HOOK'"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ ! -e "$HOME/.coworker/analytics/sessions/s1" ]
}

@test "runs its Python steps with ~/.coworker/bin/python" {
  printf '#!/bin/sh\necho "$@" >> "%s/py-calls"\nexec python3 "$@"\n' "$TEST_TMP" > "$HOME/.coworker/bin/python"
  chmod +x "$HOME/.coworker/bin/python"
  _call "{\"session_id\":\"s1\",\"cwd\":\"$HOME\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$PROJ/a.py\"}}"
  grep -q 'record.py before' "$TEST_TMP/py-calls"
  grep -q 'feature_gate.py' "$TEST_TMP/py-calls"
  [[ "$output" == *'"deny"'* ]]
}

@test "opening a pull request asks, and one reply is printed for a call" {
  _call "{\"session_id\":\"s1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"gh pr create --fill\"}}"
  [[ "$output" == *'"ask"'* ]]
  _call "{\"session_id\":\"s1\",\"cwd\":\"$PROJ\",\"tool_name\":\"mcp__github__merge_pull_request\",\"tool_input\":{}}"
  [[ "$output" == *'"ask"'* ]]
  printf 'gh pr create --fill\n' > "$PROJ/ship.sh"
  for run in "bash ship.sh" "./ship.sh"; do
    _call "{\"session_id\":\"s1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"$run\"}}"
    [[ "$output" == *'"ask"'* ]]
  done
  # The checkout has no feature, so the commit is refused; that reply goes before the question.
  _call "{\"session_id\":\"s1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"git commit -m x && gh pr create\"}}"
  [[ "$output" == *'"deny"'* && "$output" != *'"ask"'* ]]
}
