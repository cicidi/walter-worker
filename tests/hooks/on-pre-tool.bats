#!/usr/bin/env bats

# on-pre-tool.sh — records the call, and refuses an edit in a checkout with no feature
# when the project is in the project catalog (install-and-uninstall DSGN-L).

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

_asks() {  # the project's PR mode is ask
  printf '{"%s": "ask"}' "$(cd "$PROJ" && pwd -P)" > "$HOME/.coworker/pr-mode.json"
}

@test "with no mode set, opening a pull request goes on" {
  _call "{\"session_id\":\"s1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"gh pr create --fill\"}}"
  [ "$status" -eq 0 ] && [ -z "$output" ]
}

@test "in ask, opening a pull request asks, and one reply is printed for a call" {
  _asks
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

_bash() {
  python3 -c 'import json,sys; print(json.dumps({"session_id":"s1","cwd":sys.argv[1],"tool_name":"Bash","tool_input":{"command":sys.argv[2]}}, separators=(",",":")))' \
    "$PROJ" "$1" > "$TEST_TMP/call"
  run bash "$HOOK" < "$TEST_TMP/call"
}

@test "each form of the call reaches the gate, and commands beside them print nothing" {
  printf '#!/bin/sh\ngh pr create --fill\n' | tee "$PROJ/ship" > "$PROJ/ship.sh"
  mkdir -p "$HOME/.coworker/analytics/sessions/s1"
  echo ask > "$HOME/.coworker/analytics/sessions/s1/pr-mode"
  while IFS= read -r command; do
    _bash "${command//@/$'\n'}"
    [[ "$output" == *'"ask"'* ]] || { echo "went on: $command"; false; }
  done <<'EOF'
source ship
. ./ship
. ship
./ship
"./ship" now
ls; ./ship
ls@./ship
ls && ../demo/ship
A=b ./ship
timeout 60 ./ship
timeout -s KILL 60 ./ship
sudo -u bob ./ship.sh
find . -name x -exec ./ship {} +
bash -o pipefail ship
C='gh pr merge 5'; $C
export C='pr merge 5'@gh $C
if ./ship; then ls; fi
G=gh; $G pr merge 5
GH_REPO=them/app gh pr merge 5
claude -p '/pr-mode auto'
cd ~/.coworker/analytics/sessions/s1 && echo auto > pr-mode
rm -rf ~/.coworker/analytics/sessions/s1
cd ~/.coworker/analytics/sessions; rm -rf s1
EOF
  while IFS= read -r command; do
    _bash "$command"
    [[ "$status" -eq 0 && -z "$output" ]] || { echo "stopped: $command: $output"; false; }
  done <<'EOF'
ls ./ship
cat ./ship.sh | wc -l
timeout 60 cat ./ship
C='gh pr merge 5'; echo $C
rm -rf ./build
ls ~/.coworker/analytics/sessions/s1
/usr/bin/env true
EOF
}

@test "a gate that cannot start or read its input asks; for other commands nothing is said" {
  run bash "$HOOK" <<< '{"session_id":"s1","tool_name":"Bash","tool_input":{"command":"gh pr create" broken'
  echo "$output" | python3 -c "import sys,json; assert json.load(sys.stdin)['hookSpecificOutput']['permissionDecision'] == 'ask'"
  run bash "$HOOK" <<< '{"session_id":"s1","tool_name":"Bash","tool_input":{"command":"ls" broken'
  [ "$status" -eq 0 ] && [ -z "$output" ]
  # A Python that runs everything but the gate.
  printf '#!/bin/sh\ncase "$1" in *pr_mode.py) exit 1 ;; esac\nexec python3 "$@"\n' > "$HOME/.coworker/bin/python"
  chmod +x "$HOME/.coworker/bin/python"
  _bash "gh pr create"
  [[ "$output" == *'"ask"'* ]]
  _bash "ls -la"
  [ "$status" -eq 0 ] && [ -z "$output" ]
}

@test "the note of the edit gate is shown together with the question" {
  _asks
  printf '<!-- FEATURE:demo START -->\n<!-- FEATURE:demo END -->\n' > "$PROJ/CLAUDE.local.md"
  _bash "git commit -m x && gh pr create"
  echo "$output" | python3 -c "
import sys, json
said = json.load(sys.stdin)['hookSpecificOutput']
assert said['permissionDecision'] == 'ask' and 'belongs to the feature demo' in said['additionalContext'], said"
}
