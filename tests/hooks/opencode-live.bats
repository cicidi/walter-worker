#!/usr/bin/env bats

# The card of a session in OpenCode on the Live page (web dashboard DSGN-EH to DSGN-EJ): the state record the plugin
# has written, and the door through which the dashboard answers a permission.
#
# Drives .opencode/coworker-analytics/index.ts under bun (opencode-drive.ts says how) against the real hook scripts.
# on-opencode.sh is called through a small script that keeps each state, so no test depends on when one is read.
# tmux and ps answer as in a pane whose terminal is that of the process, unless a test says otherwise.

setup() {
  command -v bun >/dev/null || skip "bun is not installed"
  TEST_TMP="$(mktemp -d /tmp/ocl.XXXXXX)"  # short: a socket's path has at most 103 bytes on macOS
  export HOME="$TEST_TMP/home"
  PROJ="$HOME/project/demo"
  mkdir -p "$PROJ"
  ROOT="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"
  . "$ROOT/src/ww/analytics/hooks/places.sh"
  ww_make_folder
  WW="$ww_dir"
  LIVE="$WW/analytics/live"
  mkdir "$WW/bin"
  printf '#!/bin/sh\nexit 0\n' > "$WW/bin/ww"
  chmod +x "$WW/bin/ww"
  _switch true
  mkdir -p "$TEST_TMP/copy/.opencode" "$TEST_TMP/copy/src/ww/analytics" "$TEST_TMP/fake"
  cp -r "$ROOT/.opencode/coworker-analytics" "$TEST_TMP/copy/.opencode/"
  cp -r "$ROOT/src/ww/analytics/hooks" "$TEST_TMP/copy/src/ww/analytics/"
  PLUGIN="$TEST_TMP/copy/.opencode/coworker-analytics"
  HOOKS="$TEST_TMP/copy/src/ww/analytics/hooks"
  mv "$HOOKS/on-opencode.sh" "$HOOKS/real.sh"
  cat > "$HOOKS/on-opencode.sh" <<'KEEP'
#!/usr/bin/env bash
raw=$(cat)
if [[ "$raw" == *HANG* ]]; then sleep 300 & echo $! >> "$HOME/hangs"; wait; fi
printf '%s' "$raw" | bash "${0%/*}/real.sh"
sid=$(jq -r .session_id <<< "$raw")
get() { sed -n "s/^$1=//p" "$HOME/.ww/analytics/live/$sid"; }
echo "$sid|$(get state)|$(get tool)|$(get detail)|$(get question)|$(get prompt)|$(get reply)" >> "$HOME/history"
KEEP
  printf '#!/bin/sh\nfor a; do :; done\ncase "$a" in *tty*) echo "/dev/${PANE:-pts/77}" ;; *) echo swarm ;; esac\n' > "$TEST_TMP/fake/tmux"
  printf '#!/bin/sh\ncase "$*" in *"tty="*) echo pts/77 ;; *) exec /bin/ps "$@" ;; esac\n' > "$TEST_TMP/fake/ps"
  chmod +x "$TEST_TMP/fake/tmux" "$TEST_TMP/fake/ps"
  touch "$HOME/history"
  export TMUX=/tmp/none,1,0 TMUX_PANE=%7
}

teardown() { rm -rf "$TEST_TMP"; }

_switch() { printf 'opencode:\n  enabled: %s\n' "$1" > "$WW/coworker.yaml"; }

# The driver ends when nothing of the plugin runs any more.
_drive() {
  run timeout 60 env START="${START-window}" PATH="$TEST_TMP/fake:$PATH" bun "$BATS_TEST_DIRNAME/opencode-drive.ts" "$PLUGIN" "$PROJ" "[$1]"
  echo "$output"; echo "--- history"; cat "$HOME/history"
  [ "$status" = 0 ]
}

_event() { printf '["event",{"event":{"type":"%s","properties":%s}}]' "$1" "$2"; }
_says() { printf '["chat.message",{"sessionID":"%s","agent":"%s"},{"message":{},"parts":[{"type":"text","text":"%s"},{"type":"text","synthetic":true,"text":"not typed"}]}]' "$1" "${3:-build}" "$2"; }
_busy() { _event session.status "{\"sessionID\":\"$1\",\"status\":{\"type\":\"busy\"}}"; }
_prompt() { printf '%s,%s' "$(_says "$1" "$2")" "$(_busy "$1")"; }
_idle() { printf '%s,%s' "$(_event session.status "{\"sessionID\":\"$1\",\"status\":{\"type\":\"idle\"}}")" "$(_event session.idle "{\"sessionID\":\"$1\"}")"; }
_tool() { printf '["tool.execute.before",{"tool":"%s","sessionID":"%s","callID":"%s"},{"args":%s}]' "$1" "$2" "${4:-c9}" "$3"; }
_ask() { printf '["ask","%s","%s","%s","%s"]' "$1" "$2" "$3" "${4:-c1}"; }
_replied() { _event permission.replied "{\"sessionID\":\"$1\",\"requestID\":\"$2\",\"reply\":\"${3:-once}\"}"; }
_states() { cut -d'|' -f1,2 "$HOME/history" | uniq | tr '\n' ' '; }
_get() { sed -n "s/^$2=//p" "$LIVE/$1"; }

@test "a turn goes through working, waiting and idle, and a message alone starts nothing" {
  _drive "$(_says ses_1 "only a note")"
  [ ! -s "$HOME/history" ]
  _drive "$(_prompt ses_1 "fix the\n login"),$(_ask bash ses_1 per_1),$(_replied ses_1 per_1),$(_busy ses_1),[\"say\",\"All done.\"],$(_idle ses_1)"
  run cat "$HOME/history"
  [ "${lines[0]}" = 'ses_1|working||||fix the login|' ]
  [ "${lines[1]}" = 'ses_1|working|bash|what it is for||fix the login|' ]
  [ "${lines[2]}" = 'ses_1|waiting|bash|what it is for||fix the login|' ]
  [ "${lines[3]}" = 'ses_1|working|bash|what it is for||fix the login|' ]
  [ "${lines[4]}" = 'ses_1|idle||||fix the login|All done.' ]
  [ "${#lines[@]}" = 5 ]
  [ "$(_get ses_1 agent) $(_get ses_1 tmux) $(_get ses_1 cwd)" = "opencode swarm $PROJ" ]
  [ -z "$(grep -r "ls -la" "$LIVE")" ]
}

@test "a question of the agent, and a reply that ends with one" {
  _drive "$(_prompt ses_1 hello),$(_ask question ses_1 que_1),$(_event question.replied '{"sessionID":"ses_1","requestID":"que_1","answers":[["Left"]]}'),[\"say\",\"I looked.\\n\\nShall I go on?\"],$(_idle ses_1)"
  grep -q '^ses_1|waiting|question|Which way?' "$HOME/history"
  [ "$(_get ses_1 state) $(_get ses_1 question)" = "idle Shall I go on?" ]
}

@test "a subagent counts in the card of its main session" {
  _drive "$(_prompt ses_1 hello),$(_prompt ses_sub "do it"),$(_ask bash ses_1 per_1),$(_ask subagent ses_sub per_2 c2),$(_tool read ses_sub '{"filePath":"/a"}'),$(_replied ses_1 per_1),$(_idle ses_sub),$(_tool read ses_lost '{"filePath":"/a"}')"
  [ "$(ls "$LIVE")" = ses_1 ]
  # Allowed in the main session, the subagent still asks. When the subagent is at rest, its request is gone too.
  [ "$(cut -d'|' -f2,3 "$HOME/history" | tail -4 | tr '\n' ' ')" = "waiting|bash waiting|bash waiting|bash working|bash " ]
  [ "$(_get ses_1 prompt)" = hello ]
}

@test "the kind of start decides whether there is a card" {
  for kind in "serve" "web" "acp"; do
    START="$kind --port 1" _drive "$(_prompt ses_1 hello)"
    [ "$(_get ses_1 state) $(_get ses_1 tmux)" = "working " ]
    rm "$LIVE/ses_1"
  done
  : > "$HOME/history"
  for kind in "run hello" "--log-level ERROR serve" "models"; do
    START="$kind" _drive "$(_prompt ses_1 hello)"
    [ ! -s "$HOME/history" ]
  done
  # The name of a pane that a terminal program handed on is not that of the window.
  PANE=pts/3 _drive "$(_prompt ses_1 hello)"
  [ "$(_get ses_1 state) $(_get ses_1 tmux)" = "working " ]
}

@test "a session that was left at rest ends, one that waits stays" {
  _drive "$(_prompt ses_1 one),$(_idle ses_1),$(_prompt ses_2 two),$(_ask bash ses_2 per_2),$(_prompt ses_3 three),$(_prompt ses_1 again)"
  [ "$(_states)" = "ses_1|working ses_1|idle ses_1|ended ses_2|working ses_2|waiting ses_3|working ses_1|working " ]
  : > "$HOME/history"
  START=serve _drive "$(_prompt ses_1 one),$(_idle ses_1),$(_prompt ses_2 two)"
  [ "$(_states)" = "ses_1|working ses_1|idle ses_2|working " ]
}

@test "each prompt records the process, and a deleted session ends" {
  _drive "$(_prompt ses_1 one),[\"wait\",300],[\"do\",\"cat $WW/analytics/sessions/ses_1/process; echo \$PPID; LC_ALL=C ps -o lstart= -p \$PPID\"],$(_event session.deleted '{"info":{"id":"ses_1"}}')"
  read -r pid started <<< "$(grep -E '^[0-9]+ ' <<< "$output")"
  grep -qx "$pid" <<< "$output"
  [ "$(grep -c "$started" <<< "$output")" = 2 ]
  [ ! -e "$WW/analytics/sessions/ses_1/session.yaml" ]
  [ "$(_get ses_1 state)" = ended ]
}

@test "OpenCode waits for no state script, and one that hangs is stopped" {
  before=$(date +%s%N)
  FAST=10 _drive "$(_prompt ses_1 HANG),$(_tool read ses_1 '{"filePath":"/first"}'),$(_tool read ses_1 '{"filePath":"/second"}'),$(_tool read ses_2 '{"filePath":"/other"}'),$(_ask bash ses_1 per_1),[\"do\",\"echo here after \$(( (\$(date +%s%N) - $before) / 1000000 )) ms\"]"
  [ "$(sed -n 's/here after \(.*\) ms/\1/p' <<< "$output")" -lt 500 ]  # the limit of the script, ten times as fast
  [ "$(cut -d'|' -f1-4 "$HOME/history" | tr '\n' ' ')" = "ses_2|working|read|/other ses_1|working|bash|what it is for ses_1|waiting|bash|what it is for " ]
  [ -s "$HOME/hangs" ]
  while read -r pid; do [ -z "$(ps -o pid= -p "$pid")" ]; done < "$HOME/hangs"
  rm "$HOOKS/on-opencode.sh"
  _drive "$(_prompt ses_1 one),$(_tool read ses_1 '{"filePath":"/a"}')"
  [[ "$output" != *stopped* && "$output" != *"not caught"* ]]
}

@test "with the support off nothing is written, and what was written ends" {
  _switch false
  _drive "$(_prompt ses_1 one),$(_ask bash ses_1 per_1),$(_idle ses_1)"
  [ ! -e "$LIVE" ] && [ ! -s "$HOME/history" ]
  _switch true
  _drive "$(_prompt ses_1 one),[\"wait\",300],[\"do\",\"sed -i.bak s/true/false/ $WW/coworker.yaml\"],$(_tool read ses_1 '{"filePath":"/a"}'),$(_tool read ses_1 '{"filePath":"/b"}'),$(_idle ses_1)"
  [ "$(cut -d'|' -f1,2 "$HOME/history" | tr '\n' ' ')" = "ses_1|working ses_1|ended " ]
}
