---
feature: tmux
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# tmux — Decision History

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-G | 2026-12-27 | The shipped configuration holds the key and the count of the waiting sessions. |
| ARD-F | 2026-12-26 | `claude-tmux` is not shipped. Setup installs it from crates.io with the user's own `cargo`, and tmux works without it. |
| ARD-E | 2026-12-26 | After a restore the command that resumes a Claude Code session is typed into its pane and waits for Enter. |
| ARD-D | 2026-12-26 | The two plugins stay, at a fixed commit each. continuum saves; walter-worker's script restores. |
| ARD-C | 2026-12-26 | walter-worker's configuration is a file of its own. `~/.tmux.conf` gets one marked block at its top, and what the user writes below it wins. |
| ARD-B | 2026-12-26 | The shipped configuration is the owner's of 2026-12-26. |
| ARD-A | 2026-12-26 | tmux is a required part of walter-worker. Its configuration, the names of sessions, saving, restoring and the status bar are specified and shipped here. |

## Evidence Appendix

### ARD-G

Answered for the owner (QUES-B). The owner's running tmux server had both on 2026-12-27, but no file did, so a restart would have lost them. Setup replaces `status-right`, so a count that was only added by hand is easily lost there too. Rejected: leaving it to `ww lead inbox --tmux`, which only prints the lines.

**Depends on:** ARD-A, ARD-B, ARD-C

### ARD-F

The license of `claude-tmux` is AGPL-3.0-only (crates.io, version 0.4.0, read on 2026-12-26), while walter-worker is distributed under its own license. Answered for the owner. Rejected: putting the program into the package.

### ARD-E

The owner asked on 2026-12-26 that sessions come back. Answered for the owner: typing without Enter keeps the user in control of what starts. Rejected: starting all of them at once; printing a list only, because the user would have to match lines and panes. Can be overturned (design QUES-A).

### ARD-D

The commits are those on the owner's machine, which are also the newest of both repositories on 2026-12-26: tmux-resurrect `cff343cf9e81983d3da0c8562b01616f12e8d548`, tmux-continuum `0698e8f4b17d6454c71bf5212895ec055c578da0`. Both are MIT. The owner's script was made after sessions were lost (session `73d979e7`, 2026-12-12), and got its rule about other servers on 2026-12-25 (walter-worker-swarm ARD-I). Rejected: writing the saving part from scratch.

### ARD-C

Answered for the owner. walter-worker is public and other people have a `~/.tmux.conf`. The same worry took tmux out of walter-worker in the summer (ARD-A): the old installer wrote its own look for everyone. Rejected: a whole file, and a block at the end.

### ARD-B

The owner, 2026-12-26: "I have installed many things here; you have to bring them all over", and "make sure that all of this works". The files read are `~/.tmux.conf` (42 lines), `~/.tmux/scripts/` and `~/.tmux/plugins/`.

### ARD-A

The owner, 2026-12-26: walter-worker now has the team lead, so tmux is a must; the naming of sessions, finding them again, showing their names and the status bar should all be in walter-worker.

Overturns two earlier decisions. The [walter-worker PRD](../../walter-worker/prd/walter-worker-prd.md#out-of-scope) said that tmux and the status line belong to the computer-config repository. And the plan of 2026-08-01 for an installer `claude-tmux-config`, kept in computer-config, wanted the tmux look taken out of walter-worker, because its installer gave it to everyone. ARD-C answers that worry in another way.

Rejected: a fourth sub-feature of `ui` (ui ARD-A).


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.1.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.0 | 2026-12-27 | ARD-G |
