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

# TST-DA: Claude Code would have the text twice.
@test "a text that Claude Code loads by itself is not handed over again" {
  echo OWNWORD | tee "$PROJ/CLAUDE.local.md" > "$PROJ/AGENTS.local.md"  # the same text under both names
  _hand own "$PROJ"
  [ -z "$output" ]
  rm "$PROJ/CLAUDE.local.md" && ln -s AGENTS.local.md "$PROJ/CLAUDE.local.md"  # one leads to the other
  _hand own "$PROJ"
  [ -z "$output" ]
  rm "$PROJ/CLAUDE.local.md" && printf 'more\n@AGENTS.local.md\n' > "$PROJ/CLAUDE.local.md"
  _hand own "$PROJ"
  [ -z "$output" ]
  _hand own "$PROJ/src"  # from a subfolder the import is not followed
  [[ "$(_text)" == *OWNWORD* ]]
  rm "$PROJ/CLAUDE.local.md"
  printf '# Rules\n@AGENTS.local.md\n' > "$PROJ/AGENTS.md"
  _hand own "$PROJ"
  [ -z "$output" ]
}

@test "a private file that takes in the old one does not send the agent to read it again" {
  echo OLDWORD > "$PROJ/CLAUDE.local.md"
  printf 'OWNWORD\n@CLAUDE.local.md\n' > "$PROJ/AGENTS.local.md"
  _hand own "$PROJ"
  [[ "$(_text)" == *OWNWORD* && "$(_text)" != *"read it there"* ]]
}

@test "one file under two folders' names is told once" {
  echo OWNWORD > "$BOX/AGENTS.local.md"
  ln -s ../AGENTS.local.md "$PROJ/AGENTS.local.md"
  _hand own "$PROJ"
  [[ "$(_text)" == *OWNWORD* ]]
  _hand above "$PROJ"
  [ -z "$output" ]
}

# TST-DB: Claude Code counts two for an emoji.
@test "the limit holds with emoji and with files in many folders" {
  _size() { python3 -c "import sys,json; print(len(json.load(sys.stdin)['hookSpecificOutput']['additionalContext'].encode('utf-16-le')) // 2)" <<< "$output"; }
  python3 -c "print('😀😀😀 a line\n' * 850)" > "$PROJ/AGENTS.local.md"
  _hand own "$PROJ"
  [ "$(_size)" -le 9500 ] && [ "$(_size)" -gt 9000 ]
  [[ "$(_text)" == *"characters are missing; read the rest in the file"* ]]
  at="$PROJ"
  for n in $(seq 25); do at="$at/folder-with-a-longer-name-$n"; mkdir "$at"; _long 3000 "level$n" > "$at/AGENTS.local.md"; done
  _hand above "$at"
  [ "$(_size)" -le 9500 ]
  [[ "$(_text)" == *"level25 line 0"*"There was no room for the private files $PROJ/"*"and more in the folders above"* ]]
}

# TST-DC: a repository of another user, which git refuses to look into.
@test "when git gives no answer the file is written down as not handed over" {
  echo OWNWORD > "$PROJ/AGENTS.local.md"
  mkdir "$TEST_TMP/bin"
  printf '#!/bin/sh\necho "fatal: detected dubious ownership in repository" >&2; exit 128\n' > "$TEST_TMP/bin/git"
  chmod +x "$TEST_TMP/bin/git"
  PATH="$TEST_TMP/bin:$PATH" _hand own "$PROJ"
  [ -z "$output" ]
  [ "$(cat "$WW/analytics/sessions/s1/private-own")" = "?$PROJ/AGENTS.local.md" ]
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

# ── the third text: a company project (walter-worker DSGN-U, TST-CK, TST-CM) ──

# The checkout as a catalog project of the kind $1, with a CLAUDE.md of the team and the user's own AGENTS.md.
_company() {
  printf 'projects:\n- name: demo\n  local_path: %s\n%s' "$PROJ" "${1:+  kind: $1
}" > "$WW/project.yaml"
  printf '# Team\nCLAUDEWORD\n' > "$PROJ/CLAUDE.md"
  printf 'AGENTSWORD\nRead CLAUDE.md and AGENTS.local.md in this folder too, when they are there.\n' > "$PROJ/AGENTS.md"
}

_lines() { printf 'Read AGENTS.md and AGENTS.local.md in this folder too, when they are there.\n@AGENTS.md\n' >> "$PROJ/CLAUDE.md"; }

@test "without a kind there is no third text" {
  for kind in "" personal work; do
    _company "$kind"
    _hand shared "$PROJ"
    [ -z "$output" ]
    _hand shared "$PROJ" '"hook_event_name":"SubagentStart","turn_id":"t1"'
    [ -z "$output" ]
  done
  _company company
  _hand shared "$PROJ"
  [[ "$(_text)" == *AGENTSWORD* ]]
  [ "$(cat "$WW/analytics/sessions/s1/private-shared")" = "$PROJ/AGENTS.md" ]
}

@test "Claude Code gets AGENTS.md where it does not load it, and Codex gets CLAUDE.md" {
  _company company
  _hand shared "$PROJ"
  text="$(_text)"
  # the user's own AGENTS.md, which git does not track, holds their private text too (ARD-AL)
  [[ "$(head -1 <<< "$text")" == "What the user wrote in $PROJ/AGENTS.md, their own file beside the project's CLAUDE.md, which Claude Code does not load here by itself."* ]]
  [ "$(grep -c AGENTSWORD <<< "$text")" = 1 ] && [[ "$text" != *CLAUDEWORD* && "$text" == *"[end of $PROJ/AGENTS.md]" ]]
  _lines
  _hand shared "$PROJ"
  [ -z "$output" ]
  _hand shared "$PROJ/src/deep"  # from a subfolder Claude Code does not follow the line
  [[ "$(_text)" == *AGENTSWORD* ]]
  _hand shared "$PROJ/src" '"hook_event_name":"SubagentStart","agent_type":"general-purpose"'
  [[ "$(_text)" == *AGENTSWORD* ]]
  mkdir -p "$HOME/.claude"
  echo '{"pluginConfigs": {"cc-plugin-agents-md@builtin": {"options": {"instructionFiles": "claude-md-and-agents-md"}}}}' > "$HOME/.claude/settings.json"
  _hand shared "$PROJ/src/deep"
  [ -z "$output" ]
  # A helper of Codex, with the lines and without them; at its start on-session-start.sh gives Codex the text.
  _hand shared "$PROJ/src" '"hook_event_name":"SubagentStart","turn_id":"t1"'
  [[ "$(_text)" == *CLAUDEWORD* && "$(_text)" != *AGENTSWORD* && "$(_text)" != *"takes in"* ]]
  _hand shared "$PROJ" '"transcript_path":"/x/rollout-1.jsonl"'
  [ -z "$output" ]
  rm "$PROJ/AGENTS.md"
  _hand shared "$PROJ" '"hook_event_name":"SubagentStart","turn_id":"t1"'
  [ -z "$output" ]
}

@test "the third text is cut and says where the rest is" {
  _company company
  _long 12000 agents > "$PROJ/AGENTS.md"
  _hand shared "$PROJ"
  text="$(_text)"
  [ "${#text}" -le 9500 ]
  [[ "$text" == *"[cut here: "*" characters are missing; read the rest in the file]"*"[end of $PROJ/AGENTS.md]" ]]
  _long 30000 claude > "$PROJ/CLAUDE.md"
  _hand shared "$PROJ" '"hook_event_name":"SubagentStart","turn_id":"t1"'
  text="$(_text)"
  [ "${#text}" -le 9500 ] && [[ "$text" == *"characters are missing"*"[end of $PROJ/CLAUDE.md]" ]]
}

@test "a link from one shared file to the other gives no third text" {
  _company company
  rm "$PROJ/AGENTS.md" && ln -s CLAUDE.md "$PROJ/AGENTS.md"
  _hand shared "$PROJ"
  [ -z "$output" ]
  _hand shared "$PROJ" '"hook_event_name":"SubagentStart","turn_id":"t1"'
  [ -z "$output" ]
}

@test "the plugin of OpenCode is told which file to add to its instructions" {
  _config() { run bash -c 'printf "{\"agent\":\"opencode\",\"hook_event_name\":\"Config\",\"cwd\":\"%s\"}" "$1" | bash "$0"' "$HOOK" "$1"; }
  _company company
  _config "$PROJ/src"
  [ "$status" -eq 0 ] && [ "$output" = "{\"instructions\": [\"$PROJ/CLAUDE.md\"]}" ]
  _company personal
  _config "$PROJ"
  [ "$output" = '{"instructions": []}' ]
}
