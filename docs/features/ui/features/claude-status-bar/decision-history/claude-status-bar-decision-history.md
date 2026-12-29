---
feature: claude-status-bar
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Claude Status Bar — Decision History

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-G | 2026-12-28 | The lines of local_change count against the last commit, as the files do, no longer only what is not staged. |
| ARD-F | 2026-12-28 | A branch is compared with the branch of its own name on the remote before one of another name that it follows. |
| ARD-E | 2026-12-28 | The bar shows the branch on the remote and on GitHub, the changed files and the time since the last commit. The owner. |
| ARD-D | 2026-12-28 | The bar says whether the session is a lead, `true` or `false`. The owner. |
| ARD-C | 2026-12-26 | The bar is on by default: `coworker setup` switches it on. Where only the plugin is installed it stays off, and one line names the command. The owner. |
| ARD-B | 2026-12-26 | `coworker setup` switches the bar on where no status line is set. One of the user's own is replaced only on a yes. |
| ARD-A | 2026-12-26 | The bar is a sub-feature of `ui` and its first. Its items are those of the owner's script. |

## Evidence Appendix

<a id="ard-g"></a>

### ARD-G

**Depends on:** ARD-E

Chosen by the session that built it. `git diff` alone leaves staged changes out, so three staged files would have stood beside `clean`. PRD-A speaks of the lines that are not committed, and staged lines are not committed either. Rejected: keeping the count and explaining the difference, because the reader of the bar does not have the design at hand.

<a id="ard-f"></a>

### ARD-F

**Depends on:** ARD-E

Chosen by the session that built it. The issue asks for the branch it follows. A worktree made from `origin/master` follows `origin/master`, and one pushed without `-u` goes on doing so: the bar would count against master although the branch is on the remote. Rejected: `not pushed` for every branch that follows another name, because some people push to one.

<a id="ard-e"></a>

### ARD-E

**Depends on:** ARD-A

The owner asked for it in cicidi/walter-worker#305 and chose both parts, the remote and GitHub. The issue also names what the agent chose: the file and the process beside the bar, once a minute, old after ten minutes, and the switch that is on by default. Rejected: asking while the bar is drawn, because every drawing would wait for the network.

<a id="ard-d"></a>

### ARD-D

**Depends on:** ARD-A

The owner asked for it in cicidi/walter-worker#262, because they forget whether a session is a lead, and named the words: `Agent Lead: true`, otherwise `false`. It is the first item that the owner's script did not have. What counts as a lead was chosen by the session that built it. Rejected: only the sessions that have teammates, because a lead that watches issues by itself, or has not started a teammate yet, would read `false`.

### ARD-C

The owner, 2026-12-26: the status bar is on by default. This replaces "off until the user switches it on" (core-cli ARD-O). An install of the plugin alone changes no setting of the user (install-and-uninstall PRD-AV), so there it is only named.

### ARD-B

Until now nothing switched the bar on by itself (core-cli DSGN-J). The owner asked on 2026-12-26 that an install brings what the owner uses and that it works. Answered for the owner: setup is run by the user and says what it will do, so switching on is part of it; a bar someone chose is theirs.

**后来的修改。** The working session gave the answer marked "for the owner", as the owner confirmed on 2026-12-27.

Rejected: switching it on from the session-start hook, because a plugin must not change a user's settings unasked.

### ARD-A

The owner, 2026-12-26: under the UI feature, the Claude status bar has the higher priority. The requirements moved here from core-cli (PRD-N, DSGN-J, IMPL-L, TST-V); the code stays where it is.

Rejected: leaving them in core-cli, because the bar is something the user sees and not configuration.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | ARD-C added |
| 0.2.1 | 2026-12-27 | ARD-B: says who answered for the owner |
| 0.3.0 | 2026-12-28 | ARD-D: Agent Lead |
| 0.4.0 | 2026-12-28 | ARD-E, ARD-F and ARD-G: the state of the branch |
