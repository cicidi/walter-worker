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

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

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
| **PRD-J** | A Regenerate button asks Claude Haiku, or the cloud model the user allowed, for a new summary. It replaces the stored one when generation succeeds. If another process saves a summary while the model runs, Regenerate retains it when its input differs from the previously stored input and the new answer covers neither the saved input nor the current input. The current input remains due if the stored summary does not cover it. A failure leaves the stored summary unchanged. |
| **PRD-K** | Each session of Claude Code, Codex and OpenCode offers a command to copy that changes to the session's folder and resumes it. The page never runs the command. |
| **PRD-M** | A summary also names any method in the session worth keeping as a skill, as an offer the user can accept or ignore. An accepted one waits with the proposed skills, and is active only after the user approves it there (ARD-CP). |
| **PRD-EX** | A long model name in a table of sessions is cut so that it does not widen the table, and pointing at it shows the whole name. |
| **PRD-EY** | The user can drag the edge of a column of the session table to change its width, and the page remembers it. |
| **PRD-EZ** | When a session's record is gone, or the folder of a Claude Code session is gone, the page says why it cannot be resumed and offers no command. |
| **PRD-FA** | A message that the system put in is marked as such in the timeline, is not counted as a prompt, and is not given to the summary as the user's words. |
| **PRD-FB** | The list shows the name of each session that has one. A name the user gave comes before one that was made up. |
| **PRD-FC** | The list reaches every recorded session that matches the filters, up to 10,000, and sorting covers all of them. |
| **PRD-FD** | A row that is open stays open when the table is sorted by a column or more rows are shown. |
| **PRD-FE** | The timeline marks the tool calls that a sub-agent made. |
| **PRD-FZ** | For a summary the model is given the user's prompts and the first sentence of each reply, not the whole session. |

## Out of Scope

The page never runs the command that resumes a session (ARD-I). The search bar is in the part on search (PRD-DZ). Recording and importing sessions is the [analytics listener](../../../../analytics-listener/prd/analytics-listener-prd.md).

## Resources Needed

PRD-J needs the `claude` command, or a cloud model the user allowed with its key. The other resources are those of the [dashboard](web-dashboard-prd.md#resources-needed).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with PRD-G, PRD-I, PRD-J, PRD-K and PRD-M, moved from the analytics-dashboard PRD (ARD-DO) |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.3 | 2026-12-26 | PRD-EX to PRD-FZ added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.4 | 2026-12-26 | PRD-J and Resources: Claude Haiku, no key of DeepSeek |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-28 | PRD-K: sessions of Codex |
| 0.6.0 | 2027-01-02 | PRD-J describes concurrent Regenerate requests and imports (#446). |
| 0.6.1 | 2027-01-02 | PRD-J specifies when a concurrent summary save takes precedence (#446). |
