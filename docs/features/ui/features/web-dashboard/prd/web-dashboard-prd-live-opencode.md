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

The behavior is in the [design part](../design/web-dashboard-design-live-opencode.md), and the decision is [ARD-EA](../decision-history/web-dashboard-decision-history-02-live-sessions.md#ard-ea). Nothing of it is built yet: the [plan](../impl-plan/web-dashboard-impl-plan-08-live-opencode.md) starts when cicidi/walter-worker#275 is merged.

## Overview

The Live page shows the running sessions of Claude Code and Codex. A session of OpenCode is missing there, so the owner has to look for its window to learn whether it works or waits. The owner wants every agent to show up in the same places.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| See a session of OpenCode beside the others | Its card goes through working, waiting, idle and ended, on the web page and in `ww dashboard` |
| Never show a dead session as working | After its process is killed, the card says ended at the next look |
| Never allow something the owner did not see | An answer reaches the one request that was shown, or none |

## User Stories

- As the owner, I see on one page that a session of OpenCode waits for a permission, so that it does not stand still for an hour.
- As the owner, I read the whole command or edit on the card and allow or reject it there, so that I need not find its window.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-GG** | A session of OpenCode has a card with the mark `OpenCode`, on the Live page and in `ww dashboard`. It shows the state (working, waiting, idle or ready, ended), the last prompt and reply, the tool that runs, the folder, and the name of the tmux session. |
| **PRD-GH** | Only a session a person talks to has a card. A subagent counts in the card of the session that started it. A call that a script makes with `opencode run`, such as a background call of walter-worker, has none. |
| **PRD-GI** | When OpenCode has ended, in whatever way, the cards of its sessions say ended. |
| **PRD-GJ** | A waiting session of OpenCode is answered from its card: a permission, a question with one choice, a reply that ended with a question, and a new prompt when it is idle. The answer goes to the one request the card showed. When that request is no longer open, nothing is sent and the card says so. |
| **PRD-GK** | The card shows all of what a permission allows. When that is not certain, the card gives the reason and says "answer in the terminal". |
| **PRD-GL** | The card costs OpenCode nothing: no call waits for it, and no failure of it stops the work. While support for OpenCode is off, no card is written and no answer is taken. |

PRD-DG (only this machine), PRD-DJ (typed text is kept nowhere) and PRD-EW (no answer for a moment after another question) of the [answers PRD](web-dashboard-prd-live-answers.md) hold for OpenCode too.

The issue asks for the card alone and leaves the answers out, "as for Codex". PRD-GJ and PRD-GK go further: Codex is answered from its card since cicidi/walter-worker#275, and a trial showed that an answer can be sent to exactly one request of OpenCode. They wait for the owner's yes ([QUES-CX](../design/web-dashboard-design.md#open-questions)). Without it, a waiting card says "answer in the terminal", and the other requirements stay as they are.

## Out of Scope

- "Allow always" on the card ([QUES-CY](../design/web-dashboard-design.md#open-questions)).
- A question with several parts or several choices. It is answered in the terminal, as for Claude Code.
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
