---
feature: web-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — PRD: session history

## Overview

This is a part of the [web dashboard](web-dashboard-prd.md). The Session history lists every recorded session. An opened session shows what happened in it, what came out of it, and how to go back into it. Finding a session by words that were said in it, PRD-DN to PRD-DU and PRD-DY, is in the part [search](web-dashboard-prd-session-search.md).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DS), so they are not in a row here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

The behavior is in the [design](../design/web-dashboard-design-session-history.md), and the decisions are in the [decision history](../decision-history/web-dashboard-decision-history-05-session-history.md).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Drill into one session | A session's page shows its messages, tool calls, files, summary, and statistics in time order |
| Return to an earlier session | A session's row shows its live state, its outcome, and a command that resumes it |

## User Stories

As a developer, I want to open one session and read what happened in order, so that I can understand a long session after the fact.

As a developer who runs several sessions at once, I want each session's state, outcome, and a resume command on one page, so that I can return to any of them quickly.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-G** | The user can open one session and see its messages, tool calls, file operations, summary, and statistics, and a timeline that merges them in time order. |
| **PRD-I** | Each session has an outcome summary: one paragraph of 100 to 200 characters that covers the session from start to end: its goal, what it did, what it finished, and what is left. It is written when the session ends, without being asked for, in the language of its prompts (ARD-CP). |
| **PRD-J** | A Regenerate button asks DeepSeek, the model service that writes summaries, for a new summary and overwrites the stored one; a failure leaves it unchanged. |
| **PRD-K** | Each session of Claude Code and OpenCode offers a command to copy that changes to the session's folder and resumes it. The page never runs the command. |
| **PRD-M** | A summary also names any method in the session worth keeping as a skill, as an offer the user can accept or ignore. An accepted one waits with the proposed skills, and is active only after the user approves it there (ARD-CP). |

## Out of Scope

The page never runs the command that resumes a session (ARD-I). The search bar is in the part on search (PRD-DZ). Recording and importing sessions is the [analytics listener](../../../../analytics-listener/prd/analytics-listener-prd.md).

## Resources Needed

PRD-J needs a DeepSeek API key in the environment variable `DEEPSEEK_API_KEY`. The rest is that of the [dashboard](web-dashboard-prd.md#resources-needed).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with PRD-G, PRD-I, PRD-J, PRD-K and PRD-M, moved from the analytics-dashboard PRD (ARD-DO) |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DS) |
