---
feature: install-and-uninstall
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Install and Uninstall — PRD: setup of the terminal

This is a part of the [install and uninstall PRD](install-and-uninstall-prd.md). It says how a machine gets tmux, its plugins and the Claude status bar. What they do is in [tmux](../../tmux/prd/tmux-prd.md) and [claude-status-bar](../../ui/features/claude-status-bar/prd/claude-status-bar-prd.md).

## Overview

A Claude Code plugin cannot install a system program and must not change a user's files unasked. Installing the plugin therefore stays as it is, and one command, `ww setup`, does the rest with the user watching.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| A new machine is ready in two steps | After installing the plugin and running `ww setup`, `ww check` reports no fault about tmux |
| Nothing of the user's is lost | After `ww setup --remove`, `~/.tmux.conf` is as it was before |

## User Stories

- As the owner with a new Mac, I run one command and have the tmux and the status bar I know.
- As a user with a tmux configuration of my own, I see what will change before it changes, and I can take it back.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-AN** | tmux is required. When it is missing or too old, the user is told at the next fresh session, with the command that puts it right. walter-worker's other parts keep working until then. |
| **PRD-AO** | One command, `ww setup`, brings a machine to the full state: tmux, its two plugins, walter-worker's tmux configuration, `claude-tmux`, and the Claude status bar. It works on Linux and on macOS. |
| **PRD-AP** | Setup first shows everything it will do and asks once. It asks separately before it uses `sudo`, and before it changes something the user made. |
| **PRD-AQ** | Every file of the user's is backed up before it is changed, and can be brought back with `ww restore`. |
| **PRD-AR** | Setup can be run again at any time. What is in place is left alone. |
| **PRD-AS** | The plugins are fetched at a fixed commit, which is checked after the download. |
| **PRD-AT** | `ww setup --remove` takes out what setup put in, and leaves tmux itself, the saved tmux sessions and everything that belongs to the user. |
| **PRD-AU** | `ww check` reports when tmux, a plugin or the block in `~/.tmux.conf` is missing, and when nothing is being saved. |
| **PRD-BB** | Where Codex is used, setup offers the setting by which the Live page finds the window of a session. It is written only after a yes to that question (web-dashboard ARD-DZ). |


## Out of Scope

- Windows, and Linux systems without apt, dnf or pacman: there the user installs tmux by hand.
- The terminal program and the shell; they belong to the computer-config repository.

## Resources Needed

The same as in the [entry file](install-and-uninstall-prd.md#resources-needed), plus git for the plugins and `cargo` for a user who wants `claude-tmux`.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.1.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.2.0 | 2026-12-28 | PRD-BB: the setting of Codex (cicidi/walter-worker#275) |
