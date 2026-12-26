---
feature: walter-worker-swarm
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker Swarm — PRD

## Overview

The owner works on several projects at once. Each project is a git repository, each piece of work in it (a feature) has its own checkout of the repository (a git worktree), and each checkout may have several Claude Code sessions working in it. Today the owner goes from terminal to terminal to find out which session does what, which one waits for an answer, and which one stopped halfway.

This feature adds two things on top of what Claude Code already offers. The first is a **tech lead**: one Claude Code session that knows every project, every checkout and every session, and that the owner can ask and instruct instead of visiting each session. The second is a **worktree team**: inside one checkout, one session (the worktree lead) splits the work among a few other sessions (teammates), using Claude Code's own agent teams. An agent team is an experimental Claude Code feature in which one session starts others, sends them messages and shares a task list with them ([official page](https://code.claude.com/docs/en/agent-teams.md)).

The product is an agentic development environment whose first rule is that a requirement, its design and its way of being verified are talked through and written down before code is written, and that every document can be traced afterwards. The terms roster, brief, project catalog, analytics database and tracker are explained in the [glossary](../design/walter-worker-swarm-design.md#glossary) at the end of the design. This document states what the feature must do. The [design](../design/walter-worker-swarm-design.md) states how, and holds the open questions. Decisions and the options they rejected are in the [decision history](../decision-history/walter-worker-swarm-decision-history.md). Facts about Claude Code's behavior come from three test runs on 2026-12-25 with Claude Code 2.1.349, recorded in `../raw/research/2026-12-25-agent-teams-field-test.md`.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| One session answers "where does everything stand" | A tech lead started in an empty conversation lists every project, checkout and session of the last 10 days without the owner naming any of them |
| The owner does not have to visit each session | From the tech lead, an instruction reaches a running session in another folder and its answer comes back |
| Work in one checkout is shared out and finished | A worktree lead gives named teammates tasks, every task is finished, and the acceptance run passes before the owner is asked anything that does not block |
| Nothing is lost when a session closes | For any session of the last 10 days, the owner can find which folder and team it belonged to, and which checkout and feature that folder holds today, and reopen it with its history |
| The Live page shows the whole picture | Every running session appears under its project and checkout, with its team and its task |

## User Stories

As the owner, I want to open one session and ask which features are in progress and which sessions wait for me, so that I do not walk through fifteen terminals.

As the owner, I want to tell the tech lead "ask the session on feature X to finish and report", so that I can stay in one conversation.

As the owner, I want several sessions to work in one checkout at the same time and end with one pull request, so that a feature is built faster without my merging branches by hand.

As the owner, I want to come back two days later and continue the exact session that handled a piece of work, so that I do not have to explain its context again.

As a session working in a checkout, I want to know which other sessions work in the same checkout, so that I do not change the files they are changing.

## Functional Requirements

The requirements are in four groups. Whether each group becomes a sub-feature of its own is an open question (QUES-A in the design).

### Tech lead

| ID | Requirement |
|---|---|
| **PRD-A** | A tech lead is an ordinary Claude Code session started in the tech-lead folder. Any number may be started, and none holds knowledge the next one cannot rebuild: what it knows it reads at start from the project catalog, git, the analytics database, the tracker and the spec documents (ARD-H). |
| **PRD-B** | At start the tech lead gets a brief. The brief lists every project in the catalog, every checkout of each project with its branch and its active feature, where each feature stands, and the sessions. |
| **PRD-C** | Sessions in the brief are listed by their last activity, newest first, regardless of project and checkout. The brief covers the last 10 days unless a longer period is asked for (ARD-J). |
| **PRD-D** | A search of earlier sessions and notes looks at the last 10 days first, widens the period only when that finds nothing, and lists results by session, newest first (ARD-J). |
| **PRD-E** | The tech lead can tell which sessions are running now and the state of each, can send an instruction to a running session by its name, and receives that session's answer. |
| **PRD-F** | For a session that has ended, the tech lead can give the command that reopens it, with its history, in the tmux session of its checkout. tmux is the terminal program that keeps several terminals in one window, each called a pane. |
| **PRD-G** | Installing or upgrading walter-worker makes sure the tech-lead folder exists, with the instruction file that makes a session started there read the brief first. The folder that holds all projects is a setting; the owner's is `~/project`. |

### Worktree team

| ID | Requirement |
|---|---|
| **PRD-H** | One worktree lead works in one checkout and runs one agent team there. Every teammate works in that same folder and branch and loads the same `CLAUDE.md` and `CLAUDE.local.md`. A lead never manages another checkout or another project, and a checkout ends with one pull request (ARD-B, ARD-G). |
| **PRD-I** | One command starts a worktree lead with agent teams and the shared task list switched on. It runs inside the tmux session of that checkout, so that each teammate appears as a pane of the same window and no second tmux server is started (ARD-I). |
| **PRD-J** | The worktree lead names each teammate after its task and writes each task with the files it may change. Tasks that change the same file are done one after the other. Each commit adds its files by path. The full acceptance run happens after every task is finished, and work that fails goes back to a teammate. |
| **PRD-K** | A question that does not block the work is written down and asked once, at the end. Only a question that blocks all further work interrupts the owner. |

### Session roster

| ID | Requirement |
|---|---|
| **PRD-L** | The roster is the record of which session belonged to which folder and team. For every session it records the folder it started in and, when it belongs to a team, the team, its name in the team and the lead's session. The checkout and the feature of that folder are worked out when the roster is read. The record is kept after the session ends. |
| **PRD-M** | A session that starts in a checkout with an active feature is told which other sessions are working in that checkout now. |
| **PRD-N** | When a lead has ended or crashed, the roster is enough to reopen each teammate's session with its history, or to start replacements that know which session did the work before. |

### Live page

| ID | Requirement |
|---|---|
| **PRD-O** | The Live page of the dashboard groups sessions by project and, inside a project, by checkout, and marks which sessions form a team and which one leads it. |
| **PRD-P** | A teammate's card shows the task of the team's task list that it has taken, when it has one. Showing a tracker ticket is not in this version. |
| **PRD-Q** | Each feature on the page shows how far its documents are: which of PRD, design and test plan exist and which are final. |
| **PRD-R** | A worktree lead starts only in one checkout that has a feature, its feature context and its spec. Started in a folder that only holds checkouts, the command lists them and asks which one. A folder that is no checkout, or a checkout that lacks one of the three, is refused with what it lacks, and a lead found in such a folder hands out no task. |

## Out of Scope

- A three-dimensional hive view of the sessions. A list is enough (ARD-E).
- An account per worker of time, tokens and quality (ARD-D).
- A separate checkout per worker and a merge queue between them (ARD-B).
- Opening terminal windows or tabs automatically. The owner opens them (ARD-C).
- One team across several checkouts or projects. Claude Code cannot place a teammate in another folder (ARD-G).
- Reconnecting a restarted lead to teammates that survived it. Claude Code refuses it; PRD-N covers what is done instead.
- A terminal version of the Live page. Only a mock exists, in `../raw/mockups/`; whether to build it is QUES-H in the design.
- macOS with iTerm2. It was not tested.

## Resources Needed

- **Limits.** Agent teams are experimental and are switched on per session, never in the global settings. Teammates work only in the lead's folder. Nothing the owner's sessions say leaves the machine except to Claude itself and to the private tracker.
- **Preferences.** Use what Claude Code offers before building anything (ARD-A). Keep the layer thin: skills, commands, hooks and settings before new programs. What can be done by hand stays manual for now.
- **Time.** Not apply: no deadline was set.
- **Resources.** Running several sessions costs several times the tokens of one. Three to five teammates is the size the official page advises.
- **Tools.** Claude Code 2.1.349 or later, tmux 3.4, the `coworker` command-line tool with its analytics database and hooks, and the private tracker on GitHub.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | First draft from the owner's decisions of 2026-12-16 and 2026-12-25 and the three test runs |
| 0.2 | 2026-12-25 | PRD-R: a lead starts only in a ready checkout, and a folder of checkouts asks which one (owner, 2026-12-25) |
