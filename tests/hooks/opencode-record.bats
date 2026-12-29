#!/usr/bin/env bats

# The OpenCode plugin records nothing of what is said and done: sessions come
# from opencode.db (analytics-listener QUES-S). It keeps the state for the Live page
# and the process (web dashboard DSGN-EH), and no session.yaml, so nothing is imported twice. Drives .opencode/coworker-analytics/index.ts
# under bun with OpenCode-shaped calls (@opencode-ai/plugin 1.17.4).

setup() {
  command -v bun >/dev/null || skip "bun is not installed"
  # Bun 1.3.14 closes the pipe of an earlier script once more when it collects garbage, and with it, now and then, that of a
  # script that runs, which then ends. Bun 1.4.4, which is inside OpenCode 1.19.5, does not.
  export BUN_JSC_useGC=false
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  mkdir "$HOME"
  # OpenCode's plugin calls our program by the old name of the folder, on every machine (walter-worker DSGN-L):
  # here it is the link that a new machine has.
  . "$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/src/ww/analytics/hooks/places.sh"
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
process.argv = ["bun", "/$bunfs/root/src/cli/tui/worker.js"]
const client = { session: { get: async ({ path }: any) => ({ data: { id: path.id } }), messages: async () => ({ data: [] }) } }
const hooks: any = await plugin.server({ directory: "/", client, $ } as any)
await import(process.env.LIVE!)
await new Promise((done) => setTimeout(done, 20)) // the plugin does not wait for that file, so what comes before is left out
await hooks.event({ event: { type: "session.created", properties: { info: { id: "ses_1" } } } })
await hooks["chat.message"]?.(
  { sessionID: "ses_1" },
  { message: { id: "msg_1", role: "user" }, parts: [{ type: "text", text: "fix the login" }] },
)
await hooks.event({ event: { type: "session.status", properties: { sessionID: "ses_1", status: { type: "busy" } } } })
await hooks["tool.execute.before"]?.({ tool: "bash", sessionID: "ses_1", callID: "c1" }, { args: { command: "ls" } })
await hooks["tool.execute.after"]?.({ tool: "bash", sessionID: "ses_1", callID: "c1" }, { output: "a", metadata: {} })
await hooks["experimental.session.compacting"]({ sessionID: "ses_1" }, { context: [] })
DRIVE
  printf 'opencode:\n  enabled: true\n' > "$LINK/coworker.yaml"
  LIVE="${PLUGIN%/*}/live.ts" bun "$TEST_TMP/drive.ts" "$PLUGIN" > "$TEST_TMP/calls"
}

teardown() {
  rm -rf "$TEST_TMP"
}

@test "a session leaves its state and its process, and nothing of what was said to import" {
  [ "$(cd "$LINK/analytics" && find . -type f | sort | tr '\n' ' ')" = "./live/ses_1 ./sessions/ses_1/process " ]
}

@test "a compaction still asks for the state file to be updated" {
  [ "$(cat "$TEST_TMP/calls")" = "$LINK/bin/coworker state-update" ]
}
