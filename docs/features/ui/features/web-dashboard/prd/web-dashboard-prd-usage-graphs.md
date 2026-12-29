---
feature: web-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Web Dashboard — PRD: usage and graphs

This is a part of the [web dashboard](web-dashboard-prd.md). It holds the pages that count and draw what was used: usage by period, the Tools and skills page, the graphs of projects, skills and knowledge, and whether asking memory helps. PRD-DV to PRD-DX are item P2-4 of the owner's list of 2026-12-23: views that the dashboard of the older harness, skill-factory, had and this one did not. Tracker ticket cicidi/agent-job-tracker#100.

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. The [entry design](../design/web-dashboard-design.md#dsgn-dw) says which part holds which.

The behavior is in the [design](../design/web-dashboard-design-usage-graphs.md), and the decisions are in the [decision history](../decision-history/web-dashboard-decision-history-07-usage-graphs.md).

## Overview

The owner's list names four views of the older dashboard: the project constellation, which is a graph of which project is upstream and which is downstream of another; the skill dependency graph and the skill catalog; a usage trend with counts for today, 7 days, 30 days and the total; and MCP usage. MCP is the protocol through which Claude calls tools of a connected server.

Two of the four were already here on 2026-12-25. The page Tools and skills is the catalog: it lists every skill that was used and names the installed skills that never were. It also groups the calls of MCP tools by server (DSGN-B of the [design](../design/web-dashboard-design.md)). What was missing is in this part: the counts by period, and the two graphs.

The older dashboard is not on the machine this part was written on, so how its pages looked is UNKNOWN. This part is a first version built from the words of the list (QUES-CS).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| See at a glance how much was done today, in the last 7 days and in the last 30 days | The Overview shows the four periods side by side, and the figures of "all time" agree with the Overview's own totals of prompts and tool calls |
| See how the projects depend on each other | Every upstream and downstream line of the project catalog is one arrow on the Projects page |
| See which skill has to run before which | Every rule of the skill-order file that the skill gate uses is drawn or named on the page Tools and skills |

## User Stories

- As the owner, I open the Overview in the evening and read how many prompts I wrote today, without changing a filter.
- As the owner, I look at the Projects page before a change to one project and see which projects need it.
- As the owner, I look at the skill order I have set and see whether it says what I meant.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-CS** | The Tools and skills page shows skills first, then MCP servers, then the built-in tools. A use of a skill counts whether the agent loaded it or the user typed its name. |
| **PRD-CW** | The knowledge graph of the memory platform is a picture the user can turn and zoom, with every point in it, colored by kind. A click on a point names what it is linked to. |
| **PRD-CX** | The Memory page shows whether asking memory helps: how often an answer was found, how often it was enough so that no file was opened after it, and which questions had no answer. It compares the time, the tool calls and the tokens of turns with and without a lookup, by model. A prompt in a session shows how long it was worked on. |
| **PRD-DM** | The Tools and skills page shows, after a skill's last use, a line of how often it was used in each week of the last three months (ARD-DG). |
| **PRD-DV** | The Overview shows, side by side for today, the last 7 days, the last 30 days and all time: the sessions that were active, the prompts, the tool calls, the uses of skills and the calls of MCP tools. A prompt or a call counts in the period it happened in, regardless of when its session began. |
| **PRD-DW** | The Projects page draws the projects of the project catalog and an arrow from each upstream project to the project that needs it. A project with no arrow is named under the drawing, when there is one. When the catalog cannot be read, the page says so; an entry that is written wrongly is left out and named (core-cli PRD-AA). |
| **PRD-DX** | The page Tools and skills draws the skill-order file: an arrow from each skill that has to run first to the skill that needs it. When no file is set, or the file or one of its rules cannot be used, the page says so. It also says which skills wait for each other or for themselves. |
| **PRD-FG** | What was copied into the record of a resumed session is counted once: uses of skills, calls of tools and MCP servers, prompts, tokens and cost. `ww analytics repair` corrects records stored before. |
| **PRD-FH** | The Tools and skills page names the skills that are installed and were never used. |
| **PRD-FI** | The time of a tool is worked out only from calls with a recorded time, and the median is shown. |
| **PRD-FJ** | The Evolution page works out reuse and score from real uses of the skills the agent wrote. |
| **PRD-FK** | The number of proposed skills that wait counts only those not decided yet. Expired ones are folded away. |
| **PRD-FL** | A click on a point of the knowledge graph lists the sessions it is known to come from, and each can be opened. |
| **PRD-FM** | On Insights, tokens, and the cost where each reply has one, are listed under the model that gave the reply. A made-up name set by a launcher is replaced by the real one. |
| **PRD-FO** | The Memory page reports a failed capture as a problem only when every attempt failed. A failure that later succeeded is not one. |
| **PRD-FP** | The Memory page says how many notes each active feature gives to a new session, or why it gives none. |
| **PRD-GM** | The Memory page also shows the notes that Claude Code keeps by itself: those that `ww memory search` finds, each with its project, type, file, text and the local date of its last change. A question that memory had no answer to shows which of these notes fit it today. The text of a note is shown as text, and who may read it is the same as for the stored lessons. |

## Out of Scope

- Changing or deleting a note of Claude Code's own memory from the page.
- Another page for MCP usage or for the skill catalog: both are on the page Tools and skills.
- Editing the project catalog or the skill-order file from the page. The page reads them.
- Dependencies between skills that no file states, such as one skill's text naming another.

## Resources Needed

- Limits: the page reads the project catalog and the skill-order file on this machine and sends nothing anywhere.
- Preferences: the drawing is built like the rest of the page, with no library added.
- Time: not apply.
- Resources: not apply.
- Tools: the browser tests of this feature (Playwright).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with PRD-DV to PRD-DX |
| 0.2 | 2026-12-25 | After review: what the page says about a file or a rule that cannot be used, and about circles |
| 0.3 | 2026-12-26 | Moved from a part of the analytics-dashboard PRD (ARD-DO); PRD-CS, PRD-CW, PRD-CX and PRD-DM came from the parts on live sessions and live answers |
| 0.4 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.5 | 2026-12-26 | PRD-FG to PRD-FM, PRD-FO, PRD-FP added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.6 | 2026-12-26 | PRD-FG: every figure, not skills only |
| 0.7 | 2026-12-26 | PRD-DW: a wrong entry of the catalog is named |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.7.2 | 2026-12-27 | PRD-DW: a project with no arrow is named under the drawing, as built |
| 0.8.0 | 2026-12-28 | PRD-GM added: Claude Code's own memory (cicidi/walter-worker#291) |
