---
feature: autoworker
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Auto-worker — The Polish-Loop Scripts (PRD)

This page is a part of the [auto-worker PRD](autoworker-prd.md). It adds the requirements PRD-G and PRD-H for the polish-loop scripts under `scripts/`, which had no requirement. How the scripts behave today is in the [polish-loop design part](../design/autoworker-design-polish-loop.md). The requirements were written on 2026-12-12 from the scripts at commit `aee499f` and from the comments in them. They record what the shipped scripts are for; they are not new decisions of the owner.

## Overview

The polish loop is a second way to run unattended work on a project. A shell script, the driver, starts one OpenCode session per cycle with a manager prompt, waits, and repeats. OpenCode is an AI coding tool with a command line. A second script, the test gate, answers one question for whoever calls it: may this change be committed? It runs the tests and two checks on the change, and it answers with its exit status, so the answer does not depend on a model's judgement.

Like `coworker run --loop`, the driver is meant to run for hours with nobody watching, so it must stop on its own and leave a record.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| An unwatched polish loop ends by itself | One start of the driver runs at most the configured number of cycles, and no cycle lasts longer than its time limit |
| The loop can be stopped without killing it | Creating the stop file ends the loop before the next cycle starts |
| A bad change is not committed on a model's word alone | The test gate exits non-zero when tests fail, a protected marker is removed, or an added line looks like a secret |

## User Stories

As a maintainer, I want to start a polish loop in a terminal session before I leave, so that small fixes are worked through while I am away.

As a maintainer, I want one command that says whether a change is safe to commit, so that the agent that made the change is not the one who judges it.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-G | The polish-loop driver runs manager cycles at a fixed interval. It stops at a maximum number of cycles, when a stop file exists, or when the manager's state file says no actionable task is left. Each cycle has a time limit. Every cycle's start, end, exit status and output are written to a log. |
| PRD-H | The polish-loop test gate exits 0 only when the tests pass, the change removes no protected-block marker from a Markdown file, and no added line looks like a secret. Each kind of failure has a non-zero exit status. |

## Out of Scope

What the manager, worker and reviewer models are told to do is in a prompt file that is not part of the repository; it is open question QUES-K in the [design part](../design/autoworker-design-polish-loop.md#open-questions). Creating worktrees, commits, branches and pushes is not done by these scripts. Installing OpenCode and configuring its model provider is the user's step. Whether the polish loop is kept at all is the owner's decision (QUES-Q).

## Resources Needed

For the driver: bash, the `timeout` command, and the `opencode` command-line tool with a provider that serves the configured model. For the test gate: git, Python with pytest, and a repository that has the base branch the gate compares with. No tests exist for either script.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with PRD-G and PRD-H, backfilled from the scripts at `aee499f` |
