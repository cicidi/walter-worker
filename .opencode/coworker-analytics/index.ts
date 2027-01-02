import type { Hooks, PluginInput } from "@opencode-ai/plugin"
import { statSync } from "fs"
import { dirname, isAbsolute, join, resolve } from "path"
import { hook, isOn, LIMIT, Unchecked } from "./hook-scripts"
import { loaded, stillHere } from "./mark"
import { coworkerBin, summarise } from "./session-end"

// The only file that knows OpenCode's names (walter-worker DSGN-N). Tried with OpenCode 1.19.5.
//
// What was said and done is not written here: `ww analytics` reads it from
// OpenCode's own opencode.db (analytics-listener QUES-S).

// A tool call under the names of Claude Code, which the hook scripts know; null when they have nothing to say to it.
// Paths are made absolute here, as OpenCode does it: a ~ is a name like any other, and the scripts would expand it.
function asOurs(tool: string, args: any, folder: string) {
  if (tool === "write" || tool === "edit")
    return {
      tool_name: tool === "write" ? "Write" : "Edit",
      tool_input: { file_path: isAbsolute(args.filePath) ? args.filePath : join(folder, args.filePath) },
    }
  if (tool === "apply_patch") return { tool_name: tool, tool_input: { command: args.patchText } }
  if (tool === "bash") {
    // The scripts follow a cd, and judge a call that left every repository by the folder of the session.
    const cd = args.workdir ? `cd '${resolve(folder, args.workdir).replaceAll("'", "'\\''")}'\n` : ""
    return { tool_name: "Bash", tool_input: { command: cd + args.command } }
  }
  // A tool of an MCP server is called <server>_<tool>.
  if (tool.includes("pull_request")) return { tool_name: `mcp__${tool}`, tool_input: args }
  return null
}

export default {

  id: "coworker-analytics",

  server(input: PluginInput): Hooks {
    const $ = input.$
    void loaded(input.client)
    // Sessions that finished a turn in this process, summarised once on quit.
    // Subagent sessions are part of their parent's, as in Claude Code.
    const toSummarise = new Set<string>()
    const subagents = new Set<string>()
    const tops = new Map<string, string>()
    const starts = new Map<string, { files: string; text: Promise<string> }>()
    // What the scripts said to calls that go on, for each session, until one of its tools has an output. A tool that
    // fails has none.
    const notes = new Map<string, string[]>()
    // For each session what tells its running calls that the user stopped them. The calls after that get a new one.
    const stops = new Map<string, AbortController>()

    // The session the user talks to: a subagent is a session with a parent. null when OpenCode does not say;
    // it is then asked again the next time.
    async function topOf(id: string): Promise<string | null> {
      const known = tops.get(id)
      if (known) return known
      const find = async () => {
        for (let at = id; ; ) {
          const { data } = await input.client.session.get({ path: { id: at } })
          if (!data?.id) return null
          if (!data.parentID) return at
          at = data.parentID
        }
      }
      const late = new Promise<null>((done) => setTimeout(() => done(null), 3000))
      const top = await Promise.race([find().catch(() => null), late])
      if (top) tops.set(id, top)
      return top
    }

    // The card of a session on the Live page (live.ts). It is loaded beside this and never waited for, and what goes
    // wrong in it ends here: OpenCode leaves out a plugin that throws at load, and with it the rules below.
    let live: any
    import("./live").then((part) => (live = part.start(input, topOf))).catch(() => {})
    function tell(what: "said" | "before" | "after" | "event" | "stop", ...about: any[]) {
      try {
        Promise.resolve(live?.[what](...about)).catch(() => {})
      } catch {}
    }

    // What on-pre-tool.sh says to a call. An error of ours lets it go on, so only a refusal stops a call.
    async function judged(tool: string, id: string, args: any, stop: AbortSignal): Promise<any> {
      try {
        const call = asOurs(tool, args, input.directory)
        if (!call || !isOn()) return {}
        const top = await topOf(id)
        const agent = !top || top === id ? {} : { agent_id: id }
        const payload = { session_id: top ?? id, ...call, cwd: input.directory, ...agent }
        const said = await hook("on-pre-tool.sh", payload, stop, LIMIT, 5)
        return said.hookSpecificOutput ?? {}
      } catch (error) {
        // A check that was cut off as often as it was tried: the call may not go on.
        if (error instanceof Unchecked) return { permissionDecision: "deny", permissionDecisionReason: error.message }
        return {}
      }
    }

    // Changes when a private file, under its new or its old name, of the session's folder or of one above it does. The
    // user's own AGENTS.md can be one too (walter-worker ARD-AL); one that git tracks only makes the script run once more.
    function privateFiles(): string {
      const found = []
      for (let at = input.directory; ; at = dirname(at)) {
        for (const name of ["AGENTS.local.md", "AGENTS.md", "CLAUDE.local.md"]) {
          const file = statSync(join(at, name), { throwIfNoEntry: false })
          if (file) found.push(join(at, name), file.mtimeMs, file.size)
        }
        if (dirname(at) === at) return found.join(" ")
      }
    }

    // Worked out once, and again when the private file changed: the user gave the folder a feature, for example.
    async function startText(id: string): Promise<string> {
      if ((await topOf(id)) !== id) return ""
      const files = privateFiles()
      if (starts.get(id)?.files !== files) {
        const said = hook("on-session-start.sh", { session_id: id, cwd: input.directory })
        starts.set(id, { files, text: said.then((all) => all.hookSpecificOutput?.additionalContext ?? "") })
      }
      return starts.get(id)!.text
    }

    return {
      async "tool.execute.before"({ tool, sessionID, callID }, { args }) {
        if (!stops.has(sessionID)) stops.set(sessionID, new AbortController())
        const stop = stops.get(sessionID)!.signal
        const said = await judged(tool, sessionID, args, stop)
        // OpenCode calls the tool also when the user stopped the session while the script ran.
        if (stop.aborted) throw new Error("The user stopped this call.")
        if (said.permissionDecision === "deny") throw new Error(said.permissionDecisionReason)
        if (said.additionalContext) notes.set(sessionID, [...(notes.get(sessionID) ?? []), said.additionalContext])
        tell("before", tool, sessionID, callID, args)
      },

      async "tool.execute.after"({ sessionID, callID }, output) {
        tell("after", sessionID, callID)
        const said = notes.get(sessionID)
        if (!said || typeof output?.output !== "string") return
        output.output += `\n\n${said.join("\n\n")}`
        notes.delete(sessionID)
      },

      async "chat.message"({ sessionID, agent }, { parts }) {
        tell("said", sessionID, agent, parts)
      },

      // Only this switches the PR mode. No tool of the model runs a command except its shell, which nothing holds back
      // (feature-system ARD-W), and the user's words come apart from the text of the command. A message does not say who
      // wrote it: the tool `task` sends one to any session, and a command file or the prompt of an MCP server fills one
      // with its own words.
      // The script does the work, and the error keeps a turn from starting.
      async "command.execute.before"({ command, sessionID, arguments: words }) {
        if (command !== "pr-mode" || !isOn() || (await topOf(sessionID)) !== sessionID) return
        const prompt = `/pr-mode ${words}`.trim()
        const said = await hook("on-user-prompt.sh", { session_id: sessionID, prompt, cwd: input.directory })
        if (said.decision !== "block") return
        try {
          await input.client.tui.showToast({ body: { message: said.reason, variant: "info", duration: 10000 } })
        } catch {}
        throw new Error(said.reason)
      },

      // In a company project OpenCode reads AGENTS.md and then no longer the CLAUDE.md beside it. So that file goes into the
      // setting `instructions`, in memory only: no settings file is written (walter-worker DSGN-U). The script says which.
      async config(config: any) {
        if (!isOn()) return
        try {
          const said = await hook("on-private-context.sh", { hook_event_name: "Config", cwd: input.directory })
          const known: string[] = config.instructions ?? []
          const more = (said.instructions ?? []).filter((file: string) => !known.includes(file))
          if (more.length) config.instructions = [...known, ...more]
        } catch {}
      },

      async "experimental.chat.system.transform"({ sessionID }, { system }) {
        // The small request that names a session comes here too.
        if (!sessionID || !isOn() || system[0]?.startsWith("You are a title generator")) return
        try {
          const text = await startText(sessionID)
          if (text) system.push(text)
        } catch {}
      },

      async event({ event }) {
        stillHere()
        tell("event", event)
        try {
          if (event.type === "session.created" && event.properties.info.parentID) {
            subagents.add(event.properties.info.id)
          }
          if (event.type === "session.idle" && !subagents.has(event.properties.sessionID)) {
            toSummarise.add(event.properties.sessionID)
          }
          if (event.type === "session.error" && event.properties.error?.name === "MessageAbortedError") {
            const id = event.properties.sessionID ?? ""
            stops.get(id)?.abort()
            stops.delete(id)
          }
          if (event.type === "session.deleted") toSummarise.delete(event.properties.info.id)
        } catch {}
      },

      async dispose() {
        tell("stop")
        for (const id of toSummarise) {
          try {
            summarise(id, input.directory)
          } catch {}
        }
        toSummarise.clear()
      },

      "experimental.session.compacting"(_input, _output) {
        const coworker = coworkerBin()
        if ($ && coworker) {
          try {
            $.nothrow()`${coworker} state-update`.quiet()
          } catch {}
        }
      },
    }
  },
}
