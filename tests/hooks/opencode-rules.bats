#!/usr/bin/env bats

# The rules of a session in OpenCode: the edit gate, the PR mode and the start text (walter-worker DSGN-N).
#
# Drives .opencode/coworker-analytics/index.ts under bun with calls as OpenCode 1.19.5 makes them, against the real
# hook scripts. A step is [hook, input, output]; the driver prints what each one ended with. & before a hook does not
# wait for it. ["sh", command] runs a command, ["wait", ms] lets time pass, ["clock", ms] sets the clock that far off, and
# ["die"] kills the driver. FAST=10 lets the plugin's time limits pass ten times as fast.
#
# This runs with bash 3.2 and the tools of macOS too. That bash splits {"a":"b","c":1} at the comma when it stands with \" in
# "$( )", so the JSON of a step is written in single quotes: '{"a":"'"$b"'","c":1}'.

setup() {
  command -v bun >/dev/null || skip "bun is not installed"
  # The real path: the hooks name it, and on macOS the folder of mktemp is behind a link.
  TEST_TMP="$(cd "$(mktemp -d)" && pwd -P)"
  export HOME="$TEST_TMP/home"
  PROJ="$HOME/project/demo"
  mkdir -p "$PROJ" "$HOME/project/other"
  git -C "$PROJ" init -q
  git -C "$HOME/project/other" init -q
  ROOT="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"
  . "$ROOT/src/ww/analytics/hooks/places.sh"
  ww_make_folder
  WW="$ww_dir"
  mkdir "$WW/bin"
  cat > "$WW/bin/ww" <<WWBIN
#!/bin/sh
echo "\$1 \$2" >> "$TEST_TMP/asked"
case "\$1 \$2" in
  "handoff show") echo "HANDOFF \$3" ;;
  "feature activate") sleep "\${SLOW:-0}" ;;
esac
exit 0
WWBIN
  chmod +x "$WW/bin/ww"
  printf 'projects:\n- name: demo\n  local_path: %s\n' "$PROJ" > "$WW/project.yaml"
  printf 'opencode:\n  enabled: true\n' > "$WW/coworker.yaml"
  PLUGIN="$ROOT/.opencode/coworker-analytics"
  cat > "$TEST_TMP/drive.ts" <<'DRIVE'
import { execSync } from "child_process"
const [plugin, directory, steps] = process.argv.slice(2)
const wait = setTimeout
if (process.env.FAST) (globalThis as any).setTimeout = (what: any, ms: number) => wait(what, ms / Number(process.env.FAST))
let asked = 0
const client = {
  session: {
    // ses_sub was started by ses_1. Nothing is known of ses_lost, of ses_mute no answer comes, and ses_late is known from
    // the second question on.
    get: async ({ path: { id } }: any) => {
      if (id === "ses_lost" || (id === "ses_late" && !asked++)) return { error: { name: "NotFoundError" } }
      if (id === "ses_mute") await new Promise(() => {})
      return { data: { id, parentID: id === "ses_sub" ? "ses_1" : undefined } }
    },
  },
  _client: { get: async ({ url }: any) => ({ data: url === "/global/health" ? { healthy: true, version: "1.19.5" } : undefined }) },
  tui: { showToast: async ({ body }: any) => console.log("toast: " + body.message) },
}
const hooks: any = await (await import(plugin + "/index.ts")).default.server({ directory, client, $: null } as any)
for (const [name, input, output] of JSON.parse(steps)) {
  if (name === "sh") {
    execSync(input, { stdio: "inherit" })
    continue
  }
  if (name === "clock") {
    const now = performance.timeOrigin
    Date.now = () => Math.round(now + performance.now()) + input
    continue
  }
  if (name === "die") process.kill(process.pid, "SIGKILL")
  if (name === "wait") {
    await new Promise((done) => wait(done, input))
    continue
  }
  if (name[0] === "&") {
    const ended = (how: string) => () => console.log(how + JSON.stringify(output))
    hooks[name.slice(1)](input, output).then(ended("went on late: "), ended("stopped late: "))
    continue
  }
  try {
    await hooks[name]?.(input, output)
    console.log("went on: " + JSON.stringify(output))
  } catch (error: any) {
    console.log("stopped: " + error.message)
  }
}
DRIVE
}

teardown() { rm -rf "$TEST_TMP"; }

# Runs a command for at most so many seconds; then it is killed with all it started in its process group, and the status is
# 142. A child that stayed would hold the pipe that `run` reads to the end. macOS has no `timeout`.
_limit() {
  perl -e '
    my $seconds = shift;
    my $pid = fork;
    if (!$pid) { setpgrp(0, 0); exec { $ARGV[0] } @ARGV or exit 127 }
    $SIG{ALRM} = sub { kill "KILL", -$pid; exit 142 };
    alarm $seconds;
    waitpid $pid, 0;
    exit($? & 127 ? 128 + ($? & 127) : $? >> 8);
  ' "$@"
}

_drive() { run _limit 60 env PATH="${ONLY:-$PATH}" "$(command -v bun)" "$TEST_TMP/drive.ts" "$PLUGIN" "${DIR:-$PROJ}" "$1"; echo "status $status: $output"; [ "$status" != 142 ]; }

# The plugin beside scripts of its own, in $TEST_TMP/copy.
_copy() {
  mkdir -p "$TEST_TMP/copy/.opencode" "$TEST_TMP/copy/src/ww/analytics/hooks"
  cp -r "$ROOT/.opencode/coworker-analytics" "$TEST_TMP/copy/.opencode/"
  PLUGIN="$TEST_TMP/copy/.opencode/coworker-analytics"
}

_system() { printf '["experimental.chat.system.transform",{"sessionID":"%s"},{"system":["%s"]}]' "$1" "${2:-You are opencode.}"; }

_command() { printf '["command.execute.before",{"command":"%s","sessionID":"%s","arguments":"%s"},{"parts":[]}]' "$1" "$2" "$3"; }

# A tool call: its name, its arguments and the session.
_tool() { printf '["tool.execute.before",{"tool":"%s","sessionID":"%s","callID":"c1"},{"args":%s}]' "$1" "${3:-ses_1}" "$2"; }

_feature() { printf 'SECRETWORD\n<!-- FEATURE:shop START -->\n<!-- FEATURE:shop END -->\n' > "$PROJ/CLAUDE.local.md"; }

_asks() { printf '{"%s": "ask"}' "$(cd "$PROJ" && pwd -P)" > "$WW/pr-mode.json"; }

@test "without a feature an edit is refused in every way OpenCode has" {
  patch='{"patchText":"*** Begin Patch\n*** Add File: a.py\n+x\n*** End Patch"}'
  DIR="$HOME/project/other" _drive "[$(_tool write '{"filePath":"'"$PROJ"'/a.py","content":"x"}'),$(_tool edit '{"filePath":"../demo/a.py","oldString":"x","newString":"y"}'),$(_tool bash '{"command":"git commit -m x","workdir":"../demo"}'),$(_tool bash '{"command":"cd ../demo && git commit -m x"}')]"
  [ "$(grep -c '^stopped: .*has no feature' <<< "$output")" = 4 ]
  _drive "[$(_tool write '{"filePath":"a.py","content":"x"}'),$(_tool apply_patch "$patch"),$(_tool bash '{"command":"git commit -m x"}')]"
  [ "$(grep -c '^stopped: .*has no feature' <<< "$output")" = 3 ]
  [[ "$output" == *"ww feature activate <name> -p"* ]]
}

@test "with a feature it goes on, and what belongs to the first change stands behind the tool's output" {
  _feature
  after='["tool.execute.after",{"tool":"write","sessionID":"ses_1","callID":"c1"},{"output":"Wrote it."}]'
  _drive "[$(_tool write '{"filePath":"a.py","content":"x"}'),$after,$(_tool write '{"filePath":"a.py","content":"y"}'),$after]"
  [[ "$output" != *stopped:* ]]
  [[ "${lines[1]}" == *"Wrote it."*"belongs to the feature shop"* ]]
  [[ "${lines[3]}" == 'went on: {"output":"Wrote it."}' ]]
}

@test "a note to a tool that fails comes with the next output of the same session" {
  _feature
  other='["tool.execute.after",{"tool":"read","sessionID":"ses_%s","callID":"c%s"},{"output":"Read it."}]'
  _drive "[$(_tool write '{"filePath":"a.py","content":"x"}'),$(printf "$other" 2 2),$(printf "$other" 1 3),$(printf "$other" 1 4)]"
  [[ "${lines[1]}" == 'went on: {"output":"Read it."}' ]]
  [[ "${lines[2]}" == *"Read it."*"belongs to the feature shop"*"HANDOFF shop"* ]]
  [[ "${lines[3]}" == 'went on: {"output":"Read it."}' ]]
}

@test "a path is read as OpenCode reads it: ~ is a name, and a quote in workdir ends nothing" {
  mkdir -p "$PROJ/src" "$PROJ/it's"
  git -C "$PROJ/it's" init -q
  _drive "[$(_tool write '{"filePath":"~/../src/x.py","content":"x"}'),$(_tool apply_patch '{"patchText":"*** Begin Patch\n*** Add File:\t'"$PROJ"'/a.py\n+x\n*** End Patch"}')]"
  [ "$(grep -c '^stopped: .*has no feature' <<< "$output")" = 2 ]
  quote="{\"command\":\"git commit -m x\",\"workdir\":\"$PROJ/it's\"}"
  DIR="$HOME/project/other" _drive "[$(_tool bash "$quote"),$(_tool bash '{"command":"git commit -m x","workdir":"~/../../demo"}')]"
  [[ "${lines[0]}" == "stopped: $PROJ/it's has no feature"* && "${lines[1]}" == "stopped: $PROJ has no feature"* ]]
}

@test "the exceptions hold: the private file, a folder outside the catalog, the gate switched off" {
  _drive "[$(_tool write '{"filePath":"CLAUDE.local.md","content":"x"}'),$(_tool write '{"filePath":"'"$HOME"'/project/other/a.py","content":"x"}'),$(_tool bash '{"command":"git status"}'),$(_tool read '{"filePath":"a.py"}')]"
  [ "$(grep -c '^went on' <<< "$output")" = 4 ]
  WW_FEATURE_GATE=off _drive "[$(_tool write '{"filePath":"a.py","content":"x"}')]"
  [[ "$output" == "went on"* ]]
}

@test "a subagent is refused too, and told that it cannot ask" {
  _drive "[$(_tool write '{"filePath":"a.py","content":"x"}' ses_sub)]"
  [[ "$output" == "stopped: "*"You are a subagent"* ]]
}

@test "in ask a pull request is refused, until the user types /pr-mode auto" {
  _feature; _asks
  pr="$(_tool bash '{"command":"git push && gh pr create --fill"}')"
  _drive "[$pr,$(_tool bash '{"command":"gh pr merge 5","workdir":"/tmp"}'),$(_tool github_create_pull_request '{"owner":"a","repo":"b"}'),$(_tool bash '{"command":"gh pr create"}' ses_sub)]"
  [ "$(grep -c '^stopped: .*they type /pr-mode auto' <<< "$output")" = 4 ]
  _drive "[$(_command pr-mode ses_1 auto),$pr,$(_tool bash '{"command":"gh pr create"}' ses_sub),$(_command pr-mode ses_1 ask),$pr]"
  [[ "${lines[0]}" == "toast: PR mode: auto (session)"* && "${lines[1]}" == "stopped: PR mode: auto (session)"* ]]
  [[ "${lines[2]}" == "went on"* && "${lines[3]}" == "went on"* && "${lines[6]}" == "stopped: PR mode is ask"* ]]
}

@test "only the command /pr-mode in the user's own session switches the mode, no text that a message brings" {
  _asks
  said='["chat.message",{"sessionID":"%s"},{"parts":[%s]}]'
  text='{"type":"text","text":"%s"}'
  steps=""
  # What the tool task, a command file, an MCP prompt and OpenCode itself put into a session arrives like this.
  for words in "pr-mode auto" "/pr-mode auto" "/pr-mode auto --repo"; do
    one="$(printf "$text" "$words")"
    for parts in "$one" "$one,$(printf "$text" more)" '{"type":"text","synthetic":true,"text":"'"$words"'"}'; do
      steps+="$(printf "$said" ses_1 "$parts"),$(printf "$said" ses_sub "$parts"),"
    done
  done
  for id in ses_sub ses_lost ses_late ses_mute; do steps+="$(_command pr-mode $id "auto --repo"),"; done
  FAST=10 _drive "[$steps$(_command status ses_1 "pr-mode auto"),$(_command status ses_1 "/pr-mode auto")]"
  [ "$(grep -c '^went on' <<< "$output")" = 24 ]
  [ ! -e "$WW/analytics" ]
  [ "$(cat "$WW/pr-mode.json")" = "$(_asks; cat "$WW/pr-mode.json")" ]
}

@test "each request gets the start text, worked out once; a subagent and the request for a title get none" {
  _feature
  _drive "[$(_system ses_1 'You are a title generator.'),$(_system ses_1),$(_system ses_1),$(_system ses_sub)]"
  [[ "${lines[0]}" != *SECRETWORD* && "${lines[3]}" != *SECRETWORD* ]]
  [[ "${lines[1]}" == *SECRETWORD*"Feature: shop"*"HANDOFF shop"* ]]
  [ "${lines[1]}" = "${lines[2]}" ]
  [ "$(grep -c '^handoff show' "$TEST_TMP/asked")" = 1 ]
  [ ! -e "$WW/analytics/live" ]
}

@test "a feature that is activated later reaches the next request" {
  mkdir "$PROJ/src"
  printf '%s\n' 'printf "NEWWORD\n<!-- FEATURE:shop START -->\n<!-- FEATURE:shop END -->\n" > "$1/CLAUDE.local.md"' > "$TEST_TMP/activate"
  DIR="$PROJ/src" _drive "[$(_system ses_1),[\"sh\",\"sh $TEST_TMP/activate $PROJ\"],$(_system ses_1),$(_system ses_1)]"
  [[ "${lines[0]}" == *"has no feature"* ]]
  [[ "${lines[1]}" == *NEWWORD*"Feature: shop"* && "${lines[1]}" != *"has no feature"* ]]
  [ "${lines[1]}" = "${lines[2]}" ]
  [ "$(grep -c '^handoff show' "$TEST_TMP/asked")" = 1 ]
}

@test "a session of which OpenCode does not say whose it is gets no start text, and is asked about again" {
  _feature
  FAST=10 _drive "[$(_system ses_lost),$(_system ses_mute),$(_system ses_late),$(_system ses_late)]"
  [ "$(grep -c '^went on' <<< "$output")" = 4 ]
  [[ "${lines[0]}${lines[1]}${lines[2]}" != *SECRETWORD* && "${lines[3]}" == *SECRETWORD* ]]
  _asks
  _drive "[$(_tool bash '{"command":"gh pr create"}' ses_lost)]"
  [[ "$output" == "stopped: PR mode is ask"* ]]
}

@test "with the support off nothing is checked or added" {
  _asks
  printf 'SECRETWORD\n' > "$PROJ/CLAUDE.local.md"
  steps="[$(_tool write '{"filePath":"a.py","content":"x"}'),$(_tool bash '{"command":"gh pr create"}'),[\"experimental.chat.system.transform\",{\"sessionID\":\"ses_1\"},{\"system\":[\"a\"]}],$(_command pr-mode ses_1 auto)]"
  for file in 'opencode:\n  enabled: false\n' 'version: 1\n' ': [broken' ''; do
    printf "$file" > "$WW/coworker.yaml"
    _drive "$steps"
    [ "$(grep -c '^went on' <<< "$output")" = 4 ]
    [[ "$output" != *SECRETWORD* ]]
  done
}

@test "nothing walter-worker lacks or breaks stops OpenCode" {
  steps="[$(_tool write '{"filePath":"a.py","content":"x"}'),[\"experimental.chat.system.transform\",{\"sessionID\":\"ses_1\"},{\"system\":[\"a\"]}]]"
  mv "$WW/bin" "$WW/gone"
  _drive "$steps"
  [ "$(grep -c '^went on' <<< "$output")" = 2 ]
  mv "$WW/gone" "$WW/bin"
  ONLY=/nowhere _drive "$steps"  # there is no bash
  [[ "$status" = 0 && "$(grep -c '^went on' <<< "$output")" = 2 ]]
  # The plugin without the scripts beside it, and with scripts that fail and print no JSON.
  _copy
  _drive "$steps"
  [ "$(grep -c '^went on' <<< "$output")" = 2 ]
  for name in on-pre-tool.sh on-session-start.sh; do printf 'echo broken; exit 1\n' > "$TEST_TMP/copy/src/ww/analytics/hooks/$name"; done
  _drive "$steps"
  [ "$(grep -c '^went on' <<< "$output")" = 2 ]
}

@test "a script that hangs is stopped with what it started, and the edit goes on" {
  _copy
  printf 'sleep 300 & echo $! > "%s/pid"; wait\n' "$TEST_TMP" > "$TEST_TMP/copy/src/ww/analytics/hooks/on-pre-tool.sh"
  left='["sh","sleep 0.3; ! kill -0 $(cat '"$TEST_TMP"'/pid) 2>/dev/null && echo nothing is left"]'
  FAST=20 _drive "[$(_tool write '{"filePath":"a.py","content":"x"}'),$left]"
  [[ "$status" = 0 && "${lines[0]}" == "went on"* && "${lines[1]}" == "nothing is left" ]]
  # OpenCode ends while the script hangs.
  rm "$TEST_TMP/pid"
  _drive "[$(_tool write '{"filePath":"a.py","content":"x"}' | sed 's/"/"\&/'),[\"wait\",1500],[\"sh\",\"kill -0 \$(cat $TEST_TMP/pid)\"],[\"die\"]]"
  sleep 1
  [ -s "$TEST_TMP/pid" ]
  ! kill -0 "$(cat "$TEST_TMP/pid")"
}

@test "a call that the user stopped while the script ran does not go on, and the next one does" {
  _copy
  # The first script of a session hangs, a later one answers at once.
  printf '[ -e "%s/pid" ] && exit 0; sleep 300 & echo $! > "%s/pid"; wait\n' "$TEST_TMP" "$TEST_TMP" > "$TEST_TMP/copy/src/ww/analytics/hooks/on-pre-tool.sh"
  _esc() { printf '["event",{"event":{"type":"session.error","properties":{"sessionID":"%s","error":{"name":"%s"}}}}]' "$1" "$2"; }
  old="$(_tool write '{"filePath":"old.py","content":"x"}' | sed 's/"/"\&/')"
  _drive "[$old,[\"wait\",1000],$(_esc ses_2 MessageAbortedError),$(_esc ses_1 APIError),[\"wait\",300],[\"sh\",\"kill -0 \$(cat $TEST_TMP/pid) && echo it runs\"],$(_esc ses_1 MessageAbortedError),$(_tool write '{"filePath":"new.py","content":"x"}'),[\"wait\",500],[\"sh\",\"! kill -0 \$(cat $TEST_TMP/pid) 2>/dev/null && echo it is gone\"]]"
  [[ "$status" = 0 && "$output" == *"it runs"*'stopped late: {"args":{"filePath":"old.py"'*"it is gone" ]]
  [[ "$output" == *'went on: {"args":{"filePath":"new.py"'* && "$output" != *"went on late"* ]]
}

@test "the edit gate has the time it gives ww feature activate" {
  git -C "$PROJ" -c user.name=t -c user.email=t@t commit -q --allow-empty -m x
  git -C "$PROJ" worktree add -q "$HOME/project/demo-2"
  _feature
  # 2.1 of these seconds are 21 of the plugin's: the gate gives up at 20.
  FAST=10 SLOW=2.1 _drive "[$(_tool write '{"filePath":"'"$PROJ"'/a.py","content":"x"}'),$(_tool write '{"filePath":"'"$HOME"'/project/demo-2/a.py","content":"x"}')]"
  [[ "${lines[0]}" == "went on"* && "${lines[1]}" == "stopped: "*"demo-2 has no feature"* ]]
}

@test "a mark says that the plugin is loaded, also while the support is off, and holds only OpenCode's version" {
  printf 'opencode:\n  enabled: false\n' > "$WW/coworker.yaml"
  MARK="$WW/status/opencode-plugin"
  event='["event",{"event":{"type":"session.status","properties":{"sessionID":"ses_1","title":"SECRETWORD"}}}]'
  old="[\"sh\",\"touch -t 202001010000 $MARK\"]"
  new="[\"sh\",\"[ -n \\\"\$(find $MARK -newermt 2021-01-01)\\\" ] && echo new || echo old\"]"
  _drive "[[\"wait\",50],$new,$old,$event,$new,[\"clock\",61000],$event,$new,$old,$event,$new,[\"clock\",-7200000],$event,$new]"
  # Once a minute at most, and again at once when the clock was set back.
  [ "$(grep -E '^(new|old)$' <<< "$output" | tr '\n' ' ')" = "new old new old new " ]
  [ "$(cat "$MARK")" = 1.19.5 ]
}

@test "a mark that cannot be written stops nothing" {
  _feature
  touch "$WW/status"
  _drive "[$(_tool write '{"filePath":"a.py","content":"x"}'),[\"event\",{\"event\":{\"type\":\"session.status\",\"properties\":{}}}]]"
  [[ "$status" = 0 && "$(grep -c '^went on' <<< "$output")" = 2 ]]
  # Without the program walter-worker is not here, and no folder is made.
  rm -r "$WW/status" "$WW/bin"
  _drive "[]"
  [[ "$status" = 0 && ! -e "$WW/status" ]]
}

@test "what stands where the mark belongs is replaced and never written into" {
  MARK="$WW/status/opencode-plugin"
  mkdir "$WW/status"
  for made in 'echo old > "$MARK"; chmod 400 "$MARK"' 'ln -s "$TEST_TMP/mine" "$MARK"' 'ln "$TEST_TMP/mine" "$MARK"' 'ln -s "$TEST_TMP/none" "$MARK"' 'mkfifo "$MARK"'; do
    echo mine > "$TEST_TMP/mine"
    rm -f "$MARK"
    eval "$made"
    run _limit 10 bun "$TEST_TMP/drive.ts" "$PLUGIN" "$PROJ" '[["wait",50]]'
    echo "$made: $status $output"
    [ "$status" = 0 ]
    [[ -f "$MARK" && ! -L "$MARK" && "$(cat "$MARK")" = 1.19.5 ]]
    [[ "$(cat "$TEST_TMP/mine")" = mine && ! -e "$TEST_TMP/none" ]]
  done
  # A folder cannot be replaced; nothing is left beside it.
  rm "$MARK"
  mkdir "$MARK"
  _drive '[["wait",50]]'
  [[ "$status" = 0 && "$(ls -A "$WW/status")" = opencode-plugin && -z "$(ls -A "$MARK")" ]]
}

# walter-worker TST-AM, TST-BA.
@test "OpenCode gets the private file under its new name" {
  printf 'NEWNAME\n' > "$PROJ/AGENTS.local.md"
  _drive "[$(_tool write '{"filePath":"AGENTS.local.md","content":"x"}'),$(_system ses_1)]"
  [[ "${lines[0]}" == "went on"* ]]
  [[ "${lines[1]}" == *NEWNAME*"has no feature"* ]]
}

@test "the start is asked again when AGENTS.local.md changed" {
  printf 'FIRSTWORD\n' > "$PROJ/AGENTS.local.md"
  printf '%s\n' 'printf "SECONDWORD\n<!-- FEATURE:shop START -->\n<!-- FEATURE:shop END -->\n" > "$1/AGENTS.local.md"' > "$TEST_TMP/activate"
  _drive "[$(_system ses_1),[\"sh\",\"sh $TEST_TMP/activate $PROJ\"],$(_system ses_1)]"
  [[ "${lines[0]}" == *FIRSTWORD* ]]
  [[ "${lines[1]}" == *SECONDWORD*"Feature: shop"* && "${lines[1]}" != *FIRSTWORD* ]]
}
