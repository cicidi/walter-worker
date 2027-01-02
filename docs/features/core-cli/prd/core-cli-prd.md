---
feature: core-cli
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Core CLI — PRD

## Overview

`ww` is walter-worker's command-line tool. This feature covers its configuration core: `init` creates configuration files, `sync` writes that configuration into each AI coding tool's own settings files, `status` summarizes it, `project` keeps a catalog of the user's repositories, `skill` manages skills and the review queue for skills the memory loop proposes, `upgrade` rewrites markers of an older form in the `CLAUDE.local.md` files, `restore` brings back files from the automatic backups, and `state-update` keeps a daily progress note in the project. Analytics, the feature system, memory, and the auto-worker have their own specifications.

The configuration lives in `coworker.yaml` files: one global file at `~/.ww/coworker.yaml` and an optional project file at `<project>/.ww/coworker.yaml`. It lists MCP servers (MCP, the Model Context Protocol, is how AI tools connect to external tool servers), skills, and permissions. The [design](../design/core-cli-design.md) states how the commands behave today, including where the code does not yet meet a requirement. Facts were checked against the code at commit `a0f4ce0`.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| One source of configuration | After `ww sync`, Claude Code, Gemini CLI, and OpenCode each list the MCP servers in `coworker.yaml` |
| The user's own settings survive | A sync, init, or upgrade never removes a setting the user wrote, and every overwrite of a user-visible file can be undone with `ww restore` |
| Local only | No configuration command contacts the network |

## User Stories

As a developer on a new project, I want `ww init --project` to detect the language and tools and write a starting configuration, so that I do not write it by hand.

As a developer using three AI tools, I want one `ww sync`, so that the same MCP servers and permissions reach all of them.

As a developer whose global `CLAUDE.md` is my own, I want `ww upgrade` to leave it alone and tell me where the rules template is, so that I can copy from it by hand.

As a developer whose file was changed by mistake, I want `ww restore <label>` to bring back the copy taken before the change.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | `init --global` creates `~/.ww/coworker.yaml` from a template when it is missing and never overwrites it. |
| **PRD-B** | `init --project` detects the project's language, frameworks, and AI tools, asks for confirmation, and writes the project configuration, `CLAUDE.local.md`, and `.gitignore` entries. It writes no `CLAUDE.md`. What already exists stays: a configuration file is kept as it is; in `CLAUDE.local.md` only the facts about the project are renewed, after a backup; `.gitignore` only gets missing lines. |
| **PRD-C** | The effective configuration is the global file merged with the nearest project file, with documented precedence. An invalid file is reported with a message naming the file, not a stack trace. |
| **PRD-D** | `sync` writes the configured MCP servers, permissions, and skills into each selected tool, and adds no hook (ARD-G). It keeps every entry the user wrote, removes only entries it wrote earlier that are no longer configured, and backs up a file before changing it. A failure in one tool does not stop the others. |
| **PRD-E** | No configuration command makes a network request. |
| **PRD-F** | `status` prints the configuration and the active feature's progress without changing any file. |
| **PRD-G** | `project` adds, edits, lists, shows, and removes catalog entries, and `project sync` writes the catalog into the project's `CLAUDE.local.md` between markers without touching other text. |
| **PRD-H** | `skill list` and `skill new` show and scaffold skills. `skill pending`, `approve`, and `reject` let the user review proposed skills; an approved skill is promoted only after a safety check, and a rejected or failed one is never promoted. |
| **PRD-I** | `upgrade` rewrites `INITIATIVE` markers, the form used before "initiative" was renamed "feature", in the `CLAUDE.local.md` files walter-worker knows. It lists the files first, asks before writing, backs them up, and supports a dry run. It changes no `CLAUDE.md` and says where the rules template is. |
| **PRD-J** | `restore` brings back the files of a backup chosen by path, folder name, or label, after confirmation. |
| **PRD-K** | `state-update` appends a progress note to the managed project's state file, and does nothing outside a managed project. |
| **PRD-L** | A catalog entry also says who owns a project, who is on call, its Slack channels and where it runs. `project edit` records them. |
| **PRD-M** | `skill import` brings the skills of a folder on this machine into Claude Code, called as `/coworker:<skill>`. It looks for a checkout of skill-factory, the older harness, and otherwise takes a folder the user names. It only reads that folder, sends nothing, and does not overwrite a skill the user has edited since. |
| **PRD-N** | Moved on 2026-12-26: the status line is [claude-status-bar](../../ui/features/claude-status-bar/prd/claude-status-bar-prd.md) PRD-A to PRD-G. |
| **PRD-Z** | A deploy fact that looks like a key or a password is refused and not written into the catalog. |
| **PRD-AA** | A project entry that is wrong in the catalog affects only itself: the others are still read, and the user is told which project and field are wrong. The wrong entry stays in the file. When the file is not YAML, the message names the line. |
| **PRD-AB** | `project add` and `project edit` store the full path of a project, even when the user types `.` or `~`. |
| **PRD-AC** | A new backup never replaces an older one, even when two are made in the same second. |
| **PRD-AD** | `restore` by label accepts only an exact match of the label, and takes the newest backup with that label. |
| **PRD-AE** | With an active feature, `status` counts the stored sessions of that feature in the repository and in its worktrees under `<repo>-worktrees`. |
| **PRD-AG** | The name of a skill holds lower-case letters, digits and dashes only; no name writes a file outside its folder. |
| **PRD-AH** | In a file another program owns, such as `~/.claude.json`, `sync` and `restore` change only the list of MCP servers. A file that cannot be read is left alone and named. |
| **PRD-AI** | For each tool, `sync` replaces the settings file in one step: an interrupted run leaves either the old file or the new one. The file keeps its permissions, and a link stays a link. |
| **PRD-AJ** | `sync` writes nothing into a skill folder that is a link. From a checkout of this repository it installs its own skills as they are in that checkout, not an older copy. |
| **PRD-AK** | `restore` accepts only a folder that a backup of `ww` made. Any other folder is refused, and nothing is written. |

PRD-O to PRD-Q, the settings file, are in the part [the settings file](core-cli-prd-settings.md). PRD-R to PRD-Y, the skills this repository ships and the records of proposed skills, are in the part [the shipped skills](core-cli-prd-skills.md). PRD-AL to PRD-AW, one settings file and the page that changes it, are in the part [the settings page](core-cli-prd-settings-page.md).

## Out of Scope

A Cursor adapter: `sync` does not write Cursor configuration; skills reach Cursor through a script ([install-and-uninstall](../../install-and-uninstall/prd/install-and-uninstall-prd.md)). Expanding `$VARIABLE` references or reading `~/.ww/.env` for secrets: values are copied as written (QUES-G in the design). The feature commands, analytics, memory, and the auto-worker.

## Resources Needed

Python 3.11 or later with Click, Pydantic 2, PyYAML, and Rich. The pytest suites under `tests/python/` are the regression net.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft from the legacy core PRD (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0`; the false Cursor adapter and secret-reference claims removed; letter IDs (ARD-A) |
| 0.3 | 2026-11-24 | PRD-D: `sync` adds no hook (ARD-G) |
| 0.4 | 2026-12-25 | PRD-L: owners, on-call, Slack channels and deploy facts in the catalog |
| 0.5 | 2026-12-25 | PRD-M: importing skills; PRD-N: the status line |
| 0.6 | 2026-12-25 | Part on the settings file added: PRD-O to PRD-Q, moved from install-and-uninstall |
| 0.7 | 2026-12-25 | Part on the shipped skills added: PRD-R to PRD-Y |
| 0.8 | 2026-12-25 | PRD-B, PRD-G, PRD-I: no command writes a `CLAUDE.md` since commit `80e4465` (install-and-uninstall ARD-K); Python 3.11 |
| 0.9 | 2026-12-26 | PRD-N moved to claude-status-bar (ui ARD-A) |
| 0.10 | 2026-12-26 | PRD-N: off by default, and the installed version |
| 0.11 | 2026-12-26 | PRD-Z to PRD-AE added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30); PRD-B: what exists is kept (design QUES-B) |
| 0.12 | 2026-12-26 | PRD-AA: every field; PRD-AG added |
| 0.13 | 2026-12-26 | PRD-AH to PRD-AK added from the backfill of 2026-12-12 (cicidi/agent-job-tracker#30) |
| 0.14 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 0.14.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.15.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.16.0 | 2026-12-28 | The part on the settings page added: PRD-AL to PRD-AW (cicidi/walter-worker#302) |
