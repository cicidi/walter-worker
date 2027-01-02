---
feature: install-and-uninstall
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Install and Uninstall — Design: setup of the terminal

This is a part of the [install and uninstall design](install-and-uninstall-design.md) and meets the [PRD part on setup](../prd/install-and-uninstall-prd-setup.md). Clause identifiers continue from DSGN-R. The decisions are ARD-AI and ARD-AJ in the [decision history](../decision-history/install-and-uninstall-decision-history.md).

## Design

<a id="dsgn-s"></a>

### DSGN-S — `ww setup`

The command goes through these steps. It first looks at all of them, prints one line for each that says what is there and what it would do, and asks once (PRD-AO, PRD-AP). A step that has nothing to do says "in place" (PRD-AR).

| Step | Does | When it cannot |
|---|---|---|
| tmux | installs it when it is missing or older than 3.2 | prints the command, goes on, and ends with status 1 |
| plugins | fetches tmux-resurrect and tmux-continuum into `~/.ww/tmux/plugins/` | keeps what is there and says so |
| configuration | writes `~/.ww/tmux/` and the block in `~/.tmux.conf` (DSGN-T); sets the folder of the saves to mode 0700, and says where it is and that it holds the command line of every pane | says why |
| `claude-tmux` | installs it with `cargo install claude-tmux --locked` when `cargo` is there and the program is not | says that it is optional and how to get it; this is not a failure |
| status bar | switches walter-worker's on ([claude-status-bar DSGN-B](../../ui/features/claude-status-bar/design/claude-status-bar-design.md#dsgn-b)) | says why |
| Codex | asks whether to put one line into its `config.toml` (DSGN-V); this step is there only when Codex has a folder | names the line and the table it belongs in |
| Codex rule | asks whether sessions of Codex may run one form of `ww ask` outside their sandbox, and writes a file of its own for it ([walter-worker-swarm DSGN-AB](../../walter-worker-swarm/design/walter-worker-swarm-design-asking-models.md#dsgn-ab)); this step is there only when Codex is installed. `--yes` does not write it | says which condition is not met |

| Option | Meaning |
|---|---|
| `--dry-run` | print the steps and change nothing |
| `--yes` | answer the one question with yes. Questions about `sudo` and about the user's own settings are answered with no |
| `--remove` | undo setup's work |

**Installing tmux.** On macOS the command is `brew install tmux`. On Linux setup uses the first of `apt-get`, `dnf` and `pacman` that is there, with `sudo`; the user sees the whole command and confirms it (PRD-AP). Without a terminal to ask on, the command is printed and not run. Where none of them is found, the user is told to install tmux by hand. After the install, setup looks at the version again, because an older system can still supply one below 3.2. When a tmux server runs, setup says before the question that new windows may not reach it until it is restarted.

**Fetching the plugins.** Each is fetched with git, at the commit named in tmux ARD-D, into a folder beside its final place. Its commit is compared, and only then is it moved into place (PRD-AS). An unfinished download therefore never replaces a working plugin. This and `cargo` are the only connections setup makes; it sends nothing about the user.

**The exit status** is 1 when tmux, a plugin, the configuration or the status bar could not be put in place. It is 0 for a dry run, an answer of no, a missing `claude-tmux`, and a run without a terminal and without `--yes`.

**Without a terminal** and without `--yes`, setup prints the steps and changes nothing.

<a id="dsgn-t"></a>

### DSGN-T — The user's `~/.tmux.conf`

Setup backs the file up under the label `setup` and puts the block of [tmux DSGN-A](../../tmux/design/tmux-design.md#dsgn-a) at its top (PRD-AQ). When the block is already there, it is updated in place. The file is written in one step, so that an interruption leaves the old file in place. A file that is a link is followed, and the file it points to is changed.

When tmux starts, it reads every one of these files that exists, in this order: `~/.tmux.conf`, `$XDG_CONFIG_HOME/tmux/tmux.conf`, `~/.config/tmux/tmux.conf` (seen with tmux 3.4). The block goes into the first one the user has, or into a new `~/.tmux.conf`. Setup notes the file in `~/.ww/setup.json`, because a program that cron starts does not have `XDG_CONFIG_HOME`. Setup looks for the folder of the saves in all of them, and for needless lines only in the file with the block. A file that cannot be read is named, and nothing is changed in it.

A user who had made such a setup by hand, as the owner did, has lines that do the same as the shipped file: the same options with the same values, the loading of the two plugins, and a call of `restore_on_start.sh`. Two more kinds of line belong to this group although their values differ: a `status-right` that calls `continuum_save.sh`, shown with what replaces it, and `@continuum-restore on`, which would restore a second time. Setup shows them all and asks whether to take them out. When the answer is no, or with `--yes` alone, they stay: the restore still runs once, because both scripts use the same mark, and the user's values win. A line of the user's that does something similar in other words, such as their own key for `claude-tmux`, is not among them and wins. When the user sets an option twice, with different values, none of its lines is shown. A comment directly above a group of lines is taken out with them when all of those lines are taken out.

A `status-right` of the user's own that does not call the save replaces the one that does, and then tmux-continuum saves nothing. Setup shows such a line, says so, and offers to put one more line below it: `set -ga status-right` with the call of `continuum_save.sh`, which prints nothing, so the user's status bar looks as before. It ends in a comment that names walter-worker, by which `--remove` finds it and takes it out. `--dry-run` shows the same text. With `--yes` alone nothing is added, as with the lines above. A line that stands inside a block of its own, such as an `if`, is only named, with the line to put below it.

The lines taken out, and a status line that was replaced, are kept in `~/.ww/setup.json`. When that file does not have the shape setup writes, setup and `--remove` name it and stop.

tmux-continuum switches off the user service `tmux.service` of systemd when it is loaded without `@continuum-boot on` (`systemd_disable.sh` at `0698e8f`). A user can have their own service of that name. When it is enabled, setup says so in the printed steps, before the question. When its file is a regular one in `~/.config/systemd/user/`, setup also says how to keep it: `set -g @continuum-boot on` above the block, put there after setup, because a new block goes above everything. For a service from elsewhere setup does not give this advice, because the plugin would then write a file of its own over it (`systemd_enable.sh`).

When the server named `default` runs, setup lets it read all of the user's files, not the shipped one alone, so that the user's values win there too. No session is closed.

`--remove` takes the block out and puts the kept lines back where they stood, or at the end when their neighbors are gone. A kept line that is back already, as after `ww restore setup`, is not put in again. When setup had switched the status bar on, the command switches it off and puts the kept status line back. A status bar that the user switched on by hand stays. In the running server it unsets the two hooks of tmux-resurrect and those of its two keys that call a script in `~/.ww/tmux/`, because they would point to files that are gone, and then lets the server read the file. Then it deletes `~/.ww/tmux/` (except the notes) and `setup.json`, and names the folder of the saves, which stays (PRD-AT). `ww purge` stops and names `ww setup --remove` while the block is there.

<a id="dsgn-u"></a>

### DSGN-U — Telling the user

**At the start of a session** (PRD-AN). When tmux is missing or older than 3.2, or setup never ran, the session-start hook shows one line through `systemMessage`: what is missing, and `ww setup`. It does so at a fresh start and at most once a day.

**In `ww check`** (PRD-AU). A fifth quick check, `tmux`, looks at the version, the two plugins and the block. When a server named `default` runs, it also looks whether its `status-right` calls the save, and names `ww setup` as the way to put it right, and whether the last save misses a session. It names each session that has been open for more than ten minutes and is not in the last save, when that save is older than ten minutes too and a terminal has been attached for that long. Without a terminal, tmux draws no status bar and so saves nothing. A change of windows or panes alone is not noticed, because tmux gives no time for it. On a machine where setup never ran, the check is skipped, as other checks are when their part is not used (DSGN-O).

**After an update.** The shipped configuration can change with a new version. The installer of DSGN-B does not touch `~/.ww/tmux/`; a fresh session start copies the two files again when setup ran before and they differ. A session that is compacted does not copy them, because it still runs the hook of the old version and would bring the old files back. They are walter-worker's own files, so no question is asked.

<a id="dsgn-v"></a>

### DSGN-V — The title of a Codex window

The Live page finds the window of a Codex session by its title, which needs `terminal_title = ["thread-id"]` under `[tui]` in `config.toml` ([web dashboard DSGN-EG](../../ui/features/web-dashboard/design/web-dashboard-design-live-answers.md#dsgn-eg)). That file is the user's, in `$CODEX_HOME` or `~/.codex`. So setup shows the line and asks for it with a question of its own; with `--yes` alone nothing is written (PRD-AP).

After a yes, setup reads the file again, because it may have changed while the question stood there. It backs the file up under the label `setup` (PRD-AQ) and writes it in one step. The line goes below `[tui]`, or with that table to the end of the file. Setup reads the result before it writes it: everything but this one setting must be as it was. When it is not, when the user has a title of their own, or when the file cannot be read, setup changes nothing and names the line to add by hand.

The line ends in a comment that names walter-worker, and so does a `[tui]` that setup had to add. `--remove` takes out the line, and that `[tui]` when nothing else was written below it, and leaves what the user wrote. The ends of the lines, LF or CRLF, stay as they are.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | After the spec review: what was taken out is kept and put back; which file the server reads; two more kinds of line; private saves; the version after an install |
| 0.3 | 2026-12-26 | Exit status; which lines are not shown; what `--remove` does with the status bar and the keys |
| 0.4 | 2026-12-26 | A `tmux.service` of the user's is named before the question |
| 0.5 | 2026-12-26 | DSGN-U: when a save counts as missing, and only a fresh start renews the files |
| 0.6 | 2026-12-26 | DSGN-T: how a user keeps a `tmux.service` |
| 0.7 | 2026-12-27 | DSGN-T: which files tmux reads, and that all of them count; a line that a restore brought back is not put in twice |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.8.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.8.1 | 2026-12-27 | A `setup.json` changed by hand is named instead of ending in a Python error |
| 0.9.0 | 2026-12-27 | DSGN-T, DSGN-U: a `status-right` of the user's that stops the saving is named, and setup offers the missing call |
| 0.10.0 | 2026-12-28 | DSGN-S, DSGN-V: setup offers the line for the title of a Codex window (cicidi/walter-worker#275) |
| 0.10.1 | 2026-12-28 | DSGN-V: the file is read again after the yes, and `--remove` takes back all that setup wrote (cicidi/walter-worker#275) |
| 0.11.0 | 2026-12-28 | DSGN-S: the step for the rule that lets Codex run `ww ask` (cicidi/walter-worker#272) |
