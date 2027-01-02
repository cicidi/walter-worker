import { spawn } from "child_process"
import { coworkerBin } from "./session-end"

// What the Stop hook does for a session of Claude Code (on-stop.sh runs `analytics import-session`):
// the turn that ended is in analytics.db before the next begins, so the dashboard, `ww status` and
// `ww search` see it. Until this was here a session of OpenCode reached the database only when somebody
// ran `ww analytics once` by hand, and nothing started the daemon.
//
// OpenCode keeps no transcript, so the payload names no file: it says which session ended a turn, and
// the importer reads from opencode.db every session that changed since the last import (import_opencode).
// Detached, as the summary is: the event returns at once, and the process outlives OpenCode.
//
// Turns that end together share one import: the first starts it, and one more follows IMPORT_GAP later
// when another ended meanwhile. One that is still owed when OpenCode quits is started by dispose.

//: A turn that ended meanwhile gets one import of its own this long after the last, in ms.
const IMPORT_GAP = 10_000

let since = 0            // when the last import started; 0 when none is running
let owed: string | null = null  // the session whose turn ended inside the gap, and has no import yet
let timer: ReturnType<typeof setTimeout> | null = null  // the timer of the current gap
let windowID = 0         // the import that owns the timer; a late timer of an earlier one does nothing

function start(sessionID: string): void {
  try {
    const coworker = coworkerBin()
    if (!coworker) return
    since = Date.now()
    owed = null
    if (timer) clearTimeout(timer)
    const mine = ++windowID
    timer = setTimeout(() => { if (mine === windowID) importWhatIsOwed() }, IMPORT_GAP)
    timer.unref?.() // the gap holds nobody back from quitting
    const child = spawn(coworker, ["analytics", "import-session"], { detached: true, stdio: ["pipe", "ignore", "ignore"] })
    child.on("error", () => {}) // nothing walter-worker lacks stops OpenCode
    child.stdin.on("error", () => {}) // the importer ended without reading it all
    child.stdin.end(JSON.stringify({ agent: "opencode", session_id: sessionID }))
    child.unref()
  } catch {
    since = 0 // a failure of the import never leaves the plugin; the next turn tries again at once
  }
}

// The session the user talks to ended a turn. A subagent's turn is its parent's, and is not named here.
export function importTurn(sessionID: string): void {
  if (since && Date.now() - since < IMPORT_GAP) {
    owed = sessionID
    return
  }
  start(sessionID)
}

// An import that waited for the gap would be lost with the process, so quit starts it now.
export function importWhatIsOwed(): void {
  if (owed) start(owed)
}
