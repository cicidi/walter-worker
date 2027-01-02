---
feature: walter-worker
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker — PRD: agents beside Claude Code

This is a part of the [parent PRD](walter-worker-prd.md). It says what walter-worker does for a session of an agent that is not Claude Code. They are Codex, the coding agent of OpenAI, and OpenCode, an open source agent that works with the models of many makers.

## Overview

walter-worker was built for Claude Code. Codex can install the same plugin and runs most of its hooks, which are the scripts an agent starts at fixed moments of a session. It reads other files, though, and sends other data, so what holds in Claude Code did not hold there. OpenCode knows neither the plugin nor its hooks; it loads a plugin of its own kind. The owner wants every agent to work by the same rules and to show up in the same places (cicidi/walter-worker#251, cicidi/walter-worker#273).

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| The rules of a project are written once and every agent follows them | A session of Codex, one of OpenCode and one of Claude Code in the same checkout are given the same text |
| A feature works in both agents | For each finished feature the owner can use it in Claude Code and in Codex, or read in its spec what Codex does not allow |

## User Stories

- As somebody who uses both agents, I want a new feature to work in either, so that I need not remember which session can do what.
- As somebody who uses Claude Code and Codex in one project, I want to write a rule once, so that the two do not drift apart.
- As somebody who works in OpenCode for a day, I want its session to know my feature and to stop where Claude Code stops, so that I need not watch it more closely.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-AA** | `AGENTS.md` holds the shared rules of a project, and its `CLAUDE.md` only takes them in with the line `@AGENTS.md`. The user's private rules and the feature stay in `CLAUDE.local.md`, and a session of Codex is given that file too ([ARD-S](../decision-history/walter-worker-decision-history.md#ard-s), design [DSGN-M](../design/walter-worker-design-other-agents.md)). [PRD-AE](walter-worker-prd-project-files.md) replaces the two Claude files when it is built. |
| **PRD-AB** | A session of OpenCode starts with what a session of Codex is given: `CLAUDE.local.md`, the active feature, its last handoff and the open tasks ([ARD-T](../decision-history/walter-worker-decision-history.md#ard-t), design DSGN-N). |
| **PRD-AC** | Nothing walter-worker does in OpenCode stops OpenCode: when a script is missing, fails or hangs, the work goes on. While support for OpenCode is off, nothing is checked and nothing is added. |
| **PRD-AD** | A feature counts as finished only when it works in Claude Code and in Codex. Where Codex does not allow a part of it, the feature's spec names that part and the reason, and where the user would look for it, the program says so too ([ARD-U](../decision-history/walter-worker-decision-history.md#ard-u), design [DSGN-O](../design/walter-worker-design-other-agents.md)). |

What else holds for a session of Codex stands in its area: its records and its place on the Live page in PRD-T and PRD-U of [analytics-listener](../../analytics-listener/prd/analytics-listener-prd.md), and its tasks in PRD-AJ and PRD-AK of [walter-worker-swarm](../../walter-worker-swarm/prd/walter-worker-swarm-prd.md).

The two checks before a change, for a feature and for the pull request mode, hold in Codex and in OpenCode by PRD-K and PRD-AF of [feature-system](../../feature-system/prd/feature-system-prd.md).

## Out of Scope

- A lead that runs in Codex or OpenCode: only Claude Code leads a team for now. The owner decided it in cicidi/walter-worker#251 and cicidi/walter-worker#273.
- OpenCode on the Live page: specified and built in the [web dashboard](../../ui/features/web-dashboard/prd/web-dashboard-prd-live-opencode.md) (cicidi/walter-worker#273).
- OpenCode in the rule of PRD-AD: what it supports is said in each area.
- Rules for all projects of a user, which Codex reads from the user's own `~/.codex/AGENTS.md`.

## Resources Needed

- **Limits:** Codex 0.154.0 showed only its own status items and could not join a Claude Code agent team. Recheck the target version against [PRD-Q](../../ui/features/claude-status-bar/prd/claude-status-bar-prd.md#codex-status-bar-parity-prd-q) before claiming a footer limitation.
- **Preferences:** the rules stand under the file name that most agents read.
- **Time:** not apply; the owner set no date.
- **Resources:** not apply.
- **Tools:** the Codex and the OpenCode program, to try a change in a real session.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | PRD-AA (cicidi/walter-worker#251) |
| 0.1.1 | 2026-12-28 | Where the records and the tasks of Codex are specified |
| 0.2.0 | 2026-12-28 | PRD-AB, PRD-AC: OpenCode (cicidi/walter-worker#273) |
| 0.3.0 | 2026-12-28 | PRD-AD: a feature is finished when it works in both agents, the owner's rule, with its decision and its clause (cicidi/walter-worker#275) |
| 0.3.1 | 2026-12-28 | Where OpenCode on the Live page is specified |
| 0.3.2 | 2026-12-28 | It is built |
| 0.3.3 | 2026-12-28 | PRD-AA: PRD-AE will replace the two Claude files (cicidi/walter-worker#286) |
