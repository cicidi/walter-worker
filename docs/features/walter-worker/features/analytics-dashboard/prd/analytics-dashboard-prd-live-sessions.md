---
feature: analytics-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-13
---

# Analytics Dashboard — PRD: live sessions and spec progress

This is a part of the [analytics dashboard PRD](analytics-dashboard-prd.md). It holds what the owner asked for on 2026-12-12 and 2026-12-13: one website with a way between its pages, a board of the sessions that are running now, and, for each session, the feature it works on and how far that feature's spec has got.

**Identifiers in this part start at `CA`.** The entry file uses one-letter identifiers, and the parts written for tracker ticket 30 use the block that starts at `BA`. An identifier with one letter, such as PRD-L, refers to the entry file.

The behavior is in the [design part](../design/analytics-dashboard-design-live-sessions.md), and the decisions are in the [decision history part](../decision-history/analytics-dashboard-decision-history-03-live-sessions.md).

## Overview

The owner runs many Claude Code sessions at once, each in a window of tmux, a program that keeps several named terminals open. To find out which session has finished, which one waits for an answer, and what each is about, the owner had to open the windows one by one. The dashboard must answer those questions at a glance and stay current without a reload.

Most sessions work on a feature that has a spec: a set of documents written by the owner's spec-driven development process (SDD). Those documents are the PRD, the design, the implementation plan, the test plan, and the decision history. Today nothing on the page says which feature a session works on or how far its spec has got. The page must show both, and it must read the documents as they are now, because published pages are always older than the work.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Know where to go next | From the page alone, the user can name every session that waits for an answer or is finished, and the tmux window it is in |
| No stale state | A change of state shows on the open page within five seconds |
| Know how far a feature is | For a session that edits a spec, the page gives the length of each document and the counts of decisions, open questions, tasks, and tests, and each count equals a count made by hand in the documents |
| One address | Every page of the site can be reached from the home page by links, and has a link back |

## User Stories

As a developer who runs several sessions, I want to see which ones work, wait for me, are finished, or are idle, so that I answer the right one first.

As a developer, I want to read the question a session asks and the answers it offers, so that I can judge how urgent it is without opening its terminal.

As a developer, I want each session to name its feature and link to the feature's spec pages, so that I do not have to remember paths.

As a developer who writes specs before code, I want to see how many decisions, open questions, tasks, and tests a feature has and how many are done, so that I know what stage it has reached.

As a developer, I want to see how long the `CLAUDE.local.md` of a session's folder is and how full its context is, so that I notice a session that carries too much.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-CA** | The site has a home page with one entry for the specs and one for the dashboard. Every page has a link that leads back up. |
| **PRD-CB** | The Live page shows the sessions that are running now and follows them without a reload. The table of all sessions is the Session history page. A session that opens, changes state, or closes is seen to move. |
| **PRD-CC** | A running session is on the board, in a tmux window or not. A session that has exited leaves it within ten minutes. A session with no activity for 48 hours counts as exited. |
| **PRD-CD** | Each running session on the board whose state is known has one of four states, shown as a colored label: idle (grey), working (blue), waiting for the user (yellow), and ready (green). Ready means that the work is finished or that only the user's word is missing to commit it, to open or merge a pull request, or to review it. |
| **PRD-CE** | The board has two views. One groups the sessions by project. The other has four columns, one per state, from left to right: idle, working, waiting, ready. The page remembers the view. |
| **PRD-CF** | Each session on the board shows its name, its tmux window, how long it has been in its state, the turn it is on, its tool calls, and what it is doing now. |
| **PRD-CG** | Each session shows what Claude said last and what the user said last, in two colors. A question is shown with the answers it offers. |
| **PRD-CH** | The page sends nothing to a session but an answer or a prompt from this machine, as PRD-DD to PRD-DK say (ARD-DB, ARD-DE). |
| **PRD-CI** | Each session shows how full its context is, as the percentage its own status line shows. |
| **PRD-CJ** | Each session names the feature it works on. The name is a link to that feature's spec pages. A session that works on no feature with a spec says so. |
| **PRD-CK** | Each session shows the number of lines of the `CLAUDE.local.md` of the checkout it works in (ARD-CQ). |
| **PRD-CL** | For the session's feature the page shows the number of lines of each spec document, the number of decisions, and the number of open questions, with how many of them are answered and how many block the work. |
| **PRD-CM** | For the session's feature the page shows how many tasks the implementation plan has and how many are done, and how many tests the test plan has, how many passed, and how many failed. |
| **PRD-CN** | The page names the stage the feature has reached. |
| **PRD-CO** | Progress is read from the documents in the session's own checkout, so unpublished and uncommitted work counts. When the published pages are older than the documents, the page says so. |
| **PRD-CP** | The SDD skills keep the documents countable: the skill that finishes a task marks it done in the implementation plan, the skill that runs a test writes its result in the test plan, and the skill that publishes rebuilds the pages the page links to. |
| **PRD-CQ** | The site keeps the colors of the owner's theme, Benjamin Blue. Its parts stand in panels, and the left column is grouped, in the manner of the CodeBurn desktop app. |
| **PRD-CR** | The left column groups the pages: Overview; Session with Live and Session history; Analysis with Memory, Tools and skills, Files, Projects, Rules, and Data health; Insight with Insights and Evolution; and Spec at the bottom. It is drawn as a tree: size, ground, and indent show which entry is a group and which page belongs to it. |
| **PRD-CS** | The Tools and skills page shows skills first, then MCP servers, then the built-in tools. A use of a skill counts whether the agent loaded it or the user typed its name. |
| **PRD-CT** | Every function of every page has an automated test that uses the page in a real browser and compares what it shows with known data. A change of the code changes the design, the implementation plan, and the test plan in the same delivery. |
| **PRD-CU** | Each kind of file on a session's row has a color and a sign of its own, and a file that is missing or whose page is out of date looks different from one that is there. The rule file comes first, then the spec documents with their number of lines, and the progress of the tasks and tests last. |
| **PRD-CV** | Each file on a session's row opens the local Markdown file as it is now, also before its HTML page is built, and shows the file's full path. |
| **PRD-CW** | The knowledge graph of the memory platform is a picture the user can turn and zoom, with every point in it, colored by kind. A click on a point names what it is linked to. |
| **PRD-CX** | The Memory page shows whether asking memory helps: how often an answer was found, how often it was enough so that no file was opened after it, and which questions had no answer. It compares the time, the tool calls and the tokens of turns with and without a lookup, by model. A prompt in a session shows how long it was worked on. |
| **PRD-CY** | A card that changes its place on the board moves there slowly, along a path the eye can follow (ARD-CW). |
| **PRD-CZ** | In every group the cards are in the order of the alphabet by session name (ARD-CT). |
| **PRD-DA** | Each card shows what its status line shows, signs and colors too, but not the user, the uncommitted change, or the last commit. Nothing runs past its edge (ARD-CU). |
| **PRD-DB** | What the user and Claude said last each stand in a small sunken box, so both are easy to read (ARD-CV). |
| **PRD-DC** | A card is folded to what tells where to go next. Hover, keyboard focus, or a tap opens it with a movement; it folds when left (ARD-CV). |

## Out of Scope

Typing a prompt into a session that is working is excluded by PRD-CH. Three ideas were discussed on 2026-12-13 and are not part of this feature: a manager agent that talks to all sessions, voice input, and a page that shows how sessions relate to each other. Sessions of tools other than Claude Code have no live state.

## Resources Needed

- **Limits:** Claude Code's hooks and its list of running sessions (`claude agents --json`) exist on the machine the dashboard runs on; sessions on other machines are not seen.
- **Preferences:** the colors of PRD-CD and PRD-CG are the owner's choice (ARD-CC).
- **Time:** not apply.
- **Resources:** the spec documents of the session's checkout, readable by the dashboard.
- **Tools:** Python with FastAPI, a current browser, tmux, and the SDD skills of the repository `the-super-lab` for PRD-CP.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-13 | Created with PRD-CA to PRD-CS |
| 0.2 | 2026-12-13 | PRD-CT added; PRD-CC, PRD-CD, PRD-CG, and PRD-CK worded as built (ARD-CH, ARD-CI) |
| 0.3 | 2026-12-14 | PRD-CU added (ARD-CJ) |
| 0.4 | 2026-12-14 | PRD-CV added (ARD-CK) |
| 0.5 | 2026-12-14 | PRD-CR: the tree (ARD-CL) |
| 0.6 | 2026-12-14 | PRD-CW added (ARD-CM) |
| 0.7 | 2026-12-14 | PRD-CX added: asked for on 2026-07-28, and until now only in the older graph spec |
| 0.8 | 2026-12-14 | PRD-CX: tokens |
| 0.9 | 2026-12-14 | PRD-CK: only `CLAUDE.local.md` (ARD-CQ) |
| 0.10 | 2026-12-15 | PRD-CY to PRD-DC added: the live card (ARD-CT to ARD-CW) |
| 0.11 | 2026-12-16 | PRD-CH: an answer from this machine is allowed (ARD-DB) |
| 0.12 | 2026-12-16 | PRD-CH: also a prompt at an empty prompt line (ARD-DE) |
