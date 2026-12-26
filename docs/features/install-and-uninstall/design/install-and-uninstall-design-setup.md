---
feature: install-and-uninstall
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Install and Uninstall — Design: setup of the terminal

This is a part of the [install and uninstall design](install-and-uninstall-design.md) and meets the [PRD part on setup](../prd/install-and-uninstall-prd-setup.md). Clauses go on from DSGN-R. The decisions are ARD-AI and ARD-AJ in the [decision history](../decision-history/install-and-uninstall-decision-history.md).

## Design

<a id="dsgn-s"></a>

### DSGN-S — `coworker setup`

The command goes through these steps. It first looks at all of them, prints one line for each with what is there and what it would do, and asks once (PRD-AO, PRD-AP). A step that has nothing to do says "in place" (PRD-AR).

| Step | Does | When it cannot |
|---|---|---|
| tmux | installs it when it is missing or older than 3.2 | prints the command, goes on, and ends with status 1 |
| plugins | fetches tmux-resurrect and tmux-continuum into `~/.coworker/tmux/plugins/` | keeps what is there and says so |
| configuration | writes `~/.coworker/tmux/` and the block in `~/.tmux.conf` (DSGN-T) | says why |
| `claude-tmux` | installs it with `cargo install claude-tmux --locked` when `cargo` is there and the program is not | says that it is optional and how to get it; this is no failure |
| status bar | switches walter-worker's on ([claude-status-bar DSGN-B](../../ui/features/claude-status-bar/design/claude-status-bar-design.md#dsgn-b)) | says why |

| Option | Meaning |
|---|---|
| `--dry-run` | print the steps and change nothing |
| `--yes` | answer the one question with yes. Questions about `sudo` and about the user's own settings are answered with no |
| `--remove` | take setup's work out again |

**Installing tmux.** On macOS it is `brew install tmux`. On Linux it is the first of `apt-get`, `dnf` and `pacman` that is there, with `sudo`; the user sees the whole command and confirms it (PRD-AP). Without a terminal to ask on, the command is printed and not run. Where none of them is found, the user is told to install tmux by hand.

**Fetching the plugins.** Each is fetched with git at the commit named in tmux ARD-D into a folder beside its place, its commit is compared, and only then it takes its place (PRD-AS). An unfinished download therefore never replaces a working plugin. This and `cargo` are the only connections setup makes; it sends nothing about the user.

**Without a terminal** and without `--yes`, setup prints the steps and changes nothing.

<a id="dsgn-t"></a>

### DSGN-T — The user's `~/.tmux.conf`

Setup backs the file up under the label `setup` and puts the block of [tmux DSGN-A](../../tmux/design/tmux-design.md#dsgn-a) at its top (PRD-AQ). When the block is there, it is brought up to date in place. The file is written in one step, so that an interruption leaves the old one. A file that is a link is followed, and the file it points to is changed.

A user who had such a setup by hand, as the owner did, has lines that do the same as the shipped file: the same options with the same values, the loading of the two plugins, and a call of `restore_on_start.sh`. Setup shows them and asks whether to take them out. On no, or with `--yes` alone, they stay: the restore still runs once, because both scripts use the same mark, and the user's values win. A comment that stands directly above lines that all go is taken out with them.

When a tmux server runs, setup lets it read the new file. No session is closed.

`--remove` takes the block out, deletes `~/.coworker/tmux/` except the notes, and runs `coworker statusline off` (PRD-AT). `coworker purge` stops and names `coworker setup --remove` while the block is there.

<a id="dsgn-u"></a>

### DSGN-U — Telling the user

**At the start of a session** (PRD-AN). When tmux is missing or older than 3.2, or setup never ran, the session-start hook shows one line through `systemMessage`: what is missing, and `coworker setup`. It does so at a fresh start and at most once a day.

**In `coworker check`** (PRD-AU). A fifth quick check, `tmux`, looks at the version, the two plugins and the block. When a server named `default` runs, it also looks whether its `status-right` calls the save, and whether the last save is older than ten minutes although the sessions changed. On a machine where setup never ran the check is skipped, as others are when their part is not used (DSGN-O).

**After an update.** The shipped configuration can change with a new version. The installer of DSGN-B does not touch `~/.coworker/tmux/`; the session start copies the two files again when setup ran before and they differ. They are walter-worker's own files, so no question is asked.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
