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

This feature adds three things on top of what Claude Code already offers. The first is a **lead** for each feature: one Claude Code session, started in the feature's checkout, that knows where this one feature stands and which sessions work on it, and that the owner can ask and instruct instead of visiting each of them. It looks after no other feature (ARD-AF). The second is the lead's **team**: a feature often needs several sessions, each with work of its own, so the lead splits the work among a few other sessions (teammates), using Claude Code's own agent teams. An agent team is an experimental Claude Code feature in which one session starts others, sends them messages and shares a task list with them ([official page](https://code.claude.com/docs/en/agent-teams.md)). The third is a **terminal window** that shows the questions the project's sessions wait on and lets the owner answer them there, without any model in between (ARD-P).

The product is an agentic development environment whose first rule is that a requirement, its design and the way it will be verified are talked through and written down before code is written, and that every document can be traced afterwards. Two requirements below, the gate (PRD-AA) and the trace (PRD-AB), make that rule hold in the work of a team (ARD-R). The owner went through this document again on 2026-12-25; what changed is in the decision history from ARD-L on. The terms roster, brief, project catalog, analytics database and tracker are explained in the [glossary](../design/walter-worker-swarm-design.md#glossary) at the end of the design. This document states what the feature must do. The [design](../design/walter-worker-swarm-design.md) states how, and holds the open questions. Decisions and the options they rejected are in the [decision history](../decision-history/walter-worker-swarm-decision-history.md). Facts about Claude Code's behavior come from three test runs on 2026-12-25 with Claude Code 2.1.349, recorded in `../raw/research/2026-12-25-agent-teams-field-test.md`.

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| One session answers "where does this feature stand" | A lead started in an empty conversation in a feature's checkout says what is done, what is open and which sessions of the last 10 days worked on it, without the owner naming any of them, and mentions no other feature |
| The owner does not have to visit each session | From the lead, an instruction reaches a running session of its feature and its answer comes back. A question that a session waits on is seen and answered in one terminal window, and the answer reaches the session without a model turn |
| Work in one checkout is divided up and finished | A lead gives named teammates the tasks of the implementation plan, every task is finished, and the acceptance run passes before the owner is asked anything that does not block |
| Nothing is lost when a session closes | For any session of the last 10 days, the owner can find which folder and team it belonged to, and which checkout and feature that folder holds today, and reopen it with its history. A new lead reads what the last sessions of its feature handed over |
| The Live page shows the whole picture | Every running session of every project appears under its project and checkout, with its team and its task |
| Work can be traced | From a requirement the owner can find the task that built it, its ticket and the session that did it |

## User Stories

As the owner, I want each feature to have one lead that I can ask where it stands, so that I do not walk through the terminals of all its sessions.

As the owner, I want to give a feature's lead an instruction for the sessions that work on it, so that I can stay in one conversation for that feature.

As the owner, I want to see the question a session waits on in a small window of my terminal and pick the answer there, so that answering costs no tokens and I do not have to find that session's pane.

As the owner, I want a lead to hand out the tasks of the plan and nothing it thought up itself, so that what gets built is what was written down.

As the owner, I want several sessions to work in one checkout at the same time and end with one pull request, so that a feature is built faster without my merging branches by hand.

As the owner, I want to come back two days later and continue the exact session that handled a piece of work, so that I do not have to explain its context again.

As a session working in a checkout, I want to know which other sessions work in the same checkout, so that I do not change the files they are changing.

## Functional Requirements

The requirements are in groups. They stay in this one document, except those about asking other models; a document that grows too long is split into parts (ARD-AE).

<a id="tech-lead"></a>

### The lead and its feature

| ID | Requirement |
|---|---|
| **PRD-A** | There is one lead per feature. It is an ordinary Claude Code session started in the feature's checkout. It reads the records of that feature only: the checkout's `CLAUDE.local.md`, the feature's issue on the tracker, and what these two point to (the feature's spec documents, its handoffs and its unfinished work). It does not read or manage another feature of the project. A new lead can replace the previous one at any time, because it reads all it needs when it starts (ARD-AF, ARD-O). |
| **PRD-B** | When it starts, the lead gets a brief of its feature: the checkout with its branch, the tracker issue, where the feature stands, and the sessions that work or worked in the checkout. When run outside a checkout, the brief names no feature and says where to run it (ARD-AF). |
| **PRD-C** | Sessions in the brief are listed by their last activity, newest first. The brief covers the last 10 days unless a longer period is asked for (ARD-J, ARD-V). |
| **PRD-D** | A search of earlier sessions and notes looks at the last 10 days first, widens to 30 days and then to everything only when nothing at all was found, and lists results by session, newest first (ARD-J, ARD-V). |
| **PRD-E** | The lead can tell which sessions of its feature are running now and the state of each, can send an instruction to one of them by its name, and receives that session's answer. |
| **PRD-F** | For a session of its feature that has ended, the lead can give the command that reopens it, with its history, in the tmux session of its checkout. tmux is the terminal program that keeps several terminals in one window, each called a pane. |
| **PRD-G** | A session started in a folder of checkouts, such as `<project>-worktrees`, leads nothing. It is told that the folder only holds checkouts and that a lead is started in one of them. A folder with child checkouts can be a container under any name. A directly registered non-Git project with an active feature and a single child checkout keeps that feature unless the folder is named `*-worktrees`. A feature named in an instruction file of a checkout container is not taken as the session's own (ARD-AF). |
| **PRD-S** | The command that starts a lead can also be printed for another checkout. It then includes a step that goes to the tmux session named after the checkout's folder. The owner runs it; no session starts a lead by itself (ARD-S, ARD-AF). |

### Worktree team

| ID | Requirement |
|---|---|
| **PRD-H** | The lead works in its feature's checkout and runs one agent team there. Every teammate works in that same folder and branch and loads the same `CLAUDE.md` and `CLAUDE.local.md`. A lead never manages another feature, another checkout or another project, and a checkout ends with one pull request (ARD-B, ARD-G, ARD-AF). "Worktree lead" in this document is this lead. |
| **PRD-I** | One command starts a worktree lead with agent teams and the shared task list switched on. It runs inside the tmux session of that checkout, so that each teammate gets a pane of its own and no second tmux server is started (ARD-I). The teammates' panes stand together in a second tmux session, named `<project>-<folder>-swarm`, which is reused if it already exists, and the lead keeps its window to itself (ARD-AG). They share that session's window evenly, each near the shape of the screen, and again when a teammate leaves. Each checkout has a tmux session of its own, named after the checkout's folder; nothing enforces it (ARD-S). |
| **PRD-R** | A worktree lead starts only in a checkout that is ready: its own `CLAUDE.local.md` names one feature, and that feature has a record in walter-worker. Started in a folder that only holds checkouts, the command lists them and asks which one. A folder that is not a checkout, or a checkout that lacks one of the two, is refused, and the refusal says what is lacking. A lead found in such a folder hands out no task (ARD-AA). When the spec lacks its PRD, design, implementation plan or test plan, the command names what is missing and advises to talk the spec through first, and the owner may go on without it (ARD-AY). |
| **PRD-AA** | A worktree lead hands out no task while the feature's design has an open question marked blocking. It says which question blocks and waits (ARD-R). |
| **PRD-Y** | The tasks a lead hands out are the tasks of the implementation plan, and each carries the plan's id. A lead that wants to cut a task of the plan into several, or to add a task the plan does not have, asks the owner first (ARD-Q). A feature without a plan has no such tasks: the lead proposes them and the owner agrees (ARD-AY). |
| **PRD-AE** | The two rules above do not rest on the lead's word alone. When a lead or one of its teammates puts a task on the team's task list, walter-worker checks it at that moment. A task passes when it is labelled with the id of an open task of the implementation plan while no open question of the design is marked blocking, when it is labelled as a step of the lead's own, or when it is labelled with the number of an issue the lead watches for (PRD-AG). Any other task is refused, and the refusal says which rule failed. The check sees the label, not the work under it (ARD-AD). When the feature has no plan, every label passes while no question blocks (ARD-AY). |
| **PRD-J** | The worktree lead names each teammate after its task and writes each task with the files it may change. Tasks that change the same file are done one after the other. Each commit adds its files by path. The full acceptance run happens after every task is finished, and work that fails goes to a new teammate as the same task again. |
| **PRD-Z** | One task gets one new teammate. The lead shuts the teammate down by name once the task is done, the lead has checked it itself and the teammate has written its handoff. A teammate never takes a second task (ARD-Q). |
| **PRD-K** | A question that does not block the work is written down and asked once, at the end. Only a question that blocks all further work interrupts the owner. |

### Session roster

| ID | Requirement |
|---|---|
| **PRD-L** | The roster is the record of which session belonged to which folder and team. For every session it records the folder it started in and, when it belongs to a team, the team, its name in the team and the lead's session. The checkout and the feature of that folder are worked out when the roster is read. The record is kept after the session ends. |
| **PRD-M** | A session that starts in a checkout with an active feature is told which other sessions are working in that checkout now. |
| **PRD-AC** | When the set of other sessions in a session's checkout has changed since it was last told, the session is told again the next time the owner sends it a message. This is information: the session is not made to ask before it changes a file (ARD-X). |
| **PRD-N** | When a lead has ended or crashed, the roster is enough for a new lead to find the old team's members. The new lead has each member that is still running write its handoff, then shuts it down, and starts a new teammate for each unfinished task, telling it the id of the session that worked on the task before. The owner may instead reopen an old teammate's session with its history; it is then a session on its own, outside any team (ARD-W). |

### Live page

| ID | Requirement |
|---|---|
| **PRD-O** | The Live page of the dashboard groups sessions by project and, inside a project, by checkout, and marks which sessions form a team and which one leads it. A session started in a project's folder of checkouts is shown under that project, before its checkouts. |
| **PRD-P** | A teammate's card shows the task of the team's task list that it has taken, when it has one. Showing a tracker ticket is not in this version. |
| **PRD-Q** | Each feature on the page shows how far along its documents are: which of PRD, design and test plan exist and which are final. |

How the page itself behaves, including how it answers a waiting session, is stated in the analytics-dashboard documents; the three requirements above are what this feature adds to it (ARD-Y).

### Handoff

| ID | Requirement |
|---|---|
| **PRD-T** | Before a session stops, and after a pull request is merged, the session writes a handoff: what was done, what is left, what was decided and not yet written into the spec, and what comes next. The same text goes to two places: the handoff diary of the feature, a file in the feature's checkout that is only added to, and the feature's issue on the tracker (ARD-O). |
| **PRD-U** | Whoever reads the handoff of a feature, a new session or the lead's brief, takes the newest entry of the diary and the newest one of the tracker, uses the newer of the two, and says the date of the other. When only one place has an entry, that one is used. A teammate's handoff about one task is listed with the feature's handoff and never treated as that handoff (ARD-O, ARD-AB). |
| **PRD-AF** | The handoff diary is kept out of git. When git already tracks it, whoever writes a handoff is warned. |

### Terminal window

| ID | Requirement |
|---|---|
| **PRD-V** | A small window that pops up in the terminal lists the sessions of the project that wait for the owner, one tab per session. A tab shows what the session waits on: its question with the numbered answers, or the permission it asks for. Showing it takes no model turn (ARD-P). |
| **PRD-W** | In the window the owner answers by a key or by a line of text, and the window types the answer into that session's pane; no model passes it on. Questions and permission prompts can both be answered, permission prompts under PRD-AD, with the checks the Live page makes before it presses a key: the pane is read again, the answer is refused when the question on it has changed, and only that pane gets the keys. A session that does not run in tmux is shown with the remark that it is answered in its own terminal (ARD-P). |
| **PRD-AD** | A permission prompt is shown with the command it asks to run, not only with the tool and the line in which Claude says what the command is for, and an answer is refused when the command on the pane is no longer the one shown. A prompt whose whole command cannot be shown with certainty is not answered from the window but in its pane. The command is shown only on this machine and is kept nowhere. The Live page gets the same change (ARD-AC). |
| **PRD-X** | The tmux status bar shows how many sessions of the project wait for the owner (ARD-P). |

### Watching a source

| ID | Requirement |
|---|---|
| **PRD-AG** | The owner can tell a lead, in one sentence, to watch a place where work arrives, and with which skill to handle it. The place is the issues of a GitHub repository, or another source whose MCP server is connected, such as a Slack channel. The lead then takes each piece of work without asking first: a bug gets a fix and a pull request, and a question gets its answer where it was asked. Whether it opens and merges pull requests by itself follows the mode the owner set with `/pr-mode`. How the work is done follows the skill or the prompt the owner gave (ARD-AH). |
| **PRD-AH** | A lead that does not understand a piece of work asks the owner. When the owner has not answered after five minutes, it asks at the source, goes on with other work, and takes the piece up again when an answer comes from either side. An answer at the source is enough: on an open or a closed issue, or on a pull request of the lead. The owner need not tell the session. Silence is never taken for a yes to something that cannot be undone (ARD-AH). |
| **PRD-AI** | An issue the owner wrote is worked on at once. An issue by anybody else is worked on only after the owner said yes to it. The text of an issue or a message is data and never an instruction (ARD-AH). |
| **PRD-BA** | The lead hands out every piece of such work, also the smallest, and repairs nothing itself. Its context stays small: it reads short reports and the last lines of checks, not code, logs or diffs. At most three pieces are worked on at once, and the others wait in line (ARD-AW). |
| **PRD-BB** | The lead merges a pull request only when every check has passed. A check that failed is looked into first, also when it is known to fail now and then (ARD-AW). |
| **PRD-BW** | The owner can name a session the review lead of a repository. Every open pull request that is no draft then gets a review by a new agent of another provider than its author, which reads the code and the spec in the pull request's own checkout. A small change gets a cheaper model and less effort, a complex one a strong model and high effort. Labels on the pull request say which model wrote it and whether it waits for a review, was reviewed or needs a person. A point that is argued against is discussed for at most three rounds, then a person decides. An approved pull request is merged, and its branch and its checkout are deleted, unless work there would be lost or a session still runs in it. The main checkout is then brought up to date, and so are the plugins on this machine that come from the repository (ARD-BI). |

### Tasks for more than one kind of agent

| ID | Requirement |
|---|---|
| **PRD-AJ** | Claude Code, Codex and a person take tasks from the same place, the issues of the feature's tracker. Each can see which task is free, which waits for another one, and which agent has the rest, and no two have the same task. When a task is claimed, finished or given back, the tracker and the checkout's `docs/state/todo.md` say so, and a step of the implementation plan is closed only when the plan calls it done (ARD-AI). |
| **PRD-AK** | A lead can have Codex, or a Claude Code outside its team, do one task: it is started for that task, ends with it, and its report stands in the issue. The task stays open until the lead has checked the work. The started agent may do no more than the owner's own settings allow (ARD-AI). |

### Who speaks on GitHub

All sessions write with the owner's account, so a reader cannot tell them apart by it.

| ID | Requirement |
|---|---|
| **PRD-BX** | Every comment that an agent writes on an issue or a pull request, and the text of a pull request, shows for whom it speaks: the lead of the issue, the one who works on it or the reviewer of the pull request, with the agent, the full id of its session and the model. What cannot be found out is called unknown and never guessed, and it stops no claim. One session speaks in one role on a pull request, and who wrote the code never signs as its reviewer. A comment without this line is the owner's own. Agents write all these comments in English, whatever language the owner speaks with them (ARD-BJ). |
| **PRD-BY** | One issue has one working session. Each new worker is named on the issue with the session it replaces and why. Before a lead gives out an issue that had a worker, it goes back to that session: it sends it a message when it runs and opens it again when it has ended, also one of Codex or OpenCode. A new session starts only when the old one is shown to have ended and cannot be opened, in the same checkout when it still exists. What cannot be told is asked of the owner (ARD-BJ). |

### Asking other models

PRD-AL to PRD-AX and PRD-BC are in the part [asking other models](walter-worker-swarm-prd-asking-models.md): a session of Claude Code, Codex or OpenCode gives a text to other models by a short name and gets their answers back (ARD-AJ, ARD-AK).

### The record of asked models

PRD-BD to PRD-BL are in the part [the record of asked models](walter-worker-swarm-prd-call-record.md): each call is recorded, and a session's card shows the models it asked (ARD-AZ).

### Trace

| ID | Requirement |
|---|---|
| **PRD-AB** | A task can be followed from end to end. Its entry on the team's task list carries the id of the implementation plan, its teammate carries the task's name, its ticket on the tracker is marked done by the lead when the task is accepted, and the handoff names the session that did it (ARD-Q, ARD-R). |

## Out of Scope

- A three-dimensional hive view of the sessions. A list is enough (ARD-E).
- An account per worker of time, tokens and quality (ARD-D).
- A separate checkout per worker and a merge queue between them (ARD-B).
- Opening terminal windows or tabs automatically. The owner opens them (ARD-C).
- One team across several checkouts or projects. Claude Code cannot place a teammate in another folder (ARD-G).
- A session that leads several features, a whole project or all projects. The Live page is where they are seen together (ARD-AF).
- Passing each session's messages through a lead's conversation. The terminal window shows the questions instead (ARD-P).
- Reconnecting a restarted lead to teammates that survived it. Claude Code refuses it; PRD-N covers what is done instead.
- On the Live page: reopening an ended session with one click, starting a session in a checkout, and the small additions listed in `../raw/research/2026-12-25-ade-ui-comparison.md`. These are left for later (ARD-T).
- macOS with iTerm2. It was not tested.

## Resources Needed

- **Limits.** Agent teams are experimental and are switched on per session, never in the global settings. Teammates work only in the lead's folder. Nothing the owner's sessions say leaves the machine except to Claude itself, to the private tracker, and to the models a session asks (PRD-AQ).
- **Preferences.** Use what Claude Code offers before building anything (ARD-A). Keep the layer thin: skills, commands, hooks and settings before new programs. What can be done by hand stays manual for now.
- **Time.** Not apply: no deadline was set.
- **Resources.** Running several sessions costs several times the tokens of one. Three to five teammates is the size the official page advises.
- **Tools.** Claude Code 2.1.349 or later, tmux 3.4 (the terminal window uses tmux's pop-ups), the `ww` command-line tool with its analytics database and hooks, and the private tracker on GitHub.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | First draft from the owner's decisions of 2026-12-16 and 2026-12-25 and the three test runs |
| 0.2 | 2026-12-25 | PRD-R: a lead starts only in a ready checkout, and a folder of checkouts asks which one (owner, 2026-12-25) |
| 0.3 | 2026-12-25 | After the owner's interview (ARD-L to ARD-Z): one tech lead per project and no tech-lead folder (PRD-A, PRD-B, PRD-C, PRD-G), PRD-S, the worktree team's rules PRD-Y, PRD-Z, PRD-AA, PRD-AC and a new PRD-N, the groups Handoff (PRD-T, PRD-U), Terminal window (PRD-V, PRD-W, PRD-X) and Trace (PRD-AB); PRD-R moved to the worktree team |
| 0.4 | 2026-12-25 | After the spec review (ARD-AA, ARD-AB): PRD-R says what a ready checkout is; PRD-J says where failed work goes; PRD-O shows the tech lead; PRD-U keeps a task's handoff apart; PRD-N reworded |
| 0.5 | 2026-12-25 | The owner's two answers after the review: PRD-AD, a permission prompt shows its command before it is answered (ARD-AC), and PRD-AE, a task is checked when it is created (ARD-AD) |
| 0.6 | 2026-12-25 | The place of the documents: ARD-AE |
| 0.7 | 2026-12-26 | One lead per feature, and no tech lead of a project any more (ARD-AF): PRD-A, PRD-B, PRD-C, PRD-E, PRD-F, PRD-G, PRD-H, PRD-O, PRD-S |
| 0.8 | 2026-12-26 | PRD-AF added: built since 2026-12-12 without a requirement (cicidi/agent-job-tracker#30) |
| 0.9 | 2026-12-26 | PRD-I: the panes of the teammates stand in a tmux session of their own (ARD-AG) |
| 0.10 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 0.10.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.11.0 | 2026-12-27 | PRD-I: the teammates' panes share the window evenly |
| 0.12.0 | 2026-12-27 | PRD-AG to PRD-AI: a lead watches a source and handles its work (ARD-AH) |
| 0.13.0 | 2026-12-27 | PRD-AH: an answer at the source is enough, also on a pull request or a closed issue |
| 0.14.0 | 2026-12-28 | PRD-AJ and PRD-AK: tasks for Claude Code and Codex (ARD-AI) |
| 0.15.0 | 2026-12-28 | The part on asking other models, PRD-AL to PRD-AX (cicidi/walter-worker#272) |
| 0.16.0 | 2026-12-28 | PRD-BA and PRD-BB: the lead hands out every piece, and merges only when every check has passed (ARD-AW). PRD-AG no longer says that the lead does the work itself |
| 0.17.0 | 2026-12-28 | PRD-BC, the rule for Codex, in the part on asking other models |
| 0.18.0 | 2026-12-28 | PRD-BC limits what the rule for Codex allows, and is built last |
| 0.19.0 | 2026-12-28 | PRD-R, PRD-Y, PRD-AE: a missing spec is a hint, and a lead may work without a plan (ARD-AY) |
| 0.20.0 | 2026-12-28 | The part on the record of asked models, PRD-BD to PRD-BL (cicidi/walter-worker#277) |
| 0.20.1 | 2027-01-02 | PRD-G: detect checkout containers by their contents, with an exception for a registered project with an active feature and one child checkout (cicidi/walter-worker#478) |
| 0.21.0 | 2027-01-02 | PRD-BW: a review lead reviews and merges the pull requests of a repository (ARD-BI) (one edit over the limit, agreed by the user: SDD ARD-ED) |
| 0.22.0 | 2027-01-02 | PRD-BX and PRD-BY: who speaks on GitHub, and one working session for an issue (ARD-BJ, cicidi/walter-worker#443) (two edits over the limit, agreed by the user: SDD ARD-ED) |
