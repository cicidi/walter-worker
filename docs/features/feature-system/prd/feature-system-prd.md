---
feature: feature-system
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Feature System — PRD

## Overview

A feature, in walter-worker, is a named piece of work that may span several repositories: for example "spec-driven-development" touching two projects. The `ww feature` commands create and edit a feature's record, and activate it in a project. Activating writes a context block into that project's `CLAUDE.local.md`, the personal, uncommitted instruction file Claude Code reads at the start of every session, so the AI starts each session knowing the goal, the projects involved, the key decisions, and the reference documents. The system was called "initiative" until walter-worker PR #12 renamed it.

This document states what the feature system must do. The [design](../design/feature-system-design.md) states how it behaves today, including where the code does not yet meet a requirement. Facts were checked against the code at commit `a0f4ce0`.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| A session starts with the right context | After `ww feature activate <name>`, the project's `CLAUDE.local.md` contains that feature's block and no other feature's block |
| The user's own notes survive | Activating or deactivating changes only the text between the feature markers |
| Old installs keep working | A machine that stored initiatives under the old name can list, show, activate, and remove them |
| Hooks the user can steer | The edit gate can be off for a machine, a project or a folder |

## User Stories

As a developer starting work that spans two repositories, I want one command that records the feature and activates it here, so that I do not hand-write the same context into each project.

As a developer switching tasks, I want to activate a different feature, so that the previous feature's context is replaced rather than piled on top.

As a developer who used walter-worker before the rename, I want my initiatives to keep working, so that the rename costs me nothing.

As a user of a project where I do not want to name a feature before each edit, I switch the edit gate off for that project and keep it on for the others.

As the owner, I name the skills I want in every session, and I write down which skill must run before which.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | A feature has a kebab-case name (lowercase letters and digits joined by single hyphens). Every command rejects any other name with a clear error and a non-zero exit status. |
| **PRD-B** | A feature's record is stored once per machine and shared by every project. It holds a description, the projects in scope with a role and branches each, links, decisions, and reference documents. |
| **PRD-C** | `create` records a new feature and scaffolds its documentation folders in the current project. Creating a name that exists reports it and changes nothing. |
| **PRD-D** | `start` creates the feature if needed, adds the current project to its scope, and activates it, in one command. |
| **PRD-E** | `activate` makes a feature the only active feature of one project, by writing its context block into that project's `CLAUDE.local.md`. `deactivate` removes the block. Text outside the block is never changed. |
| **PRD-F** | `edit` adds projects, links, decisions, and reference documents, changes the description, or archives the feature. Every option given in one command takes effect, or none does. |
| **PRD-G** | `list` and `show` display features without changing anything. |
| **PRD-H** | `remove` asks for confirmation, deletes the record, removes the feature's block from every project in the project catalog (the list kept by `ww project`) and from every worktree of those projects that has it, and keeps the documentation folders. It names the feature's worktrees and branch that are left, with the commands to remove them, and deletes neither. |
| **PRD-I** | Records, markers, and commands from the old "initiative" name keep working until they are removed after 0.2.0; `ww upgrade` migrates old markers in the known instruction files. |
| **PRD-J** | A command that changes `CLAUDE.local.md` in a project other than the current one takes a backup first. |
| **PRD-K** | Claude, Codex and OpenCode cannot change files or commit in a checkout that has no feature. The refusal says how to give it one. |
| **PRD-L** | A new session is given its feature's latest handoff from the tracker. A session that changed files and wrote no handoff gets an automatic one when it closes. |
| **PRD-M** | An automatic handoff goes only to a private repository, and known forms of keys and passwords are taken out first. |
| **PRD-N** | A new session is given where the code is, who is involved, what the work depends on, the documents and the latest decisions. |
| **PRD-O** | walter-worker marks its block in `CLAUDE.local.md` with the word `FEATURE`. Blocks written before with another word, `WW-FEATURE` or `INITIATIVE`, keep working. |
| **PRD-P** | A session started in a folder that has no `CLAUDE.local.md` is told which parent folder's `CLAUDE.local.md` Claude Code loaded in its place, and tells the user. |
| **PRD-Q** | A new session is told, for each project in scope, its team, owners, on-call, Slack channels, upstream, downstream, where it runs and its stack. |
| **PRD-R** | The user can switch the edit gate off for the whole machine, for one catalog project, or for named folders. |
| **PRD-S** | The user can list skills that are on in every session. Each new session is told to load them. |
| **PRD-T** | The user can write rules that say which skills must have run in a session before another skill may run. A call of a skill by the model that breaks a rule is refused and told why. A skill the user types is never refused. |
| **PRD-AK** | The edit gate and the note at session start act only in projects of the catalog; one setting makes both act in every git checkout. The user's list of skills is named everywhere. |
| **PRD-AL** | The handoff of a session that was killed after it changed files is written when the next session starts. A session that is only idle has not ended. |
| **PRD-AM** | When a feature has no main issue on the tracker, the first automatic handoff opens one. |
| **PRD-AN** | When the handoff or the facts of the feature could not be loaded, the new session is told so, with the command that reads them. |
| **PRD-AO** | When the model twice gives no usable handoff, one is written from the git history alone. |
| **PRD-AP** | When the tracker is a local folder, a new session is told how many tickets of its feature are not done. |
| **PRD-AQ** | `edit` also records the people involved, what the feature depends on, and its main issue on the tracker. |
| **PRD-AR** | A new session is told the repository's other checkouts, or only those of its feature when there are many. State notes with nothing in them are left out. |
| **PRD-AS** | A worktree with no feature takes, at its first edit, the feature this session last used in the repository, and a copy of the original's `CLAUDE.local.md` if it has none. |
| **PRD-AT** | `activate` can create a feature that does not exist yet, when the user asks for that with an option. |
| **PRD-AU** | A decision is kept in four parts: the date, the decision, the reason, and who decided. |
| **PRD-AV** | The worktree of a feature is made in the folder `<project>-worktrees`, beside the original checkout when that is there too. |
| **PRD-AW** | The user can switch the behaviors that have a flag, and each skill in `~/.claude/skills`, on or off, also on the dashboard. Claude is refused a skill that is off. A behavior gets a switch when it costs money, sends content out or interrupts the user; the notes taken from a session, the handoff written at its end and being told of the other sessions each have such a switch, on by default. |
| **PRD-AX** | Writing the standing rules loses nothing: comments and other keys in the rules file stay, after a backup; a `CLAUDE.local.md` whose block has no end marker is left as it is and named; a rule is written as its text stands. |
| **PRD-AY** | In a git checkout, `start` gives the feature a worktree on the branch `feat/<name>`, or takes the one it has, and activates it there. The original stays as it is. |
| **PRD-AZ** | When no branch is given, `start` records the branch that is checked out where the feature is activated, and none outside git. |

PRD-U to PRD-AB, the user's standing rules in `CLAUDE.local.md`, are in the part [the standing rules](feature-system-prd-standing-rules.md). PRD-AC to PRD-AJ, the question before a pull request, are in the part [the PR mode](feature-system-prd-pr-mode.md).

## Out of Scope

The project catalog (`ww project`) and `ww status` belong to the [core CLI](../../core-cli/prd/core-cli-prd.md); this feature only supplies the active feature's name and record to them. The daily state file written by `ww state-update` is not feature-aware and is also covered there. Writing a feature's specification documents is the job of the spec skills, not of this command group.

## Resources Needed

Python 3 with the walter-worker package installed. The pytest suites under `tests/python/` cover the commands and the block injection.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft as `initiative-system` (never committed) |
| 0.2 | 2026-11-24 | Renamed to `feature-system` and rewritten from the code at `a0f4ce0` (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: PRD-H names the project catalog; requirements unchanged (ARD-D, ARD-E) |
| 0.4 | 2026-12-07 | PRD-I: marker migration and removal point (ARD-F) |
| 0.5 | 2026-12-14 | PRD-K to PRD-M: the feature gate and the handoff (ARD-G) |
| 0.6 | 2026-12-14 | PRD-N: the fixed facts (ARD-H) |
| 0.7 | 2026-12-25 | PRD-O: a marker of its own (ARD-I) |
| 0.8 | 2026-12-25 | PRD-P: a `CLAUDE.local.md` loaded from a parent folder is named |
| 0.9 | 2026-12-25 | PRD-Q: a session is told the context of each project in scope |
| 0.10 | 2026-12-25 | PRD-R to PRD-T, the switches of the edit gate and the skill settings, moved here from install-and-uninstall (PRD-W to PRD-Y) |
| 0.11 | 2026-12-25 | PRD-O: the word is `FEATURE` again (ARD-K) |
| 0.12 | 2026-12-25 | PRD-U to PRD-AB: the standing rules, in a part of their own (ARD-L to ARD-P) |
| 0.13 | 2026-12-26 | PRD-AC to PRD-AJ: the PR mode, in a part of its own (ARD-Q to ARD-U) |
| 0.14 | 2026-12-26 | PRD-AK to PRD-AW added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.15 | 2026-12-26 | PRD-AX added |
| 0.16 | 2026-12-26 | PRD-AY and PRD-AZ added from the backfill of 2026-12-12 (cicidi/agent-job-tracker#30) |
| 0.17 | 2026-12-26 | PRD-AW: which behaviors get a switch (cicidi/agent-job-tracker#154) |
| 0.18 | 2026-12-26 | PRD-H: worktrees (QUES-AA) |
| 0.18.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.19.0 | 2026-12-27 | PRD-K holds in Codex too (ARD-Y) |
| 0.20.0 | 2026-12-28 | PRD-K holds in OpenCode too (ARD-Z) |
