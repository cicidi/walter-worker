---
feature: analytics-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Analytics Dashboard — PRD: usage by period, and two graphs

This is a part of the [analytics dashboard PRD](analytics-dashboard-prd.md). It holds item P2-4 of the owner's list of 2026-12-23: views that the dashboard of the older harness, skill-factory, had and this one does not. Tracker ticket cicidi/agent-job-tracker#100.

**Identifiers go on from the part on session search,** which ends at PRD-DU.

The behavior is in the [design part](../design/analytics-dashboard-design-graphs-and-periods.md).

## Overview

The owner's list names four views of the older dashboard: the project constellation, which is a graph of which project is upstream and which is downstream of another; the skill dependency graph and the skill catalog; a usage trend with counts for today, 7 days, 30 days and the total; and MCP usage. MCP is the protocol through which Claude calls tools of a connected server.

Two of the four were already here on 2026-12-25. The page Tools and skills lists every skill that was used and names the installed skills that never were, which is the catalog, and it groups the calls of MCP tools by server (DSGN-B of the [design](../design/analytics-dashboard-design.md)). What was missing is in this part: the counts by period, and the two graphs.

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
| **PRD-DV** | The Overview shows, side by side for today, the last 7 days, the last 30 days and all time: the sessions that were active, the prompts, the tool calls, the uses of skills and the calls of MCP tools. A prompt or a call counts in the period it happened in, whenever its session began. |
| **PRD-DW** | The Projects page draws the projects of the project catalog and an arrow from each upstream project to the project that needs it. A project with no arrow is named beside the drawing, when there is one. When the catalog cannot be read, the page says so. |
| **PRD-DX** | The page Tools and skills draws the skill-order file: an arrow from each skill that has to run first to the skill that needs it. When no file is set, or the file or one of its rules cannot be used, the page says so. It also says which skills wait for each other or for themselves. |

## Out of Scope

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
