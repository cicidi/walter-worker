---
feature: walter-worker-swarm
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# walter-worker Swarm — Implementation Plan

This plan builds what the owner agreed to on 2026-12-25, ARD-T of the [decision history](../decision-history/walter-worker-swarm-decision-history.md). Every task on this page is done; IMPL-AB to IMPL-AL and IMPL-AN are in the part [asking other models](walter-worker-swarm-impl-plan-02-asking-models.md), where IMPL-AN is open and IMPL-AK lacks one trial. IMPL-AP to IMPL-AV, all open, are in the part [the record of asked models](walter-worker-swarm-impl-plan-03-call-record.md). IMPL-AW to IMPL-BB, all open, are in the part [a team of models](walter-worker-swarm-impl-plan-04-model-team.md). IMPL-A to IMPL-H and IMPL-J were built first (pull requests 149 and 155 of walter-worker). IMPL-K to IMPL-R built the first six things of this round, and IMPL-I, the field-test script, was the seventh and came last. IMPL-S and IMPL-T built the two things the owner added after the review: the stronger reader of a permission prompt (ARD-AC) and the hook that refuses a task (ARD-AD). IMPL-U tried, with a real session, what both rest on, and came before them. IMPL-V and IMPL-W came after that round: one lead per feature (ARD-AF), and the teammates' own tmux session (ARD-AG). IMPL-X lays their panes out evenly. The [design](../design/walter-worker-swarm-design.md) says how each works. A worktree lead hands out exactly the tasks of this plan that are not done, under their ids (design DSGN-I). Each task names the design clauses it implements and the test cases of the [test plan](../test-plan/walter-worker-swarm-test-plan.md) that show it is done.

## Global Constraints

- Nothing in this plan changes `~/.claude/settings.json`. Agent teams are switched on only by the start command, for one session, and the hook of IMPL-T is given the same way, which works (design QUES-N).
- `ww lead brief` and `ww lead reopen` read and print. `ww lead start` starts Claude Code. `ww lead inbox` reads, and types only an answer the owner gave. `ww handoff write` adds to the diary and to the tracker. None of them deletes or overwrites a file of the owner's.
- Nothing in this plan writes an instruction file into a folder of checkouts, and nothing installs a line into the owner's tmux configuration: such lines are printed.
- The command of a permission prompt is read from the pane each time. It is written to no log and no database, and is given only to the terminal window and to a browser on this machine (design DSGN-N).
- The terminal window reads with `read` of `src/ww/dashboard/answers.py` and sends through `answer` of `src/ww/dashboard/live.py`, which makes the check before a key. It copies neither and never calls `answers.send` by itself.
- New code goes under `src/ww/` with tests under `tests/python/`, and passes `ruff` and `pytest` before it is committed.
- A change of behavior updates the design, this plan and the test plan in the same pull request.
- A decision that was answered for the owner may be overturned (design QUES-J). A task builds such a decision so that a different answer means a change in one place.
- A skill whose text changes gets a new `version:` line in the same commit; the commit hook that checks this, `.githooks/pre-commit`, runs only where someone turned it on (core-cli QUES-AC).

## Acceptance Criteria

- Every automated case of the test plan passes, and every field and by-hand case has been run and passes.
- A lead started in a feature's checkout, given only a first question, says where that feature stands and names its sessions of the last 10 days, and mentions no other feature (TST-T).
- A question that a real session waits on is answered from the terminal window, and the session goes on (TST-AK).
- A lead started in this checkout hands out the open tasks of this plan under their ids and nothing else, and a task the plan does not have is refused when the lead tries to create it (TST-Q, TST-AQ).
- A permission prompt shows its command in the window before it can be answered there (TST-AK).
- The Live page shows every running session under its project and checkout.
- `ruff check` and the full `pytest` run pass.

## Execution order

Every task on this page is done. The parts on asking other models and on the record of asked models have orders of their own. This section keeps the order that was planned. IMPL-A to IMPL-H and IMPL-J came first. The order of the other tasks follows the files they change, because tasks that change the same file are done one after the other (PRD-J). Among them IMPL-K comes first: it changes the brief, the hook and the commands that the others build on. IMPL-U, the two trials, changes no code under `src/` and can be done at once, beside IMPL-K; when a trial fails, the owner is asked before IMPL-S or IMPL-T is built. IMPL-L, IMPL-M and IMPL-T follow IMPL-K in that order; all three change the start command. IMPL-Q and IMPL-S can be done beside them once IMPL-K is finished: IMPL-Q then shares no file with any other task, and IMPL-S changes only the page's reader and card, which IMPL-K changes before it. IMPL-O and IMPL-P come after IMPL-T; they share no file and can be done beside each other. IMPL-P also waits for IMPL-S, whose reader it shows. IMPL-R follows both, because it changes the brief after IMPL-O and the `lead` commands after IMPL-P. IMPL-N changes the skill `worktree-lead` and follows IMPL-R, whose command the skill names. IMPL-I is the last of this round, because its script runs what the others built with real sessions. A field case named in a task's Verify line is run then, with that script. It does not hold the task open, but the task's automated cases must pass first. IMPL-V came after this round and follows IMPL-K, IMPL-L and IMPL-N, whose work it changes. IMPL-W follows IMPL-V, and IMPL-X follows IMPL-W.

## IMPL-A — Roster columns and importer

Status: done 2026-12-25 (PR #149)

Add the columns `team`, `agent_name` and `lead_session` to the `sessions` table, with a migration that leaves existing rows empty, and have the transcript importer fill them from the name and team recorded in each transcript (DSGN-G). Add the queries "members of a team" and "sessions of a checkout".

Depends on: none

Blocks: IMPL-B, IMPL-F, IMPL-G and IMPL-H

Verify: TST-E and TST-F pass.

## IMPL-B — The brief

Status: done 2026-12-25 (PR #149)

`ww lead brief`, with `--json`, `--days` and `--all`: projects from the catalog, checkouts from git, the active feature and its unfinished lines from each checkout, and sessions sorted by last activity (DSGN-B, DSGN-C).

Depends on: IMPL-A

Blocks: IMPL-D

Verify: TST-A, TST-B and TST-C pass.

## IMPL-C — Recent first in memory search

Status: done 2026-12-25 (PR #149)

`ww memory search` looks at the last 10 days, then 30, then everything, says which period it used, and lists results by session from newest to oldest; `--days` and `--all` skip the widening (DSGN-C).

Depends on: none

Blocks: IMPL-D

Verify: TST-D passes.

## IMPL-D — Tech-lead folder, setting and skill

Status: done 2026-12-25 (PR #149)

The setting `projects_root`, the creation of `<projects_root>/tech-lead` with its `CLAUDE.local.md` during install and upgrade and by `ww lead folder`, and the skill `tech-lead` with the rules for instructing a session (DSGN-D, DSGN-E).

Depends on: IMPL-B and IMPL-C

Blocks: none

Verify: TST-G passed when it was built; TST-N has been run by hand.

Changed later: the folder, the setting and `ww lead folder` are taken out again by IMPL-K (ARD-M). IMPL-V removed the skill as well (ARD-AF); how a lead instructs a session is now in the skill `worktree-lead`.

## IMPL-E — Start command and worktree-lead skill

Status: done 2026-12-25 (PR #149)

`ww lead start`, which starts Claude Code in a checkout with teammate mode `auto`, agent teams and the task tools switched on, and refuses outside tmux unless `--no-panes` is given; and the skill `worktree-lead` with the working rules and the handling of a lead that ended (DSGN-H, DSGN-I, DSGN-K).

Depends on: none

Blocks: IMPL-I and IMPL-J

Verify: TST-H passes.

## IMPL-F — Peers at session start

Status: done 2026-12-25 (PR #149)

The session-start hook tells a new session which other sessions run in its checkout (DSGN-J).

Depends on: IMPL-A

Blocks: none

Verify: TST-I passes.

## IMPL-G — Reopen command

Status: done 2026-12-25 (PR #149)

`ww lead reopen <session>` prints the command that resumes the session in a new pane of its checkout's tmux session, and runs nothing (DSGN-F).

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

Status: done 2026-12-26 (PR #171). All eight cases were run with real sessions and pass; the results are in the test plan

A script that starts a tmux server of its own in an ordinary temporary folder, makes a small checkout there with a feature and a plan of two tasks, starts a lead with the start command, and checks what real sessions do: panes, task files and instruction files; that the lead's tasks carry the plan's ids and that a task the plan does not have is refused when the lead, and when a teammate, is told to create one; that a teammate is shut down after its task; that the window answers a waiting session, a teammate's permission prompt included; and the steps after the lead was killed, with the untested points of design QUES-K. It also writes down the tokens each teammate used, from the analytics database. It stops and waits for the owner wherever a permission prompt or a folder-trust question appears, and removes everything it started (design, Testing Decisions and Further Notes).

Depends on: IMPL-E, IMPL-N and IMPL-P

Blocks: none

Files: a new script under `tests/field/`, and nothing under `src/`.

Verify: TST-O, TST-P, TST-Q, TST-S, TST-AI, TST-AJ, TST-AK and TST-AM have been run with it, and each has its result in the test plan.

## IMPL-J — A lead starts only in a ready checkout

Status: done 2026-12-25 (PR #155)

`ww lead start` checks its folder before it starts Claude Code: in a folder that only holds checkouts it lists them and asks which one, and it refuses a folder that is no checkout or a checkout without a feature, its feature context or its spec. The skill `worktree-lead` runs the same check first and hands out nothing when it fails (design DSGN-H, DSGN-I).

Depends on: IMPL-E

Blocks: IMPL-AO

Verify: TST-V passes.

## IMPL-K — One tech lead per project

Status: done 2026-12-25 (8284084, ec6c12a, 25b3c6e)

The brief covers one project: the one of the folder it is run in, or the one `--project` names; in a folder that belongs to no catalog project it prints the projects' names only (design DSGN-B). The session-start hook tells a session started in a catalog project's folder of checkouts that it is that project's tech lead and uses the skill `tech-lead`, before it looks for a feature named in that folder; a session in a checkout is not told (DSGN-D). The key `projects_root` of `~/.coworker/coworker.yaml`, the command `ww lead folder` and the step of install and upgrade that made the tech-lead folder are taken out; `dashboard.projects_root` stays. The skill `tech-lead` and its description speak of one project. The Live page puts a tech lead's card under its project, before the checkouts (DSGN-L).

Depends on: none

Blocks: IMPL-L, IMPL-Q, IMPL-S and IMPL-V

Files: `src/coworker/lead.py`, `src/coworker/cli_lead.py`, `src/coworker/cli.py` and `src/coworker/cli_self_install.py` (the folder step of install and upgrade), `src/coworker/facts.py`, `src/coworker/analytics/hooks/on-session-start.sh`, `src/coworker/dashboard/live.py` and `src/coworker/dashboard/static/app/pages-core.js` (the tech lead's card), `skills/tech-lead/SKILL.md`, and the tests `tests/python/test_lead_brief.py`, `tests/python/test_facts.py`, `tests/python/test_tech_lead_folder.py` and `tests/python/test_live_teams.py`. Also changed, because they served the old folder or show the card: `tests/python/conftest.py`, `pyproject.toml` and `tests/browser/test_pages.py`.

Verify: TST-W, TST-X, TST-Y and TST-AN pass; TST-A, TST-B and TST-C pass again; TST-T has been run by hand.

## IMPL-L — The printed start command

Status: done 2026-12-25 (49516d6)

`ww lead start --print --checkout <folder>`, run from another folder, prints the tmux step that makes or enters the tmux session named after the checkout's folder, and then the start command with panes, without asking whether the command itself runs inside tmux (design DSGN-H). The skill `tech-lead` tells the tech lead to print it when the owner wants work started, and never to start a session itself.

Depends on: IMPL-K

Blocks: IMPL-M and IMPL-V

Files: `src/coworker/lead.py`, `src/coworker/cli_lead.py`, `skills/tech-lead/SKILL.md`, `tests/python/test_lead_start.py`.

Verify: TST-Z passes, and TST-H and TST-V pass again.

## IMPL-M — The gate

Status: done 2026-12-25 (e005d009, 08c1f125)

`ww lead start`, with and without `--print`, reads the Open Questions table of the feature's design and stops with the id and the text of every question marked blocking; it stops as well when the table cannot be found or read. It also stops when the Live records show a lead that runs now in the same checkout, unless `--replace` is given (design DSGN-H).

Depends on: IMPL-L

Blocks: IMPL-T, IMPL-AO

Files: `src/coworker/lead.py`, `src/coworker/cli_lead.py`, `tests/python/test_lead_start.py`.

Verify: TST-AA passes.

## IMPL-N — The worktree lead's rules

Status: done 2026-12-26, commit `14cff385`

The skill `worktree-lead` gains the rules of design DSGN-I and the steps of DSGN-K. Tasks are the open tasks of the implementation plan under their ids, and the owner is asked before one is cut or added. Each task gets one new teammate, shut down by name after the lead has checked the task and the handoff is written; the skill also says what to do when it does not shut down. Failed work is the same task under `impl-k-2`. The lead sets the task's status in the plan and marks its ticket on the tracker. Handoffs are written with `ww handoff write`, a teammate's with its task's id. The gate is checked before any task is cut. A task that the hook of IMPL-T refuses is passed on to the owner with the hook's message, and is not renamed to get it through. A step a teammate notes for itself begins with its task's id, and a step of the lead's own with `lead:`. The lead sets a task's status in the plan to `in progress` when it hands the task out and again before a second teammate takes it. The skill also gains the four steps after a lead ended, with `ww lead tell`. The steps are written as the design has them. Four of their points are untested (design QUES-K): when a field case shows that one fails, the design and the skill are changed in the pull request that records the result.

Depends on: IMPL-R

Blocks: IMPL-I and IMPL-V

Files: `skills/worktree-lead/SKILL.md` and a new test file that reads the skill's text.

Verify: TST-AH passes; TST-Q, TST-AI, TST-AJ and TST-AM are run with the script of IMPL-I.

## IMPL-O — The handoff diary

Status: done 2026-12-26 (70a165f, 6ac41ed, bae31949, 7ee44190, 483c55c3)

`ww handoff write` takes a handoff's text and puts it into the diary `docs/state/handoff.md` of the checkout and onto the tracker, under a file lock, with one time line in both copies, with secrets removed and only to a private tracker. The handoffs walter-worker writes itself go to both too, and a write sends the diary's entries that never reached a tracker. `ww handoff show` and the brief read both places as one list: the newest handoff about the feature is shown, the date of the other place is named when the two differ, handoffs about single tasks are listed, and with one place empty or out of reach the other is used and named. Reading the handoffs adds to the diary those of the tracker that it lacks. The line about handoffs that the session-start hook gives, and the skill `tech-lead`, name the new command (design DSGN-M).

Depends on: IMPL-T

Blocks: IMPL-R

Files: `src/coworker/handoff.py`, `src/coworker/tracker.py`, `src/coworker/cli.py` (the `handoff` commands), `src/coworker/lead.py` (the brief), `src/coworker/analytics/hooks/on-session-start.sh`, `skills/tech-lead/SKILL.md`, `tests/python/test_handoff.py`, `tests/python/test_lead_brief.py`.

Verify: TST-AB and TST-AC pass.

## IMPL-P — The terminal window

Status: done 2026-12-26, commits `ddfb8697`, `0382d037`

`ww lead inbox`: a terminal program that lists the waiting sessions of the project, one tab each. It shows the question or the permission prompt that the page's reader finds on the session's pane, a permission prompt together with its command, and sends the owner's answer through the page's answer entry, which checks the pane before any key. A session outside tmux is shown with the remark that it is answered in its own terminal. The keys are those of the design's table; nothing is sent to a pane in copy mode or in a window with synchronized panes, an answer that allows something from now on needs its key twice, and a permission prompt whose command the reader marks as cut is shown without a way to answer. `--folder` names the folder whose project is shown, `--count` prints the number of waiting sessions, `--tmux` prints the two lines for the owner's tmux configuration, and `--all` covers every project (design DSGN-N). What the window shows and what it sends are computed apart from the drawing, so that they can be tested without a terminal.

Depends on: IMPL-T and IMPL-S

Blocks: IMPL-R and IMPL-I

Files: a new module under `src/coworker/` for the window, `src/coworker/cli_lead.py`, and a new test file under `tests/python/`. `src/coworker/dashboard/answers.py` and `src/coworker/dashboard/live.py` are called and not changed.

Verify: TST-AD, TST-AE and TST-AF pass; TST-AK is run with the script of IMPL-I; TST-AL has been done by hand.

## IMPL-Q — Peers told again

Status: done 2026-12-25 (e50d05b)

The hook that runs when the owner types a message to a session compares the sessions that run now in the checkout with the set this session was last told, adds the peers with who came and who left when the two differ, and stores the new set; it adds nothing when they are the same (design DSGN-J).

Depends on: IMPL-K

Blocks: none

Files: `src/coworker/facts.py`, `src/coworker/analytics/hooks/on-user-prompt.sh`, `tests/python/test_session_start_peers.py`.

Verify: TST-AG passes, and TST-I passes again.

## IMPL-R — Reaching an old teammate

Status: done 2026-12-26, commits `27868932`, `0da6bd21`, `9e246e2e`, `8147ba4f`, `bdb884ec`, `255dea27`, `e8c9f811`, `29f18662`

The brief's `--json` carries the pane id of each session that runs in tmux. `ww lead tell <session> "<text>"` types one line into that session's pane, by the pane's id, and presses Enter, only when the pane shows an empty prompt line; it sends nothing and says why when the pane shows a question or a permission prompt, or when the session has no pane. `ww lead reopen`, given a name that several sessions carry, takes the sessions of the checkout it is run in first (design DSGN-K, DSGN-F, DSGN-O).

Depends on: IMPL-O and IMPL-P

Blocks: IMPL-N

Files: `src/coworker/lead.py`, `src/coworker/cli_lead.py`, `tests/python/test_lead_brief.py`, `tests/python/test_lead_reopen.py`, and a new test file for `tell`. Also `src/coworker/dashboard/live.py` and `src/coworker/dashboard/answers.py` with their tests, for two gaps found on 2026-12-26 on this team's own panes: Claude Code's list of running sessions leaves out teammates in panes, so they were taken for ended and had no pane; and the rule above the prompt line of a teammate or a named session carries a label, so the line was not seen as empty.

Verify: TST-AO passes, and TST-J passes again.

## IMPL-S — The stronger reader of a permission prompt

Status: done 2026-12-26 (7f66fcb5, 578b8a43, 6edbaa2b)

The page's reader takes the text in the box of a permission prompt with the prompt and makes the mark from it too, so that a prompt with another command has another mark. It reads the pane's lines above the visible screen as well, and flags a prompt as not safe to answer in the three cases of design DSGN-N; no answer is taken for a flagged prompt, nor for a permission prompt that came without its command. The Live page's card shows the command to a browser on this machine; another machine gets neither the command nor the mark of a permission prompt. A new permission prompt under an open box takes no click for a moment. The command is kept nowhere (design DSGN-N; analytics-dashboard design DSGN-DF, DSGN-DG and DSGN-DI, changed by that feature's ARD-DM). The rules follow the screens that IMPL-U captured. The case TST-EW of the analytics-dashboard test plan, which says today that the command is left out, is changed in the same pull request.

Depends on: IMPL-K and IMPL-U

Blocks: IMPL-P

Files: `src/coworker/dashboard/answers.py`, `src/coworker/dashboard/live.py`, `src/coworker/dashboard/app.py` (the route that gives the Live page its states), `src/coworker/dashboard/static/app/pages-core.js` (the card), `tests/python/test_live_answers.py`, `tests/browser/test_pages.py`, and the analytics-dashboard test plan part on live answers.

Verify: TST-AP passes; the cases of the analytics-dashboard test plan that read a permission prompt pass again; TST-AK is run with the script of IMPL-I.

## IMPL-T — The hook that refuses a task

Status: done 2026-12-26 (99e2f222)

A script that Claude Code runs when a task is being created. It finds the checkout, the feature, its implementation plan in all its part files and its design from the folder it is given. It lets a task through when its title begins with the id of an open task of the plan (`impl-k`, `impl-k-2`, `impl-k: a step`; capitals ignored; open means not done and not dropped, in either spelling, or no status line) and the gate of IMPL-M is open, or when its title begins with `lead:`. Otherwise it refuses with a message that names the rule and what to do, and it refuses as well when the plan cannot be read or the script itself fails. It is built the way IMPL-U found the hook to work: the settings give it `"onFailure": "block"`, because without that a hook that crashes, runs out of time or cannot be started lets the task through (design QUES-N). The start command gives a lead the hook in the settings it passes, with and without `--print`; `--no-task-hook` leaves it out (design DSGN-H).

Depends on: IMPL-M and IMPL-U

Blocks: IMPL-O, IMPL-P, IMPL-Y and IMPL-AO

Files: `src/coworker/lead.py`, `src/coworker/cli_lead.py`, a new script under `src/coworker/analytics/hooks/`, `tests/python/test_lead_start.py`, and a new test file for the hook. The function of IMPL-M that reads the Open Questions table is called and not copied.

Verify: TST-AQ passes; TST-Q is run with the script of IMPL-I.

## IMPL-U — Two trials with a real session

Status: done 2026-12-25 (e601d9b, f0a5a93, 7561bf9)

Two things this plan rests on were never tried, and both are tried here before any code for them is written. For the hook (design QUES-N): one session started with the start command's settings and a trial hook that refuses every task shows whether a hook given that way runs, whether it runs when a teammate creates a task, what Claude Code passes to it, and whether the lead's tasks go through it. For the reader (design QUES-O): the screens of real permission prompts are captured from a pane with `tmux capture-pane`, for a command of several lines, one taller than the pane, a change to a file, a tool whose prompt has no box, and a command that holds border-like lines; with them, how far up the pane's earlier lines can be read. The answers are written into the design's Open Questions and the clauses that depend on them are corrected; when the hook cannot refuse a task, the owner is asked before IMPL-T goes on. The session that runs the trials does not answer a permission prompt for the owner: the owner presses the keys.

Depends on: none

Blocks: IMPL-S and IMPL-T

Files: new screens under `tests/python/fixtures/live_answers/`, a record under `docs/features/walter-worker-swarm/raw/research/`, and the design. Nothing under `src/`.

Verify: QUES-N and QUES-O have their answers in the design, each with the record it rests on.

## IMPL-V — One lead per feature

Status: done 2026-12-26 (PR #179)

The tech lead of a project is taken out (ARD-AF). `ww lead brief` covers the checkout it is run in and its one feature, stops in a folder that is no checkout, and has no `--project` (design DSGN-B). The session-start hook tells a session in a folder of checkouts that it leads no feature (DSGN-D). The skill `tech-lead` is removed; the skill `worktree-lead` says what a lead reads and how it instructs another session of its feature (DSGN-A, DSGN-E). The Live page shows no tech-lead mark (DSGN-L). It undoes the tech lead of IMPL-K and what IMPL-L says of the skill `tech-lead`.

Depends on: IMPL-K, IMPL-L and IMPL-N

Blocks: IMPL-W and IMPL-Y

Files: `src/coworker/lead.py`, `src/coworker/cli_lead.py`, `src/coworker/facts.py`, `src/coworker/analytics/hooks/on-session-start.sh`, `src/coworker/dashboard/live.py`, `src/coworker/dashboard/static/app/pages-core.js`, `src/coworker/tui/board.py`, `skills/`, and their tests.

Verify: TST-A, TST-B, TST-C, TST-W, TST-X, TST-AH and TST-AN pass; TST-T is done by hand.

## IMPL-W — Teammates in a tmux session of their own

Status: done 2026-12-26 (PR #186)

The start command gives the lead a hook that moves the pane of each new teammate into the tmux session `<project>-<folder>-swarm` (design DSGN-H, ARD-AG). The skill `worktree-lead` tells the owner how to see that session. The start command no longer prints the hint for a wider pane.

Depends on: IMPL-V

Blocks: IMPL-X

Files: `src/coworker/analytics/hooks/team_panes.py`, `src/coworker/lead.py`, `src/coworker/cli_lead.py`, `skills/worktree-lead/SKILL.md`, `tests/field/`, and their tests.

Verify: TST-H and TST-AS pass; the trial with real sessions in the notes of the test plan.

## IMPL-X — An even layout of the teammates' panes

Status: done 2026-12-27

The hook's script works out the layout itself in place of tmux's `tiled`, and sets a tmux hook on the team's window that runs it again when a pane has gone (design DSGN-H).

Depends on: IMPL-W

Blocks: nothing

Files: `src/coworker/analytics/hooks/team_panes.py` and `tests/python/test_team_panes.py`.

Verify: TST-AS and TST-AT pass.

## IMPL-Y — A lead watches a source

Status: done 2026-12-27 (6cc99c52). The field case TST-AW is run in part

The command `ww lead watch`, the skill `lead-watch`, a sentence in the skill `worktree-lead` that leads to it, and the task check that lets `issue-<number>` through (design DSGN-P, ARD-AH).

Depends on: IMPL-T and IMPL-V

Blocks: IMPL-Z and IMPL-AM

Files: `src/coworker/watch.py`, `src/coworker/cli_lead.py`, `src/coworker/analytics/hooks/task_gate.py`, `skills/lead-watch/SKILL.md`, `skills/worktree-lead/SKILL.md`, and their tests.

Verify: TST-AU, TST-AV and TST-AQ pass; TST-AW is run with a real lead.

## IMPL-Z — Replies on pull requests and closed issues

Status: done 2026-12-27 (6f655cc0)

`ww lead watch` also names a reply on a pull request of the lead and on a closed issue, and the skill `lead-watch` has the lead sign its pull requests and answer each reply where it was written (design DSGN-P).

Depends on: IMPL-Y

Blocks: IMPL-AA

Files: `src/ww/watch.py`, `skills/lead-watch/SKILL.md`, and their tests.

Verify: TST-AU and TST-AV pass.

## IMPL-AA — Tasks for Claude Code and Codex

Status: done 2026-12-28 (cicidi/walter-worker#252)

The command `ww task`, the sentence a new session is told, and the part of the skill `worktree-lead` on an agent outside the team (design DSGN-Q, ARD-AI).

Depends on: IMPL-Z

Blocks: nothing

Files: `src/ww/tasks.py`, `src/ww/cli_task.py`, `src/ww/analytics/hooks/on-session-start.sh`, `skills/worktree-lead/SKILL.md`, and their tests.

Verify: TST-AY and TST-AZ pass.

## IMPL-AM — The lead hands out every issue

Status: done 2026-12-28 (branch `feat/lead-watch-hands-out`)

The skill `lead-watch` has every piece done by a teammate and merges only in a command that tests every check; the skill `worktree-lead` no longer says the opposite (design DSGN-P, ARD-AW).

Depends on: IMPL-Y

Blocks: nothing

Files: `skills/lead-watch/SKILL.md`, `skills/worktree-lead/SKILL.md`, `tests/python/test_lead_watch_skill.py`.

Verify: TST-AV passes.

## IMPL-AO — A missing spec is a hint

Status: done 2026-12-28 (branch `fix/lead-start-spec-hint`)

`ww lead start` names the documents the spec lacks and starts all the same; the gate and the hook let a feature without a design or a plan through; the skill `worktree-lead` says how a lead works without a plan (design DSGN-H, DSGN-I, ARD-AY). It changes what IMPL-J built.

Depends on: IMPL-J, IMPL-M, IMPL-T

Blocks: nothing

Files: `src/ww/lead.py`, `src/ww/cli_lead.py`, `src/ww/analytics/hooks/task_gate.py`, `skills/worktree-lead/SKILL.md`, `tests/python/test_lead_start.py`, `tests/python/test_task_gate.py`.

Verify: TST-V and TST-AQ pass.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | IMPL-A to IMPL-I |
| 0.2 | 2026-12-25 | IMPL-A to IMPL-H built; IMPL-I open |
| 0.3 | 2026-12-25 | After the spec review: what each command changes, ARD-K as a proposal, TST-T |
| 0.4 | 2026-12-25 | IMPL-J: a lead starts only in a ready checkout |
| 0.5 | 2026-12-25 | After the owner's interview (ARD-T): IMPL-K to IMPL-Q added; IMPL-I covers the new field cases; IMPL-D's folder is taken out by IMPL-K |
| 0.6 | 2026-12-25 | After the spec review (ARD-AB): the order follows the files each task changes; IMPL-R added; IMPL-K, IMPL-M, IMPL-N, IMPL-O and IMPL-P say what the review added; IMPL-J names its pull request |
| 0.7 | 2026-12-25 | The owner's two answers after the review: IMPL-S (the stronger reader of a permission prompt, ARD-AC) and IMPL-T (the hook that refuses a task, ARD-AD); IMPL-T comes after IMPL-M and before IMPL-O and IMPL-P, and IMPL-P also waits for IMPL-S |
| 0.8 | 2026-12-25 | After the review of those two answers: IMPL-U, the two trials, comes first and blocks IMPL-S and IMPL-T; IMPL-S and IMPL-T say what the review added; a field case does not hold a task open |
| 0.9 | 2026-12-25 | IMPL-U done: both trials answered; IMPL-T gives the hook `onFailure` |
| 1.0 | 2026-12-25 | The path of the raw folder follows the move (ARD-AE) |
| 1.1 | 2026-12-26 | IMPL-V: one lead per feature (ARD-AF) |
| 1.2 | 2026-12-26 | IMPL-W: teammates in a tmux session of their own (ARD-AG) |
| 1.3 | 2026-12-26 | IMPL-V names IMPL-W as the task it blocks |
| 1.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 1.3.2 | 2026-12-27 | The introduction and the execution order say that every task is done, and name IMPL-V and IMPL-W. IMPL-K, IMPL-L and IMPL-N name IMPL-V as a task they block, as IMPL-V depends on them. IMPL-D: the skill `tech-lead` was removed by IMPL-V. Global Constraints: QUES-N is answered |
| 1.4.0 | 2026-12-27 | IMPL-X: an even layout of the teammates' panes |
| 1.5.0 | 2026-12-27 | IMPL-Y: a lead watches a source (ARD-AH) |
| 1.5.1 | 2026-12-27 | IMPL-Y: TST-AW is run in part |
| 1.6.0 | 2026-12-27 | Global Constraints: `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 1.7.0 | 2026-12-27 | IMPL-Z added and done |
| 1.8.0 | 2026-12-28 | IMPL-AA added and done |
| 1.9.0 | 2026-12-28 | The part on asking other models, IMPL-AB to IMPL-AL |
| 1.10.0 | 2026-12-28 | IMPL-AM added and done |
| 1.11.0 | 2026-12-28 | IMPL-AN in the part on asking other models |
| 1.11.1 | 2026-12-28 | IMPL-AN is the last task of that part and has a pull request of its own |
| 1.12.0 | 2026-12-28 | IMPL-AO added and done |
| 1.12.1 | 2026-12-28 | The part on asking other models is built, except IMPL-AN and one trial of IMPL-AK |
| 1.13.0 | 2026-12-28 | The part on the record of asked models, IMPL-AP to IMPL-AV |
| 1.14.0 | 2026-12-28 | The part on a team of models, IMPL-AW to IMPL-BB |
