import { spawn } from "child_process"
import { readFileSync } from "fs"
import { join } from "path"
import { coworkerBin } from "./session-end"

// The scripts that run as hooks in Claude Code and Codex. They hold the rules; nothing is decided here.
const SCRIPTS = join(import.meta.dir, "..", "..", "src", "ww", "analytics", "hooks")

// Whether walter-worker does anything in OpenCode: it is built, and `opencode.enabled` in coworker.yaml is on
// (ww/config.py, opencode_enabled). Read each time, so the switch on the Flags page holds at once.
export function isOn(): boolean {
  const bin = coworkerBin()
  if (!bin) return false
  try {
    const config: any = (globalThis as any).Bun.YAML.parse(readFileSync(join(bin, "..", "..", "coworker.yaml"), "utf8"))
    return /^(true|yes|on|1)$/i.test(String(config?.opencode?.enabled))
  } catch {
    return false
  }
}

// Seconds a script has. feature_gate.py waits up to 33 for a new worktree: for the command that gives it its feature,
// for git and for the handoff. A patch into two of them can take longer, and then goes on unchecked.
const LIMIT = 60

// Runs a script and beside it a shell that reads a pipe from OpenCode. The pipe ends when the time is over, when the
// user stops the call, or when OpenCode ends in whatever way. Then that shell ends the script with all it started:
// they are one process group.
const WATCHED = '(read -r _ <&3; kill -9 0) >/dev/null 2>&1 & exec 3<&-; bash "$0"; kill $!'

// What a script answers to `payload`. {} when it says nothing, fails or takes too long: OpenCode goes on in every case.
// {} too when `stop` comes; what follows then is for the caller to say.
export async function hook(script: string, payload: object, stop?: AbortSignal, limit = LIMIT): Promise<any> {
  if (stop?.aborted) return {}
  try {
    const said = await new Promise<string>((done) => {
      const child = spawn("bash", ["-c", WATCHED, join(SCRIPTS, script)], {
        detached: true,
        stdio: ["pipe", "pipe", "ignore", "pipe"],
      })
      const giveUp = () => end("")
      const timer = setTimeout(giveUp, limit * 1000)
      stop?.addEventListener("abort", giveUp)
      const end = (text: string) => {
        clearTimeout(timer)
        stop?.removeEventListener("abort", giveUp)
        child.stdio[3]?.destroy()
        done(text)
      }
      let text = ""
      child.stdout!.setEncoding("utf8").on("data", (part) => (text += part))
      child.on("error", giveUp).on("close", () => end(text))
      child.stdio[3]?.on("error", () => {})
      child.stdin!.on("error", () => {}) // the script ended without reading it all
      child.stdin!.end(JSON.stringify({ agent: "opencode", ...payload }))
    })
    return JSON.parse(said) ?? {}
  } catch {
    return {}
  }
}
