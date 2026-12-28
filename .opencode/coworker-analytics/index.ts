import type { Hooks, PluginInput } from "@opencode-ai/plugin"
import { hook, isOn } from "./hook-scripts"
import { coworkerBin, summarise } from "./session-end"

// The only file that knows OpenCode's names (walter-worker DSGN-N). Tried with OpenCode 1.19.5.
//
// What was said and done is not written here: `ww analytics` reads it from
// OpenCode's own opencode.db (analytics-listener QUES-S).

// A tool call under the names of Claude Code, which the hook scripts know; null when they have nothing to say to it.
function asOurs(tool: string, args: any) {
  if (tool === "write" || tool === "edit")
    return { tool_name: tool === "write" ? "Write" : "Edit", tool_input: { file_path: args.filePath } }
  if (tool === "apply_patch") return { tool_name: tool, tool_input: { command: args.patchText } }
  if (tool === "bash") {
    // The scripts follow a cd, and judge a call that left every repository by the folder of the session.
    const cd = args.workdir ? `cd '${args.workdir.replaceAll("'", "'\\''")}'\n` : ""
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
    // Sessions that finished a turn in this process, summarised once on quit.
    // Subagent sessions are part of their parent's, as in Claude Code.
    const toSummarise = new Set<string>()
    const subagents = new Set<string>()
    const tops = new Map<string, Promise<string>>()
    const starts = new Map<string, Promise<string>>()
    // What a script said to a call that goes on, until the tool has its output.
    const notes = new Map<string, string>()

    // The session the user talks to: a subagent is a session with a parent.
    function topOf(id: string): Promise<string> {
      if (!tops.has(id)) {
        const found = async () => {
          const { data } = await input.client.session.get({ path: { id } })
          return data?.parentID ? topOf(data.parentID) : id
        }
        tops.set(id, Promise.race([found().catch(() => id), Bun.sleep(3000).then(() => id)]))
      }
      return tops.get(id)!
    }

    // What on-pre-tool.sh says to a call. An error of ours lets it go on, so only a refusal stops a call.
    async function judged(tool: string, id: string, args: any): Promise<any> {
      try {
        const call = asOurs(tool, args)
        if (!call || !isOn()) return {}
        const top = await topOf(id)
        const agent = top === id ? {} : { agent_id: id }
        const said = await hook("on-pre-tool.sh", { session_id: top, ...call, cwd: input.directory, ...agent })
        return said.hookSpecificOutput ?? {}
      } catch {
        return {}
      }
    }

    async function startText(id: string): Promise<string> {
      if ((await topOf(id)) !== id) return ""
      const said = await hook("on-session-start.sh", { session_id: id, cwd: input.directory }, 40)
      return said.hookSpecificOutput?.additionalContext ?? ""
    }

    // /pr-mode is carried out by the script and starts no turn: the error stops the message. OpenCode then shows
    // "Failed to send prompt", so the answer comes a moment later and takes its place on the screen.
    // What a subagent is told comes from the model, and only the user switches the mode.
    async function prMode(id: string, prompt: string) {
      if (!isOn() || !prompt.includes("pr-mode") || (await topOf(id)) !== id) return
      const said = await hook("on-user-prompt.sh", { session_id: id, prompt, cwd: input.directory })
      if (said.decision !== "block") return
      setTimeout(async () => {
        try {
          await input.client.tui.showToast({ body: { message: said.reason, variant: "info", duration: 10000 } })
        } catch {}
      }, 500)
      throw new Error(said.reason)
    }

    return {
      async "tool.execute.before"({ tool, sessionID, callID }, { args }) {
        const said = await judged(tool, sessionID, args)
        if (said.permissionDecision === "deny") throw new Error(said.permissionDecisionReason)
        if (said.additionalContext) notes.set(`${sessionID} ${callID}`, said.additionalContext)
      },

      async "tool.execute.after"({ sessionID, callID }, output) {
        const note = notes.get(`${sessionID} ${callID}`)
        if (note && typeof output?.output === "string") output.output += `\n\n${note}`
        notes.delete(`${sessionID} ${callID}`)
      },

      async "chat.message"({ sessionID }, { parts }) {
        const typed = parts.flatMap((part) => (part.type === "text" && !part.synthetic ? [part.text] : []))
        if (typed.length === 1) await prMode(sessionID, typed[0])
      },

      async "command.execute.before"({ command, sessionID, arguments: words }) {
        if (command === "pr-mode") await prMode(sessionID, `/pr-mode ${words}`)
      },

      async "experimental.chat.system.transform"({ sessionID }, { system }) {
        // The small request that names a session comes here too.
        if (!sessionID || !isOn() || system[0]?.startsWith("You are a title generator")) return
        if (!starts.has(sessionID)) starts.set(sessionID, startText(sessionID))
        const text = await starts.get(sessionID)
        if (text) system.push(text)
      },

      async event({ event }) {
        try {
          if (event.type === "session.created" && event.properties.info.parentID) {
            subagents.add(event.properties.info.id)
          }
          if (event.type === "session.idle" && !subagents.has(event.properties.sessionID)) {
            toSummarise.add(event.properties.sessionID)
          }
          if (event.type === "session.deleted") toSummarise.delete(event.properties.info.id)
        } catch {}
      },

      async dispose() {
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
