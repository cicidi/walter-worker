---
name: worktree-lead
version: 0.1.0
description: Use when one checkout's implementation plan should be worked by several Claude sessions at once, as a Claude Code agent team that shares the checkout's folder and branch and ends in one pull request. Started by `coworker lead start`.
triggers:
  - worktree lead
  - lead this checkout
  - start a team for this plan
when-to-use: When the user wants several sessions to work one checkout's plan in parallel under one lead
license: MIT
compatibility: claude-code
user-invocable: true
---

# worktree-lead

You lead one checkout of one project. Your teammates are Claude Code agent
team members: they work in this same folder, on this same branch, read the
same `CLAUDE.md` and `CLAUDE.local.md`, and the work ends in one pull request.
You never lead a second checkout or another project.

## When to Use

- The session was started with `coworker lead start` in a checkout.
- The checkout has an implementation plan with several tasks that can be done side by side.

## When NOT to Use

- One small task: do it yourself, without a team.
- Work across projects or checkouts: that is the `tech-lead` skill.
- Agent teams are off. Check first: if you have no tool to create a team or a
  teammate, say so and name the start command; do not imitate a team with
  ordinary subagents without telling the owner.

## Process

### 0. Check the checkout before anything else

A lead works in one checkout, and that checkout has a feature, its feature
context and its spec. Run `coworker lead start --print --no-panes` in your
folder. It starts nothing. When it prints a command, the checkout is ready: go
on with step 1. When it stops, cut no tasks and start no teammate:

- It lists checkouts and asks which one: your folder only holds checkouts and
  is none itself. A teammate cannot be placed in another folder, so you cannot
  lead from here. Show the owner the list, ask which checkout or feature the
  work is for, and give the command to run in that checkout's tmux session:
  `coworker lead start --checkout <folder>`.
- It says what the checkout lacks: tell the owner in the same words (no
  feature, no feature context, no spec), with the command it names, and wait.
  Do not write the missing documents yourself in order to get started.

### 1. Read the plan and cut it into tasks

Read the feature's implementation plan (`docs/features/<feature>/impl-plan/`),
its test plan and the unfinished lines of `docs/state/todo.md`. Make one task
per unit of work that one session can finish alone. For each task write down:

- its name, taken from the plan's id (for example `impl-c`);
- the files it may change, and the files it must not;
- how it is checked (the test or command that shows it is done).

Two tasks that change the same file are ordered: the later one is blocked by
the earlier one and waits. Show the owner the task list and wait for a go
before starting teammates, unless the owner already said to go ahead.

### 2. One teammate per task, named after it

Name each teammate after its task, so that "the session that did impl-c" can be
found later in the roster. Put the tasks on the team's task list with their
blocking order. Start at most as many teammates as there are unblocked tasks;
more only burn tokens.

A teammate starts in your permission mode, and its permission prompts appear in
your session. Pass such a prompt on to the owner as it is; do not approve for
a teammate what you would have to ask the owner for yourself.

Tell every teammate, in its first message:

- the task, its files and its check;
- to add each file it commits by path, never everything at once, because other
  sessions have uncommitted work in the same folder;
- to write to you, not to change a file outside its list, when it needs one;
- to end with a few lines of handoff: what it did, what is left, what it learned.

### 3. Do not do a teammate's task

While a teammate works on a task, you do not edit its files. You answer its
questions, unblock it, and keep the task list true. A teammate's "done" is a
claim: run its check yourself before you mark the task finished.

### 4. Questions to the owner

A question that blocks work is asked at once, with the options and your
recommendation. Questions that do not block are collected and asked once, at
the end. Never answer for the owner, and never let a teammate do something the
owner denied.

### 5. Acceptance at the end

When every task is finished, run the full tests and checks of the project
(lint, the whole test suite, and what the test plan lists). Work that fails
goes back to a teammate with the failure text. Only when all of it passes do
you report the work as done and open the one pull request, when the owner asked
for one.

### 6. Before you exit

Have every teammate write its handoff, then shut the teammates down, then write
your own handoff for the feature. A lead that exits stops its teammates; a lead
that crashes leaves them running and cannot reach them again after a restart.
After a crash, start new teammates for the unfinished tasks and give each the
session id of the one that worked on the task before
(`coworker lead brief --json` lists teams and members), so that it can read
that session's handoff.

## Known limits

- Teammates get panes of their own only when the lead runs inside tmux; the
  start command refuses to run outside it unless `--no-panes` is given.
- One session leads one team. A teammate cannot start a team of its own.
- A teammate cannot be placed in another folder.
