#!/usr/bin/env bats

# on-session-start.sh — the SessionStart hook: registers the session and checks
# that the session's project folder has its own initiative.

setup() {
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  mkdir -p "$HOME"
  # A parent folder's initiative must not count for a child project.
  printf '<!-- INITIATIVE:parent-initiative START -->\n' > "$HOME/CLAUDE.local.md"
  PROJ="$HOME/project/demo"
  mkdir -p "$PROJ"
  HOOK="$(cd "$(dirname "$BATS_TEST_DIRNAME")/.." && pwd)/src/coworker/analytics/hooks/on-session-start.sh"
}

teardown() {
  rm -rf "$TEST_TMP"
}

_run_hook() {
  run bash -c "printf '{\"session_id\":\"sess1\",\"cwd\":\"%s\",\"source\":\"startup\"}' '$1' | bash '$HOOK'"
}

_context() {
  echo "$output" | python3 -c "import sys,json; print(json.load(sys.stdin)['hookSpecificOutput']['additionalContext'])"
}

@test "registers the session" {
  _run_hook "$PROJ"
  [ "$status" -eq 0 ]
  [ -f "$HOME/.coworker/analytics/sessions/sess1/session.yaml" ]
}

@test "asks for an initiative when the folder has no CLAUDE.local.md" {
  _run_hook "$PROJ"
  ctx="$(_context)"
  [[ "$ctx" == *"Session sess1"* ]]
  [[ "$ctx" == *"has no initiative"* ]]
  [[ "$ctx" == *"coworker feature start <name> -p $PROJ"* ]]
  [[ "$ctx" != *"Initiative: parent-initiative"* ]]
}

@test "asks when CLAUDE.local.md has no marker" {
  echo "# notes" > "$PROJ/CLAUDE.local.md"
  _run_hook "$PROJ"
  [[ "$(_context)" == *"has no initiative"* ]]
}

@test "reports the FEATURE marker" {
  printf '<!-- FEATURE:demo-feature START -->\n' > "$PROJ/CLAUDE.local.md"
  _run_hook "$PROJ"
  [[ "$(_context)" == *"Initiative: demo-feature"* ]]
}

@test "reports the legacy INITIATIVE marker" {
  printf '<!-- INITIATIVE:old-one START -->\n' > "$PROJ/CLAUDE.local.md"
  _run_hook "$PROJ"
  [[ "$(_context)" == *"Initiative: old-one"* ]]
}

@test "reads the git root from a subfolder" {
  git -C "$PROJ" init -q
  printf '<!-- FEATURE:demo-feature START -->\n' > "$PROJ/CLAUDE.local.md"
  mkdir -p "$PROJ/sub/dir"
  _run_hook "$PROJ/sub/dir"
  [[ "$(_context)" == *"Initiative: demo-feature"* ]]
}

@test "says nothing about progress when there is none" {
  printf '<!-- FEATURE:demo-feature START -->\n' > "$PROJ/CLAUDE.local.md"
  _run_hook "$PROJ"
  [[ "$(_context)" != *"Where the last session stopped"* ]]
  [[ "$(_context)" != *"todo.md"* ]]
}

@test "reports the wayfinder map, open tickets and unfinished todo lines" {
  git -C "$PROJ" init -q
  printf '<!-- FEATURE:demo-feature START -->\n' > "$PROJ/CLAUDE.local.md"
  mkdir -p "$PROJ/docs/state/wayfinder-demo"
  printf 'phase: Converge\nfeature: demo-feature\nlast_action: 2026-12-01 - round 3 done\n\n## Destination\n' \
    > "$PROJ/docs/state/wayfinder-demo/map.md"
  issues="$PROJ/docs/features/demo-feature/raw/state/spec-ticket/issues"
  mkdir -p "$issues"
  printf '# [demo-feature] IMPL-A — parse input\n\nParent: _feature\nBlocked by: none\nStatus: done\n' > "$issues/IMPL-A-parse-input.md"
  printf '# [demo-feature] IMPL-B — write output\n\nParent: _feature\nBlocked by: none\n' > "$issues/IMPL-B-write-output.md"
  printf '# Open work\n\n- [x] rename the flag\n- [ ] update the README\n' > "$PROJ/docs/state/todo.md"

  _run_hook "$PROJ"
  ctx="$(_context)"
  [[ "$ctx" == *"Where the last session stopped"* ]]
  [[ "$ctx" == *"feature demo-feature, phase Converge; last action: 2026-12-01 - round 3 done."* ]]
  [[ "$ctx" == *"Tickets: 1 of 2 not done. Next: [demo-feature] IMPL-B — write output."* ]]
  [[ "$ctx" != *"IMPL-A"* ]]
  [[ "$ctx" == *"update the README"* ]]
  [[ "$ctx" != *"rename the flag"* ]]
}

@test "asks a git checkout to keep todo.md current" {
  git -C "$PROJ" init -q
  _run_hook "$PROJ"
  [[ "$(_context)" == *"Keep $PROJ/docs/state/todo.md current"* ]]
}

@test "points a new initiative at its worktree" {
  _run_hook "$PROJ"
  [[ "$(_context)" == *"$PROJ-worktrees/<name>"* ]]
}

@test "says how to search earlier sessions when notes were captured" {
  mkdir -p "$HOME/.coworker/memory"
  : > "$HOME/.coworker/memory/audit.log"
  _run_hook "$PROJ"
  [ "$status" -eq 0 ]
  [[ "$(_context)" == *'coworker memory search "<question>" --project demo --limit 10'* ]]
}

@test "does not mention the notes on a machine that never captured any" {
  _run_hook "$PROJ"
  [ "$status" -eq 0 ]
  [[ "$(_context)" != *"coworker memory search"* ]]
}
