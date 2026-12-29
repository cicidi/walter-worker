import { randomUUID } from "crypto"
import { mkdirSync, renameSync, rmSync, writeFileSync } from "fs"
import { dirname, join } from "path"
import { coworkerBin } from "./session-end"

// The mark by which `ww check` sees that this plugin is loaded (install-and-uninstall DSGN-O): a file whose time counts,
// with nothing in it but the version of OpenCode. It is left while the support is off too. Otherwise what was done
// before somebody turns it on would look like work without the plugin.
//
// The check also asks when this file came to the machine: a plugin loaded before that leaves no mark.

const EVERY = 60_000 // the check knows that a mark can be this old
let version = ""
let last = 0

export function stillHere(): void {
  const now = Date.now()
  if (Math.abs(now - last) < EVERY) return // the clock can be set back
  last = now
  const bin = coworkerBin()
  if (!bin) return
  const mark = join(bin, "..", "..", "status", "opencode-plugin")
  const fresh = `${mark}.${randomUUID()}`
  try {
    mkdirSync(dirname(mark), { recursive: true })
    // Never into what stands there: it can be read-only, a link to another file, or a pipe that nobody reads.
    writeFileSync(fresh, version + "\n", { flag: "wx" })
    renameSync(fresh, mark)
  } catch {
    try {
      rmSync(fresh, { force: true })
    } catch {}
  }
}

// OpenCode gives a plugin its version only over its own service, which answers inside the process. Nothing waits for it:
// without an answer the first event leaves the mark.
export async function loaded(client: any): Promise<void> {
  try {
    version = (await client._client.get({ url: "/global/health" })).data.version ?? ""
  } catch {}
  stillHere()
}
