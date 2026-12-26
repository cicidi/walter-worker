import { spawn } from "child_process"
import { accessSync, constants, mkdtempSync, writeFileSync } from "fs"
import { homedir, tmpdir } from "os"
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
  '"$4" memory capture < "$3/payload.json"; "$4" memory close; rm -rf "$3"'

// The program built in ~/.coworker/bin, the one the Claude Code hooks call
// (common.sh). One of the same name on the PATH is never run. A build from before
// the name ww has only the old one. Null until the build exists; the plugin then runs nothing.
export function coworkerBin(): string | null {
  for (const name of ["ww", "coworker"]) {
    const bin = join(homedir(), ".coworker", "bin", name)
    try {
      accessSync(bin, constants.X_OK)
      return bin
    } catch {}
  }
  return null
}

// process.execPath is the opencode binary that wrote the session; under a
// plain runtime (bun in tests, a source checkout) fall back to PATH.
function opencodeBin(): string {
  return basename(process.execPath).startsWith("opencode") ? process.execPath : "opencode"
}

export function summarise(sessionID: string, cwd: string): void {
  const coworker = coworkerBin()
  if (!coworker) return
  const dir = mkdtempSync(join(tmpdir(), "coworker-session-end."))
  const payload = {
    session_id: sessionID,
    transcript_path: join(dir, "transcript.json"),
    cwd,
    hook_event_name: "SessionEnd",
  }
  writeFileSync(join(dir, "payload.json"), JSON.stringify(payload))
  spawn("sh", ["-c", RUN, "sh", opencodeBin(), sessionID, dir, coworker], {
    detached: true,
    stdio: "ignore",
  }).unref()
}
