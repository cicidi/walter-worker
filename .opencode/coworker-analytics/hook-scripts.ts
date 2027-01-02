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
export const LIMIT = 60

// A check that died by a signal before it said a word, again and again: the call may not go on.
export class Unchecked extends Error {}

// Runs a script and beside it a shell that reads a pipe from OpenCode. The pipe ends when the time is over, when the
// user stops the call, or when OpenCode ends in whatever way. Then that shell ends the script with all it started:
// they are one process group.
const WATCHED = '(read -r _ <&3; kill -9 0) >/dev/null 2>&1 & exec 3<&-; bash "$0"; st=$?; kill $! >/dev/null 2>&1; exit "$st"'

type Spoken = { text: string; killed: boolean }

function speak(script: string, payload: object, stop: AbortSignal | undefined, limit: number): Promise<Spoken> {
  return new Promise((done) => {
    const child = spawn("bash", ["-c", WATCHED, join(SCRIPTS, script)], {
      detached: true,
      stdio: ["pipe", "pipe", "ignore", "pipe"],
    })
    let text = ""
    let ended = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const end = (killed: boolean, ok = true) => {
      if (ended) return
      ended = true
      clearTimeout(timer)
      stop?.removeEventListener("abort", giveUp)
      child.stdio[3]?.destroy()
      done({ text: ok ? text : "", killed })
    }
    const giveUp = () => end(false, false)
    timer = setTimeout(giveUp, limit * 1000)
    stop?.addEventListener("abort", giveUp)
    child.stdout!.setEncoding("utf8").on("data", (part) => (text += part))
    // Killed by a signal on its own, before it said a word: cut off, not a hang (the timer is not up) and not
    // a failure that answered (the shell says so itself).
    child.on("error", giveUp).on("close", (code, signal) => {
      if (!ended && code === null && signal !== null && text === "") return end(true)
      end(false, code === 0)
    })
    child.stdio[3]?.on("error", () => {})
    child.stdin!.on("error", () => {}) // the script ended without reading it all
    child.stdin!.end(JSON.stringify({ agent: "opencode", ...payload }))
  })
}

// What a script answers to `payload`. {} when it says nothing, fails or takes too long: OpenCode goes on in every case.
// {} too when `stop` comes; what follows then is for the caller to say. A script that is cut off is tried again, up to
// `tries` times. With more than one try, a script that never answered throws Unchecked, so that a call is not made.
export async function hook(script: string, payload: object, stop?: AbortSignal, limit = LIMIT, tries = 1): Promise<any> {
  if (stop?.aborted) return {}
  for (let n = 1; n <= tries; n++) {
    const said = await speak(script, payload, stop, limit)
    if (said.killed) {
      if (tries <= 1) return {}
      if (n < tries) continue
      throw new Unchecked("This call could not be checked, so it may not run. If nobody can answer here, stop and report it.")
    }
    try {
      return JSON.parse(said.text) ?? {}
    } catch {
      return {}
    }
  }
  return {}
}
