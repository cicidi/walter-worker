---
feature: core-cli
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Core CLI — PRD: file safety

## Overview

This part belongs to the [PRD](core-cli-prd.md). It adds the requirements that walter-worker PRs #40, #45, #46, #49, #51, and #64 put into effect between commits `634adf1` and `aee499f`. They share one subject: `sync`, `restore`, and `upgrade` rewrite files that the user or another program also owns, and each of these PRs removed a way in which such a rewrite lost data.

The clearest case is `~/.claude.json`. It is the file where Claude Code, the AI coding tool, keeps its own state, such as its project list and usage counters. `sync` writes one key of it, `mcpServers`, the list of MCP servers (MCP, the Model Context Protocol, is how an AI tool connects to external tool servers). Until PR #46, every global sync wrote the file back with that one key and nothing else. How the commands behave today is in the [design part](../design/core-cli-design-file-safety.md).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Another program's file keeps its own content | After `coworker sync` and after `coworker restore`, every key of `~/.claude.json` other than `mcpServers` is unchanged |
| An interrupted command loses nothing | A settings file or the record of written servers is either the old version or the new one after a crash, never empty |
| A restore can be undone | After `coworker restore`, a backup labelled `pre-restore` holds the files it overwrote |
| A skill's source is never overwritten by its copy | After `coworker sync`, no file in the walter-worker repository's `skills/` folder has changed |

## User Stories

As a Claude Code user, I want `coworker sync` to change only the MCP server list in `~/.claude.json`, so that my projects, counters, and onboarding state survive every sync.

As a developer who restored the wrong backup, I want the files that the restore overwrote to be kept, so that I can put them back.

As a maintainer who edits walter-worker's skills in the repository, I want `sync` to install the repository's version and never to write into the repository, so that my edits reach Claude Code and are not replaced by an old copy.

As a developer upgrading from the "initiative" name, I want `upgrade` to show me which files it will rewrite and to ask first, so that no instruction file changes without my knowledge.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-L | In a file that another program owns, `sync` and `restore` change only the keys walter-worker manages. In `~/.claude.json` that is the `mcpServers` key alone. When the file cannot be read as a JSON object, the command leaves it untouched and says so. |
| PRD-M | Each settings file `sync` writes, and its record of the servers it wrote, is replaced in one step, so that an interruption leaves the old file or the new one. A write keeps the file's permission bits, follows a symbolic link, is skipped when nothing changes, and is preceded by a backup of the old file. The record is saved only after the settings file. |
| PRD-N | `sync` never writes into a skill folder that is a symbolic link. |
| PRD-O | For a skill that the walter-worker repository ships, `sync` installs the repository's current version, not an older copy. |
| PRD-P | `restore` accepts only a backup folder that walter-worker's own snapshot made, and refuses any other folder without writing a file. |
| PRD-Q | Before `restore` overwrites any file, it copies the current files into a new backup, so that the restore can be undone. |
| PRD-R | `upgrade` rewrites old `INITIATIVE` markers as `FEATURE` only in files that hold them, after a backup. It lists the files first. It writes nothing in a dry run or without a terminal unless `-y` is given, and in a terminal it asks before writing. A second run changes nothing. |

PRD-D in the [PRD](core-cli-prd.md) already requires `sync` to remove entries it wrote earlier that are no longer configured. PR #49 made that hold when the `mcp` list becomes empty; the design part states this under DSGN-L.

## Out of Scope

Moving a `mcpServers` block found in Claude Code's `settings.json` into `~/.claude.json` is still not done (QUES-O in the [design](../design/core-cli-design.md#open-questions)). Restoring the pristine snapshot belongs to `uninstall.sh --restore-pristine` in [setup-deploy](../../setup-deploy/prd/setup-deploy-prd.md). Which markers a feature block uses, and when the old-marker reading code is removed, belong to the [feature system](../../feature-system/prd/feature-system-prd.md) (PRD-I there).

## Resources Needed

Nothing beyond the [PRD](core-cli-prd.md#resources-needed). The marker migration runs `git worktree list` to find a project's checkouts, so git must be installed. What `upgrade` does on a machine without git is UNKNOWN: no test covers it, and the owner should say whether that case must work.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with PRD-L to PRD-R, from the code at `aee499f` and PRs #40, #45, #46, #49, #51, and #64 |
