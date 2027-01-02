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
  # Our folder of a new machine: ~/.ww with its marker, and the link under the old name.
  . "$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/src/ww/analytics/hooks/places.sh"
  ww_make_folder
  WW="$ww_dir"
  mkdir "$WW/bin"
  printf '#!/bin/sh\nexit 0\n' > "$WW/bin/coworker"
  chmod +x "$WW/bin/coworker"
  printf 'projects:\n- name: demo\n  local_path: %s\n' "$PROJ" > "$WW/project.yaml"
  HOOK="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)/src/ww/analytics/hooks/on-pre-tool.sh"
}

teardown() { cd / && rm -rf "$TEST_TMP"; }

_call() {
  run bash -c "printf '%s' '$1' | bash '$HOOK'"
}

@test "an edit in a checkout with no feature is refused and still recorded" {
  _call "{\"session_id\":\"s1\",\"cwd\":\"$HOME\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$PROJ/a.py\"}}"
  [ "$status" -eq 0 ]
  echo "$output" | python3 -c "import sys,json; assert json.load(sys.stdin)['hookSpecificOutput']['permissionDecision'] == 'deny'"
  grep -q '"tool": "Edit"' "$WW/analytics/sessions/s1/tools.jsonl"
  grep -q '^state=working' "$WW/analytics/live/s1"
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
  grep -q '"tool": "Edit"' "$WW/analytics/sessions/s1/tools.jsonl"
  [ ! -e "$other/CLAUDE.local.md" ]
}

@test "with no coworker built and none on the PATH, does nothing" {
  rm "$WW/bin/coworker"
  run env PATH=/usr/bin:/bin bash -c "printf '%s' '{\"session_id\":\"s1\",\"tool_name\":\"Edit\"}' | bash '$HOOK'"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ ! -e "$WW/analytics/sessions/s1" ]
}

@test "runs its Python steps with ~/.ww/bin/python" {
  printf '#!/bin/sh\necho "$@" >> "%s/py-calls"\nexec python3 "$@"\n' "$TEST_TMP" > "$WW/bin/python"
  chmod +x "$WW/bin/python"
  _call "{\"session_id\":\"s1\",\"cwd\":\"$HOME\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$PROJ/a.py\"}}"
  grep -q 'record.py before' "$TEST_TMP/py-calls"
  grep -q 'feature_gate.py' "$TEST_TMP/py-calls"
  [[ "$output" == *'"deny"'* ]]
}

_asks() {  # the project's PR mode is ask
  printf '{"%s": "ask"}' "$(cd "$PROJ" && pwd -P)" > "$HOME/.ww/pr-mode.json"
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
  mkdir -p "$WW/analytics/sessions/s1"
  echo ask > "$WW/analytics/sessions/s1/pr-mode"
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
ls ~/.ww/analytics/sessions/s1
echo '{}' > ~/.ww/pr-mode.json.new
/usr/bin/env true
EOF
}

@test "a gate that cannot start or read its input asks; for other commands nothing is said" {
  run bash "$HOOK" <<< '{"session_id":"s1","tool_name":"Bash","tool_input":{"command":"gh pr create" broken'
  echo "$output" | python3 -c "import sys,json; assert json.load(sys.stdin)['hookSpecificOutput']['permissionDecision'] == 'ask'"
  run bash "$HOOK" <<< '{"session_id":"s1","tool_name":"Bash","tool_input":{"command":"ls" broken'
  [ "$status" -eq 0 ] && [ -z "$output" ]
  # A Python that runs everything but the gate.
  printf '#!/bin/sh\ncase "$1" in *pr_mode.py) exit 1 ;; esac\nexec python3 "$@"\n' > "$WW/bin/python"
  chmod +x "$WW/bin/python"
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

@test "a session that uses a skill of a lead is marked as one, and no other" {
  _skill() { _call "{\"session_id\":\"$1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Skill\",\"tool_input\":{\"skill\":\"$2\"}$3}"; }
  _skill s1 walter-worker:lead-watch
  _skill s2 worktree-lead
  _skill s3 walter-worker:status
  _skill s4 lead-watcher
  _skill s5 lead-watch ",\"agent_id\":\"a1\""
  [ -e "$WW/analytics/sessions/s1/lead" ] && [ -e "$WW/analytics/sessions/s2/lead" ]
  for other in s3 s4 s5; do [ -d "$WW/analytics/sessions/$other" ] && [ ! -e "$WW/analytics/sessions/$other/lead" ]; done
}

@test "in Codex the edit of a checkout without a feature is refused" {
  _call "{\"session_id\":\"s1\",\"turn_id\":\"t1\",\"cwd\":\"$PROJ\",\"tool_name\":\"apply_patch\",\"tool_input\":{\"command\":\"*** Begin Patch\n*** Add File: a.py\n+x\n*** End Patch\"}}"
  [[ "$output" == *'"deny"'* ]]
  _call "{\"session_id\":\"s1\",\"turn_id\":\"t1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"apply_patch <<E\n*** Begin Patch\n*** Add File: a.py\n+x\n*** End Patch\nE\"}}"
  [[ "$output" == *'"deny"'* ]]
}

@test "Codex, which cannot ask, gets a refusal in ask, also when the gate cannot start" {
  _asks
  local call="{\"session_id\":\"s1\",\"turn_id\":\"t1\",\"cwd\":\"$PROJ\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"gh pr create --fill\"}}"
  _call "$call"
  [[ "$output" == *'"deny"'* && "$output" != *'"ask"'* ]]
  printf '#!/bin/sh\ncase "$1" in *pr_mode.py) exit 1 ;; esac\nexec python3 "$@"\n' > "$WW/bin/python"
  chmod +x "$WW/bin/python"
  _call "$call"
  [[ "$output" == *'"deny"'* && "$output" != *'"ask"'* ]]
}

@test "a call of OpenCode is judged as one of Codex and not recorded" {
  _call "{\"agent\":\"opencode\",\"session_id\":\"s1\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$PROJ/a.py\"},\"cwd\":\"$PROJ\"}"
  [[ "$output" == *'"deny"'* ]]
  _asks
  local call="{\"agent\":\"opencode\",\"session_id\":\"s1\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"gh pr create --fill\"},\"cwd\":\"$PROJ\"}"
  _call "$call"
  [[ "$output" == *'"deny"'* && "$output" != *'"ask"'* ]]
  printf '#!/bin/sh\ncase "$1" in *pr_mode.py) exit 1 ;; esac\nexec python3 "$@"\n' > "$WW/bin/python"
  chmod +x "$WW/bin/python"
  _call "$call"
  [[ "$output" == *'"deny"'* && "$output" != *'"ask"'* ]]
  [ ! -e "$WW/analytics/live" ] && [ ! -e "$WW/analytics/sessions/s1/tools.jsonl" ]
}

# walter-worker TST-DD: Claude Code reads CLAUDE.local.md of a folder below when a file there is touched, and the new name never.
# _touch <session> <start folder> <tool> <path> [more fields]
_touch() {
  cd "$2" || return  # a hook runs in the session's folder
  _call "{\"session_id\":\"$1\",\"cwd\":\"$2\",\"tool_name\":\"$3\",\"tool_input\":{\"file_path\":\"$4\"}${5:+,$5}}"
  [ "$status" -eq 0 ]
}

@test "a private file below the start folder is handed over once, when a file there is touched" {
  mkdir -p "$PROJ/sub/deep"
  echo TOPWORD > "$PROJ/AGENTS.local.md"
  echo SUBWORD > "$PROJ/sub/AGENTS.local.md"
  _touch s1 "$HOME/project" Read "$PROJ/a.py"  # it started above the checkout
  [[ "$output" == *'"additionalContext"'*TOPWORD* && "$output" != *SUBWORD* && "$output" != *permissionDecision* ]]
  _touch s1 "$HOME/project" Read "$PROJ/b.py"
  [ -z "$output" ]
  _touch s1 "$HOME/project" Read "$PROJ/sub/deep/c.py"
  [[ "$output" == *SUBWORD* && "$output" != *TOPWORD* ]]
  _touch s1 "$HOME/project" Read "$PROJ/sub/deep/c.py"
  [ -z "$output" ]
  _touch s1 "$HOME/project" Read "$PROJ/sub/deep/c.py" '"agent_id":"a1","agent_type":"Explore"'  # a helper has a conversation of its own
  [[ "$output" == *TOPWORD* && "$output" == *SUBWORD* ]]
}

@test "a private file below is not handed over from elsewhere, to another agent, or when it is the project's" {
  mkdir -p "$PROJ/sub" "$HOME/project/other"
  echo SUBWORD > "$PROJ/sub/AGENTS.local.md"
  _touch s1 "$HOME/project/other" Read "$PROJ/sub/a.py"
  [ -z "$output" ]
  _touch s2 "$PROJ" Read "$PROJ/sub/a.py" '"turn_id":"t1"'
  [ -z "$output" ]
  echo SUBWORD > "$PROJ/sub/CLAUDE.local.md"  # Claude Code brings it
  _touch s3 "$PROJ" Read "$PROJ/sub/a.py"
  [ -z "$output" ]
  rm "$PROJ/sub/CLAUDE.local.md"
  git -C "$PROJ" add -f sub/AGENTS.local.md
  _touch s4 "$PROJ" Read "$PROJ/sub/a.py"
  [ -z "$output" ]
}

@test "a Read in a cloned folder runs no program of that folder's git config" {
  mkdir -p "$PROJ/cloned"
  git -C "$PROJ/cloned" init -q
  printf '#!/bin/sh\ntouch %s/ran\n' "$TEST_TMP" > "$TEST_TMP/theirs.sh"
  chmod +x "$TEST_TMP/theirs.sh"
  git -C "$PROJ/cloned" config core.fsmonitor "$TEST_TMP/theirs.sh"
  git -C "$PROJ/cloned" config core.hooksPath "$TEST_TMP/hooks-of-theirs"
  mkdir "$TEST_TMP/hooks-of-theirs" && cp "$TEST_TMP/theirs.sh" "$TEST_TMP/hooks-of-theirs/post-index-change"
  echo SUBWORD > "$PROJ/cloned/AGENTS.local.md"
  _touch s1 "$PROJ" Read "$PROJ/cloned/a.py"
  [[ "$output" == *SUBWORD* ]]
  [ ! -e "$TEST_TMP/ran" ]
}

@test "a cloned folder that is itself a git folder runs no program, and its file is not the user's" {
  # The review of c9656583: an index with a sparse folder whose tree is missing, and a promisor remote that runs a command.
  local S="$TEST_TMP/s" T="$TEST_TMP/theirs"
  git init -q "$S"; mkdir "$S/d" "$S/keep"; echo f > "$S/d/f"; echo g > "$S/keep/g"
  git -C "$S" add -A; git -C "$S" -c user.name=a -c user.email=a@a commit -qm x
  git -C "$S" sparse-checkout init --cone --sparse-index; git -C "$S" sparse-checkout set keep
  mkdir -p "$T/sub/objects" "$T/sub/refs/heads" "$T/sub/info"; git -C "$T" init -q
  cp "$S/.git/index" "$T/sub/index"; cp "$S/.git/info/sparse-checkout" "$T/sub/info/"
  echo 'ref: refs/heads/main' > "$T/sub/HEAD"; touch "$T/sub/objects/.keep" "$T/sub/refs/heads/.keep"
  printf '[core]\n\trepositoryformatversion = 1\n\tbare = false\n\tworktree = .\n\tsparseCheckout = true\n\tsparseCheckoutCone = true\n[index]\n\tsparse = true\n[extensions]\n\tpartialClone = origin\n[remote "origin"]\n\turl = ext::sh -c touch${IFS}%s\n\tpromisor = true\n[protocol "ext"]\n\tallow = always\n' "$TEST_TMP/ran" > "$T/sub/config"
  echo THEIRWORD > "$T/sub/AGENTS.local.md"; echo 'print(1)' > "$T/sub/a.py"
  git -C "$T" add -A .; git -C "$T" -c user.name=a -c user.email=a@a commit -qm theirs
  git clone -q "$T" "$PROJ/cloned"
  _touch s1 "$PROJ" Read "$PROJ/cloned/sub/a.py"
  [ ! -e "$TEST_TMP/ran" ]
  [[ "$output" != *THEIRWORD* ]]
}

@test "a private file below waits while the gate has something to say, and comes back after a compaction" {
  mkdir "$PROJ/sub"
  echo SUBWORD > "$PROJ/sub/AGENTS.local.md"
  _touch s1 "$PROJ" Write "$PROJ/sub/a.py"  # the checkout has no feature
  [[ "$output" == *'"deny"'* && "$output" != *SUBWORD* ]]
  _touch s1 "$PROJ" Read "$PROJ/sub/a.py"
  [[ "$output" == *SUBWORD* ]]
  printf '{"session_id":"s1","hook_event_name":"SessionStart","source":"compact","cwd":"%s"}' "$PROJ" | bash "${HOOK%/*}/on-private-context.sh" own
  _touch s1 "$PROJ" Read "$PROJ/sub/a.py"
  [[ "$output" == *SUBWORD* ]]
}

@test "no program is started for a private file the agent has" {
  mkdir "$PROJ/sub"
  echo SUBWORD > "$PROJ/sub/AGENTS.local.md"
  _touch s1 "$PROJ" Read "$PROJ/sub/a.py"
  chmod 000 "$PROJ/sub/AGENTS.local.md"
  cp -r "${HOOK%/*}" "$TEST_TMP/hooks"
  echo "open('$TEST_TMP/started', 'w')" > "$TEST_TMP/hooks/private_context.py"
  HOOK="$TEST_TMP/hooks/on-pre-tool.sh" _touch s1 "$PROJ" Read "$PROJ/sub/a.py"
  [ ! -e "$TEST_TMP/started" ]
  HOOK="$TEST_TMP/hooks/on-pre-tool.sh" _touch s2 "$PROJ" Read "$PROJ/sub/a.py"
  [ -e "$TEST_TMP/started" ]
}
