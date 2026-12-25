---
feature: standing-rules
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Standing Rules — PRD

## Overview

A standing rule is one sentence the user wants every AI coding session to follow, such as "Stage files by explicit path." The user keeps these sentences in one file, `~/.coworker/rules.yaml`, and each rule has its own on-off switch. When a [feature](../../feature-system/prd/feature-system-prd.md) is started or activated in a project folder, walter-worker writes the rules that are switched on into that folder's `CLAUDE.local.md`, the personal instruction file Claude Code reads at the start of every session (see the [glossary](../../../design/walter-worker-design.md#glossary)). The dashboard has a Rules page with one switch per rule, and a switch changed there is written at once into every folder that already takes the rules.

The [design](../design/standing-rules-design.md) states how this behaves today, including where the code does not yet meet a requirement. Facts were checked against the code at commit `aee499f`. The feature was added by walter-worker pull requests #35 (`d44cac8`) and #42 (`2784a67`), both merged on 2026-12-05.

The word "rules" names three other things in walter-worker, none of which this feature covers: the wrong-history rules that the [memory platform](../../../../memory-platform/prd/memory-platform-prd.md) writes, the protected critical-rules block of a project's `CLAUDE.md` that `coworker init` writes ([core-cli](../../core-cli/prd/core-cli-prd.md)), and the validation rules of the [review loop](../../../../autoworker/prd/autoworker-prd.md).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| A short list the user controls | Every standing rule a session is given comes from `~/.coworker/rules.yaml`, and only rules that are switched on are given |
| A switch takes effect without activating again | When a switch request returns, every folder that takes the rules already holds the new block |
| Nothing of the user's is lost | No write made by this feature removes text the user wrote, in the rules file or in a `CLAUDE.local.md`; this is the parent PRD's second goal, and it is not yet met (design QUES-A and QUES-B) |

## User Stories

As a developer whose stored lessons are never read by a session, I want a short list of rules that I picked by hand, so that every session in my projects starts with them.

As a developer trying out a rule, I want to switch one rule off and on without editing files in each project, so that I can see whether the rule helps.

As a developer who works in several git worktrees of one project, I want a switch to reach all of them at once, so that no folder keeps an old set of rules until I remember to activate its feature again.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | The rules are kept in one file that the user owns and can edit by hand, `~/.coworker/rules.yaml`. A rule has an id and a text, and may have a category, an on-off flag that is off unless set, an evidence note, and the date it was added. A missing file means there are no rules. |
| **PRD-B** | Starting or activating a feature in a folder writes the rules that are switched on, in the order of the file, into that folder's `CLAUDE.local.md` as one block between two markers, and reports how many rules it wrote. |
| **PRD-C** | Activating again leaves exactly one rules block. When no rule is switched on, the block is removed and nothing about rules is reported. |
| **PRD-D** | The dashboard lists every rule with its text, category, evidence, id, and date, shows how many are switched on, and shows where the rules file is. |
| **PRD-E** | A switch on the dashboard sets one rule's on-off flag in the rules file. A switch for an unknown rule is refused as not found, and a switch request that another website could have sent is refused; in both cases the file is unchanged. |
| **PRD-F** | A switch is written at once into every folder that takes the rules: the checkout of each project in the project catalog (the list kept by `coworker project`) and each of its git worktrees, where `CLAUDE.local.md` has an active feature or a rules block. A folder with neither is left alone, and the reply names the files that changed. |
| **PRD-G** | A write made by this feature changes only what it owns: the on-off flag in the rules file, and the rules block in a `CLAUDE.local.md`. Text the user wrote elsewhere in either file survives, and an overwritten file can be recovered, as the parent PRD's second goal requires. |
| **PRD-H** | The automated tests never read the developer's own rules file and never write into the developer's real project folders. |

## Out of Scope

Adding, rewording, or deleting a rule through a command or the dashboard: the user edits the rules file by hand, and no command creates the file (design QUES-F). Choosing different rules for different projects: every folder gets the same enabled rules. Writing the rules into Gemini CLI's files: activation writes only `CLAUDE.local.md`. Checking whether a session obeyed a rule. The wrong-history rules, the critical-rules block, and the review loop's validation rules named in the Overview.

## Resources Needed

Python 3.10 or later with PyYAML and Pydantic 2. The dashboard (FastAPI and uvicorn) for the Rules page and the switch. The `git` command for listing a project's worktrees. The pytest suite `tests/python/test_rules.py` is the regression net.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Written from the code at `aee499f`, after PRs #35 and #42 shipped (ARD-F) |
