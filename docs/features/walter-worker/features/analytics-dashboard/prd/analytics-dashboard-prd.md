---
feature: analytics-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Analytics Dashboard — PRD

## Overview

The analytics dashboard is a local web page, started with `coworker analytics dashboard`, that shows what the [analytics listener](../../analytics-listener/prd/analytics-listener-prd.md) recorded: sessions, the tools and files they used, skills, knowledge cards (entries that `coworker knowledge` derives from recorded sessions and stores in the analytics database), features, costs, errors, and the memory graph. It must also let the user act on a few things from the page, such as approving a skill that the memory loop proposed. The memory loop is the part of the [memory platform](../../memory-platform/prd/memory-platform-prd.md) that extracts candidate skills from finished sessions and stages them for review. The dashboard reads the local analytics database and a few other local stores. By default it must be reachable only from the machine it runs on.

This document states what the dashboard must do. The [design](../design/analytics-dashboard-design.md) states how it behaves today, including where the code does not yet meet a requirement. Facts were checked against the code at commit `a0f4ce0`.

The running sessions, their spec progress, and the live card, PRD-CA to PRD-DC, are in the part [live sessions](analytics-dashboard-prd-live-sessions.md). Answering a waiting session, PRD-DD to PRD-DM, is in the part [live answers](analytics-dashboard-prd-live-answers.md). Searching the text of sessions, PRD-DN to PRD-DU and PRD-DY to PRD-EA, is in the part [session search](analytics-dashboard-prd-session-search.md). The dashboard in the terminal, PRD-EB to PRD-EH, is in the part [terminal](analytics-dashboard-prd-terminal.md). Usage by period and two graphs, PRD-DV to PRD-DX, are in the part [graphs and periods](analytics-dashboard-prd-graphs-and-periods.md).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| See recent work at a glance | The summary page shows session totals, active sessions, recent sessions, top tools, and a 14-day activity chart |
| Drill into one session | A session's page shows its messages, tool calls, files, summary, and statistics in time order |
| Safe by default | A fresh start listens only on the loopback address (`127.0.0.1`, reachable only from the same machine), and a write request from another site is refused |
| Return to an earlier session | A session's row shows its live state, its outcome, and a command that resumes it |

## User Stories

As a developer, I want a dashboard of my recent sessions, so that I can see which projects and tools take my time.

As a developer, I want to open one session and read what happened in order, so that I can understand a long session after the fact.

As a developer reviewing skills the memory loop proposed, I want to approve or reject them from the page, so that I do not need the command line for it.

As a developer who runs several sessions at once, I want each session's state, outcome, and a resume command on one page, so that I can return to any of them quickly.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | `coworker analytics dashboard` starts the page on a chosen port and host, defaulting to the loopback address, warns when bound elsewhere, and can point at a different database. |
| **PRD-B** | The page shows sessions, the tools, skills, and files they used, projects, rules, memory, the health of the data, insights, and the evolution of skills. The groups are those of PRD-CR. |
| **PRD-C** | Every page reads data through a documented HTTP interface; each read endpoint answers without a server error even when the database is empty or new. |
| **PRD-D** | Actions that change state are accepted only from the dashboard's own page. These actions are approving or rejecting proposed skills, changing a skill's status, switching a rule, writing a session's summary, and accepting an offered method. Refreshing the memory snapshot is left to the command line (ARD-CR). The memory circuit breaker has no reset: it clears when its 24-hour window ends (ARD-DL). |
| **PRD-E** | Every number on the page comes from recorded data; a figure that has no data behind it is shown as missing, not as zero. |
| **PRD-F** | The summary refreshes itself while the page is open. |
| **PRD-G** | The user can open one session and see its messages, tool calls, file operations, summary, and statistics, and a timeline that merges them in time order. |
| **PRD-H** | While a Claude Code session runs, its row on the Live page shows what its status line (the text under the prompt) shows: model, effort, cost, context use, and lines changed. They follow the status line without a reload. Where the database has another cost, the status line's is shown (ARD-CN). |
| **PRD-I** | Each session has an outcome summary: one paragraph of 100 to 200 characters that covers the session from start to end: its goal, what it did, what it finished, and what is left. It is written when the session ends, without being asked for, in the language of its prompts (ARD-CP). |
| **PRD-J** | A Regenerate button asks DeepSeek, the model service that writes summaries, for a new summary and overwrites the stored one; a failure leaves it unchanged. |
| **PRD-K** | Each session of Claude Code and OpenCode offers a command to copy that changes to the session's folder and resumes it. The page never runs the command. |
| **PRD-L** | Each Claude Code session shows a live state: working, waiting for the user, idle, or ended, and unknown when no recent report exists. PRD-CD adds a state, ready. |
| **PRD-M** | A summary also names any method in the session worth keeping as a skill, as an offer the user can accept or ignore. An accepted one waits with the proposed skills, and is active only after the user approves it there (ARD-CP). |

## Out of Scope

Recording and importing sessions is the [analytics listener](../../analytics-listener/prd/analytics-listener-prd.md). The memory graph itself and the skill proposal loop belong to the [memory platform](../../memory-platform/prd/memory-platform-prd.md). A login with several users is not provided; there is one password (ARD-N).

## Resources Needed

Python with FastAPI and uvicorn; a browser. Tests are pytest suites under `tests/python/` and `tests/analytics/`. PRD-J needs a DeepSeek API key in the environment variable `DEEPSEEK_API_KEY`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0`; the false Flask, read-only, waterfall, replay, and heatmap claims removed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: the Overview states requirements, not current behavior; terms explained; memory platform linked; PRD-G added for viewing one session (ARD-E) |
| 0.4 | 2026-12-12 | Sessions page additions: PRD-H to PRD-M, one goal, and one user story (ARD-G to ARD-M) |
| 0.5 | 2026-12-13 | Linked the part on live sessions |
| 0.6 | 2026-12-13 | PRD-B names the pages of today; the login is in scope (ARD-N) |
| 0.7 | 2026-12-14 | PRD-D, PRD-H, PRD-I, and PRD-M follow the owner's answers (ARD-CN to ARD-CR) |
| 0.8 | 2026-12-15 | The live sessions part holds PRD-CY to PRD-DC |
| 0.9 | 2026-12-16 | The live answers part is linked |
| 0.10 | 2026-12-25 | PRD-K: OpenCode sessions too |
| 0.11 | 2026-12-25 | The session search part is linked |
| 0.12 | 2026-12-25 | PRD-D: the circuit breaker has no reset (ARD-DL) |
| 0.13 | 2026-12-25 | The part on usage by period and two graphs is linked |
| 0.14 | 2026-12-25 | PRD-DY is in the session search part |
| 0.15 | 2026-12-26 | The part on the terminal is linked; PRD-DZ and PRD-EA are in the session search part |
