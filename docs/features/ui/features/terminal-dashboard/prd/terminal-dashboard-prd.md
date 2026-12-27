---
feature: terminal-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Terminal Dashboard — PRD

This is a sub-feature of [ui](../../../prd/ui-prd.md). It was a part of the PRD of [web-dashboard](../../web-dashboard/prd/web-dashboard-prd.md) until 2026-12-26 (web-dashboard ARD-DV). It holds what the owner asked for on 2026-12-26: a version of the dashboard that runs in the terminal and comes as close as it can to the web page, in look and in function. Tracker ticket cicidi/agent-job-tracker#131.

**Identifiers go on from those of the web dashboard, which ended at** PRD-EA.

The behavior is in the [design part](../design/terminal-dashboard-design.md), and the decisions are in the [decision history part](../decision-history/terminal-dashboard-decision-history.md).

## Overview

The owner works in tmux. The dashboard is a web page, so looking at it means leaving the terminal and keeping a server running. The dashboard in the terminal shows the same pages and figures in a tmux pane, takes the same actions, and needs no server.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Everything the web page shows is there | Every page of the web's left column is a page of the terminal version, under the same name |
| The figures are the same | Both take them from the same functions, so they cannot differ |
| It can be used without a mouse | Every page and every action is reached with keys |

## User Stories

- As the owner in tmux, I type `ww dashboard`, so that I see my sessions and figures without a browser.
- As the owner, I see in a pane which session waits for me, and answer it there.
- As the owner, I search the sessions, copy the command that resumes the one I want, and paste it into the next pane.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-EB** | `ww dashboard` opens the dashboard in the terminal. No server has to run, and nothing is opened on a port. |
| **PRD-EC** | It has every page of the web dashboard, in the same order, groups, and words, with the same figures and the same filters. |
| **PRD-ED** | Its colors are those of the web page. Tables, bars, the weekday and hour map, and the cards of the running sessions are drawn with characters. |
| **PRD-EE** | It has the actions of the web page: search, sort, filter, copy a resume command, open a session, write its summary, switch a rule or a flag, approve or reject a draft, and answer a waiting session. |
| **PRD-EF** | The Live page follows the running sessions by itself. An answer being typed is never lost, and it goes only to the question it was typed for. |
| **PRD-EG** | It can be used from 80 columns by 24 lines up, with keys alone. A table that does not fit leaves out its least important columns or can be moved sideways. |
| **PRD-EH** | Recorded text cannot steer the terminal: a control character in a prompt or a reply does nothing. |
| **PRD-EI** | While the user types, the likely rest of the text is shown dim behind the cursor, as in Claude Code. The right arrow or Tab takes it. It is never sent unless it was taken. The word being typed is completed too, even in the middle of a sentence, and so is a command or a skill after `/`. |
| **PRD-EJ** | The specs are a tree: project, feature, kind of document, document. A Mermaid diagram in a document, such as a sequence diagram, is drawn, with nothing more to install. |
| **PRD-EK** | The left arrow leads from a page to the list of pages, and the right arrow back into a page. From a text, the left arrow does so when the cursor is at the start, and the text is kept. |

## Out of Scope

The drawn picture of the knowledge graph is not provided; its points and links are listed as tables. A spec opens as its Markdown document and not as its built HTML page. The width of a column cannot be dragged. What the web page shows is decided there; the look of both is [ui](../../../prd/ui-prd.md) PRD-E to PRD-H.

## Resources Needed

- **Limits:** the Python the program itself needs, and a terminal that shows colors.
- **Preferences:** closeness to the web page is the owner's preference (ARD-DQ).
- **Time:** not apply.
- **Resources:** two more Python packages: Textual, which draws the screen (ARD-DR), and termaid, which draws diagrams (ARD-DU).
- **Tools:** Textual, which is built on Rich. The program uses Rich already.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with PRD-EB to PRD-EH, from tracker ticket 131 |
| 0.2 | 2026-12-26 | Moved here from the web dashboard's documents (web-dashboard ARD-DV) |
| 0.3 | 2026-12-26 | PRD-EI to PRD-EK: the rest of a typed text, the tree of specs and drawn diagrams, the arrow keys |
| 0.4 | 2026-12-26 | PRD-EI: Tab, words, commands; PRD-EK: from a text; the look is in ui (ui ARD-C) |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
