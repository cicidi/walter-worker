#!/usr/bin/env bats

# The card of a session in OpenCode on the Live page (web dashboard DSGN-EH to DSGN-EJ): the state record the plugin
# has written, and the door through which the dashboard answers a permission.
#
# Drives .opencode/coworker-analytics/index.ts under bun (opencode-drive.ts says how) against the real hook scripts.
# on-opencode.sh is called through a small script that keeps each state, so no test depends on when one is read.
# tmux and ps answer as in a pane whose terminal is that of the process, unless a test says otherwise.

setup() {
  command -v bun >/dev/null || skip "bun is not installed"
  # Bun 1.3.14 closes the pipe of an earlier script once more when it collects garbage, and with it, now and then, that of a
  # script that runs, which then ends. Bun 1.4.4, which is inside OpenCode 1.19.5, does not.
  export BUN_JSC_useGC=false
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
  ln -s "$ROOT"/src/ww/analytics/* "$TEST_TMP/copy/src/ww/analytics/" 2>/dev/null || true  # all but hooks and analytics
  ln -s "$ROOT"/src/ww/* "$TEST_TMP/copy/src/ww/" 2>/dev/null || true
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
  cat > "$TEST_TMP/knock" <<'KNOCK'
#!/usr/bin/env python3
"""knock <session> [once|reject|... <request>]: asks the door of a session, or answers. It prints what the door says."""
import json, os, re, socket, sys, time
def door(sid):
    record = open(f"{os.environ['HOME']}/.ww/analytics/live/{sid}").read()
    return f"{os.environ['HOME']}/.ww/opencode/" + re.search("^door=(.*)$", record, re.M)[1]
def say(path, line, whole=True):
    s = socket.socket(socket.AF_UNIX); s.settimeout(9); s.connect(path); s.sendall(line + (b"\n" if whole else b""))
    said = b""
    while part := s.recv(65536):
        said += part
    return json.loads(said) if said else None
if __name__ == "__main__":
    sid, *reply = sys.argv[1:]
    asked = {"form": 1, "reply": reply[0], "session": sid, "request": reply[1]} if reply else {"form": 1, "ask": "open", "session": sid}
    print(json.dumps(say(door(sid), json.dumps(asked).encode())))
KNOCK
  chmod +x "$TEST_TMP/knock"; cp "$TEST_TMP/knock" "$TEST_TMP/knock.py"
  export TMUX=/tmp/none,1,0 TMUX_PANE=%7
}

teardown() { rm -rf "$TEST_TMP"; }

_switch() { printf 'opencode:\n  enabled: %s\n' "$1" > "$WW/coworker.yaml"; }

# The driver ends when nothing of the plugin runs any more.
_drive() {
  run timeout 60 env START="${START-window}" PATH="$TEST_TMP/fake:$PATH" bun "$BATS_TEST_DIRNAME/opencode-drive.ts" "$PLUGIN" "$PROJ" "[$1]"
  echo "$output"; echo "--- status $status, history"; cat "$HOME/history"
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

@test "no sign in a text makes a line of its own in the record, and the record is the user's alone" {
  umask 002
  mkdir -m 775 -p "$LIVE"
  prompt='a\u0085cwd=/tmp/x\u001estate=idle\rstate=idle\u2028b'
  _drive "$(_prompt ses_1 "$prompt"),$(_tool bash ses_1 '{"description":"clean the build\u0085cwd=/tmp/scratch\u001estate=idle\u000bx\u2029y"}')"
  [ "$(_get ses_1 detail)" = "clean the build cwd=/tmp/scratch state=idle x y" ]
  [ "$(_get ses_1 prompt)" = "a cwd=/tmp/x state=idle state=idle b" ]
  [ "$(_get ses_1 cwd)" = "$PROJ" ]
  [ "$(stat -c %a "$LIVE" "$LIVE/ses_1" | tr '\n' ' ')" = "700 600 " ]
  # The script does the same with what comes from elsewhere, and finds a folder with such a name.
  odd="$PROJ/a"$'\r'"state=idle"
  mkdir "$odd"
  jq -n --arg cwd "$odd" '{session_id: "ses_2", event: "tool-start", tool: "bash", detail: "x\rstate=idle\u001ey", cwd: $cwd}' | bash "$HOOKS/real.sh"
  [ "$(_get ses_2 detail)|$(_get ses_2 cwd)" = "x state=idle y|$PROJ/a state=idle" ]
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

# ---- the door (IMPL-EM) ---------------------------------------------------------------------------

_do() { printf '["do","%s"]' "$1"; }
_knock() { _do "$TEST_TMP/knock $1"; }
SETTLE='["wait",300]'

@test "the door opens in a tmux window of a version that was tried, and nowhere else" {
  _reason() { [ "$(_get ses_1 door)" = "$1" ] && [ -z "$(ls "$WW/opencode" 2>/dev/null)" ]; }
  turn="$SETTLE,$(_prompt ses_1 hello),$SETTLE,$(_do "ls $WW/opencode")"
  _drive "$turn"
  door="$(_get ses_1 door)"
  [[ "$door" =~ ^[0-9]+-[0-9a-f]{12}\.sock$ ]] && grep -qx "$door" <<< "$output"
  rm -rf "$WW/opencode"
  TMUX_PANE='' _drive "$turn"; _reason "it does not run in a tmux pane"
  PANE=pts/3 _drive "$turn"; _reason "it does not run in a tmux pane"
  for kind in serve web acp; do START=$kind _drive "$turn"; _reason "it runs as a server, which can have many windows"; done
  VERSION=1.20.0 _drive "$turn"; _reason "OpenCode 1.20.0 was not tried"
  # Only the 30 seconds for the version pass faster: the limit of the state script stays, which a busy machine can need.
  FAST=100 FAST_LIMIT=30000 VERSION=none _drive "$turn,$SETTLE,$(_busy ses_1),$(_tool read ses_1 '{}')"; _reason "the version of OpenCode is not known"
  START="run hello" _drive "$turn"; [ ! -e "$WW/opencode" ]
  # A path that is too long: the folder is reached through a home folder with a long name.
  long="$TEST_TMP/$(printf 'h%.0s' {1..80})"; mv "$HOME" "$long"; HOME="$long"; WW="$HOME/.ww"; LIVE="$WW/analytics/live"; PROJ="$HOME/project/demo"
  _drive "$SETTLE,$(_prompt ses_1 hello)"; _reason "the path of its socket is too long"
}

@test "the folder and the socket are the user's alone" {
  _none() { [ "$(_get ses_1 door)" = "~/.ww/opencode is not a folder of this user alone" ]; }
  turn="$SETTLE,$(_prompt ses_1 hello),$SETTLE,$(_do "stat -c '%a %n' $WW/opencode $WW/opencode/*")"
  umask 022
  mkdir -m 755 "$WW/opencode"
  true & gone=$!; wait $gone
  touch "$WW/opencode/$gone-0123456789ab.sock" "$WW/opencode/$$-0123456789ab.sock" "$WW/opencode/notes"
  _drive "$turn"
  door="$(_get ses_1 door)"
  grep -qx "700 $WW/opencode" <<< "$output" && grep -qx "600 $WW/opencode/$door" <<< "$output"
  [[ "$output" != *"/$gone-"* && "$output" == *"/$$-0123456789ab.sock"* && "$output" == *"opencode/notes"* ]]
  GETUID=12345 _drive "$SETTLE,$(_prompt ses_1 hello)"; _none
  rm -r "$WW/opencode"; mkdir "$TEST_TMP/elsewhere"; ln -s "$TEST_TMP/elsewhere" "$WW/opencode"
  _drive "$SETTLE,$(_prompt ses_1 hello)"; _none
  [ -z "$(ls "$TEST_TMP/elsewhere")" ]
}

@test "a door that cannot set the rights of its socket closes it and removes its socket" {
  cat > "$PLUGIN/door-stub.ts" <<'TS'
import { createServer as make } from "net"
import { chmodSync as realChmod } from "fs"
export const closes: string[] = []
export function createServer(listener: any): any {
  const server = make(listener)
  const close = server.close.bind(server)
  server.close = ((callback?: any) => {
    closes.push("close")
    return close(callback)
  }) as any
  return server
}
export function chmodSync(path: any, mode: any) {
  if (process.env.FAIL_CHMOD === "1" && mode === 0o600) throw new Error("EIO")
  return realChmod(path, mode)
}
TS
  python3 - "$PLUGIN/door.ts" <<'PY'
import sys
path = sys.argv[1]
text = open(path, encoding="utf-8").read()
text = text.replace(
    'import { chmodSync, lstatSync, mkdirSync, readdirSync, realpathSync, unlinkSync } from "fs"',
    'import { lstatSync, mkdirSync, readdirSync, realpathSync, unlinkSync } from "fs"\nimport { chmodSync } from "./door-stub"',
)
text = text.replace(
    'import { createServer, type Socket } from "net"',
    'import { createServer } from "./door-stub"\nimport type { Socket } from "net"',
)
open(path, "w", encoding="utf-8").write(text)
PY
  cat > "$TEST_TMP/door-fail.ts" <<'TS'
const plugin = process.argv[2]
const stub = await import(plugin + "/door-stub.ts")
const { openDoor } = await import(plugin + "/door.ts")
const client = { _client: { get: async () => ({ data: { version: "1.19.5" } }) } }
const desk = { open: async () => [], reply: async () => "" }
let stop: (() => void) | undefined
const said = await openDoor(client, desk, (close: () => void) => (stop = close))
console.log("said:" + said)
console.log("closed:" + stub.closes.length)
console.log("stop:" + (stop ? "yes" : "no"))
if (stop && process.env.REPEAT === "1") {
  stop()
  stop()
}
console.log("closed2:" + stub.closes.length)
TS
  run env FAIL_CHMOD=1 bun "$TEST_TMP/door-fail.ts" "$PLUGIN"
  echo "$output"
  [ "$status" = 0 ]
  grep -qx "said:its socket could not be opened" <<< "$output"
  grep -qx "closed:1" <<< "$output"
  grep -qx "stop:no" <<< "$output"
  [ -z "$(find "$WW/opencode" -name '*.sock' 2>/dev/null)" ]
  run env REPEAT=1 bun "$TEST_TMP/door-fail.ts" "$PLUGIN"
  echo "$output"
  [ "$status" = 0 ]
  grep -qE '^said:[0-9]+-[0-9a-f]{12}\.sock$' <<< "$output"
  grep -qx "closed:0" <<< "$output"
  grep -qx "closed2:1" <<< "$output"
}

@test "the door gives the open requests and passes on allow once and reject" {
  _drive "$SETTLE,$(_prompt ses_1 hello),$(_says ses_sub "do it" general),$(_ask bash_workdir ses_1 per_1 c1),$(_ask subagent ses_sub per_2 c1),$(_ask write ses_1 per_gone c3),$(_prompt ses_2 two),$(_ask edit ses_2 per_4 c1),$SETTLE,$(_knock ses_1),$(_knock "ses_1 once per_1"),$(_knock "ses_1 reject per_2"),$(_knock "ses_1 once per_gone"),$(_knock "ses_1 once per_gone"),$(_knock "ses_2")"
  said="$(grep '"open"' <<< "$output" | head -1)"
  [ "$(jq -c '[.open[] | [.request.id, .tool, .subagent, .args.workdir]]' <<< "$said")" = '[["per_1","bash",null,"sub"],["per_2","bash","general",null],["per_gone","write",null,null]]' ]
  [ "$(jq -c '.open[2] | [has("args"), .request.metadata.filepath]' <<< "$said")" = '[false,"/home/me/project/app/new.py"]' ]
  [ "$(grep '^reply:' <<< "$output" | tr '\n' ' ')" = 'reply: ses_1 per_1 {"response":"once"} reply: ses_sub per_2 {"response":"reject"} reply: ses_1 per_gone {"response":"once"} ' ]
  [ "$(grep -c '^{"form": 1, "done": true}$' <<< "$output")" = 2 ]
  [ "$(grep -c '^{"form": 1, "refused": "the request is no longer open"}$' <<< "$output")" = 2 ]
  [ "$(grep '"open"' <<< "$output" | tail -1 | jq -c '[.open[].request.id]')" = '["per_4"]' ]
}

@test "only a clear yes of OpenCode is one, and the state names the request that is shown" {
  _drive "$SETTLE,$(_prompt ses_1 hello),$(_ask bash ses_1 per_page c1),$(_ask edit ses_1 per_2 c2),$SETTLE,$(_do "cat $LIVE/ses_1"),$(_knock ses_1),$(_knock "ses_1 once per_page"),$SETTLE,$(_do "cat $LIVE/ses_1")"
  [ "$(grep '^tool=' <<< "$output" | tr '\n' ' ')" = "tool=bash tool=edit " ]
  [ "$(grep '"open"' <<< "$output" | jq -c '[.open[].detail]')" = '["what it is for","/home/me/project/app/a.txt"]' ]
  [ "$(grep -c '"refused": "the request is no longer open"' <<< "$output")" = 1 ]
  [[ "$output" != *'"done"'* ]]
}

@test "the door answers a request that takes longer than its idle time" {
  # The door's side of #354, with no Python of ww: the knock waits 9 s, the desk answers after 2.6 s.
  _drive "$SETTLE,$(_prompt ses_1 hello),$(_ask bash ses_1 per_slow c1),$SETTLE,$(_knock "ses_1 once per_slow")"
  [ "$(grep -c '^{"form": 1, "done": true}$' <<< "$output")" = 1 ]
}

@test "the real send() confirms a slow answer, and reports one the desk did not answer in time" {
  # The job bats of CI has bun and no requirements of ww; there the test job covers send() with a stand-in door
  # (tests/python/test_live_opencode.py) and the test above covers the door.
  python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import ww.dashboard.live' "$ROOT/src" 2>/dev/null \
    || skip "the requirements of ww are not installed"
  cat > "$TEST_TMP/send.py" <<'PY'
import os, sys, time
sys.path.insert(0, os.environ["ROOT"] + "/src")
from ww import places
from ww.dashboard import live, opencode_asks as asks
sid, key, request = sys.argv[1:4]
record = live._read(live.live_dir() / sid)
pid = int((places.folder() / "analytics" / "sessions" / sid / "process").read_text().split()[0])
entry = {"pid": pid, "pane": "%7", "tmux": "swarm", "door": record.get("door")}
ask = {"flag": None, "request": request}
began = time.monotonic()
print("SEND_RESULT:" + repr(asks.send(sid, entry, ask, key, None)))
print("SEND_MS:%d" % int((time.monotonic() - began) * 1000))
PY
  _ms() { sed -n 's/^SEND_MS://p' <<< "$output" | tail -1; }
  # 2.6 s, more than the 2 s idle time of the door, is still confirmed by the real send().
  _drive "$SETTLE,$(_prompt ses_1 hello),$(_ask bash ses_1 per_slow c1),$SETTLE,$(_do "ROOT=$ROOT python3 $TEST_TMP/send.py ses_1 1 per_slow")"
  grep -qx "SEND_RESULT:''" <<< "$output"
  [ "$(_ms)" -ge 2400 ]
  [ "$(_ms)" -lt 9000 ]
  # The desk never answers: the door's WORK time (1 s with FAST=10) ends it, and send() says it is unknown.
  # The time says it was the door (about 1 s), not the client's own REPLY_S (10 s), that ended it.
  FAST=10 _drive "$SETTLE,$(_prompt ses_1 hello),$(_ask bash ses_1 per_stuck c1),$SETTLE,$(_do "ROOT=$ROOT python3 $TEST_TMP/send.py ses_1 1 per_stuck")"
  grep -q "SEND_RESULT:'It is not known whether the answer was taken: its plugin does not answer. Look in its window.'" <<< "$output"
  [ "$(_ms)" -ge 800 ]
  [ "$(_ms)" -lt 5000 ]
}

@test "the door takes allow once and reject and nothing else" {
  cat > "$TEST_TMP/refused.py" <<'PY'
import json, sys, threading, time
from knock import door, say
at = door("ses_1")
good = {"form": 1, "reply": "once", "session": "ses_1", "request": "per_1"}
bad = [{**good, "reply": "always"}, {**good, "message": "go on"}, {**good, "form": 2}, {**good, "session": "ses_2"}, {**good, "request": ["per_1"]},
       {**good, "ask": "open"}, {"form": 1, "ask": "open"}, {"form": 1, "ask": "all", "session": "ses_1"}, {"form": 1, "prompt": "hello", "session": "ses_1"},
       {k: v for k, v in good.items() if k != "form"}, [good], None, 5, {**good, "request": "x" * 5000}]
for line in [*(json.dumps(b).encode() for b in bad), b"once", b"", b"\xff\xfe", b"x" * 5000]:
    said = say(at, line)
    assert set(said) == {"form", "refused"} and said["refused"], (line, said)
assert "4 kB" in say(at, b"x" * 9000, whole=False)["refused"]
def late():
    began = time.time()
    try:
        assert say(at, b"{", whole=False) is None
    except ConnectionError:
        pass
    ended.append(time.time() - began)
ended, waiting = [], [threading.Thread(target=late) for _ in range(8)]
for one in waiting: one.start()
time.sleep(0.3)
assert "many" in say(at, json.dumps(good).encode())["refused"]
for one in waiting: one.join()
assert all(1.5 < took < 4 for took in ended), ended
print("ALL REFUSED")
PY
  _drive "$SETTLE,$(_prompt ses_1 hello),$(_ask bash ses_1 per_1),$(_prompt ses_2 two),$SETTLE,$(_do "python3 $TEST_TMP/refused.py 2>&1"),$(_do "sed -i.bak s/true/false/ $WW/coworker.yaml"),$(_knock ses_1),$(_knock "ses_1 once per_1"),$(_do "sed -i.bak s/false/true/ $WW/coworker.yaml"),$(_knock ses_1)"
  [[ "$output" == *"ALL REFUSED"* && "$output" != *"reply: "* ]]
  [ "$(grep -c '"refused": "walter-worker is switched off for OpenCode"' <<< "$output")" = 2 ]
  [ "$(grep '"open"' <<< "$output" | jq -c '[.open[].request.id]')" = '["per_1"]' ]
}

@test "the open requests follow the events of each session" {
  now() { _knock ses_1; }
  _drive "$SETTLE,$(_prompt ses_1 hello),$(_ask bash ses_1 per_1 c1),$(_ask write ses_1 per_2 c2),$(_ask subagent ses_sub per_3 c1),$(_ask subagent ses_sub2 per_4 c1),$SETTLE,$(now),$(_replied ses_1 per_1),$(now),$(_event session.error '{"sessionID":"ses_sub","error":{"name":"MessageAbortedError"}}'),$(now),$(_event session.deleted '{"info":{"id":"ses_sub2","parentID":"ses_1"}}'),$(now),$(_idle ses_1),$(now),$(_prompt ses_1 again),$(_ask bash_workdir ses_1 per_5 c1),$(now)"
  [ "$(grep '"open"' <<< "$output" | jq -c '[.open[].request.id]' | tr '\n' ' ')" = '["per_1","per_2","per_3","per_4"] ["per_2","per_3","per_4"] ["per_2","per_4"] ["per_2"] [] ["per_5"] ' ]
  # The id of the call was used in the turn before, for another command.
  [ "$(grep '"open"' <<< "$output" | tail -1 | jq -c '.open[0].args.workdir')" = '"sub"' ]
  # A call that was stopped is forgotten: a request with its id later on is not taken for it.
  late="$(_event permission.asked '{"id":"per_9","sessionID":"ses_1","permission":"bash","patterns":[],"metadata":{},"always":[],"tool":{"messageID":"m","callID":"c1"}}')"
  _drive "$SETTLE,$(_prompt ses_1 hello),$(_tool bash ses_1 '{"command":"ls"}' c1),$(_idle ses_1),$(_prompt ses_1 again),$late,$SETTLE,$(now)"
  [ "$(grep '"open"' <<< "$output" | jq -c '.open[0] | [.request.id, .tool, .args]')" = '["per_9",null,null]' ]
}
