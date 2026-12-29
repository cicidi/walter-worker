---
feature: walter-worker
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker — PRD: agents beside Claude Code

This is a part of the [parent PRD](walter-worker-prd.md). It says what walter-worker does for a session of an agent that is not Claude Code. Codex, the coding agent of OpenAI, is the first of them; OpenCode has its own requirements in the areas that support it.

## Overview

walter-worker was built for Claude Code. Codex can install the same plugin and runs most of its hooks, which are the scripts an agent starts at fixed moments of a session. It reads other files, though, and sends other data, so what holds in Claude Code did not hold there. The owner wants every agent to work by the same rules and to show up in the same places (cicidi/walter-worker#251).

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| The rules of a project are written once and every agent follows them | A session of Codex and one of Claude Code in the same checkout are given the same text |
| A feature works in both agents | For each finished feature the owner can use it in Claude Code and in Codex, or read in its spec what Codex does not allow |

## User Stories

- As somebody who uses both agents, I want a new feature to work in either, so that I need not remember which session can do what.
- As somebody who uses Claude Code and Codex in one project, I want to write a rule once, so that the two do not drift apart.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-AA** | `AGENTS.md` holds the shared rules of a project, and its `CLAUDE.md` only takes them in with the line `@AGENTS.md`. The user's private rules and the feature stay in `CLAUDE.local.md`, and a session of Codex is given that file too ([ARD-S](../decision-history/walter-worker-decision-history.md#ard-s), design [DSGN-M](../design/walter-worker-design-other-agents.md)). |
| **PRD-AD** | A feature counts as finished only when it works in Claude Code and in Codex. Where Codex does not allow a part of it, the feature's spec names that part and the reason, and where the user would look for it, the program says so too ([ARD-U](../decision-history/walter-worker-decision-history.md#ard-u), design [DSGN-O](../design/walter-worker-design-other-agents.md)). |

What else holds for a session of Codex stands in its area: its records and its place on the Live page in PRD-T and PRD-U of [analytics-listener](../../analytics-listener/prd/analytics-listener-prd.md), and its tasks in PRD-AJ and PRD-AK of [walter-worker-swarm](../../walter-worker-swarm/prd/walter-worker-swarm-prd.md).

The two checks before a change, for a feature and for the pull request mode, hold in Codex by PRD-K and PRD-AF of [feature-system](../../feature-system/prd/feature-system-prd.md).

## Out of Scope

- OpenCode in the rule of PRD-AD: what it supports is said in each area (cicidi/walter-worker#273 has its sessions on the Live page).
- A lead that runs in Codex: only Claude Code leads a team for now, and Codex takes tasks. The owner decided it in cicidi/walter-worker#251.
- Rules for all projects of a user, which Codex reads from the user's own `~/.codex/AGENTS.md`.

## Resources Needed

- **Limits:** Codex draws only its own items in its status bar, and it cannot be a member of a Claude Code agent team; both were seen in Codex 0.154.0.
- **Preferences:** the rules stand under the file name that most agents read.
- **Time:** not apply; the owner set no date.
- **Resources:** not apply.
- **Tools:** the Codex program, to try a change in a real session.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | PRD-AA (cicidi/walter-worker#251) |
| 0.1.1 | 2026-12-28 | Where the records and the tasks of Codex are specified |
| 0.2.0 | 2026-12-28 | PRD-AD: a feature is finished when it works in both agents, the owner's rule (cicidi/walter-worker#275) |
| 0.2.1 | 2026-12-28 | PRD-AD names its decision and its clause |
