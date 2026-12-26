import type { Hooks, PluginInput } from "@opencode-ai/plugin"
import { coworkerBin, summarise } from "./session-end"

// What was said and done is not written here: `coworker analytics` reads it from
// OpenCode's own opencode.db (analytics-listener QUES-S).
export default {

  id: "coworker-analytics",

  server(input: PluginInput): Hooks {
    const $ = input.$
    // Sessions that finished a turn in this process, summarised once on quit.
    // Subagent sessions are part of their parent's, as in Claude Code.
    const toSummarise = new Set<string>()
    const subagents = new Set<string>()

    return {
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
