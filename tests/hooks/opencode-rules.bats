#!/usr/bin/env bats

# The rules of a session in OpenCode: the edit gate, the PR mode and the start text (walter-worker DSGN-N).
#
# Drives .opencode/coworker-analytics/index.ts under bun with calls as OpenCode 1.19.5 makes them, against the real
# hook scripts. A step is [hook, input, output]; the driver prints what each one ended with.

setup() {
  command -v bun >/dev/null || skip "bun is not installed"
  TEST_TMP="$(mktemp -d)"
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
  printf '#!/bin/sh\ncase "$1 $2" in "handoff show") echo "HANDOFF $3" ;; esac\nexit 0\n' > "$WW/bin/ww"
  chmod +x "$WW/bin/ww"
  printf 'projects:\n- name: demo\n  local_path: %s\n' "$PROJ" > "$WW/project.yaml"
  printf 'opencode:\n  enabled: true\n' > "$WW/coworker.yaml"
  PLUGIN="$ROOT/.opencode/coworker-analytics"
  cat > "$TEST_TMP/drive.ts" <<'DRIVE'
const [plugin, directory, steps] = process.argv.slice(2)
const client = {
  // ses_sub was started by ses_1.
  session: { get: async ({ path }: any) => ({ data: { id: path.id, parentID: path.id === "ses_sub" ? "ses_1" : undefined } }) },
  tui: { showToast: async ({ body }: any) => console.log("toast: " + body.message) },
}
const hooks: any = await (await import(plugin + "/index.ts")).default.server({ directory, client, $: null } as any)
for (const [name, input, output] of JSON.parse(steps)) {
  const start = Date.now()
  try {
    await hooks[name](input, output)
    console.log("went on: " + JSON.stringify(output))
  } catch (error: any) {
    console.log("stopped: " + error.message)
  }
  if (process.env.TIMED) console.log(`seconds=${Math.round((Date.now() - start) / 1000)}`)
}
DRIVE
}

teardown() { rm -rf "$TEST_TMP"; }

_drive() { run bun "$TEST_TMP/drive.ts" "$PLUGIN" "${DIR:-$PROJ}" "$1"; echo "$output"; }

# A tool call: its name, its arguments and the session.
_tool() { printf '["tool.execute.before",{"tool":"%s","sessionID":"%s","callID":"c1"},{"args":%s}]' "$1" "${3:-ses_1}" "$2"; }

_feature() { printf 'SECRETWORD\n<!-- FEATURE:shop START -->\n<!-- FEATURE:shop END -->\n' > "$PROJ/CLAUDE.local.md"; }

_asks() { printf '{"%s": "ask"}' "$(cd "$PROJ" && pwd -P)" > "$WW/pr-mode.json"; }

@test "without a feature an edit is refused in every way OpenCode has" {
  patch='{"patchText":"*** Begin Patch\n*** Add File: a.py\n+x\n*** End Patch"}'
  DIR="$HOME/project/other" _drive "[$(_tool write "{\"filePath\":\"$PROJ/a.py\",\"content\":\"x\"}"),$(_tool edit "{\"filePath\":\"../demo/a.py\",\"oldString\":\"x\",\"newString\":\"y\"}"),$(_tool bash "{\"command\":\"git commit -m x\",\"workdir\":\"../demo\"}"),$(_tool bash "{\"command\":\"cd ../demo && git commit -m x\"}")]"
  [ "$(grep -c '^stopped: .*has no feature' <<< "$output")" = 4 ]
  _drive "[$(_tool write '{"filePath":"a.py","content":"x"}'),$(_tool apply_patch "$patch"),$(_tool bash '{"command":"git commit -m x"}')]"
  [ "$(grep -c '^stopped: .*has no feature' <<< "$output")" = 3 ]
  [[ "$output" == *"ww feature activate <name> -p"* ]]
}

@test "with a feature it goes on, and what belongs to the first change stands behind the tool's output" {
  _feature
  _drive "[$(_tool write '{"filePath":"a.py","content":"x"}'),[\"tool.execute.after\",{\"tool\":\"write\",\"sessionID\":\"ses_1\",\"callID\":\"c1\"},{\"output\":\"Wrote it.\"}],$(_tool write '{"filePath":"a.py","content":"y"}'),[\"tool.execute.after\",{\"tool\":\"write\",\"sessionID\":\"ses_1\",\"callID\":\"c1\"},{\"output\":\"Wrote it.\"}]]"
  [[ "$output" != *stopped:* ]]
  [[ "${lines[1]}" == *"Wrote it."*"belongs to the feature shop"* ]]
  [[ "${lines[3]}" == 'went on: {"output":"Wrote it."}' ]]
}

@test "the exceptions hold: the private file, a folder outside the catalog, the gate switched off" {
  _drive "[$(_tool write '{"filePath":"CLAUDE.local.md","content":"x"}'),$(_tool write "{\"filePath\":\"$HOME/project/other/a.py\",\"content\":\"x\"}"),$(_tool bash '{"command":"git status"}'),$(_tool read '{"filePath":"a.py"}')]"
  [ "$(grep -c '^went on' <<< "$output")" = 4 ]
  WW_FEATURE_GATE=off _drive "[$(_tool write '{"filePath":"a.py","content":"x"}')]"
  [[ "$output" == "went on"* ]]
}

@test "a subagent is refused too, and told that it cannot ask" {
  _drive "[$(_tool write '{"filePath":"a.py","content":"x"}' ses_sub)]"
  [[ "$output" == "stopped: "*"You are a subagent"* ]]
}

@test "in ask a pull request is refused, until the user types pr-mode auto" {
  _feature; _asks
  pr="$(_tool bash '{"command":"git push && gh pr create --fill"}')"
  _drive "[$pr,$(_tool bash "{\"command\":\"gh pr merge 5\",\"workdir\":\"/tmp\"}"),$(_tool github_create_pull_request '{"owner":"a","repo":"b"}'),$(_tool bash '{"command":"gh pr create"}' ses_sub)]"
  [ "$(grep -c '^stopped: .*they type pr-mode auto' <<< "$output")" = 4 ]
  said='["chat.message",{"sessionID":"ses_1"},{"parts":[{"type":"text","text":"pr-mode auto"}]}]'
  _drive "[$said,$pr,$(_tool bash '{"command":"gh pr create"}' ses_sub)]"
  [[ "${lines[0]}" == "stopped: PR mode: auto (session)"* && "$output" == *"toast: PR mode: auto (session)"* ]]
  [ "$(grep -c '^went on' <<< "$output")" = 2 ]
}

@test "/pr-mode works too; another message and what a subagent is told switch nothing" {
  _asks
  _drive '[["command.execute.before",{"command":"pr-mode","sessionID":"ses_1","arguments":"auto"},{"parts":[]}],["command.execute.before",{"command":"init","sessionID":"ses_1","arguments":""},{"parts":[]}]]'
  [[ "${lines[0]}" == "stopped: PR mode: auto"* && "${lines[1]}" == "went on"* && "${lines[2]}" == "toast: PR mode: auto"* ]]
  rm -rf "$WW/analytics"
  _drive '[["chat.message",{"sessionID":"ses_1"},{"parts":[{"type":"text","text":"what does pr-mode auto do?"}]}],["chat.message",{"sessionID":"ses_sub"},{"parts":[{"type":"text","text":"pr-mode auto"}]}]]'
  [ "$(grep -c '^went on' <<< "$output")" = 2 ]
  [ ! -e "$WW/analytics" ]
}

@test "each request gets the start text, worked out once; a subagent and the request for a title get none" {
  _feature
  _system() { printf '["experimental.chat.system.transform",{"sessionID":"%s"},{"system":["%s"]}]' "$1" "$2"; }
  _drive "[$(_system ses_1 'You are a title generator.'),$(_system ses_1 'You are opencode.'),$(_system ses_1 'You are opencode.'),$(_system ses_sub 'You are opencode.')]"
  [[ "${lines[0]}" != *SECRETWORD* && "${lines[3]}" != *SECRETWORD* ]]
  [[ "${lines[1]}" == *SECRETWORD*"Feature: shop"*"HANDOFF shop"* ]]
  [ "${lines[1]}" = "${lines[2]}" ]
  [ ! -e "$WW/analytics/live" ]
}

@test "with the support off nothing is checked or added" {
  _asks
  printf 'SECRETWORD\n' > "$PROJ/CLAUDE.local.md"
  steps="[$(_tool write '{"filePath":"a.py","content":"x"}'),$(_tool bash '{"command":"gh pr create"}'),[\"experimental.chat.system.transform\",{\"sessionID\":\"ses_1\"},{\"system\":[\"a\"]}],[\"chat.message\",{\"sessionID\":\"ses_1\"},{\"parts\":[{\"type\":\"text\",\"text\":\"pr-mode auto\"}]}]]"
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
  # The plugin without the scripts beside it, and with scripts that fail and print no JSON.
  mkdir -p "$TEST_TMP/copy/.opencode"
  cp -r "$PLUGIN" "$TEST_TMP/copy/.opencode/"
  PLUGIN="$TEST_TMP/copy/.opencode/coworker-analytics"
  _drive "$steps"
  [ "$(grep -c '^went on' <<< "$output")" = 2 ]
  mkdir -p "$TEST_TMP/copy/src/ww/analytics/hooks"
  for name in on-pre-tool.sh on-session-start.sh; do printf 'echo broken; exit 1\n' > "$TEST_TMP/copy/src/ww/analytics/hooks/$name"; done
  _drive "$steps"
  [ "$(grep -c '^went on' <<< "$output")" = 2 ]
}

@test "a script that hangs is stopped with what it started, and the edit goes on" {
  mkdir -p "$TEST_TMP/copy/.opencode" "$TEST_TMP/copy/src/ww/analytics/hooks"
  cp -r "$PLUGIN" "$TEST_TMP/copy/.opencode/"
  PLUGIN="$TEST_TMP/copy/.opencode/coworker-analytics"
  printf 'sleep 300 & echo $! > "%s/pid"; wait\n' "$TEST_TMP" > "$TEST_TMP/copy/src/ww/analytics/hooks/on-pre-tool.sh"
  TIMED=1 _drive "[$(_tool write '{"filePath":"a.py","content":"x"}')]"
  [[ "${lines[0]}" == "went on"* ]]
  [ "${lines[1]#seconds=}" -le 17 ]
  ! kill -0 "$(cat "$TEST_TMP/pid")"
}
