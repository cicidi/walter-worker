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

// What a script answers to `payload`. {} when it says nothing, fails, or takes longer than `seconds`: OpenCode
// goes on in every case. It runs in a process group of its own, so that all it started ends with it.
export async function hook(script: string, payload: object, seconds = 15): Promise<any> {
  try {
    const said = await new Promise<string>((done) => {
      const child = spawn("bash", [join(SCRIPTS, script)], { detached: true, stdio: ["pipe", "pipe", "ignore"] })
      const timer = setTimeout(() => {
        try {
          process.kill(-child.pid!, "SIGKILL")
        } catch {}
        done("")
      }, seconds * 1000)
      const end = (text: string) => {
        clearTimeout(timer)
        done(text)
      }
      let text = ""
      child.stdout.setEncoding("utf8").on("data", (part) => (text += part))
      child.on("error", () => end("")).on("close", () => end(text))
      child.stdin.on("error", () => {}) // the script ended without reading it all
      child.stdin.end(JSON.stringify({ agent: "opencode", ...payload }))
    })
    return JSON.parse(said) ?? {}
  } catch {
    return {}
  }
}
