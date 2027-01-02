---
feature: core-cli
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Core CLI — Decision History, part 02 (one settings file and its page)

This is a part of the [decision history](core-cli-decision-history.md). It holds the decisions on cicidi/walter-worker#302. Newest first. ARD-Q is the owner's. ARD-Z, ARD-AA and ARD-AB are the lead's, made after a review of the first draft; the owner can widen them. The others are the author's choices. The owner has confirmed none of these yet; the open questions QUES-AK to QUES-AO are the place to say otherwise.

The entries ARD-T to ARD-W were rewritten in place on 2026-12-28 after the review, since they were never published. ARD-X and ARD-Y are left out, because these documents cite ARD-X of another feature.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-AC | 2027-01-01 | The stand-in's key may be text in the user's settings file, or a file it names. The owner. |
| ARD-AB | 2026-12-28 | The rule that forbids the folder of the secrets comes before the cleaning of results. A new form of a secret is written only one release after the version that reads it. The plugin's options go last. The lead. |
| ARD-AA | 2026-12-28 | While the settings file cannot be read or is gone, no model is asked, nothing is sent out and no protection is off, and it is said. The lead. |
| ARD-Z | 2026-12-28 | The first version is smaller: no changes from other machines, no cleaning of the database, no address and port in the file, no model for each kind of work, no new name for a project's file; and the move is one task. The lead. |
| ARD-W | 2026-12-28 | By default a key is kept as a path to a file of its own, and the dashboard's password as a hash. Whether a key may be text in the file is one line, which waits for the owner. walter-worker takes the values out of what a model sees, and says plainly that a session that tries can still read a key. |
| ARD-V | 2026-12-28 | `walter-worker.json` becomes `ww-config.json` and leaves a link under the old name. The file lists the places that were taken over. Older places that older programs still read get a copy for one release, and a command of its own goes back. |
| ARD-U | 2026-12-28 | On the machine a setting has one of two levels: also in the browser, or only outside it. |
| ARD-T | 2026-12-28 | The two options of the plugin in Claude Code are taken over once and then given up. |
| ARD-S | 2026-12-28 | Rules, projects, features and what `ww sync` writes into the tools stay in files of their own. The PR mode stays with the typed command, the status line in Claude Code's file. |
| ARD-R | 2026-12-28 | The Settings page takes in the Flags page. |
| ARD-Q | 2026-12-28 | Every setting is in one file, `ww-config.json`, and one page in the web dashboard and in the terminal changes it. Every model can be chosen there. The owner. |

## Evidence Appendix

<a id="ard-ac"></a>

### ARD-AC — The stand-in's key may be text in the user's settings file, or a file it names. The owner.

**Changes.** ARD-W, this sentence: "Whether a key may be text in the file is one line, which waits for the owner."

**Reason.** The owner's answer to QUES-AK on 2027-01-01, as the lead passed it on: "can be ww-config.json. this one support both api key and file path." A path stays what is offered first.
The lead added on the same day: the file that holds a key as text is readable only by its user (mode 600), a key as text is never taken from a file that can be in git, and no page, log, error or copy that others can read holds it.

**Rejected.** Text refused for another release.

**Not covered.** The lead decided that walter-worker's record of tool calls leaves the key out and is mode 600.
Still open: a session can read the file, its model sees what a tool read, and the tools' own session files keep it.
The not-in-git check is by path only: it finds a checkout above the file, not a copy or link of it in one.

**Depends on:** ARD-Q

### ARD-AB

**Depends on:** ARD-W, ARD-T

The lead on 2026-12-28, after the review. The rule costs nothing at run time and stops the plain attempt; the cleaning runs at every tool call and has cases that nobody has tried yet. In a trial the code in use today let a caller in the network into a dashboard whose password had a new form, so programs that run for weeks need a release in between. The options of the plugin can go only when an older plugin that writes them back does no more harm.
Rejected: both protections in one task (the slower one would hold up the cheap one); asking a running dashboard for its version (whether it asks for the password is what counts, and that can be tested without one).

### ARD-AA

**Depends on:** ARD-Q

The lead on 2026-12-28. The first draft gave five settings a careful value. The review found that this is the wrong cut: with a damaged file Claude was still asked, and past the company's own address, and a file that is gone was not noticed at all. One rule is shorter and keeps the promise of PRD-AR.
Rejected: the defaults, as today; the last values that could be read (they would have to be kept somewhere, which is a second place); stopping every tool call (a comma would stop all work, and the user would switch walter-worker off).
The author added that nothing goes to a tracker either, since the tracker is a setting, and that the hook asks before each skill, since it cannot know which one was off.

### ARD-Z

**Depends on:** ARD-Q

The lead on 2026-12-28, for the owner to widen (QUES-AM for the changes from other machines). The review found that the first level, "harmless from any machine", was not harmless: one such setting chooses the companies that `ww ask` sends to. The other parts were not asked for by the owner, or have a simpler answer that holds. What each would need stands in [DSGN-AC](../design/core-cli-design-settings-page.md#dsgn-ac). A move in two tasks was dropped, because between them nobody could tell which places had been taken over.

### ARD-W

**Depends on:** ARD-Q

The owner asked for a path or a value in the file, and that no model can read the values. The trials show that the second cannot be had for a key that `ww` sends ([DSGN-AA](../design/core-cli-design-secrets.md#dsgn-aa)). The owner decides under QUES-AK and QUES-AL. The design describes the text form too, so a yes changes one line in the code and one row in the table of [DSGN-Z](../design/core-cli-design-secrets.md#dsgn-z).
A path was chosen because the settings file is read by hooks and by sessions, so no rule can forbid it; the file of a key can be forbidden by name. A password is only compared, so a hash is enough, and it is the one secret that no session can read back.
Not the default: a value in `ww-config.json`, because every session that opens the settings would see it, and so would everybody who gets the file. Rejected: the key store as the only way (a second program got the value without a question, and the services run when nobody is logged in to open the store, which is an inference); encrypting the file with a key that lies beside it (whoever reads one reads the other); saying that the rule in the tool is enough (10 of 21 commands got past it).

**后来的修改。** [ARD-AC](#ard-ac): The stand-in's key may be text in the user's settings file, or a file it names. The owner.

### ARD-V

**Depends on:** ARD-Q

Sessions run for days with the hooks they started with, and a machine updates its tools at different times. With a link both names are one file, and today's code read and wrote through it in the trial. A second file with a copy was rejected for the settings themselves, because two files that both are written soon differ. For `flags.json` and the switch in `coworker.yaml` a link is not possible, since their form is another; there a copy is written that the new program never reads.
The list `taken_over` is needed because the file can exist before anything was taken over: written by hand, or brought from a machine that has not moved. A file from a machine that has moved brings that machine's list along; what then happens stands in [DSGN-U](../design/core-cli-design-settings-page.md#dsgn-u).
#286 moves a project's text files only when no older session is left, and this move does not wait for that. A settings file is read by walter-worker alone and can have two names. The text files are committed, and three programs of other makers look for each name by itself.
`ww restore` cannot be the way back, because it writes through the link (tried).
Rejected: moving at the start of a session (many start at once, and nobody reads the message); keeping the name `walter-worker.json` (the owner named the file).

### ARD-U

**Depends on:** ARD-Q, ARD-Z, [web-dashboard ARD-N](../../ui/features/web-dashboard/decision-history/web-dashboard-decision-history.md)

A browser can be made to do something by a page or by a mistake in the server. For most settings that is a nuisance that can be seen and taken back. The password, the addresses and the paths can open the machine or give a key away, so they stay in the terminal. This does not stop somebody who controls the browser on the machine; [DSGN-X](../design/core-cli-design-settings-page.md#dsgn-x) says what else is open to them.
Rejected: everything in the browser (the reason above); nothing in the browser (the owner asked for the web page); a second password for the page (one more secret, on the same line).

### ARD-T

**Depends on:** ARD-Q

It changes [install-and-uninstall ARD-E](../../install-and-uninstall/decision-history/install-and-uninstall-decision-history.md) and ARD-X there, which keep the option of the plugin as one way to set a cloud model and the tracker. It is carried out last (ARD-AB). Claude Code holds the options in its own file and `ww` in another, so one value would stand in two places, and the page would change only one.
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
| 0.2.0 | 2026-12-28 | After a review: ARD-Z, ARD-AA and ARD-AB added (the lead's); ARD-T to ARD-W rewritten, never published |
| 0.2.1 | 2026-12-28 | ARD-V: a file from another machine can have the list |
| 0.3.0 | 2027-01-01 | ARD-AC: the owner's answer to QUES-AK; it changes a sentence of ARD-W |
| 0.3.1 | 2027-01-01 | ARD-AC says what is not covered |
| 0.3.2 | 2027-01-02 | ARD-AC: the git check is by path only |
