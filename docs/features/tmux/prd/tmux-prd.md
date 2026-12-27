---
feature: tmux
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# tmux — PRD

## Overview

tmux is a program that keeps several terminals open in one window and keeps them running when the window closes. walter-worker needs it: a team of sessions works in tmux panes ([walter-worker-swarm](../../walter-worker-swarm/prd/walter-worker-swarm-prd.md) PRD-I), and the dashboards answer a waiting session by typing into its pane. Until now the owner's machine had a tmux configuration made by hand, and every other machine had none. This feature covers what walter-worker provides for tmux: how sessions are named, how they are saved and come back after a restart, how their names are shown, and the status bar of tmux. Installing tmux and its plugins is in [install-and-uninstall](../../install-and-uninstall/prd/install-and-uninstall-prd-setup.md).

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| Nothing is lost when the machine restarts | After a restart every tmux session, window, pane and folder of the last save is back, and each pane that ran Claude Code offers the command that resumes that very session |
| The owner's tmux is the shipped tmux | After setup on the owner's machine, the settings that were there before are still in force |
| A second machine is like the first | The same command gives the same tmux on Linux and on a Mac |
| A user's own settings win | A setting the user writes in `~/.tmux.conf` is in force, not walter-worker's |

## User Stories

- As the owner, I restart my computer and find my fourteen sessions where they were, and I go on with each conversation by pressing Enter.
- As the owner, I see at the foot of the terminal which session I am in and in which folder.
- As a new user with a tmux configuration of my own, I get what walter-worker needs without losing a line of mine.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | walter-worker ships one tmux configuration. It holds what the owner's configuration held on 2026-12-26: 24-bit color, pass-through, mouse, clipboard, the status bar, the pop-up of `claude-tmux`, saving and restoring. |
| **PRD-B** | A checkout's tmux session is named after the checkout's folder (walter-worker-swarm ARD-S). One command makes or enters it. |
| **PRD-C** | The status bar of tmux is one line. The name of the session is on the left, and the folder of the current pane is on the right, with `~` for the home folder. After it stands how many sessions of that folder's project wait for an answer, and a key opens them in a pop-up. The current window is marked. |
| **PRD-D** | The sessions, windows, panes and folders are saved every minute, without the user doing anything. |
| **PRD-E** | When the tmux server starts, the last save comes back once, even when several terminals connect at the same moment. A second tmux server that another program starts restores nothing and overwrites no save. |
| **PRD-F** | A save also records which Claude Code session ran in which pane. After a restore, each of these panes has the command that resumes its session typed in, and the user starts it with Enter. |
| **PRD-G** | The user's own `~/.tmux.conf` stays theirs: walter-worker adds one marked block, after a backup, and what the user writes below it wins. |
| **PRD-H** | Without the plugins or without `claude-tmux` tmux still starts, without an error message. |
| **PRD-I** | The saves hold the command line of every pane. Only the user can read them, and setup says what they hold and where they are. |

## Out of Scope

- The names of the terminal program's own tabs (WezTerm). They belong to the computer-config repository.
- Renaming tmux sessions that exist.
- What the panes showed before the restart: only their folders and Claude sessions come back.
- The window that lists the waiting sessions, and its count in the status bar: walter-worker-swarm PRD-V to PRD-X.

## Resources Needed

- **Limits:** tmux 3.2 or later, the first with `display-popup` ([tmux CHANGES](https://raw.githubusercontent.com/tmux/tmux/master/CHANGES), "CHANGES FROM 3.1c TO 3.2").
- **Preferences:** the owner's present look, Benjamin Blue.
- **Time:** not apply.
- **Resources:** a Mac or a macOS runner, to test there.
- **Tools:** the plugins [tmux-resurrect](https://github.com/tmux-plugins/tmux-resurrect) and [tmux-continuum](https://github.com/tmux-plugins/tmux-continuum), both MIT; the program [claude-tmux](https://crates.io/crates/claude-tmux), AGPL-3.0-only.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | PRD-I: who can read the saves |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.0 | 2026-12-27 | PRD-C: the count of the waiting sessions and the key that opens them |
