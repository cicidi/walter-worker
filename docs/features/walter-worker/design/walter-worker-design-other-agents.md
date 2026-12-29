---
feature: walter-worker
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# walter-worker — Design: agents beside Claude Code

This is a part of the [parent design](walter-worker-design.md). It meets the [PRD part on agents beside Claude Code](../prd/walter-worker-prd-other-agents.md). What is said of Codex was tried with version 0.154.0.

## Problem Statement

Claude Code loads `CLAUDE.md` and `CLAUDE.local.md`. Codex loads `AGENTS.md` and neither of the two ([its documentation](https://learn.chatgpt.com/docs/agent-configuration/agents-md)). A project with rules for Claude Code alone therefore had none in Codex, and a session there did not know its feature's context.

## Goals and Non-goals

The rules reach both agents without a second copy. Rules for all projects of a user are not covered: Codex reads those from `~/.codex/AGENTS.md`, which is the user's file, and walter-worker does not write it.

## Design

### DSGN-M — The rules of a project

This implements PRD-AA.

| File | Holds | Read by Claude Code | Read by Codex |
|---|---|---|---|
| `AGENTS.md` | The shared rules, in the repository | Through the line in `CLAUDE.md` | By itself |
| `CLAUDE.md` | The one line `@AGENTS.md` | By itself | No |
| `CLAUDE.local.md` | The user's private rules and the active feature, not in the repository | By itself | From the hook at the start of a session |

walter-worker's own repository is laid out this way. In a user's project walter-worker still writes no `CLAUDE.md` ([install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-F): when `ww init` finds a `CLAUDE.md` and no `AGENTS.md`, it prints the command that makes the two files, and the user decides.

The hook `on-session-start.sh` knows Codex by `in_codex` in `feature_gate.py`: a call names its turn, and at the start of a session the name of the session's file begins with `rollout-`. In a project of the catalog it then does three things:

- It puts the text of the project's `CLAUDE.local.md` first in what it tells the model. After 12,000 characters it stops and says that the rest is in the file.
- When there is a `CLAUDE.md` and no `AGENTS.md`, it tells the model to read `CLAUDE.md` before it changes anything.
- It leaves out the warning about the `CLAUDE.local.md` of a parent folder, because Codex loaded none.

Codex shortens what a hook says to about 2,500 tokens and drops the middle. The hook's entry in `hooks/hooks.json` therefore sets `additionalContextLimit` to 12,000. Claude Code 2.1.349 accepts the entry and ignores that key.

### DSGN-O — A feature works in both agents

This implements PRD-AD. The specification of a feature says what a session of Codex gets, in the clause that says it for Claude Code or in one beside it. What Codex does not allow stands there with the reason and the version it was seen in. The review of a feature asks for it. The first clause written this way is [DSGN-EG](../../ui/features/web-dashboard/design/web-dashboard-design-live-answers.md#dsgn-eg) of the web dashboard.

## Test Strategy

PRD-AD is a rule for documents and is checked in the review of each feature. For PRD-AA there is TST-AG of the [test plan](../test-plan/walter-worker-test-plan.md). Codex itself needs an account or a stand-in for the model, so the last part is done by hand.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A line `@file` inside `CLAUDE.local.md` is not taken in by Codex | None; the model sees the line and can read the file |
| Codex renames its session files, and the hook takes it for Claude Code | The calls are still recognized by their turn; the start then lacks the private file |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | DSGN-M (cicidi/walter-worker#251) |
| 0.2.0 | 2026-12-28 | DSGN-O (cicidi/walter-worker#275) |
