---
feature: claude-status-bar
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Claude Status Bar — PRD

## Overview

Claude Code can show the output of a command under its prompt. walter-worker ships such a command. It shows four rows about the session: where it works, how much it has used, what changed, and which session it is. The owner had used a shell script of their own for this since the summer of 2026; walter-worker's version was written from that script on 2026-12-25 with the Python standard library, so that it is the same on Linux and on a Mac. These requirements were core-cli PRD-N until 2026-12-26.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| Everything the owner's script showed is there | On the same input both print the same items with the same values (TST-B) |
| It never disturbs the session | It prints within half a second, and on bad input it prints one line and does not fail |
| It is there after an install | On a machine without a status line, `ww setup` switches it on |

## User Stories

- As the owner with many sessions open, I read under the prompt which project and feature this one is, how full its context is and what it has cost.
- As the owner, who forgets which of the open sessions is a lead, I read it in the bar.
- As a user with a status line of my own, I keep it until I say otherwise.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | The bar shows, in four rows: the project's path, feature, tmux session, user and machine, start time; model, effort, how full the context is, cost, prompts, time, average time of the model for a prompt; branch, lines Claude changed, lines not committed, last commit; session name, session ID, the folder when it is another one, and the installed version. Where the PR mode is checked, the bar shows the mode too. |
| **PRD-H** | The bar always says whether this session is an agent lead, a session that hands work to others or watches a source: `Agent Lead: true` or `Agent Lead: false` ([ARD-D](../decision-history/claude-status-bar-decision-history.md#ard-d)). |
| **PRD-B** | It looks the same on Linux and on a Mac. In a narrow terminal a row continues on the next line, and no item is split. |
| **PRD-C** | For a model that a router put in Claude's place, the cost is worked out from that model's own prices and the context is measured against its own size. |
| **PRD-D** | The user switches the bar on and off with one command. Switching changes only this one setting, after a backup. |
| **PRD-E** | A status line of the user's own is replaced only when the user says so. |
| **PRD-F** | `ww setup` switches the bar on when Claude Code has no status line, and asks when it has another one. |
| **PRD-G** | The bar keeps the figures of the session for the dashboards. |

## Out of Scope

- The status bar of tmux: [tmux](../../../../tmux/prd/tmux-prd.md).
- Choosing or ordering the items. The owner may ask for it later (ui QUES-A).

## Resources Needed

- **Limits:** Claude Code draws the bar again and again while it works, so all calls of git together may take two seconds at most.
- **Preferences:** the items, signs and colors of the owner's script.
- **Time:** not apply.
- **Resources:** not apply.
- **Tools:** the Python standard library, `git`, `tmux`.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | PRD-A: the path, the PR mode and the installed version, as built on master |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.0 | 2026-12-28 | PRD-H: whether the session is a lead (cicidi/walter-worker#262) |
