#!/usr/bin/env bats

# The OpenCode plugin writes nothing of its own while a session runs: sessions come
# from opencode.db (analytics-listener QUES-S). Drives .opencode/coworker-analytics/index.ts
# under bun with OpenCode-shaped calls (@opencode-ai/plugin 1.17.4).

setup() {
  command -v bun >/dev/null || skip "bun is not installed"
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  mkdir "$HOME"
  # OpenCode's plugin calls our program by the old name of the folder, on every machine (walter-worker DSGN-L):
  # here it is the link that a new machine has.
  . "$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/src/coworker/analytics/hooks/places.sh"
  ww_make_folder
  LINK="$_ww_old"
  [ -L "$LINK" ]
  mkdir -p "$LINK/bin"
  printf '#!/bin/sh\n' > "$LINK/bin/coworker"
  chmod +x "$LINK/bin/coworker"
  PLUGIN="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/.opencode/coworker-analytics/index.ts"
  cat > "$TEST_TMP/drive.ts" <<'DRIVE'
// OpenCode passes Bun's shell; this one prints what it is asked to run.
const $: any = { nothrow: () => (text: any, ...v: any[]) => { console.log(String.raw({ raw: text }, ...v)); return { quiet() {} } } }
const plugin = (await import(process.argv[2])).default
const hooks: any = await plugin.server({ directory: "/p/my-app", $ } as any)
await hooks.event({ event: { type: "session.created", properties: { info: { id: "ses_1" } } } })
await hooks["chat.message"]?.(
  { sessionID: "ses_1" },
  { message: { id: "msg_1", role: "user" }, parts: [{ type: "text", text: "fix the login" }] },
)
await hooks["tool.execute.before"]?.({ tool: "bash", callID: "c1" }, { args: { command: "ls" } })
await hooks["tool.execute.after"]?.({ tool: "bash", callID: "c1" }, { output: "a", metadata: {} })
await hooks["experimental.session.compacting"]({ sessionID: "ses_1" }, { context: [] })
DRIVE
  bun "$TEST_TMP/drive.ts" "$PLUGIN" > "$TEST_TMP/calls"
}

teardown() {
  rm -rf "$TEST_TMP"
}

@test "a session leaves no folder under analytics/sessions" {
  [ ! -e "$LINK/analytics" ]
}

@test "a compaction still asks for the state file to be updated" {
  [ "$(cat "$TEST_TMP/calls")" = "$LINK/bin/coworker state-update" ]
}
