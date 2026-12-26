---
feature: walter-worker-swarm
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker Swarm — Implementation Plan

This plan builds the first version proposed in ARD-K of the [decision history](../decision-history/walter-worker-swarm-decision-history.md), which waits for the owner (design QUES-I): everything of the [design](../design/walter-worker-swarm-design.md) but reopening sessions from the page and a terminal version. Each task names the design clauses it implements and the test cases of the [test plan](../test-plan/walter-worker-swarm-test-plan.md) that show it is done.

## Global Constraints

- Nothing in this plan changes `~/.claude/settings.json`. Agent teams are switched on only by the start command, for one session.
- `coworker lead brief` and `coworker lead reopen` read and print. `coworker lead start` starts Claude Code. `coworker lead folder` makes one folder with one file when the folder is missing. None deletes or overwrites a file of the owner's.
- New code goes under `src/coworker/` with tests under `tests/python/`, and passes `ruff` and `pytest` before it is committed.
- A change of behavior updates the design, this plan and the test plan in the same pull request.
- The open questions of the design each have a default. A task builds the default, in a way that a different answer changes one place.

## Acceptance Criteria

- Every automated case of the test plan passes, and the field cases have been run once by hand.
- A tech lead started in the tech-lead folder, given only a first question, names every catalog project, its checkouts and the sessions of the last 10 days (TST-T).
- The Live page shows every running session under its project and checkout.
- `ruff check` and the full `pytest` run pass.

## Execution order

IMPL-A comes first because the brief, the page, the hook and the reopen command all read the roster. IMPL-C and IMPL-E depend on nothing and can be done beside it. IMPL-B, IMPL-F, IMPL-G and IMPL-H follow IMPL-A and can be done in parallel. IMPL-D follows IMPL-B and IMPL-C. IMPL-I is last, because it tests the start command of IMPL-E with real sessions.

## IMPL-A — Roster columns and importer

Status: done 2026-12-25 (PR #149)

Add the columns `team`, `agent_name` and `lead_session` to the `sessions` table, with a migration that leaves existing rows empty, and have the transcript importer fill them from the name and team recorded in each transcript (DSGN-G). Add the queries "members of a team" and "sessions of a checkout".

Depends on: none

Blocks: IMPL-B, IMPL-F, IMPL-G and IMPL-H

Verify: TST-E and TST-F pass.

## IMPL-B — The brief

Status: done 2026-12-25 (PR #149)

`coworker lead brief`, with `--json`, `--days` and `--all`: projects from the catalog, checkouts from git, the active feature and its unfinished lines from each checkout, and sessions sorted by last activity (DSGN-B, DSGN-C).

Depends on: IMPL-A

Blocks: IMPL-D

Verify: TST-A, TST-B and TST-C pass.

## IMPL-C — Recent first in memory search

Status: done 2026-12-25 (PR #149)

`coworker memory search` looks at the last 10 days, then 30, then everything, says which period it used, and lists results by session from newest to oldest; `--days` and `--all` skip the widening (DSGN-C).

Depends on: none

Blocks: IMPL-D

Verify: TST-D passes.

## IMPL-D — Tech-lead folder, setting and skill

Status: done 2026-12-25 (PR #149)

The setting `projects_root`, the creation of `<projects_root>/tech-lead` with its `CLAUDE.local.md` during install and upgrade and by `coworker lead folder`, and the skill `tech-lead` with the rules for instructing a session (DSGN-D, DSGN-E).

Depends on: IMPL-B and IMPL-C

Blocks: none

Verify: TST-G passes; TST-N and TST-T have been run by hand.

## IMPL-E — Start command and worktree-lead skill

Status: done 2026-12-25 (PR #149)

`coworker lead start`, which starts Claude Code in a checkout with teammate mode `auto`, agent teams and the task tools switched on, and refuses outside tmux unless `--no-panes` is given; and the skill `worktree-lead` with the working rules and the handling of a lead that ended (DSGN-H, DSGN-I, DSGN-K).

Depends on: none

Blocks: IMPL-I

Verify: TST-H passes.

## IMPL-F — Peers at session start

Status: done 2026-12-25 (PR #149)

The session-start hook tells a new session which other sessions run in its checkout (DSGN-J).

Depends on: IMPL-A

Blocks: none

Verify: TST-I passes.

## IMPL-G — Reopen command

Status: done 2026-12-25 (PR #149)

`coworker lead reopen <session>` prints the command that resumes the session in a new pane of its checkout's tmux session, and runs nothing (DSGN-F).

Depends on: IMPL-A

Blocks: none

Verify: TST-J passes.

## IMPL-H — Live page

Status: done 2026-12-25 (PR #149)

The Live data of each session gains its team, its name in the team, whether it leads and its task; the page groups by project and checkout, keeps a team together, and shows which documents of each feature exist and which are final (DSGN-L).

Depends on: IMPL-A

Blocks: none

Verify: TST-K, TST-L and TST-M pass, and the page has been opened in a browser with real sessions.

## IMPL-I — Field-test script

Status: todo

A script that starts a tmux server of its own in an ordinary temporary folder, starts a lead with the start command, has it make two teammates and a task each, checks panes, task files and instruction files, and removes everything it started (design, Testing Decisions).

Depends on: IMPL-E

Blocks: none

Verify: TST-O, TST-P and TST-Q have been run with it.

## IMPL-J — A lead starts only in a ready checkout

Status: done 2026-12-25

`coworker lead start` checks its folder before it starts Claude Code: in a folder that only holds checkouts it lists them and asks which one, and it refuses a folder that is no checkout or a checkout without a feature, its feature context or its spec. The skill `worktree-lead` runs the same check first and hands out nothing when it fails (design DSGN-H, DSGN-I).

Depends on: IMPL-E

Blocks: none

Verify: TST-V passes.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | IMPL-A to IMPL-I |
| 0.2 | 2026-12-25 | IMPL-A to IMPL-H built; IMPL-I open |
| 0.3 | 2026-12-25 | After the spec review: what each command changes, ARD-K as a proposal, TST-T |
| 0.4 | 2026-12-25 | IMPL-J: a lead starts only in a ready checkout |
