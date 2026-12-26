import type { Hooks, PluginInput } from "@opencode-ai/plugin"
import { createSession } from "./session"
import { Recorder } from "./recorder"
import { coworkerBin, summarise } from "./session-end"

export default {

  id: "coworker-analytics",

  server(input: PluginInput): Hooks {
    let currentRecorder: Recorder | null = null
    let currentSessionId: string | null = null
    const $ = input.$
    // Sessions that finished a turn in this process, summarised once on quit.
    // Subagent sessions are part of their parent's, as in Claude Code.
    const toSummarise = new Set<string>()
    const subagents = new Set<string>()

    return {
      async event({ event }) {
        try {
          if (event.type === "session.created") {
            if (event.properties.info.parentID) subagents.add(event.properties.info.id)
            const { id, recorder } = createSession(process.cwd(), "opencode")
            currentSessionId = id
            currentRecorder = recorder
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

      "chat.message"(input, output) {
        if (!currentRecorder) return
        try {
          const msg = output.message
          const type = msg.role === "user" ? "user" : "assistant"
          const content = msg.parts?.map((p: any) => p.text || p.tool_use?.name || "").filter(Boolean).join(" ") || ""
          currentRecorder.writeJSONL("messages.jsonl", {
            ts: new Date().toISOString(),
            type,
            seq: currentRecorder.nextSeq(),
            content: content.slice(0, 5000),
          })
        } catch {}
      },

      "tool.execute.before"(input, output) {
        if (!currentRecorder) return
        try {
          currentRecorder.writeJSONL("tools.jsonl", {
            ts: new Date().toISOString(),
            phase: "before",
            tool: input.tool,
            tool_type: "builtin",
            call_id: input.callID,
            seq: currentRecorder.nextSeq(),
            args: output.args,
          })
        } catch {}
      },

      "tool.execute.after"(input, output) {
        if (!currentRecorder) return
        try {
          currentRecorder.writeJSONL("tools.jsonl", {
            ts: new Date().toISOString(),
            phase: "after",
            tool: input.tool,
            tool_type: "builtin",
            call_id: input.callID,
            seq: currentRecorder.nextSeq(),
            result: typeof output.output === "string" ? output.output.slice(0, 10000) : JSON.stringify(output.output).slice(0, 10000),
            duration_ms: output.metadata?.duration || 0,
          })
        } catch {}
      },

      "experimental.session.compacting"(_input, _output) {
        if (currentRecorder) {
          try {
            currentRecorder.writeSessionYaml({ compacted: new Date().toISOString() })
          } catch {}
        }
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
