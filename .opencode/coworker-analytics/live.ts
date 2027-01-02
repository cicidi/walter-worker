import { execFile } from "child_process"
import { type Desk, openDoor } from "./door"
import { hook, isOn } from "./hook-scripts"

// The card of a session on the Live page (web dashboard DSGN-EH, DSGN-EI), and what its door gives out. index.ts loads this beside its own work and
// tells it what happens; nothing in OpenCode waits for it, and without it everything else goes on.

// Seconds the script has that writes the state.
const LIMIT = 5

// What says most about a call, as in record.py. A command is not among them: it can hold a secret.
const TELLING = ["description", "filePath", "pattern", "name", "query", "url", "path"]

export type Call = { tool: string; args: any }
// Something the user is asked: a permission, or a question of the agent.
export type Asked = { id: string; session: string; top: string; tool: string; detail: string; call?: Call; request?: any }

// Every sign that can end a line or is not seen is a space: a value cannot name another field or folder.
const oneLine = (text: any, most: number) => [...String(text ?? "").replace(/[\s\u0085\u001c-\u001f]+/g, " ").trim()].slice(0, most).join("")

// "window": OpenCode with its screen. There a plugin runs in a second thread, which has a command of its own.
// "server": one that can have many windows or none. null: no card, as for `opencode run`, which is made for scripts.
export function started(argv = process.argv): "window" | "server" | null {
  if (argv[1]?.endsWith("/tui/worker.js")) return "window"
  return ["serve", "web", "acp"].includes(argv[2]) ? "server" : null
}

// What a program prints; nothing when it fails.
const asked = (program: string, ...args: string[]) =>
  new Promise<string>((done) => {
    execFile(program, args, { timeout: 2000 }, (error, said) => done(error ? "" : said.trim()))
  })

// Whether this process stands in the tmux pane that TMUX_PANE names: a terminal program started from tmux hands the
// name on to other terminals (ARD-EC).
async function inPane(): Promise<boolean> {
  const pane = process.env.TMUX_PANE
  if (!pane) return false
  const [there, here] = await Promise.all([
    asked("tmux", "display-message", "-p", "-t", pane, "#{pane_tty}"),
    asked("ps", "-o", "tty=", "-p", String(process.pid)),
  ])
  return here !== "" && there === `/dev/${here}`
}

function purpose({ tool, args }: Call): string {
  if (tool === "apply_patch") return oneLine(/^\*\*\* \w+ File: (.+)$/m.exec(args?.patchText)?.[1], 80)
  return oneLine(TELLING.map((name) => args?.[name]).find((value) => typeof value === "string" && value.trim()), 80)
}

export function start(input: any, topOf: (id: string) => Promise<string | null>) {
  const kind = started()
  if (!kind) return null

  // The state of each main session as it was last written. One that ended is not in it.
  const cards = new Map<string, "working" | "waiting" | "idle">()
  const prompts = new Map<string, string>() // typed, and the turn has not started yet
  const calls = new Map<string, Call>() // those that run, by session and call
  const open: Asked[] = [] // in the order they were asked
  const agents = new Map<string, string>() // the name of each subagent
  let tmux = false
  let door = kind === "server" ? "it runs as a server, which can have many windows" : ""

  // Everything goes through here one after another, in the order of the events. An event whose main session OpenCode
  // does not tell is left out.
  let line: Promise<unknown> = kind === "window" ? inPane().then((is) => (tmux = is)) : Promise.resolve()
  if (kind === "window")
    void line
      .then(async () => (door = tmux ? await openDoor(input.client, desk, (close) => (shut = close)) : "it does not run in a tmux pane"))
      .catch(() => (door = "its socket could not be opened"))
  function inTurn(session: string, what: (top: string) => unknown) {
    line = line
      .then(async () => {
        const top = await topOf(session)
        if (top) await what(top)
      })
      .catch(() => {})
  }

  // What the dashboard can ask for and do. That a request is one of the card's is checked here: OpenCode asks only that
  // the session exists, and then goes by the id of the request.
  let shut = () => {}
  const desk: Desk = {
    async open(main) {
      await line
      return open
        .filter((one) => one.top === main && one.request)
        .map(({ session, call, detail, request }) => ({
          request,
          tool: call?.tool,
          detail,
          args: call?.tool === "bash" ? call.args : undefined,
          subagent: session === main ? undefined : (agents.get(session) ?? ""),
        }))
    },
    async reply(main, id, response) {
      await line
      const one = open.find((one) => one.id === id && one.top === main && one.request)
      if (one) {
        const path = { id: one.session, permissionID: id }
        const { data } = await input.client.postSessionIdPermissionsPermissionId({ path, body: { response } })
        if (data === true) return ""
        inTurn(one.session, (top) => {
          drop((other) => other === one)
          settle(top)
        })
      }
      return "the request is no longer open"
    },
  }

  // The scripts run one after another too, but events do not wait for them. A tool call takes the place of an older one
  // of its session that no script has begun, so the row stays short.
  const row: any[] = []
  let running = false
  function write(top: string, event: string, more: object = {}) {
    // The process stands beside the record: from the first event of a session on, and anew at each prompt.
    const pid = event === "prompt" || !cards.has(top) ? process.pid : undefined
    const step = { cwd: input.directory, pid, tmux, door, ...more }
    if (!isOn()) {
      for (const id of cards.keys()) row.push({ session_id: id, event: "end", ...step })
      cards.clear()
    } else {
      const older = event === "tool-start" ? row.findIndex((one) => one.session_id === top && one.event === event) : -1
      if (older >= 0) row.splice(older, 1)
      row.push({ session_id: top, event, ...step })
      if (event === "end") cards.delete(top)
      else cards.set(top, event === "stop" ? "idle" : event === "ask" ? "waiting" : "working")
    }
    if (!running) void run()
  }
  async function run() {
    running = true
    for (let step; (step = row.shift()); ) await hook("on-opencode.sh", step, undefined, LIMIT)
    running = false
  }

  const asks = (one: Asked) => write(one.top, "ask", { tool: one.tool, detail: one.detail })

  // An answer was given, or what asked is gone: the next request of the card is shown, or the turn runs on.
  function settle(top: string) {
    if (cards.get(top) !== "waiting") return
    const next = open.find((one) => one.top === top)
    if (next) asks(next)
    else write(top, "tool-end")
  }

  function drop(is: (one: Asked) => boolean) {
    for (let n = open.length; n--; ) if (is(open[n])) open.splice(n, 1)
  }

  // A session is at rest or gone. OpenCode takes its requests off the list without an event when their call was stopped.
  function over(session: string) {
    drop((one) => one.session === session)
    for (const key of calls.keys()) if (key.startsWith(session + " ")) calls.delete(key)
  }

  // What the model said last. It is not waited for without end, as nothing else is written meanwhile.
  async function reply(session: string): Promise<string> {
    const read = async () => {
      const { data } = await input.client.session.messages({ path: { id: session }, query: { limit: 1 } })
      const last = data?.at(-1)
      if (last?.info.role !== "assistant") return ""
      return last.parts.filter((part: any) => part.type === "text").map((part: any) => part.text).join("\n\n")
    }
    return Promise.race([read().catch(() => ""), new Promise<string>((done) => setTimeout(() => done(""), 3000))])
  }

  function busy(session: string, top: string) {
    if (session !== top || open.some((one) => one.top === top)) return
    const prompt = prompts.get(top)
    if (prompt === undefined && cards.get(top) === "working") return
    prompts.delete(top)
    // No window shows a session at rest any more when another one of this window gets a prompt.
    if (kind === "window") for (const [id, state] of cards) if (id !== top && state === "idle") write(id, "end")
    write(top, prompt === undefined ? "wake" : "prompt", { text: prompt })
  }

  // Two events tell that a session is at rest; the second changes nothing.
  async function rest(session: string, top: string) {
    over(session)
    if (session !== top) return settle(top)
    if (cards.has(top) && cards.get(top) !== "idle") write(top, "stop", { last_assistant_message: await reply(top) })
  }

  function ask(session: string, id: string, callID: string | undefined, question?: string, request?: any) {
    inTurn(session, (top) => {
      const call = calls.get(`${session} ${callID}`)
      const tool = question === undefined ? (call?.tool ?? request.permission) : "question"
      const detail = question ?? (call ? purpose(call) : "")
      open.push({ id, session, top, tool, detail: oneLine(detail, 600), call, request })
      // The state names the request that is shown, which is the first one until it is answered.
      asks(open.find((one) => one.top === top)!)
    })
  }

  return {
    said(session: string, agent: string | undefined, parts: any[]) {
      inTurn(session, (top) => {
        if (session !== top) agents.set(session, agent ?? "")
        const typed = parts.filter((part) => part.type === "text" && !part.synthetic).map((part) => part.text)
        if (session === top) prompts.set(top, oneLine(typed.join(" "), 200))
      })
    },

    before(tool: string, session: string, callID: string, args: any) {
      inTurn(session, (top) => {
        calls.set(`${session} ${callID}`, { tool, args })
        if (!open.some((one) => one.top === top)) write(top, "tool-start", { tool, detail: purpose({ tool, args }) })
      })
    },

    after(session: string, callID: string) {
      inTurn(session, () => calls.delete(`${session} ${callID}`))
    },

    event({ type, properties: about }: any) {
      const session = about?.sessionID
      if (type === "session.status" && about.status.type !== "idle") inTurn(session, (top) => busy(session, top))
      else if (type === "session.idle" || type === "session.status") inTurn(session, (top) => rest(session, top))
      else if (type === "permission.asked") ask(session, about.id, about.tool?.callID, undefined, about)
      else if (type === "question.asked")
        ask(session, about.id, undefined, about.questions.map((one: any) => one.question).join(" · "))
      else if (["permission.replied", "question.replied", "question.rejected"].includes(type))
        inTurn(session, (top) => {
          drop((one) => one.id === about.requestID)
          settle(top)
        })
      else if (type === "session.error" && session)
        inTurn(session, (top) => {
          over(session)
          settle(top)
        })
      else if (type === "session.deleted")
        inTurn(about.info.parentID ?? about.info.id, (top) => {
          over(about.info.id)
          if (about.info.parentID) settle(top)
          else if (cards.has(top)) write(top, "end")
        })
    },

    stop() {
      shut()
    },
  }
}
