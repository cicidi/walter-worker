---
feature: web-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-13
---

# Web Dashboard — PRD: live sessions

This is a part of the [web dashboard](web-dashboard-prd.md). It holds what the owner asked for since 2026-12-12: a board of the sessions that are running now, and, for each session, the feature it works on and how far that feature's spec has got. Answering a waiting session, PRD-DD to PRD-DL, PRD-EW, PRD-GE and PRD-GF, is in the part [answers](web-dashboard-prd-live-answers.md).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

The behavior is in the [design](../design/web-dashboard-design-live-sessions.md), and the decisions are in the [decision history](../decision-history/web-dashboard-decision-history-02-live-sessions.md).

## Overview

The owner runs many Claude Code sessions at once, each in a window of tmux, a program that keeps several named terminals open. To find out which session has finished, which one waits for an answer, and what each is about, the owner had to open the windows one by one. The dashboard must answer those questions at a glance and stay current without a reload.

Most sessions work on a feature that has a spec: a set of documents written by the owner's spec-driven development process (SDD). Those documents are the PRD, the design, the implementation plan, the test plan, and the decision history. Today nothing on the page says which feature a session works on or how far its spec has got. The page must show both, and it must read the documents as they are now, because published pages are always older than the work.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Know where to go next | From the page alone, the user can name every session that waits for an answer or is finished, and the tmux window it is in |
| No stale state | A change of state shows on the open page within five seconds |
| Know how far a feature is | For a session that edits a spec, the page gives the length of each document and the counts of decisions, open questions, tasks, and tests, and each count equals a count made by hand in the documents |

## User Stories

As a developer who runs several sessions, I want to see which ones work, wait for me, are finished, or are idle, so that I answer the right one first.

As a developer, I want to read the question a session asks and the answers it offers, so that I can judge how urgent it is without opening its terminal.

As a developer, I want each session to name its feature and link to the feature's spec pages, so that I do not have to remember paths.

As a developer who writes specs before code, I want to see how many decisions, open questions, tasks, and tests a feature has and how many are done, so that I know what stage it has reached.

As a developer, I want to see how long the `CLAUDE.local.md` of a session's folder is and how full its context is, so that I notice a session that carries too much.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-H** | While a Claude Code session runs, its row on the Live page shows what its status line (the text under the prompt) shows: model, effort, cost, context use, and lines changed. They follow the status line without a reload. Where the database has a different cost, the one from the status line is shown (ARD-CN). |
| **PRD-L** | Each Claude Code session shows a live state: working, waiting for the user, idle, or ended, and unknown when no recent report exists. PRD-CD adds a state, ready. |
| **PRD-CB** | The Live page shows the sessions that are running now and follows them without a reload. The table of all sessions is the Session history page. A session that opens, changes state, or closes is seen to move. |
| **PRD-CC** | A running session is on the board, whether or not it is in a tmux window. A session that has exited leaves it within ten minutes. A session with no activity for 48 hours counts as exited. |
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
| **PRD-CU** | Each kind of file on a session's row has a color and a sign of its own, and a file that is missing or whose page is out of date looks different from one that is there. The rule file comes first, then the spec documents with their number of lines, and the progress of the tasks and tests last. |
| **PRD-CV** | Each file on a session's row opens the local Markdown file as it is now, even before its HTML page is built, and shows the file's full path. |
| **PRD-CY** | A card that changes its place on the board moves there slowly, along a path the eye can follow (ARD-CW). |
| **PRD-CZ** | In every group the cards are in alphabetical order by session name (ARD-CT). |
| **PRD-DA** | Each card shows what its status line shows, including its signs and colors, but not the user, the uncommitted change, or the last commit. Nothing runs past its edge (ARD-CU). |
| **PRD-DB** | What the user and Claude said last each stand in a small sunken box, so both are easy to read (ARD-CV). |
| **PRD-DC** | A card is folded to what tells where to go next. Hover, keyboard focus, or a tap opens it with a movement; it folds when left (ARD-CV). |
| **PRD-EL** | In the view by project, a session that has just closed turns grey, is marked closed, and leaves the board after ten minutes; in the view by state it leaves at once. |
| **PRD-EM** | When a tmux session has several panes, the card says which pane the session is in, and names the window when it is not the first. |
| **PRD-EN** | The name of a tmux session is a colored label. The same tmux session always has the same color. |
| **PRD-EO** | A task or a test that carries no mark is shown as unmarked. It is not counted as not done. |
| **PRD-EP** | The progress of the tasks and of the tests is drawn as a bar with one stretch for each state. |
| **PRD-EQ** | A file opened from a card shows in a panel over the board. Esc or a click beside the panel closes it. |
| **PRD-ER** | When a turn has ended but a program it started still runs, the session counts as waiting or ready if its reply says so, and as working otherwise, and the card says that a program is running. |
| **PRD-ES** | A session's feature is taken from the spec it edited last, then from its last change of a file; the folder it runs in decides only when neither does. |
| **PRD-ET** | What Claude said is shown without the Markdown signs for headings, bold text and code, and a Markdown link shows only its text. |
| **PRD-EU** | Right after the context was compacted, when there is no new percentage yet, the card says that it was just compacted. |
| **PRD-EV** | While the Live page is open, the title of the browser tab shows how many of the sessions on it wait for the user. |
| **PRD-GC** | The database holds how sessions relate: one started the other (parent), both worked on one feature at the same time (siblings), or one was started to argue against the other (adversarial). |

## Out of Scope

Typing a prompt into a session that is working is excluded by PRD-CH. Three ideas were discussed on 2026-12-13 and are not part of this feature: a manager agent that talks to all sessions, voice input, and a page that shows how sessions relate to each other; the relations are stored (PRD-GC). Sessions of tools other than Claude Code have no live state.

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
| 0.13 | 2026-12-26 | Moved from a part of the analytics-dashboard PRD (ARD-DO): PRD-H and PRD-L came from its entry; PRD-CA, PRD-CQ, PRD-CR and PRD-CT went to it, and PRD-CS, PRD-CW and PRD-CX to usage-graphs |
| 0.14 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.15 | 2026-12-26 | PRD-EL to PRD-EV added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.16 | 2026-12-26 | PRD-GC: relations are stored; the page that shows them stays out of scope |
| 0.16.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.16.2 | 2026-12-27 | The introduction names PRD-EW, which is in the part on answers too |
| 0.16.3 | 2026-12-28 | The introduction names PRD-GE, which is in the part on answers |
| 0.16.4 | 2026-12-28 | The introduction names PRD-GF, which is in the part on answers |
