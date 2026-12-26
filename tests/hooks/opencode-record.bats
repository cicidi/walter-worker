#!/usr/bin/env bats

# What the OpenCode plugin writes under ~/.coworker/analytics/sessions while a
# session runs. Drives .opencode/coworker-analytics/index.ts under bun with
# OpenCode-shaped calls (@opencode-ai/plugin 1.17.4).

setup() {
  command -v bun >/dev/null || skip "bun is not installed"
  TEST_TMP="$(mktemp -d)"
  export HOME="$TEST_TMP/home"
  mkdir -p "$HOME"
  PLUGIN="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)/.opencode/coworker-analytics/index.ts"
  cat > "$TEST_TMP/drive.ts" <<'DRIVE'
const plugin = (await import(process.argv[2])).default
const hooks: any = await plugin.server({ directory: "/p/my-app", $: null } as any)
await hooks.event({ event: { type: "session.created", properties: { info: { id: "ses_1" } } } })
await hooks["chat.message"](
  { sessionID: "ses_1" },
  { message: { id: "msg_1", role: "user" }, parts: [{ type: "text", text: "fix the login" }, { type: "text", text: "and test it" }] },
)
await hooks["experimental.session.compacting"]({ sessionID: "ses_1" }, { context: [] })
DRIVE
  bun "$TEST_TMP/drive.ts" "$PLUGIN"
  SESSION="$(echo "$HOME"/.coworker/analytics/sessions/*)"
}

teardown() {
  rm -rf "$TEST_TMP"
}

# OpenCode passes the parts beside the message, not in it.
@test "a message is recorded with its text" {
  run python3 -c 'import json,sys; r=json.loads(open(sys.argv[1]).readline()); print(r["type"], r["content"])' "$SESSION/messages.jsonl"
  [ "$output" = "user fix the login and test it" ]
}

# `coworker analytics once` skips these folders by the field ide; without it the
# session is imported a second time beside the copy from opencode.db.
@test "a compaction keeps the fields the session started with" {
  grep -q '^compacted: ' "$SESSION/session.yaml"
  grep -q '^ide: "opencode"$' "$SESSION/session.yaml"
  grep -q '^session_id: ' "$SESSION/session.yaml"
}
