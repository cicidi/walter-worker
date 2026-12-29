#!/usr/bin/env bats

# on-private-context.sh — hands the user's private files to an agent that does not read them by itself
# (walter-worker DSGN-R, TST-AO to TST-AT). $1 of the script is the part: own or above.

setup() {
  TEST_TMP="$(cd "$(mktemp -d)" && pwd -P)"
  export HOME="$TEST_TMP/home"
  export GIT_CONFIG_GLOBAL=/dev/null
  BOX="$HOME/project/box"
  PROJ="$BOX/demo"
  mkdir -p "$PROJ/src/deep"
  git -C "$PROJ" init -q
  printf 'AGENTS.local.md\nCLAUDE.local.md\n.claude/\n' > "$PROJ/.git/info/exclude"
  ROOT="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"
  . "$ROOT/src/ww/analytics/hooks/places.sh"
  ww_make_folder
  WW="$ww_dir"
  HOOK="$ROOT/src/ww/analytics/hooks/on-private-context.sh"
}

teardown() { rm -rf "$TEST_TMP"; }

# _hand <part> <folder> [more fields of the event, which count after the ones here]
_hand() {
  run bash -c 'cd "$2" && printf "{\"session_id\":\"s1\",\"hook_event_name\":\"SessionStart\",\"source\":\"startup\",\"cwd\":\"%s\"%s}" "$2" "$3" | bash "$0" "$1"' "$HOOK" "$1" "$2" "${3:+,$3}"
  [ "$status" -eq 0 ]
}

_text() { python3 -c "import sys,json; print(json.load(sys.stdin)['hookSpecificOutput']['additionalContext'])" <<< "$output"; }

# A text of so many characters whose lines have numbers.
_long() { python3 -c "import sys; n=int(sys.argv[1]); print(''.join(f'{sys.argv[2]} line {i}\n' for i in range(n))[:n - 1])" "$1" "$2"; }

@test "the first text is the checkout's file, also from a subfolder" {
  echo OWNWORD > "$PROJ/AGENTS.local.md"
  for at in "$PROJ" "$PROJ/src/deep"; do
    _hand own "$at"
    [ "$(grep -c OWNWORD <<< "$(_text)")" = 1 ]
  done
  rm "$PROJ/AGENTS.local.md"
  _hand own "$PROJ"
  [ -z "$output" ]
}

@test "the first text says whose rules these are and where it ends" {
  echo OWNWORD > "$PROJ/AGENTS.local.md"
  _hand own "$PROJ"
  first="$(_text | head -1)"
  [[ "$first" == *"the user wrote for this project in $PROJ/AGENTS.local.md."* ]]
  [[ "$first" == *"They expect you to follow them"*"Where another private file says something else, this one counts."* ]]
  [ "$(_text | tail -1)" = "[end of $PROJ/AGENTS.local.md]" ]
}

@test "a tracked file and another user's file are not handed over" {
  echo OWNWORD > "$PROJ/AGENTS.local.md"
  git -C "$PROJ" add -f AGENTS.local.md
  _hand own "$PROJ"
  [ -z "$output" ]
  [ "$(stat -c %u /etc/hostname 2>/dev/null || stat -f %u /etc/hosts)" != "$(id -u)" ] || skip "this user owns the system's files"
  git -C "$PROJ" rm -q --cached AGENTS.local.md
  ln -sf /etc/hosts "$PROJ/AGENTS.local.md"
  _hand own "$PROJ"
  [ -z "$output" ]
}

@test "the second text holds every other private file up to the home folder" {
  git -C "$PROJ" -c user.name=t -c user.email=t@t commit -q --allow-empty -m x
  tree="$PROJ/.claude/worktrees/fix"
  git -C "$PROJ" worktree add -q "$tree"
  mkdir "$tree/sub"
  echo OWNWORD > "$tree/AGENTS.local.md"
  echo SUBWORD > "$tree/sub/AGENTS.local.md"
  echo MAINWORD > "$PROJ/AGENTS.local.md"
  echo BOXWORD > "$BOX/AGENTS.local.md"
  echo HOMEWORD > "$HOME/AGENTS.local.md"
  echo OUTSIDE > "$TEST_TMP/AGENTS.local.md"
  _hand above "$tree/sub"
  text="$(_text)"
  [[ "$text" == *"$tree/sub/AGENTS.local.md, which counts for this subfolder."*SUBWORD*"$PROJ/AGENTS.local.md"*MAINWORD*"$BOX/AGENTS.local.md"*BOXWORD*"$HOME/AGENTS.local.md"*HOMEWORD* ]]
  [[ "$text" != *OWNWORD* && "$text" != *OUTSIDE* ]]
  rm "$tree/sub/AGENTS.local.md" "$PROJ/AGENTS.local.md" "$BOX/AGENTS.local.md" "$HOME/AGENTS.local.md"
  _hand above "$tree/sub"
  [ -z "$output" ]
}

@test "the second text says that a feature above belongs to other work" {
  echo BOXWORD > "$BOX/AGENTS.local.md"
  _hand above "$PROJ"
  [[ "$(_text | head -1)" == *"The private file of the checkout counts before them, and a feature named here belongs to other work"* ]]
}

@test "a long text is cut and says what is missing and where" {
  _long 12000 own > "$PROJ/AGENTS.local.md"
  _hand own "$PROJ"
  text="$(_text)"
  [ "${#text}" -le 9500 ]
  [[ "$text" == *"[cut here: "*" characters are missing; read the rest in the file]"*"[end of $PROJ/AGENTS.local.md]" ]]
  missing="$(sed -n 's/.*\[cut here: \([0-9]*\) characters.*/\1/p' <<< "$text")"
  [ "$missing" -gt 2400 ]
}

@test "the nearest file above comes first when the room is short" {
  _long 6000 near > "$BOX/AGENTS.local.md"
  _long 6000 mid > "$HOME/project/AGENTS.local.md"
  _long 6000 far > "$HOME/AGENTS.local.md"
  _hand above "$PROJ"
  text="$(_text)"
  [ "${#text}" -le 9500 ]
  [[ "$text" == *"$(tail -1 "$BOX/AGENTS.local.md")"* ]]
  [ "$(grep -c "characters are missing" <<< "$text")" = 2 ]
  [[ "$text" == *"mid line 0"*"far line 0"* ]]
}

@test "a line that takes in a file is named" {
  echo more > "$PROJ/notes.md"
  printf 'OWNWORD\n@notes.md\n@none.md\n' > "$PROJ/AGENTS.local.md"
  _hand own "$PROJ"
  [[ "$(_text)" == *"[$PROJ/AGENTS.local.md takes in $PROJ/notes.md. That text is not here; read it there.]"* ]]
}

@test "two runs in the same state give the same bytes" {
  echo OWNWORD > "$PROJ/AGENTS.local.md"
  echo BOXWORD > "$BOX/AGENTS.local.md"
  for part in own above; do
    _hand "$part" "$PROJ"
    first="$output"
    _hand "$part" "$PROJ"
    [ "$output" = "$first" ]
  done
}

@test "every source gets the text" {
  echo OWNWORD > "$PROJ/AGENTS.local.md"
  for source in startup resume clear compact fork; do
    _hand own "$PROJ" "\"source\":\"$source\""
    [[ "$(_text)" == *OWNWORD* ]]
  done
}

@test "a helper gets both texts, unless its type runs without the project's rules" {
  echo OWNWORD > "$PROJ/AGENTS.local.md"
  _hand own "$PROJ" '"hook_event_name":"SubagentStart","agent_type":"general-purpose"'
  [[ "$(_text)" == *OWNWORD* && "$output" == *'"hookEventName": "SubagentStart"'* ]]
  for kind in Explore Plan web-fetch; do
    _hand own "$PROJ" "\"hook_event_name\":\"SubagentStart\",\"agent_type\":\"$kind\""
    [ -z "$output" ]
  done
  [ ! -e "$WW/analytics/sessions/s1/private-own" ]
}

@test "an old file is left to Claude Code" {
  echo OLDWORD > "$PROJ/CLAUDE.local.md"
  _hand own "$PROJ"
  [ -z "$output" ]
  # A helper of Codex reads neither.
  _hand own "$PROJ" '"hook_event_name":"SubagentStart","turn_id":"t1"'
  [[ "$(_text)" == *OLDWORD* ]]
  # At its start on-session-start.sh gives Codex the text.
  _hand own "$PROJ" '"transcript_path":"/x/rollout-1.jsonl"'
  [ -z "$output" ]
}

@test "the same text under both names is told once" {
  echo OWNWORD | tee "$PROJ/CLAUDE.local.md" > "$PROJ/AGENTS.local.md"
  _hand own "$PROJ" '"hook_event_name":"SubagentStart","turn_id":"t1"'
  [ "$(grep -c OWNWORD <<< "$(_text)")" = 1 ]
}

@test "the mark is left also when there is nothing to hand over" {
  _hand above "$PROJ"
  [ -z "$output" ]
  [ -e "$WW/analytics/sessions/s1/private-above" ]
  [ ! -e "$WW/analytics/sessions/s1/private-own" ]
}

@test "a program that fails is told to the user and leaves no mark" {
  mkdir -p "$TEST_TMP/hooks"
  cp "$ROOT/src/ww/analytics/hooks/"{common.sh,places.sh,on-private-context.sh} "$TEST_TMP/hooks/"
  echo 'raise SystemExit(3)' > "$TEST_TMP/hooks/private_context.py"
  HOOK="$TEST_TMP/hooks/on-private-context.sh" _hand own "$PROJ"
  [[ "$output" == *'"systemMessage"'*"were not given to this session"* ]]
  [ ! -e "$WW/analytics/sessions/s1/private-own" ]
}
