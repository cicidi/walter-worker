---
feature: analytics-listener
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Listener — PRD: session hooks and import

This is a part of the [analytics listener PRD](analytics-listener-prd.md). The entry file holds requirements PRD-A to PRD-H, written from the code at commit `634adf1`. This part holds PRD-I to PRD-Q, the requirements that the pull requests merged between `634adf1` and `aee499f` added. How the code behaves at `aee499f` is in two design parts: [session hooks](../design/analytics-listener-design-session-hooks.md) and [import](../design/analytics-listener-design-import.md).

## Overview

After 2026-11-24 the listener grew in two directions. First, it gained hooks that speak to the session instead of only recording it. A hook is a command that Claude Code (the AI coding tool) runs on an event. One new hook runs when a session starts and tells the agent which feature the session's folder belongs to. Another raises a desktop notification when Claude Code is waiting for the user. The plugin for OpenCode (a second AI coding tool in the terminal) was put back into the repository and now starts the session summary when OpenCode quits.

Second, the importers were rewritten so that the database agrees with its sources. An importer is the code that copies recorded sessions into the local SQLite database `~/.coworker/analytics/analytics.db`. Before the rewrite the [analytics dashboard](../../analytics-dashboard/prd/analytics-dashboard-prd.md) showed wrong numbers, because times were stored in three formats, one project appeared under two names, OpenCode sessions were stored twice, and replayed tool calls were counted twice (walter-worker PR #27).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| A session starts in the right context | The first thing the agent reads names the feature of its own project folder, or tells it to ask the user for one |
| The user notices a waiting session | One desktop notification names the folder of the session that waits |
| The database agrees with its sources | For one session, the number of messages and tool calls in the database equals the number in the transcript or in OpenCode's database |
| Every source is imported by one command | `coworker analytics import` reads Claude Code transcripts, hook directories, and OpenCode's database |

## User Stories

As a developer who runs sessions in many folders, I want each session to be told which feature its folder has, so that the agent does not load another project's context.

As a developer who runs several sessions at once, I want a desktop notification that names the folder of the session that is waiting, so that I do not have to look through every terminal.

As a developer who reads the dashboard, I want every imported session stored in one shape and counted once, so that totals per day, per project, and per tool are true.

As a developer who uses OpenCode, I want my OpenCode sessions summarized when they end, as Claude Code sessions are, so that their lessons are not lost.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-I | When a Claude Code session starts, the session is registered, and the agent is told which feature the session's own project folder has. When that folder has no feature, the agent is told to ask the user to create or activate one, and not to use a feature found in a parent folder. |
| PRD-J | The same start-of-session message also carries, each only when its source exists: where the last session stopped, how to search notes from earlier sessions, the result of the scheduled harness check, and up to five notes picked for the session's feature. |
| PRD-K | When Claude Code waits for the user, the user gets one desktop notification that names the session's folder. A session raises at most one notification in 30 seconds. The user can switch notifications off. The hook never blocks the session and never prints. |
| PRD-L | Every importer stores the same shape: times in UTC in one format, one name per project, one name per tool, and one name per AI tool. Session counts equal the rows stored for that session. |
| PRD-M | A Claude Code transcript import stores only the conversation as messages, stores each tool call once, and records whether each tool call failed, the token counts, the model, and the active time of the session. |
| PRD-N | OpenCode sessions are imported from OpenCode's own database with their messages, tool calls, token counts, and cost. A sub-agent session is counted inside the session that started it. No OpenCode session is stored twice. |
| PRD-O | `coworker analytics import` runs every importer. A session whose source changed after its last import is imported again, and a session whose source did not change is skipped. |
| PRD-P | A database written by the earlier importers can be repaired by one command. The command copies the database aside first and keeps every session whose source no longer exists. |
| PRD-Q | When an OpenCode session ends, the session summary runs once for it, in the background, as it does for a Claude Code session. |

## Out of Scope

The session summary itself (`coworker memory capture` and `coworker memory close`) and the notes picked for a feature belong to the [memory platform](../../../../memory-platform/design/memory-platform-design.md) (its DSGN-A and DSGN-E). Starting a feature and its worktree belong to the [feature system](../../feature-system/design/feature-system-design.md). The scheduled harness check is the `coworker check` command of the [health check](../../health-check/prd/health-check-prd.md) feature; this document describes only how the start-of-session hook reports its result. Registering hooks and the OpenCode plugin is done by the installer ([setup-deploy](../../setup-deploy/design/setup-deploy-design.md)); this document states only what is registered. The pages that show the imported data are the [analytics dashboard](../../analytics-dashboard/prd/analytics-dashboard-prd.md).

## Resources Needed

bash and python3 for the Claude Code hooks; `notify-send` on Linux or `osascript` on macOS for notifications; the `opencode` command and its plugin runtime for the OpenCode plugin; Python with the walter-worker package for the importers. Tests are pytest suites under `tests/python/` and `tests/analytics/` and bats suites under `tests/hooks/` and `tests/setup/`. The OpenCode plugin tests need the `bun` runtime and skip without it.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: PRD-I to PRD-Q for walter-worker PRs #25, #27, #33, #34, #36, #50, #52, #55, #61, #64, #67, and #69 |
