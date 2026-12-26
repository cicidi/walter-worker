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

The owner's tmux was put together by hand: a `~/.tmux.conf` of 47 lines, two plugins cloned into `~/.tmux/plugins/`, and three scripts in `~/.tmux/scripts/`. None of it was under version control. walter-worker relies on it, and on another machine it is missing.

Two faults of the plugins had been repaired there and must not come back. tmux-continuum restores nothing when more than one tmux program runs at the start, as when a terminal opens all its tabs after a restart, and then saves the nearly empty server over the last good save. And it does not begin to save when another tmux server runs, such as one that a team of Claude Code sessions started (`continuum.tmux` at `0698e8f`, `another_tmux_server_running`; seen on a trial server on 2026-12-26).

One thing never worked: a pane that ran Claude Code comes back as an empty shell. tmux-resurrect starts again only programs of a short list, and Claude Code is not one (`scripts/variables.sh` at `cff343c`).

## Solution

walter-worker ships the configuration as a file of its own and has the user's `~/.tmux.conf` read it. The two plugins do the saving and the restoring; a small script of walter-worker decides when to restore. Beside each save, `coworker` notes the Claude Code session of each pane, and after a restore types the command that resumes it.

## User Stories

In the [PRD](../prd/tmux-prd.md#user-stories).

## Implementation Decisions

ARD-A to ARD-F in the [decision history](../decision-history/tmux-decision-history.md).

## Design

<a id="dsgn-a"></a>

### DSGN-A — The files

| Path | Holds | Written by |
|---|---|---|
| `src/coworker/tmux/tmux.conf`, `restore_on_start.sh` | the shipped configuration and the restore script | the package |
| `~/.coworker/tmux/tmux.conf`, `~/.coworker/tmux/restore_on_start.sh` | their copies on this machine | `coworker setup`, and again after an update |
| `~/.coworker/tmux/plugins/` | the two plugins | `coworker setup` |
| `~/.coworker/tmux/claude/` | one file for each save, with the Claude Code sessions of its panes | `coworker tmux note` |
| the first block of `~/.tmux.conf` | one line that reads the shipped configuration | `coworker setup` |
| `~/.tmux/resurrect/`, or `~/.local/share/tmux/resurrect/` when the first is missing | the saves | tmux-resurrect, by its own rule |

The block is the first thing in the user's file:

```tmux
# >>> walter-worker tmux >>>
source-file -q ~/.coworker/tmux/tmux.conf
# <<< walter-worker tmux <<<
```

It comes first so that whatever the user writes below it is read later and wins, and because the restore must begin before the first save. `-q` keeps tmux quiet when the file is gone. Where the user has no `~/.tmux.conf` but has `~/.config/tmux/tmux.conf`, the block goes there. This meets PRD-G.

<a id="dsgn-b"></a>

### DSGN-B — The settings

The shipped file sets what the owner's file set (PRD-A): the terminal `tmux-256color` with 24-bit color, `allow-passthrough`, `COLORTERM` for new sessions, mouse and clipboard on. An option that an older tmux does not know is set with `set -q`, which says nothing. The prefix key followed by Ctrl-c opens `claude-tmux` in a pop-up; when the program is missing, the pop-up says how to install it (PRD-H).

The status bar (PRD-C) has the ground `#102D46`. On the left stands the name of the session in yellow. On the right stands the folder of the current pane. The folder is written by tmux's own format, with the home folder replaced by `~`, so no script runs for it. The current window stands on yellow. The colors are the palette of [ui PRD-C](../../ui/prd/ui-prd.md#functional-requirements).

<a id="dsgn-c"></a>

### DSGN-C — Names

`coworker tmux open [FOLDER]` makes or enters the tmux session of a checkout. Its name is the name of the checkout's folder, and a folder inside a checkout counts as the checkout. tmux does not allow a dot or a colon in a name and puts `_` in their place; the command does the same, so that it finds the session again. Inside tmux it switches to the session, outside it attaches. When a session of that name stands in another folder, the command says so and takes a name with `--name`. This meets PRD-B.

The start command of a team ([walter-worker-swarm DSGN-H](../../walter-worker-swarm/design/walter-worker-swarm-design.md)) uses the same rule for the name.

<a id="dsgn-d"></a>

### DSGN-D — Saving

tmux-continuum saves when tmux draws the status bar and a minute has passed (`@continuum-save-interval 1`). It normally puts its call into `status-right` by itself, but not when another tmux server runs. The shipped `status-right` therefore names the call itself (PRD-D). A user who sets `status-right` below the block takes the call away; `coworker check` then reports that nothing is saved ([install-and-uninstall DSGN-U](../../install-and-uninstall/design/install-and-uninstall-design-setup.md#dsgn-u)).

tmux-resurrect keeps saves for 30 days and at least five (its own default).

<a id="dsgn-e"></a>

### DSGN-E — Restoring once

continuum's own restore is off. The first line of the shipped file runs `restore_on_start.sh`, the owner's script, with these rules (PRD-E):

1. It does nothing in a tmux server other than the one named `default`.
2. It does nothing when the server is more than ten seconds old, or when it has run before in this server. The mark is the option `@restored-on-start`.
3. It remembers which save is the last one and holds the automatic save for one interval, so that no save of the empty server can take its place.
4. Two seconds later, when the plugins are loaded, it lets tmux-resurrect restore that save in the background.

The script asks tmux-resurrect's own rule for the folder of the saves, instead of naming `~/.tmux/resurrect`.

<a id="dsgn-f"></a>

### DSGN-F — Claude Code sessions come back

After each save tmux-resurrect runs `coworker tmux note`. It asks for the running Claude Code sessions and their panes, by the same function the Live page uses (`src/coworker/dashboard/live.py`), and writes them to `~/.coworker/tmux/claude/<name of the save>.json`: the tmux session, window and pane, the session's id and its folder. No text of a conversation is written. A file whose save is gone is deleted. Asking took 0.04 seconds on 2026-12-26.

When a save changes nothing, tmux-resurrect deletes it and the last save stays the last; the note is then written for that one, so a conversation begun since is in it.

After a restore tmux-resurrect runs `coworker tmux resume`. For each noted session it looks at the pane at that place. It types `claude --resume <id>` into it, without Enter, when all of this holds: the pane exists, a shell runs in it, the pane's folder is the noted one, the session does not run anywhere, and the id has the form of a session id. The user starts it with Enter or deletes the line. This meets PRD-F. The command can also be run by hand; `--list` prints what it would type.

Teammates of a team are not noted: a restarted lead cannot take them back (walter-worker-swarm design, DSGN-K). They are told apart by their process, which Claude Code starts with the name of its parent session.

<a id="dsgn-g"></a>

### DSGN-G — The names of the commands

| Command | Does |
|---|---|
| `coworker tmux open [FOLDER] [--name N]` | makes or enters the session of a checkout |
| `coworker tmux note` | writes the note beside the last save; called after each save |
| `coworker tmux resume [--list]` | types the resume commands; called after a restore |

`ww` is a short name of `coworker`, so `ww tmux open` is the same. `note` and `resume` never fail towards tmux: an error goes to `~/.coworker/logs/tmux.log`.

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

Everything runs against a tmux server of the test's own, with a socket and a home folder of its own, so that no test touches the sessions of the person who runs it. Tests that need tmux skip where it is missing; CI installs it. A restart of the machine is tried by hand.

## Out of Scope

As in the [PRD](../prd/tmux-prd.md#out-of-scope).

## Further Notes

The two scripts `status_info.sh` and `git_branch.sh` in the owner's `~/.tmux/scripts/` are not taken over: tmux writes the folder itself, and nothing calls the second.

walter-worker-swarm prints two lines for tmux, the key of its window and the count of waiting sessions, for the user to add. When its pull request 171 is merged, the shipped configuration can hold them (QUES-B).

## Alternatives Considered

- The block at the end of the user's file. Rejected: walter-worker's settings would then win over the user's.
- Writing the whole `~/.tmux.conf`. Rejected: it is the user's file.
- `@resurrect-processes` with `claude`. Rejected: it starts the command line of the time of the save, which is mostly `claude` alone, so a new and empty session would open.
- tpm, the plugin manager of tmux. Rejected: it follows the newest version of each plugin, and it is one more thing to install.

## Drawbacks

The notes tie walter-worker to the way tmux-resurrect names its saves. The version of the plugin is therefore fixed.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A resume command is typed into a pane where something runs | It is typed only where a shell runs, and without Enter |
| Two servers write the same saves | The script and the note work only for the server named `default` |
| The user already loads the plugins | Setup shows these lines and offers to take them out ([install-and-uninstall DSGN-T](../../install-and-uninstall/design/install-and-uninstall-design-setup.md#dsgn-t)) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | After a restart, should the Claude sessions start by themselves, instead of waiting for Enter? | Built so by the AI's choice: they wait. Fourteen sessions that start together use memory and may each ask something. | cicidi | no |
| QUES-B | Should the shipped configuration hold the key and the count of the waiting sessions (walter-worker-swarm PRD-V to PRD-X)? | Yes, by the AI's choice, once pull request 171 is merged. | cicidi | no |

## Reversibility

`coworker setup --remove` takes the block out of `~/.tmux.conf`. The saves stay, and the plugins can be used without walter-worker.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
