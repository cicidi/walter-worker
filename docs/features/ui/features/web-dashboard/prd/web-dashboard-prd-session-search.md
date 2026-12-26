---
feature: web-dashboard
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — PRD: search the text of recorded sessions

This is a part of the [session history PRD](web-dashboard-prd-session-history.md). It holds what the owner asked for on 2026-12-25: a command that finds earlier sessions by words that were said in them, and that gives with each session found the command that resumes it. Tracker tickets cicidi/agent-job-tracker#95 and, for the search bar, cicidi/agent-job-tracker#98.

The behavior is in the [design part](../design/web-dashboard-design-session-search.md), and the decisions are in the [decision history part](../decision-history/web-dashboard-decision-history-06-session-search.md).

## Overview

The analytics database holds the prompts and replies of every recorded session: 27,721 messages in 571 sessions on 2026-12-25 (design part, DSGN-DM). Nothing searches their text. The owner often asks Claude what was done or decided earlier, and Claude then has two ways to look.

The first way is the memory search, `ww memory search`. It searches notes that a model wrote from sessions, such as lessons and preferences. A note says what rule was learned. It does not say what happened in a session, and the search returns its nearest notes even when none fits: on 2026-12-25 a search for "orca" returned ten notes, none of them about it (session `dcaf382f`).

The second way is to open the transcript files and read them with a script written on the spot. In December 2026 about 27 sessions did that, and about 18 of them had run the memory search first. These two counts come from matching the text of recorded commands, so they are approximate (session `dcaf382f`).

The owner wants the second way to be one command. It searches the words themselves, so it finds what was said and says plainly when nothing was said. A session that is found can be resumed with the command that the Session history already gives (PRD-K).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Find an earlier session by words I remember | On the owner's database, a phrase from the first prompt of a known session finds that session |
| Fast enough to use without thinking | The command answers in under one second on the owner's database |
| Go back into the session that was found | The command printed with a session resumes that session when it is pasted into a terminal |
| No false finds | A search for words that no message holds lists no session and says so |

## User Stories

- As the owner, I type a few words I remember from an earlier session, so that I find the session without knowing its date or its project.
- As the owner, I search in Chinese or in English, because my sessions hold both.
- As the owner, I copy the command printed with a session, so that I am back in that session in its folder.
- As the owner on the dashboard, I type words above the Session history, see what each session found was about, and copy the command that resumes it.
- As Claude in a session, when the owner asks what was done before, I run one command and read the matching text, so that I do not write a script to read transcript files.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-DN** | A command searches the text of every recorded user prompt and assistant reply, and lists the sessions that hold the words asked for. |
| **PRD-DO** | Chinese and English text are both found, whatever the length of a word. What is typed is searched as text and is never read as an instruction to the search. |
| **PRD-DP** | Each session found shows when it ran, its project, a piece of the matching text, and the command that resumes it (PRD-K), with the note or the reason the Session history gives when a folder or a transcript is gone. |
| **PRD-DQ** | The list can be limited to one project and to messages since a date, cut to a number of sessions, and given as JSON for a program to read. The session found most recently comes first. |
| **PRD-DR** | A message is found as soon as the import that stored it has ended. A message that was replaced or removed is no longer found. |
| **PRD-DS** | When no message holds the words, the command says so and lists nothing. It never lists a session that does not hold them. |
| **PRD-DT** | The search stores nothing. It reads the analytics database on this machine and, for the resume command, the names of the transcript folders and OpenCode's list of sessions. It runs none of the commands it shows, and it replaces keys, tokens, and passwords in the text it prints. |
| **PRD-DU** | The command is typed as `ww search`. `ww` is the name of the program; the older name `coworker` runs the same command until it is taken out (walter-worker PRD-X). |
| **PRD-DY** | At the start of a session in a project of the catalog, Claude is told that `ww search` finds what earlier sessions said, and to use it after CLAUDE.local.md and the tracker. |
| **PRD-DZ** | The Session history has a search bar. It uses the search of `ww search` and lists the sessions found, the newest find first, in these columns: the time to the second, the name, what the session did, its first prompt, its directory, and a button that copies the command that goes to that folder and resumes the session. |
| **PRD-EA** | The search bar obeys the filters above the page, "Only mine" among them. A session that runs now is not offered to be resumed a second time. |
| **PRD-FF** | The note at the start of a session does not tell Claude to look for earlier sessions with the memory search. |

## Out of Scope

A search box on any page other than the Session history is not asked for (ARD-DP). The memory search is not changed, and whether it stays is not decided here. Tool results are not searched, because they are not stored as messages. A search by meaning, which finds text that uses other words for the same thing, is not provided. Links from a session to a pull request or to an issue are not part of this.

## Resources Needed

- **Limits:** not apply; SQLite is already used, and no module of it is added (design part, DSGN-DN).
- **Preferences:** that the search is a command, that the resume command is given with it, and that the Session history has a search bar too are the owner's choices of 2026-12-25 (ARD-DI, ARD-DP). So is the command's name, `ww search` (ARD-DK).
- **Time:** not apply.
- **Resources:** not apply; nothing is stored for the search.
- **Tools:** not apply; SQLite is already used.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with PRD-DN to PRD-DT, from tracker ticket 95 |
| 0.2 | 2026-12-25 | After the review: PRD-DP, PRD-DQ, PRD-DT reworded, PRD-DU added, no index is needed |
| 0.3 | 2026-12-25 | PRD-DY, the note at the start of a session (ARD-DN) |
| 0.4 | 2026-12-26 | Moved from a part of the analytics-dashboard PRD (ARD-DO) |
| 0.5 | 2026-12-26 | PRD-DZ and PRD-EA, the search bar of the Session history (ARD-DP) |
| 0.6 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.7 | 2026-12-26 | PRD-FF added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30); the sentence on the note left Out of Scope |
| 0.8 | 2026-12-26 | PRD-EA: a script's sessions are found unless "Only mine" is on (ARD-DW) |
| 0.9 | 2026-12-26 | PRD-DU: `ww` is the name of the program (walter-worker PRD-X) |
