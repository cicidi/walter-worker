import { spawn } from "child_process"
import { mkdtempSync, writeFileSync } from "fs"
import { tmpdir } from "os"
import { basename, join } from "path"

// The session summary, as on-session-end.sh runs it for Claude Code: memory
// capture (one 15-20 s LLM call), then memory close to fold it into the graph.
//
// OpenCode has no session-end event. The plugin's dispose hook fires once when
// OpenCode quits (end of `opencode run`, /exit, ctrl+c, closed terminal), and
// the process is gone moments later. So the work starts here in a session of
// its own that outlives OpenCode, and this returns at once.
//
// capture reads {session_id, transcript_path} on stdin. OpenCode keeps its
// transcript in a database, so the detached run first writes it to a file with
// `opencode export`, once this process has let go.
const RUN =
  '"$1" export "$2" > "$3/transcript.json" 2>/dev/null && ' +
  'coworker memory capture < "$3/payload.json"; coworker memory close; rm -rf "$3"'

// process.execPath is the opencode binary that wrote the session; under a
// plain runtime (bun in tests, a source checkout) fall back to PATH.
function opencodeBin(): string {
  return basename(process.execPath).startsWith("opencode") ? process.execPath : "opencode"
}

export function summarise(sessionID: string, cwd: string): void {
  const dir = mkdtempSync(join(tmpdir(), "coworker-session-end."))
  const payload = {
    session_id: sessionID,
    transcript_path: join(dir, "transcript.json"),
    cwd,
    hook_event_name: "SessionEnd",
  }
  writeFileSync(join(dir, "payload.json"), JSON.stringify(payload))
  spawn("sh", ["-c", RUN, "sh", opencodeBin(), sessionID, dir], {
    detached: true,
    stdio: "ignore",
  }).unref()
}
