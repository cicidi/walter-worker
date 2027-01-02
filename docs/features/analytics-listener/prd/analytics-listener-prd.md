---
feature: analytics-listener
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Analytics Listener — PRD

## Overview

The analytics listener records what happens in Claude Code sessions so that walter-worker can later show statistics, summarize sessions, and learn from them. It has two halves. Hooks (commands Claude Code runs on events such as "the user sent a prompt" or "a tool finished") append records to per-session files under `~/.ww/analytics/sessions/<session id>/`. Importers then load those files, and Claude Code's own session transcripts, into a local SQLite database at `~/.ww/analytics/analytics.db`, which the [analytics dashboard](../../ui/features/web-dashboard/prd/web-dashboard-prd.md) and the [memory platform](../../memory-platform/prd/memory-platform-prd.md) read. A third, smaller hook watches prompts for signs that the user is correcting the agent and writes a draft note when it finds one. Sessions of OpenCode, another AI coding tool in the terminal, are read from the database it keeps itself.

This document states what the listener must do. The [design](../design/analytics-listener-design.md) states how it behaves today, including where the code does not yet meet a requirement. Facts were checked against the code at commit `a0f4ce0`, and against `634adf1` for walter-worker PRs #22 and #23.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Sessions are recorded | Every prompt and every tool call in a Claude Code session appears in the database after an import |
| Recording never gets in the way | No hook failure stops or slows the user's session noticeably |
| Data stays on the machine | No hook or importer sends session content anywhere |

## User Stories

As a developer, I want my sessions recorded automatically, so that I can later see which tools and files I use most and how long sessions take.

As a developer, I want recording to be invisible, so that a full disk or a malformed event never interrupts my work.

As a developer, I want my session data kept locally and easy to find, so that I control what is stored and can delete it.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | Each prompt the user submits and each tool call, before and after it runs, is appended to that session's files with a timestamp and a per-session sequence number. |
| **PRD-B** | A hook never blocks the session: it finishes quickly and exits successfully even when it cannot write. |
| **PRD-C** | Records that arrive without a session id are kept apart from attributed sessions instead of being lost or mixed in. |
| **PRD-D** | The importers load hook records, Claude Code transcripts, and OpenCode sessions into the database. Running an import twice gives the same database. |
| **PRD-E** | The database location can be overridden with the `WW_ANALYTICS_DB` environment variable, and the database is created with its full schema on first use. |
| **PRD-F** | When a prompt reads as a correction of the agent, a draft trace is written for later review. |
| **PRD-G** | All recorded data stays on the machine. Secrets in prompts and tool inputs are not stored in plain text. |
| **PRD-H** | Raw session directories are removed once they are imported and old; the database itself is kept until the user deletes it. |
| **PRD-I** | The present state of each running session is kept on the machine and follows each event. It holds no text of a command. |
| **PRD-J** | A session under a `project` folder belongs to its repository; checkouts in `<repo>` and `<repo>-worktrees` are one project. Elsewhere its folder name counts. |
| **PRD-K** | A turn the user interrupted, and the last work of a stored session whose terminal was closed, are recorded later, at the latest when any session ends. |
| **PRD-L** | A session in which nothing happened is not stored. |
| **PRD-M** | `ww analytics repair` backs up the database, removes invented and duplicate sessions, and imports again what is still there; OpenCode only while its support is on. |
| **PRD-N** | A tool call is recorded with the time from the call to its result, when the source has both. |
| **PRD-O** | The tool calls and tokens of a sub-agent count in the session that started it. Its tokens are kept under its own model. |
| **PRD-P** | The cost the status line last reported for a session is stored in the database for the history and overview pages. The Live page reads the status line directly. |
| **PRD-Q** | Each call of a skill is recorded with the skill's name and counted once, however it was recorded. |
| **PRD-R** | When Claude waits for the user, one desktop alert names the session's folder; at most one per session in 30 seconds. The user can switch it off, and it never disturbs the session. |
| **PRD-S** | Whatever recorded a session, the database holds its times in UTC in one form, one name for each tool, and counts taken from the stored rows. |
| **PRD-T** | A session of Codex, the coding agent of OpenAI, is recorded like the others: its prompts and replies, tool calls, changed files, model, tokens and sub-agents. |
| **PRD-U** | A session of Codex shows on the Live page with its state while it runs. When it ends it gets a summary, a handoff and lessons like a session of Claude Code. |
| **PRD-V** | When a turn of an OpenCode session ends, the session is imported into the database without the user running a command. Turns that end within ten seconds share one import, and one still owed when OpenCode quits is started at once. A sub-agent's turn starts nothing; when `ww` is not built nothing is started, and when the support for OpenCode is off nothing is imported. |

## Out of Scope

The web dashboard is the [analytics dashboard](../../ui/features/web-dashboard/prd/web-dashboard-prd.md) feature. Session summaries, knowledge cards (`ww knowledge`), the memory curator, and the `SessionEnd` hook that runs `ww memory capture` and `ww memory close` belong to the [memory platform](../../memory-platform/prd/memory-platform-prd.md) feature. Registering the hooks is specified in [install-and-uninstall](../../install-and-uninstall/prd/install-and-uninstall-prd.md). Gemini CLI sessions are not recorded.

## Resources Needed

bash and python3 for the hooks; Python with the walter-worker package for the importers; SQLite through Python's standard library. Tests are pytest suites under `tests/analytics/` and `tests/python/` plus bats tests under `tests/hooks/`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten from the code at `a0f4ce0`; the false OpenCode plugin and `index.jsonl` claims removed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: memory platform linked, OpenCode explained; requirements unchanged (ARD-D, ARD-E) |
| 0.4 | 2026-11-24 | Out of Scope names the SessionEnd hook (walter-worker PR #22); facts rechecked at `634adf1` |
| 0.5 | 2026-12-25 | Out of Scope names install-and-uninstall in place of setup-deploy, which is deleted |
| 0.6 | 2026-12-26 | PRD-I to PRD-Q added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.7 | 2026-12-26 | PRD-R and PRD-S added from the backfill of 2026-12-12; OpenCode sessions are imported whole |
| 0.8.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.9.0 | 2026-12-28 | PRD-T: sessions of Codex (cicidi/walter-worker#251) |
| 0.10.0 | 2026-12-28 | PRD-U: a running and an ended session of Codex (cicidi/walter-worker#251) |
| 0.11.0 | 2027-01-02 | PRD-V: the OpenCode plugin imports after each turn (cicidi/walter-worker#336) |
