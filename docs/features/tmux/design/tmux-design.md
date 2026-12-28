---
feature: tmux
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# tmux — Design

How walter-worker meets the [PRD](../prd/tmux-prd.md). Decisions are in the [decision history](../decision-history/tmux-decision-history.md). How tmux, its plugins and this configuration get onto a machine is [install-and-uninstall DSGN-S to DSGN-U](../../install-and-uninstall/design/install-and-uninstall-design-setup.md).

## Problem Statement

The owner's tmux was put together by hand: a `~/.tmux.conf` of 42 lines, two plugins cloned into `~/.tmux/plugins/`, and three scripts in `~/.tmux/scripts/`. None of it was under version control. walter-worker relies on it, and on another machine it is missing.

Two faults of the plugins had been repaired there and must not come back. First, tmux-continuum restores nothing when more than one tmux program runs at the start, as when a terminal opens all its tabs after a restart, and then saves the nearly empty server over the last good save. Second, it does not begin to save when another tmux server runs, such as one that a team of Claude Code sessions started (`continuum.tmux` at `0698e8f`, `another_tmux_server_running`; seen on a trial server on 2026-12-26).

One thing never worked: a pane that ran Claude Code comes back as an empty shell. tmux-resurrect restarts only the programs on a short list, and Claude Code is not on it (`scripts/variables.sh` at `cff343c`).

## Solution

walter-worker ships the configuration as a file of its own and has the user's `~/.tmux.conf` read it. The two plugins do the saving and the restoring; a small script of walter-worker decides when to restore. Beside each save, `ww` notes the Claude Code session of each pane, and after a restore it types the command that resumes that session.

## User Stories

In the [PRD](../prd/tmux-prd.md#user-stories).

## Implementation Decisions

ARD-A to ARD-F in the [decision history](../decision-history/tmux-decision-history.md).

## Design

<a id="dsgn-a"></a>

### DSGN-A — The files

| Path | Holds | Written by |
|---|---|---|
| `src/ww/tmux/tmux.conf`, `restore_on_start.sh` | the shipped configuration and the restore script | the package |
| `~/.ww/tmux/tmux.conf`, `~/.ww/tmux/restore_on_start.sh` | their copies on this machine | `ww setup`, and again after an update |
| `~/.ww/tmux/plugins/` | the two plugins | `ww setup` |
| `~/.ww/tmux/claude/` | one file for each save, with the Claude Code sessions of its panes | `ww tmux note` |
| the first block of `~/.tmux.conf` | one line that reads the shipped configuration | `ww setup` |
| `~/.tmux/resurrect/`, or `~/.local/share/tmux/resurrect/` when the first is missing | the saves | tmux-resurrect, by its own rule |

The folder of the saves holds the command line of every pane, which can contain a prompt or a password given as an argument. Setup therefore sets it, and `~/.ww/tmux/claude/`, to mode 0700. This meets PRD-I.

The block is the first thing in the user's file:

```tmux
# >>> walter-worker tmux >>>
source-file -q ~/.coworker/tmux/tmux.conf
# <<< walter-worker tmux <<<
```

The block and the shipped file say `~/.coworker`, because tmux reads them as they are; the link of that name leads to `~/.ww` ([walter-worker DSGN-L](../../walter-worker/design/walter-worker-design.md)).

It comes first so that whatever the user writes below it is read later and wins, and because the restore must begin before the first save. An option that a plugin reads only when it is loaded, such as `@resurrect-save`, must stand above the block; setup says so when it finds one below. `-q` keeps tmux quiet when the file is gone. Where the user has no `~/.tmux.conf` but has `~/.config/tmux/tmux.conf`, the block goes there. This meets PRD-G.

<a id="dsgn-b"></a>

### DSGN-B — The settings

The shipped file sets what the owner's file set (PRD-A): the terminal `tmux-256color` with 24-bit color, `allow-passthrough`, `COLORTERM` for new sessions, mouse and clipboard on. `tmux-256color` is used only where `infocmp` knows it, otherwise `screen-256color`. Entries of the lists `terminal-overrides` and `update-environment` are added only when they are missing, so that reading the file again adds nothing. The folder of `tmux` itself is added to the server's `PATH`, because a server that a Mac's terminal program starts may lack Homebrew's folder.

An option that an older tmux does not know is set with `set -q`, which says nothing. The prefix key followed by Ctrl-c opens `claude-tmux` in a pop-up; when the program is missing, the pop-up says how to install it (PRD-H). The prefix key followed by `a` opens `ww lead inbox` for the project of the current pane ([walter-worker-swarm DSGN-N](../../walter-worker-swarm/design/walter-worker-swarm-design.md)).

The status bar (PRD-C) has the background `#102D46`. The name of the session is on the left, in yellow. The folder of the current pane is on the right. The folder is written by tmux's own format, with the home folder replaced by `~`, so no script runs for it. Only `$HOME` itself or `$HOME/` is replaced: `/home/x2` is not `~2`. After the folder come a yellow ❓ and the number that `ww lead inbox --count` prints, which tmux asks for again every 15 seconds; without `~/.coworker/bin/ww` nothing stands there. The current window has a yellow background. Its color is written in small letters, `#f2c94c`: tmux reads this style as a format too, and there `#F` stands for the marks of a window, so that the yellow was lost before. When setup looks for lines of the user that the shipped file makes needless, a color in a style counts as the same in capitals. The colors are the palette of [ui PRD-C](../../ui/prd/ui-prd.md#functional-requirements).

<a id="dsgn-c"></a>

### DSGN-C — Names

`ww tmux open [FOLDER]` makes or enters the tmux session of a checkout. Its name is the name of the checkout's folder, and a folder inside a checkout counts as the checkout. tmux does not allow a dot or a colon in a name and puts `_` in their place; the command does the same, so that it finds the session again. Inside tmux it switches to the session, outside it attaches. When a session of that name already exists in another folder, the command says so and accepts a name with `--name`. This meets PRD-B.

Every command that names a session names it exactly, as `=name:`, or uses the id of a pane. Without `=`, tmux takes `walter-worker` for `walter-worker-ui` when only the second exists.

Where tmux makes a session, window or pane, it reads a `#` followed by a letter, as in `C#Project`, as a format. Every `#` in the name and the folder is therefore doubled there, and only there: a target is read as it is.

The start command of a team ([walter-worker-swarm DSGN-H](../../walter-worker-swarm/design/walter-worker-swarm-design.md)) uses the same rule for the name.

<a id="dsgn-d"></a>

### DSGN-D — Saving

tmux-continuum saves when tmux draws the status bar and a minute has passed (`@continuum-save-interval 1`). It normally puts its call into `status-right` by itself, but not when another tmux server runs. The shipped `status-right` therefore names the call itself (PRD-D), with an absolute path, so that continuum recognizes it and adds no second one. The call stands under the condition `#{==:#{b:socket_path},default}`: continuum's own guard is bypassed here, and a server of another name must not write over the saves (PRD-E). A user who sets `status-right` below the block removes the call; `ww check` then reports that nothing is saved ([install-and-uninstall DSGN-U](../../install-and-uninstall/design/install-and-uninstall-design-setup.md#dsgn-u)).

tmux-resurrect keeps saves for 30 days and at least five (its own default).

<a id="dsgn-e"></a>

### DSGN-E — Restoring once

continuum's own restore is off. The first line of the shipped file runs `restore_on_start.sh`, the owner's script, with these rules (PRD-E):

1. It does nothing in a tmux server other than the one named `default`.
2. It does nothing when the server is more than ten seconds old, or when it has run before in this server. The mark is the option `@restored-on-start`.
3. It sets the mark, remembers which save is the last one, and holds the automatic save for one interval, so that no save of the empty server can take its place.
4. Two seconds later, when the whole file is read and the plugins are loaded, it goes on in the background. When `@resurrect-dir` now names another folder than before, it looks for the last save there.
5. tmux-resurrect looks a session up by the beginning of its name (`restore.sh:90` at `cff343c`), so it would not restore `walter-worker` when `walter-worker-ui` is already open. The script therefore makes such a session itself: one whose exact name is missing and for which tmux finds another open session. It gets one placeholder window, with a number the save does not use for it, so that tmux-resurrect makes all windows of the save and starts their programs. Other sessions are left to tmux-resurrect, because it does not start the program of a pane that is already there, and keeps an empty session `0` when it finds more than that one. When more than one pane is open at that moment, the names in the save count as open sessions too. The reason is that a terminal that opens its tabs can open one of them a moment later, and tmux-resurrect would then make windows of `walter-worker` inside `walter-worker-ui`. With a single pane open they do not count, so that the empty session `0` is replaced; two names of the same save are not a problem there, because tmux lists sessions by name, so the shorter one is saved and restored first.
6. It lets tmux-resurrect restore that save, selects the window that was active, and closes the placeholder, but never the only window of a session.
7. When a session of the save is still missing by its exact name, because a terminal opened another one meanwhile, it does steps 5 and 6 once more.

The script does not use `readlink -f`, which older Macs lack.

<a id="dsgn-f"></a>

### DSGN-F — Claude Code sessions come back

After each save tmux-resurrect runs `ww tmux note`. The hook names `~/.coworker/bin/ww` and does nothing when it is missing. The command gets the running Claude Code sessions and the id of each one's pane through the functions of the Live page (`src/ww/dashboard/live.py`). It then asks tmux for the session, window and pane number of that id, and writes them to `~/.ww/tmux/claude/<name of the save>.json`: the tmux session, window and pane, the session's id and its folder. No text of a conversation is written. A file whose save is gone is deleted. Asking took 0.04 seconds on 2026-12-26.

Two rules keep a note from being lost. An entry of the previous note stays as long as its pane exists, whatever program runs there. It goes when its session runs again, when another Claude Code session runs in that pane, or when the pane is gone. Without this rule, the first save after a restore would drop every session the user has not started yet. And when Claude Code cannot be asked, the entries of the previous note are kept and written under the name of the new save, because `resume` reads the note of the last save.

When a save changes nothing, tmux-resurrect deletes it and the save before it stays the last one. The note is then written for that save, so it includes a conversation begun since.

After a restore tmux-resurrect runs `ww tmux resume`, which goes on in the background. For each noted session it looks at the pane at that place. It types `claude --resume <id>` into it, without Enter, when all of this holds: the pane exists, a shell runs in it, nothing was typed for this session there before, the session does not run anywhere, Claude Code can be asked about that, and the id has the form of a session id. When the pane stands in another folder, which happens when the terminal opened the session before the restore, it types `cd <the noted folder> && claude --resume <id>`, with the folder quoted for the shell.

A shell that is still starting shows another program, so each pane is looked at again for up to 30 seconds. When the command gives up on a pane, it writes that to the log, and the pane stays noted. What was typed is marked in the pane option `@coworker-resume`, so a second restore does not type into the same line. The user starts it with Enter or deletes the line. This meets PRD-F. The command can also be run by hand; `--list` prints what it would type.

Teammates of a team are not noted: a restarted lead cannot take them back (walter-worker-swarm design, DSGN-K). They are told apart by their process, which Claude Code starts with the name of its parent session.

<a id="dsgn-g"></a>

### DSGN-G — The names of the commands

| Command | Does |
|---|---|
| `ww tmux open [FOLDER] [--name N]` | makes or enters the session of a checkout |
| `ww tmux note` | writes the note beside the last save; called after each save |
| `ww tmux resume [--list]` | types the resume commands; called after a restore |

The older name `coworker` runs the same commands. `note` and `resume` never fail towards tmux: an error goes to `~/.ww/logs/tmux.log`.

### Sub-problem ownership (子问题归属)

| Sub-problem | Owner | Evidence |
|---|---|---|
| Whether tmux belongs to walter-worker | 人决定 | ARD-A |
| What the configuration holds | 人决定 | the owner's files, ARD-B |
| Where the user's file is changed, and who wins | AI 查完人决定 | ARD-C |
| Whether a resumed session starts by itself | AI 查完人决定 | ARD-E, QUES-A |
| Whether a shipped `claude-tmux` is allowed | AI 查 | its license is AGPL-3.0-only (crates.io, 2026-12-26), ARD-F |
| Whether the scripts work on a Mac | AI 查 | UNKNOWN until TST-I runs there |

## Testing Decisions

Everything runs against a tmux server of the test's own: `TMUX_TMPDIR` and `HOME` are folders of the test, `TMUX` is not set, and the server there is named `default`, because restoring and noting work only for that name. `tmux -L` is only for the cases with a server of another name. This way no test touches the sessions of the person who runs it. Tests that need tmux skip where it is missing; CI installs it. A restart of the machine is tried by hand.

## Out of Scope

As in the [PRD](../prd/tmux-prd.md#out-of-scope).

## Further Notes

The two scripts `status_info.sh` and `git_branch.sh` in the owner's `~/.tmux/scripts/` are not taken over: tmux writes the folder itself, and nothing calls the second.

`ww lead inbox --tmux` prints the key and the count for a user who does not run `ww setup`. A user who added these two lines by hand takes them out after setup, or the count stands there twice.

## Alternatives Considered

- The block at the end of the user's file. Rejected: walter-worker's settings would then win over the user's.
- Writing the whole `~/.tmux.conf`. Rejected: it is the user's file.
- `@resurrect-processes` with `claude`. Rejected: it starts the command line that ran at the time of the save, which is mostly `claude` alone, so a new and empty session would open.
- tpm, the plugin manager of tmux. Rejected: it follows the newest version of each plugin, and it is one more thing to install.

## Drawbacks

Two rare cases remain after a restore. When exactly one pane is open at the check and a terminal opens a session with a longer name right after it, some windows can stand in that session as well. And a session that the user closes within the seconds of the restore comes back once.

The notes tie walter-worker to the way tmux-resurrect names its saves. The version of the plugin is therefore fixed.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A resume command is typed into a pane where something runs | It is typed only where a shell runs, and without Enter |
| Two servers write the same saves | The save, the script and the note work only for the server named `default` |
| A save holds private text | Its folder can be read by the user only; the user is told (PRD-I) |
| The user already loads the plugins | Setup shows these lines and offers to take them out ([install-and-uninstall DSGN-T](../../install-and-uninstall/design/install-and-uninstall-design-setup.md#dsgn-t)) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | After a restart, should the Claude sessions start by themselves, instead of waiting for Enter? | Built so by the AI's choice: they wait. Fourteen sessions that start together use memory and may each ask something. | cicidi | no |
| QUES-B | Should the shipped configuration hold the key and the count of the waiting sessions (walter-worker-swarm PRD-V to PRD-X)? | Yes, by the AI's choice; built on 2026-12-27 (ARD-G). | cicidi | no |
| QUES-C | Should a tab of the terminal wait until the restore is done, instead of the script repairing what a tab does meanwhile (DSGN-E steps 5 to 7)? | Not built. The proposal is a lock with `tmux wait-for -L`: the script holds it, and a tab takes and releases it before `new-session -A`. Tried by another session on private servers of tmux 3.4: a waiting tab came in after the lock was released. Not tried: a real start, many tabs, macOS. It needs a maximum wait, because a restore that hangs would lock out every tab, and the terminal would have to call a command of walter-worker. | cicidi | no |

## Reversibility

`ww setup --remove` takes the block out of `~/.tmux.conf`. The saves stay, and the plugins can be used without walter-worker.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | After the spec review: only the server `default` saves; exact names; sessions are created before the restore; notes outlive a save; another folder, a slow shell and a second restore; file modes |
| 0.3 | 2026-12-26 | DSGN-F: when a noted session goes, and what is written when Claude Code cannot be asked |
| 0.4 | 2026-12-26 | DSGN-E: only sessions that tmux would mistake are made first, with a placeholder window; a second pass |
| 0.5 | 2026-12-26 | DSGN-E: when the names in the save count too; the two cases that remain |
| 0.6 | 2026-12-26 | QUES-C: a lock that tabs wait for |
| 0.7 | 2026-12-26 | The hooks run `~/.coworker/bin/ww` (walter-worker PRD-X) |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.8.0 | 2026-12-27 | DSGN-B: the key and the count of the waiting sessions (QUES-B, ARD-G) |
| 0.9.0 | 2026-12-27 | The folder is `~/.ww`; the shipped file says `~/.coworker`, which leads there (walter-worker DSGN-L) |
| 0.10.0 | 2026-12-27 | DSGN-C: a `#` in a name or a folder |
| 0.10.1 | 2026-12-28 | The current window gets its yellow background |
