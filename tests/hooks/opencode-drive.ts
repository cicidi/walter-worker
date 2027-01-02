// Drives the plugin in the folder <plugin> as OpenCode 1.19.5 does: bun opencode-drive.ts <plugin> <folder> <steps>
//
// A step is [hook, input, output]; the driver prints what each one ended with. & before a hook does not wait for it.
// ["sh", command] runs a command while everything else stands still, and ["do", command] while the plugin goes on.
// ["wait", ms] lets time pass, ["clock", ms] sets the clock that far off, ["say", text] is what the model said last, and
// ["die"] kills the driver. ["ask", name, session, request, call] is a tool call that asks, as it was recorded in
// tests/python/fixtures/live_opencode. FAST=10 lets the plugin's time limits pass ten times as fast,
// and with FAST_LIMIT=30000 only the limit of 30000 ms.
//
// START says how OpenCode was started: "window", or the words behind `opencode`. Without it the plugin sees the driver's
// own command, which is none of them. VERSION is the version it gives; "none" gives no answer. GETUID is who runs it.
// <steps> is JSON, or @ and the file it stands in. TIMES=1 prints behind each hook that is waited for how many milliseconds OpenCode would have waited, and when it ended.
import { execSync, spawnSync } from "child_process"
import { readFileSync } from "fs"
import { join } from "path"
const [plugin, directory, steps] = process.argv.slice(2)
const start = process.env.START
if (start === "window") {
  process.argv = ["bun", "/$bunfs/root/src/cli/tui/worker.js"]
  for (const name of ["uncaughtException", "unhandledRejection"]) // as its worker.js does
    process.on(name, (error: any) => console.log("not caught: " + error.message))
} else if (start) process.argv = ["bun", "/$bunfs/root/opencode", ...start.split(" ")]
if (process.env.GETUID) process.getuid = () => Number(process.env.GETUID)
const wait = setTimeout
const only = Number(process.env.FAST_LIMIT)
if (process.env.FAST)
  (globalThis as any).setTimeout = (what: any, ms: number, ...more: any[]) =>
    wait(what, !only || ms === only ? ms / Number(process.env.FAST) : ms, ...more)
let asked = 0
let last = "Done."
const client = {
  session: {
    // ses_sub and ses_sub2 were started by ses_1. Nothing is known of ses_lost, of ses_mute no answer comes, and
    // ses_late is known from the second question on.
    get: async ({ path: { id } }: any) => {
      if (id === "ses_lost" || (id === "ses_late" && !asked++)) return { error: { name: "NotFoundError" } }
      if (id === "ses_mute") await new Promise(() => {})
      return { data: { id, parentID: id.startsWith("ses_sub") ? "ses_1" : undefined } }
    },
    messages: async () => ({ data: [{ info: { role: "assistant" }, parts: [{ type: "text", text: last }] }] }),
  },
  _client: {
    get: async ({ url }: any) => {
      if (process.env.VERSION === "none") await new Promise(() => {})
      return { data: url === "/global/health" ? { healthy: true, version: process.env.VERSION ?? "1.19.5" } : undefined }
    },
  },
  // per_gone was answered in the window a moment ago, and with per_bad the call fails. To a path that it does not know,
  // as another version might with per_page, OpenCode answers 200 and a web page.
  postSessionIdPermissionsPermissionId: async ({ path, body }: any) => {
    console.log(`reply: ${path.id} ${path.permissionID} ${JSON.stringify(body)}`)
    if (path.permissionID === "per_bad") throw new Error("the call failed")
    if (path.permissionID === "per_page") return { data: "<!doctype html>" }
    // per_slow takes longer than the idle time of the door, and the answer still reaches the guest.
    if (path.permissionID === "per_slow") {
      await new Promise((done) => wait(done, 2600))
      return { data: true }
    }
    // per_stuck never answers: the door's time for the desk to answer has to end the wait.
    if (path.permissionID === "per_stuck") return new Promise(() => {})
    return path.permissionID === "per_gone" ? { error: { name: "NotFoundError" } } : { data: true }
  },
  tui: { showToast: async ({ body }: any) => console.log("toast: " + body.message) },
}
const hooks: any = await (await import(plugin + "/index.ts")).default.server({ directory, client, $: null } as any)
// OpenCode does not wait for live.ts, and neither does the plugin; the steps begin when it is there.
if (start) {
  await Promise.race([import(plugin + "/live.ts").catch(() => {}), new Promise((done) => wait(done, 1000))])
  await new Promise((done) => wait(done, 20))
}
for (const [name, input, output, ...more] of JSON.parse(steps.startsWith("@") ? readFileSync(steps.slice(1), "utf8") : steps)) {
  if (name === "sh") {
    execSync(input, { stdio: "inherit" })
    continue
  }
  if (name === "do") {
    console.log(await new Response((globalThis as any).Bun.spawn(["bash", "-c", input]).stdout).text())
    continue
  }
  if (name === "say") {
    last = input
    continue
  }
  if (name === "ask") {
    const said = JSON.parse(readFileSync(join(import.meta.dir, "../python/fixtures/live_opencode", input + ".json"), "utf8"))
    const [sessionID, id, callID] = [output, more[0], more[1] ?? "c1"]
    await hooks["tool.execute.before"]({ tool: said.tool, sessionID, callID }, { args: said.args })
    const properties = { ...said.request, id, sessionID, tool: { ...said.request.tool, callID } }
    await hooks.event({ event: { type: said.event, properties } })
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
  const began = performance.now()
  try {
    await hooks[name]?.(input, output)
    console.log("went on: " + JSON.stringify(output))
  } catch (error: any) {
    console.log("stopped: " + error.message)
  }
  if (process.env.TIMES) console.log(`took: ${name} ${performance.now() - began} ${Date.now()}`)
}
// The scripts that write the state run on for a moment. A door that was knocked at can hold bun after them.
if (start) {
  for (let quiet = 0; quiet < 3; await new Promise((done) => wait(done, 50)))
    quiet = spawnSync("pgrep", ["-P", String(process.pid)]).status === 0 ? 0 : quiet + 1
  process.exit()
}
