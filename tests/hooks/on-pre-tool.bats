#!/usr/bin/env bats

# on-pre-tool.sh — records the call, and refuses an edit in a checkout with no feature
# when the project is in the coworker catalog (install-and-uninstall DSGN-L).

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  PROJ="$HOME/project/demo"
  mkdir -p "$PROJ"
  git -C "$PROJ" init -q
  mkdir -p "$HOME/.coworker"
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
