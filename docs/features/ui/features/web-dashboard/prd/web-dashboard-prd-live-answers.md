---
feature: web-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — PRD: answer a waiting session from the page

This is a part of the [live sessions PRD](web-dashboard-prd-live-sessions.md). It holds what the owner asked for on 2026-12-16: a card of the Live page that waits for the owner says what it waits for, offers the answers with the recommended one marked, and sends the answer the owner picks or types to the session. Tracker ticket cicidi/agent-job-tracker#76.

The behavior is in the [design part](../design/web-dashboard-design-live-answers.md), and the decisions are in the [decision history part](../decision-history/web-dashboard-decision-history-04-live-answers.md).

## Overview

A card of the Live page says "waiting for you" when a Claude Code session waits on the owner. Until now the page showed the question, and the owner had to find the session's tmux window and answer there (ARD-CB). With many sessions open, that walk is most of the work of answering. The owner now wants to read the question on the card, see the answers and which one Claude recommends, and answer with one click or a line of text; the answer reaches the session as if it had been typed in its terminal.

A session waits in four ways. A **choice dialog** is a list of numbered answers that Claude Code draws when Claude asks a question with its question tool. A **permission prompt** is the same kind of list that Claude Code draws when a tool needs the owner's leave to run. A **text question** is a reply of Claude that ends with a question, sometimes with lettered or numbered answers in its text. And a session that waits at its prompt takes **free text**.

Typing into a session is the most powerful thing the dashboard can do, and the dashboard can be reached from other machines with a password. So an answer is taken only from a browser on the machine the sessions run on.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Answer without finding the terminal | For each of the four ways of waiting, a session in tmux is answered from its card, and the session goes on as if the answer had been typed in its terminal |
| Know the recommended answer | When Claude marks an answer as recommended, the card marks the same answer |
| Never answer the wrong question | An answer sent after the session has moved on to another question is refused, and nothing reaches the session |
| Only from this machine | From any other machine the card shows the question and the answers, and no request can send an answer |

## User Stories

- As the owner, when a card waits for me, I read what it asks and the answers it offers, so that I can decide without opening its terminal.
- As the owner, I click the answer I want, or the recommended one, so that the session goes on at once.
- As the owner, I type a short answer when none of the offered ones fits, so that I can say what I want instead.
- As the owner, when I look at the board from my phone, I still see what every session waits for, and I know I must answer on my computer.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-DD** | A waiting card shows what the session waits for: the question of a choice dialog or of a text question, or the tool and the purpose of a permission prompt and, on this machine, the command it asks to run (ARD-DM). |
| **PRD-DE** | The card lists the answers the session offers, in its order, and marks the one Claude marked as recommended. |
| **PRD-DF** | A click on an answer gives that answer in the session; a waiting card also takes a line of free text as the answer. |
| **PRD-DG** | An answer is taken only from a browser on the machine the sessions run on. Elsewhere the card shows the question and the answers without a way to send, and without the command of a permission prompt (ARD-DM). |
| **PRD-DH** | An answer is sent only while the session still waits on the question the owner saw; otherwise it is refused and the card says so. |
| **PRD-DI** | A reply that ends by asking the owner to pick, such as "Reply with A or B", counts as waiting, like one that ends with a question mark. |
| **PRD-DK** | A card whose session sits at its empty prompt, waiting or not, takes a new prompt from this machine, and shows the prompt Claude Code suggests there; a click puts that suggestion in the box to send or change (ARD-DE). |
| **PRD-GE** | While the owner types in the line of a card, the likely rest of the text stands dim behind the cursor, the same as in the terminal dashboard (ARD-DX). `→` or Tab takes it; it is never sent unless it was taken. Earlier prompts are given to a browser on this machine only. |
| **PRD-GF** | A waiting session of Codex is answered from its card under the same rules as one of Claude Code: an approval prompt for a command or an edit, a reply that ended with a question, and a new prompt at its empty line (ARD-DY). What cannot be answered there says "answer in the terminal" with the reason. |
| **PRD-DL** | The state of a card is marked by a small moving figure: a person typing for working, a farmer at work for idle, a raised hand for waiting, a person making OK for ready (ARD-DF, ARD-DH). |
| **PRD-DJ** | Text the owner types is sent as text and never run; neither the dashboard nor its logs keep it. |
| **PRD-EW** | A permission prompt after another question takes no answer for a moment, on the page and in the terminal dashboard. So no key meant for the first question approves it. |

## Out of Scope

A session that does not run in tmux cannot be answered from the page; the card shows the question only. A dialog whose answers have no numbers, such as Claude Code's question whether to trust a folder, and a question that takes several answers at once, are answered in the terminal. For a session of OpenCode, only a permission is answered, in the way of [PRD-GJ](web-dashboard-prd-live-opencode.md).

## Resources Needed

- **Limits:** the sessions run in tmux on the machine of the dashboard; Claude Code draws its dialogs with numbered answers, as measured on version 2.1.348 (ARD-DB). Codex draws its prompts as measured on versions 0.154.0 and 0.180.0, and its settings hold the line that puts the session's id into the title of its window ([DSGN-EG](../design/web-dashboard-design-live-answers.md#dsgn-eg)).
- **Preferences:** which ways of waiting are answered, where the answers come from, and who may send are the owner's choices of 2026-12-16 (ARD-DB, ARD-DC, ARD-DD).
- **Time:** not apply.
- **Resources:** not apply.
- **Tools:** tmux, which reads a pane's screen and presses keys in it.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-16 | Created with PRD-DD to PRD-DJ, from tracker ticket 76 |
| 0.2 | 2026-12-16 | PRD-DK, the suggested prompt, and PRD-DL, the moving figures (ARD-DE, ARD-DF) |
| 0.3 | 2026-12-16 | PRD-DM, the wave of a skill's use, asked the same night |
| 0.4 | 2026-12-16 | PRD-DL adds working (ARD-DH) |
| 0.5 | 2026-12-25 | PRD-DD and PRD-DG: the command of a permission prompt, on this machine only (ARD-DM) |
| 0.6 | 2026-12-26 | Moved from a part of the analytics-dashboard PRD (ARD-DO); PRD-DM, the wave of a skill's use, is in usage-graphs |
| 0.7 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.8 | 2026-12-26 | PRD-EW added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.8.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.9.0 | 2026-12-28 | PRD-GE: a typed text is completed (cicidi/walter-worker#271) |
| 0.10.0 | 2026-12-28 | PRD-GF: a session of Codex is answered too (cicidi/walter-worker#275) |
| 0.10.1 | 2026-12-28 | Out of Scope: a permission of OpenCode is answered (cicidi/walter-worker#273) |
