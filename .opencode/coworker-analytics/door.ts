import { randomBytes } from "crypto"
import { chmodSync, lstatSync, mkdirSync, readdirSync, realpathSync, unlinkSync } from "fs"
import { createServer, type Socket } from "net"
import { join } from "path"
import { isOn } from "./hook-scripts"
import { coworkerBin } from "./session-end"

// The door: a socket through which the dashboard asks which permissions are open, and allows or rejects one of them
// (web dashboard DSGN-EJ, DSGN-EL). Every program of this user can open it, so it takes these two answers and nothing
// else. `opencode_asks.py` is on its other side.

// The versions of OpenCode with which the requests, their content and the answers were tried.
const TRIED = ["1.19.5"]
const FORM = 1 // of the lines below; another one means that the dashboard and this plugin are of different versions
const LONGEST = 4096 // of a line, in bytes
const GUESTS = 8
const PATH = process.platform === "darwin" ? 103 : 107 // bytes the path of a socket may have
const NAME = /^(\d+)-[0-9a-f]{12}\.sock$/ // the process, and a random part

export type Desk = {
  open(session: string): Promise<object[]>
  reply(session: string, request: string, answer: "once" | "reject"): Promise<string> // "", or why not
}

// The reason why there is no door, which the card shows.
class No extends Error {}

async function version(client: any): Promise<string> {
  const read = async () => (await client._client.get({ url: "/global/health" })).data.version
  const late = new Promise<undefined>((done) => setTimeout(() => done(undefined), 30_000).unref?.())
  const said = await Promise.race([read().catch(() => undefined), late])
  if (!/^[\w.+-]{1,40}$/.test(said ?? "")) throw new No("the version of OpenCode is not known")
  return said
}

// The folder, for this user alone. One that was there keeps its rights until they are set, so they are read back.
function folder(): string {
  const at = join(realpathSync(join(coworkerBin()!, "..", "..")), "opencode")
  try {
    mkdirSync(at, { recursive: true, mode: 0o700 })
    const ours = () => {
      const is = lstatSync(at)
      return is.isDirectory() && is.uid === process.getuid!() ? is.mode & 0o777 : -1
    }
    if (ours() >= 0) chmodSync(at, 0o700)
    if (ours() === 0o700) return at
  } catch {}
  throw new No("~/.ww/opencode is not a folder of this user alone")
}

// A process that was killed leaves its socket.
function clean(at: string) {
  for (const name of readdirSync(at)) {
    const pid = Number(NAME.exec(name)?.[1])
    if (!pid) continue
    try {
      process.kill(pid, 0)
    } catch (error: any) {
      if (error.code !== "ESRCH") continue
      try {
        unlinkSync(join(at, name))
      } catch {}
    }
  }
}

const has = (said: any, ...names: string[]) =>
  Object.keys(said).sort().join() === names.sort().join() && names.every((name) => name === "form" || typeof said[name] === "string")

async function answer(line: Buffer, desk: Desk): Promise<object> {
  let said: any
  try {
    said = JSON.parse(line.toString("utf8"))
  } catch {}
  if (!said || typeof said !== "object") return { refused: "this is no line of the door" }
  if (said.form !== FORM) return { refused: "the dashboard and the plugin in OpenCode are of different versions" }
  if (!isOn()) return { refused: "walter-worker is switched off for OpenCode" }
  if (has(said, "form", "ask", "session") && said.ask === "open") return { open: await desk.open(said.session) }
  if (has(said, "form", "reply", "session", "request") && (said.reply === "once" || said.reply === "reject")) {
    const refused = await desk.reply(said.session, said.request, said.reply)
    return refused ? { refused } : { done: true }
  }
  return { refused: "the door takes only allow once and reject" }
}

// The time a guest has before it has sent a whole line, and the time the desk has to answer once it has.
// The second is REPLY_S in src/ww/dashboard/opencode_asks.py: a shorter time there would give up on an answer
// the door was still waiting for.
const IDLE = 2000
const WORK = 10_000

// One line in and one line out. A guest that says nothing is sent away after two seconds; once the whole line has
// come, the desk has WORK to answer it.
function receive(guest: Socket, desk: Desk, full: boolean) {
  let said = Buffer.alloc(0)
  let heard = false
  let timer = setTimeout(() => guest.destroy(), IDLE)
  const ended = () => clearTimeout(timer)
  const reply = (text: object) => {
    ended()
    guest.end(JSON.stringify({ form: FORM, ...text }) + "\n")
  }
  guest.on("close", ended)
  guest.on("data", (part: Buffer) => {
    if (heard) return
    if (full) {
      heard = true
      return reply({ refused: "too many ask at once" })
    }
    said = Buffer.concat([said, part])
    const end = said.indexOf("\n")
    if (end < 0 && said.length <= LONGEST) return
    heard = true
    ended()
    if (end < 0 || end > LONGEST) return reply({ refused: "the line has more than 4 kB" })
    timer = setTimeout(() => guest.destroy(), WORK)
    answer(said.subarray(0, end), desk)
      .catch(() => ({ refused: "the plugin in OpenCode could not answer" }))
      .then(reply)
      .catch(() => {})
  })
}

// Opens the door of a window in tmux. Gives the name of its socket, or why there is none.
export async function openDoor(client: any, desk: Desk, stopped: (close: () => void) => void): Promise<string> {
  let server: ReturnType<typeof createServer> | undefined
  let path: string | undefined
  let listening = false
  try {
    const is = await version(client)
    if (!TRIED.includes(is)) throw new No(`OpenCode ${is} was not tried`)
    const at = folder()
    clean(at)
    const name = `${process.pid}-${randomBytes(6).toString("hex")}.sock`
    path = join(at, name)
    if (Buffer.byteLength(path) > PATH) throw new No("the path of its socket is too long")
    let guests = 0
    server = createServer((guest) => {
      guest.on("error", () => {})
      guests++
      guest.on("close", () => guests--)
      receive(guest, desk, guests > GUESTS)
    })
    await new Promise<void>((done, failed) => server!.on("error", failed).listen(path, done))
    listening = true
    chmodSync(path, 0o600)
    server.unref() // it does not hold OpenCode
    const opened = server
    stopped(() => {
      if (opened.listening) opened.close()
    })
    return name
  } catch (error) {
    if (listening && server) {
      try {
        server.close()
      } catch {}
      try {
        if (path) unlinkSync(path)
      } catch {}
    }
    return error instanceof No ? error.message : "its socket could not be opened"
  }
}
