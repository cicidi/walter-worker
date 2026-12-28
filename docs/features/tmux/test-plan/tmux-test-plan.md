---
feature: tmux
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# tmux — Test Plan

Cases for the [PRD](../prd/tmux-prd.md) as designed in the [design](../design/tmux-design.md). Every automated case starts a tmux server of its own.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-A | A server that reads the shipped file has the owner's settings of 2026-12-26 in force, and prints no error; reading it three times adds no entry twice; without a `tmux-256color` in the terminal database `screen-256color` is used | `tests/python/test_tmux_conf.py` | pass 2026-12-26 |
| **TST-B** | PRD-C | The left of the bar holds the name of the session. The right holds the folder, with `~` for the home folder and the whole path elsewhere, including for a folder whose name begins like the home folder's. After it stand ❓ and the count of the project's waiting sessions, and nothing without `ww`; the prefix key and `a` open them, and `ww setup --remove` takes the key back. The colors of the window names reach the bar as they are written | the same file; the key's removal: `test_tmux_block.py::test_remove_unbinds_the_key_of_the_waiting_sessions` | pass 2026-12-27 |
| **TST-C** | PRD-G | A setting below the block wins over the shipped one | the same file | pass 2026-12-26 |
| **TST-D** | PRD-D, PRD-H | The bar calls the save even when another tmux server runs, and only once. A server of another name, with a client attached, writes no save. Without the plugins and without `claude-tmux` the server starts without a message | the same file | pass 2026-12-26 |
| **TST-E** | PRD-E | A fresh server restores the last save once; a second reading of the file, an old server and a server of another name restore nothing; a save made meanwhile does not take the place of the one restored; `walter-worker` comes back when `walter-worker-ui` is already open; `@resurrect-dir` below the block is followed | `tests/python/test_tmux_restore.py` | pass 2026-12-26 |
| **TST-F** | PRD-B | `open` makes a session named after the checkout's folder, also from a folder inside it and for a name with a dot or a `#`; a second call enters it; a session of that name in another folder is refused with a hint at `--name` | `tests/python/test_cli_tmux.py` | pass 2026-12-27 |
| **TST-G** | PRD-F, PRD-I | `note` writes the panes and ids beside the last save, no text of a conversation and no teammate, and deletes notes without a save; after a restore and one more save the sessions not started yet are still noted; when Claude Code cannot be asked the old note stays; in a server of another name it writes nothing; the note can be read by the user only | `tests/python/test_tmux_sessions.py` | pass 2026-12-26 |
| **TST-H** | PRD-F | `resume` types the command without Enter into a pane with a shell, with a `cd` before it when the pane is in another folder; it waits for a shell that starts slowly; it types once, even when it runs twice; it types nothing into a pane that runs a program or is gone, nor for a session that runs, nor for an id of another form, nor when Claude Code cannot be asked | the same file | pass 2026-12-26 |
| **TST-I** | PRD-A to PRD-F | TST-A to TST-H on macOS | by hand on a Mac with tmux installed: `python -m pytest tests/ -q` and `bats tests/setup/ tests/hooks/` (walter-worker ARD-N) | not run |
| **TST-J** | PRD-A, PRD-C, PRD-G | On the owner's machine the options in force before and after setup are compared, and none is lost; every session still runs | By hand: `tmux show -g` before and after | pass 2026-12-27; see the notes below |
| **TST-K** | PRD-E, PRD-F | After a restart of the machine the sessions are back and the panes hold their resume commands | By hand, at the owner's next restart | not run |

## Test Execution Order

TST-A to TST-H, TST-I by hand on a Mac, TST-J, and TST-K at the next restart.

## Expected Pass Threshold

TST-A to TST-J pass before the work is called done. The result of TST-K is noted when it has been run.

TST-J on 2026-12-27, Linux, tmux 3.4: all 26 panes kept their processes. The options for windows and for the server are the same. Of the global options these changed, as DSGN-B and DSGN-C want it: the plugins are loaded from `~/.coworker/tmux`, continuum no longer restores by itself, two hooks for the Claude sessions were added, and the folder in the status bar is worked out by tmux and not by a script. The next automatic save was made by the new plugin, and a second look with `ww setup --dry-run` found everything in place. The two lines of `ww lead inbox --tmux` stood in the owner's file, so the count stood there twice; they were taken out by hand after a backup.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-A | TST-A, TST-I, TST-J |
| PRD-B | TST-F, TST-I |
| PRD-C | TST-B, TST-I, TST-J |
| PRD-D | TST-D, TST-I |
| PRD-E | TST-E, TST-I, TST-K |
| PRD-F | TST-G, TST-H, TST-I, TST-K |
| PRD-G | TST-C, TST-J |
| PRD-H | TST-D |
| PRD-I | TST-G, install-and-uninstall TST-BB |


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | After the spec review: cases for names, other servers, slow shells, a second restore, and private saves |
| 0.3 | 2026-12-26 | TST-I: by hand on a Mac, because no CI job runs on one (walter-worker ARD-N) |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.2 | 2026-12-27 | Test Execution Order: TST-I runs by hand on a Mac, not in CI, as its row says |
| 0.4.0 | 2026-12-27 | TST-B: the count and the key |
| 0.4.1 | 2026-12-27 | TST-J passed on the owner's machine |
| 0.4.2 | 2026-12-27 | TST-F: a name with a `#` |
| 0.4.3 | 2026-12-28 | TST-B: the colors of the window names |
