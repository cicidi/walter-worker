---
feature: feature-system
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Feature System — PRD: the standing rules

This is a part of the [feature system PRD](feature-system-prd.md). The behavior is in the [design part](../design/feature-system-design-standing-rules.md). Identifiers continue from the entry file, which ends at PRD-T.

## Overview

A standing rule is one sentence the user wants every AI coding session to follow, such as "Stage files by explicit path." The user keeps these sentences in one file, `~/.ww/rules.yaml`, and switches each one on or off. Activating a feature writes the rules that are on into the folder's `CLAUDE.local.md`, next to the feature's block. A switch changed on the dashboard's Rules page is written at once into every folder that already takes the rules.

Four other things are called rules and are not meant here: the skill-order file of PRD-T, which says which skills must run before another; the wrong-history rules of the [memory platform](../../memory-platform/prd/memory-platform-prd.md); the critical-rules block that `ww init` writes ([core CLI](../../core-cli/prd/core-cli-prd.md)); and the validation rules of the [review loop](../../autoworker/prd/autoworker-prd.md).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| A short list the user controls | Every standing rule a session is given comes from the user's rules file and is switched on there |
| A switch needs no new activation | When a switch request returns, every folder that takes the rules holds the new block |
| Nothing of the user's is lost | No write removes text the user wrote, in the rules file or in a `CLAUDE.local.md` (PRD-AX) |

## User Stories

- As a developer whose stored lessons no session reads, I want a short list of rules I picked by hand, so that every session starts with them.
- As a developer trying out a rule, I want to switch it off and on without editing files in each project.
- As a developer with several git worktrees of one project, I want a switch to reach all of them, so that no folder keeps an old set of rules.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-U** | The rules are kept in one file that the user owns and can edit by hand. A rule has an id and a text, and may have a category, an on-off flag that is off unless set, a note on why it exists, and the date it was added. A missing file means there are no rules. |
| **PRD-V** | Starting or activating a feature in a folder writes the rules that are switched on, in the order of the file, into that folder's `CLAUDE.local.md` as one block between two markers, and says how many it wrote. |
| **PRD-W** | Activating again leaves exactly one rules block. When no rule is switched on, the block is removed and nothing is said about rules. |
| **PRD-X** | The dashboard shows every rule with its text, category, note, id and date, how many are switched on, and where the rules file is. |
| **PRD-Y** | A switch on the dashboard sets one rule's flag in the rules file. A switch for an unknown rule is refused as not found, and a request that another website could have sent is refused. In both cases the file is unchanged. |
| **PRD-Z** | A switch is written at once into every folder that takes the rules: the checkout of each project in the project catalog and each of its git worktrees, where `CLAUDE.local.md` has an active feature or a rules block. Any other folder is left alone. The reply names the files that changed. |
| **PRD-AA** | A write changes only the flag in the rules file and the rules block in a `CLAUDE.local.md`. Other text in either file survives, and an overwritten file can be recovered, as the [parent PRD](../../walter-worker/prd/walter-worker-prd.md) asks of every command. |
| **PRD-AB** | The automated tests never read the developer's own rules file and never write into the developer's real project folders. |

## Out of Scope

- Adding, rewording or deleting a rule through a command or the dashboard: the user edits the file (design QUES-R).
- Different rules for different projects.
- Checking whether a session obeyed a rule.

## Resources Needed

The dashboard for the Rules page, and `git` for listing a project's worktrees. Otherwise as in the [entry file](feature-system-prd.md#resources-needed).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Written from the code at `07fe388`, starting from the draft in walter-worker PR #141 |
| 0.2 | 2026-12-26 | Nothing of the user's is lost: met (feature-system IMPL-S) |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
