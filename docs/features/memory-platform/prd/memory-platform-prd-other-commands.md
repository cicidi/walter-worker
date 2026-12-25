---
feature: memory-platform
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Reporting, Training and Validation Commands (PRD)

This page is a part of the [memory-platform PRD](memory-platform-prd.md). It adds the requirements PRD-T to PRD-W for four `coworker memory` subcommands that had no requirement: `stats`, `metrics`, `train` and `validate`. How the code behaves today is in the [other-commands design part](../design/memory-platform-design-other-commands.md). The requirements were written on 2026-12-12 from the code and its tests at commit `aee499f`. They record what the shipped commands are for; they are not new decisions of the owner.

## Overview

A coverage check on 2026-12-12 compared the 14 subcommands of `coworker memory` with the entry PRD and design. Ten were specified. `stats` and `metrics` were not mentioned. `train` and `validate` were named in the entry PRD's Out of Scope as experimental and described only briefly. This page gives each of the four one requirement, so that every command a user can run has a stated purpose. The entry PRD's statement that `train` and `validate` are experimental still holds.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| The user can see what the graph holds | `coworker memory stats` prints the number of nodes and edges and how many edges have faded |
| The command line and the dashboard agree | `coworker memory metrics` prints the same evolution score the dashboard shows |
| Lessons can be extracted from sessions recorded before capture existed | `coworker memory train` stores lessons from past sessions and does not stage more skills than the daily limit allows |
| A comparison that could not be run is not reported as a result | `coworker memory validate` gives no verdict of better or equal when one of its two runs failed |

## User Stories

As a developer, I want one command that tells me how large the memory graph is and how much of it has faded, so that I can tell whether it is being fed.

As a developer who installed walter-worker after months of sessions, I want to extract lessons from those sessions in one run.

As a developer, I want to compare a task run without and with memory, so that I can see whether memory helps.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-T | `coworker memory stats` prints the graph's schema version, its nodes by type, its number of edges, and how many edges are normal, stale and suppressed. It changes nothing. |
| PRD-U | `coworker memory metrics` prints an evolution report whose score is the one the dashboard shows, read from the analytics database. It changes nothing. |
| PRD-V | Experimental. `coworker memory train` extracts lessons from the sessions recorded in the analytics database, skips sessions that already have lessons unless told otherwise, stages only skills that recur across sessions, never stages more than the daily limit of PRD-F, and writes a report. |
| PRD-W | Experimental. `coworker memory validate` runs one task twice in headless sessions, once told not to use memory and once told to search it, and reports the difference. When either run failed, it reports that the comparison is inconclusive. |

## Out of Scope

Deciding whether `train` and `validate` are finished or removed is the owner's decision and is open question QUES-AA in the [design](../design/memory-platform-design-open-questions.md). Recording the seven rates that `metrics` prints is not required here (QUES-Y). The memory MCP server stays unspecified, as in the entry design.

## Resources Needed

For `stats`: the knowledge graph. For `metrics` and `train`: the analytics database of the [analytics listener](../../walter-worker/features/analytics-listener/prd/analytics-listener-prd.md). For `train`: the vector store and the model provider of the entry PRD. For `validate`: the `claude` command-line tool. Tests are `tests/python/test_metrics.py`, `tests/python/test_train.py`, `tests/python/test_validate.py` and `tests/python/test_cli.py`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with PRD-T to PRD-W, backfilled from the code at `aee499f` after the command coverage check |
