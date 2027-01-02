---
feature: web-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — PRD: sessions of OpenCode on the Live page

This is a part of the [live sessions PRD](web-dashboard-prd-live-sessions.md). It holds what the Live page and the terminal dashboard do for a session of OpenCode, an open source agent that works with the models of many makers. It is requirement R4 of cicidi/walter-worker#273.

The behavior is in the [design part](../design/web-dashboard-design-live-opencode.md), and the decisions are ARD-EA to ARD-EC in the [decision history](../decision-history/web-dashboard-decision-history-02-live-sessions.md#ard-ea). It is built by the [plan](../impl-plan/web-dashboard-impl-plan-08-live-opencode.md) and tested by the [test plan part](../test-plan/web-dashboard-test-plan-live-opencode.md).

## Overview

Before this, the Live page showed the running sessions of Claude Code and Codex only. The owner had to look for the window of an OpenCode session to learn whether it works or waits. The owner wants every agent to show up in the same places.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| See a session of OpenCode beside the others | Its card goes through working, waiting, idle and ended, on the web page and in `ww dashboard` |
| Never show a dead session as working | After its process is killed, the card says ended at the next look |
| Never allow something the owner did not see | An answer reaches the one request that was shown, or none |

## User Stories

- As the owner, I see on one page that a session of OpenCode waits for a permission, so that it does not stand still for an hour.
- As the owner, I read the whole command or edit on the card and allow or refuse it there, so that I need not find its window.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-GG** | A session of OpenCode has a card with the OpenCode logo on the Live page and the text `OpenCode` in `ww dashboard`. It shows the state (working, waiting, idle or ready, ended), the last prompt and reply, the tool that runs, the folder, and the name of the tmux session. |
| **PRD-GH** | Only a session a person talks to has a card. A subagent counts in the card of the session that started it. A call that a script makes with `opencode run`, such as a background call of walter-worker, has none. |
| **PRD-GI** | When OpenCode has ended, in whatever way, the cards of its sessions say ended. |
| **PRD-GJ** | A permission that a session of OpenCode in a tmux window asks for is answered from its card with "Allow once" or "Reject". The answer goes to the one request the card showed. When that request is no longer open, nothing is sent and the card says so. Everything else a session waits for is shown, and the card says "answer in the terminal". |
| **PRD-GK** | The card shows all of what "Allow once" lets through, and before the press what a rejection takes with it. When the card cannot show all of it, or does not know the kind of request or the version of OpenCode, it gives the reason and says "answer in the terminal". |
| **PRD-GL** | The card costs OpenCode nothing: no call waits for it, and no failure of it stops the work or switches off the edit gate or the PR mode. While support for OpenCode is off, no card is written and no answer is taken. |

PRD-DG (only this machine) and PRD-EW (no answer for a moment after another question) of the [answers PRD](web-dashboard-prd-live-answers.md) hold for OpenCode too.

The issue asked for the card alone. The owner added the answers on 2026-12-28: allow or refuse, and no more (ARD-EB).

## Out of Scope

- A new prompt, an answer to a question of the agent, and any other text from the card (ARD-EB).
- "Allow always" (ARD-EB).
- An answer to a session outside tmux (ARD-EC).
- How full the context is, the cost, and the other figures of the status line.
- A desktop alert when a session of OpenCode waits. The issue does not ask for it.

## Resources Needed

- **Limits:** the plugin of walter-worker runs inside OpenCode. What is said of OpenCode was tried with version 1.19.5 on Linux.
- **Preferences:** the same card and the same rules for every agent.
- **Time:** not apply; the owner set no date.
- **Resources:** not apply.
- **Tools:** OpenCode and a stand-in for the model service, to try a change without an account.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1.0 | 2026-12-28 | Created with PRD-GG to PRD-GL (cicidi/walter-worker#273) |
| 0.2.0 | 2026-12-28 | PRD-GJ, PRD-GK, PRD-GL: allow and refuse only, in a tmux window only, and what a failure must not touch (ARD-EB, ARD-EC) |
| 0.2.1 | 2026-12-28 | It is built; the test plan |
