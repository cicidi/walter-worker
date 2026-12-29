---
feature: core-cli
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — Decision History, part 02 (one settings file and its page)

This is a part of the [decision history](core-cli-decision-history.md). It holds the decisions on cicidi/walter-worker#302. Newest first. ARD-Q is the owner's. The others are the author's choices for the design; the owner has not confirmed them, and each names the open question under which the owner can say otherwise.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-W | 2026-12-28 | A secret is kept as a path, and the dashboard's password as a hash. walter-worker takes the values out of what a model sees, and says plainly that a session that tries can still read a key. |
| ARD-V | 2026-12-28 | `walter-worker.json` becomes `ww-config.json` and leaves a link under the old name. Older places that older programs still read get a copy for one release. |
| ARD-U | 2026-12-28 | A setting has one of three levels: any browser with the password, only a browser on this machine, only outside the browser. |
| ARD-T | 2026-12-28 | The two options of the plugin in Claude Code are taken over once and then given up. |
| ARD-S | 2026-12-28 | Rules, projects, features and what `ww sync` writes into the tools stay in files of their own. The PR mode stays with the typed command, the status line in Claude Code's file. |
| ARD-R | 2026-12-28 | The Settings page takes in the Flags page. |
| ARD-Q | 2026-12-28 | Every setting is in one file, `ww-config.json`, and one page in the web dashboard and in the terminal changes it. Every model can be chosen there. The owner. |

## Evidence Appendix

### ARD-W

**Depends on:** ARD-Q

The owner asked for a path or a value in the file, and that no model can read the values. The trials show that both cannot be had for a key that `ww` sends ([DSGN-AA](../design/core-cli-design-secrets.md#dsgn-aa)). The owner decides under QUES-AK and QUES-AL.
A path was chosen because the settings file is read by hooks and by sessions, so no rule can forbid it; the file of a key can be forbidden by name. A password is only compared, so a hash is enough, and it is the one secret that no session can read back.
Rejected: a value in `ww-config.json` (it would stand in every copy of the file, and in every session that opens the settings); the key store as the only way (a second program got the value without a question, and the services run when nobody is logged in to open the store, which is an inference); encrypting the file with a key that lies beside it (whoever reads one reads the other); saying that the rule in the tool is enough (8 of 16 commands got past it).

### ARD-V

**Depends on:** ARD-Q

Sessions run for days with the hooks they started with, and a machine updates its tools at different times. With a link both names are one file, and today's code read and wrote through it in the trial. A second file with a copy was rejected for the settings themselves, because two files that both are written soon differ. For `flags.json` and the switch in `coworker.yaml` a link is not possible, since their form is another; there a copy is written that the new program never reads.
Rejected: moving at the start of a session (many start at once, and nobody reads the message); keeping the name `walter-worker.json` (the owner named the file).

### ARD-U

**Depends on:** ARD-Q, [web-dashboard ARD-N](../../ui/features/web-dashboard/decision-history/web-dashboard-decision-history.md)

The dashboard can be opened in the network with a password that goes over it unprotected. Whoever has it could, on a page without levels, switch on a model in the cloud, or name a command that the server runs.
Rejected: everything from everywhere (the reason above); nothing from the web (the owner asked for the web page); a second password for the page (it goes over the same line, and is one more secret). QUES-AM lets the owner close the first level or widen it.

### ARD-T

**Depends on:** ARD-Q

It changes [install-and-uninstall ARD-E](../../install-and-uninstall/decision-history/install-and-uninstall-decision-history.md) and ARD-X there, which keep the option of the plugin as one way to set a cloud model and the tracker. Claude Code holds the options in its own file and `ww` in another, so one value would stand in two places, and the page would change only one.
Rejected: `ww` writes the options in Claude Code's file as well (two writers for one value, and no option in Codex and OpenCode); the option wins over the file (then the page cannot change the two settings that need it most). The price: `/plugin configure` no longer shows them. The message at the first session, which names the options today, names the page then. QUES-AN.

### ARD-S

**Depends on:** ARD-Q

"Everything if configurable" is read as: every switch and every value that changes how walter-worker behaves. A list of projects or a rule in three sentences is content, and its own page and command check it. `ww sync` reads a description of what goes into other programs' files; mixing it in would put the servers' own keys into the file that every session opens.
The PR mode is a permission that the user gives by typing. A page can be used by a program, so the page only shows it. QUES-AO asks whether the parts of `coworker.yaml` should move after all.

### ARD-R

**Depends on:** ARD-Q

The owner wants no second place beside others. Both pages would show the same switches, and the Flags page has everything that the new one needs for on and off: the source, the lock, the projects that differ ([web-dashboard DSGN-EE](../../ui/features/web-dashboard/design/web-dashboard-design.md#dsgn-ee)). The old address leads to the new page.
Rejected: a Settings page beside Flags; more rows on Flags under its old name (its name says on and off, and most settings are neither).

### ARD-Q

**Depends on:** none

The owner on 2026-12-28 in cicidi/walter-worker#302; the words stand in the [PRD part](../prd/core-cli-prd-settings-page.md#overview). It goes further than [install-and-uninstall ARD-X](../../install-and-uninstall/decision-history/install-and-uninstall-decision-history.md), after which every setting *can* stand in one file and the older places go on, and it replaces the sentence of the [PRD part on the settings file](../prd/core-cli-prd-settings.md) that a settings page is out of scope.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1.0 | 2026-12-28 | ARD-Q to ARD-W recorded (cicidi/walter-worker#302) |
