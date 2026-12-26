---
feature: analytics-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-13
---

# Analytics Dashboard — Implementation Plan, part 03 (live sessions)

This is a part of the [implementation plan](analytics-dashboard-impl-plan.md). It holds the tasks for the [live sessions design](../design/analytics-dashboard-design-live-sessions.md).

**Identifiers in this part start at `CA`.** The entry file uses one-letter identifiers, and the parts written for tracker ticket 30 use the block that starts at `BA`. An identifier with one letter, such as IMPL-D, refers to the entry file.

Each task has a status line in the form DSGN-CL gives. This plan is the first to use it.

## Global Constraints

- A hook never fails and never prints anything into a session.
- No request of the dashboard acts on a session.
- A value that was not recorded is shown as missing, never as zero.
- The command a tool runs and the text given to a subagent are never shown on the board.
- Spec documents are only read. The dashboard never writes one.
- A change of a page comes with its browser test and with the change of the test plan (PRD-CT).

## Acceptance Criteria

The part is done when every task is marked done, every test of the [test plan part](../test-plan/analytics-dashboard-test-plan-live-sessions.md) has passed, and the owner can see this feature's own progress on the row of the session that builds it.

## Execution order

IMPL-CA to IMPL-CI are built, in this order, because IMPL-CH and IMPL-CI show what IMPL-CG reads. IMPL-CL and IMPL-CM do not depend on them. IMPL-CN and IMPL-CO follow the review of 2026-12-13. IMPL-CP changes the look of the row, IMPL-CQ opens its files, and IMPL-CR draws the left column as a tree. IMPL-CJ is in another repository and can proceed in parallel.

## IMPL-CA — The home page and the way back

The page at `/`, the dashboard at `/dashboard/`, the links the server adds to spec pages (DSGN-CA).

Depends on: nothing. Blocks: IMPL-CI.

Verify: `tests/python/test_web_site.py` passes.

Status: done 2026-12-12 (PR #75)

## IMPL-CB — Live states from hooks and the running list

Record each session's state in a file, compare it with Claude Code's list of running sessions, and show the sessions grouped by project (DSGN-CB, DSGN-CE).

Depends on: nothing. Blocks: IMPL-CC, IMPL-CD, IMPL-CG, IMPL-CV.

Verify: `tests/python/test_dashboard_v2.py` `test_the_running_list_gives_the_state_and_the_sessions_no_hook_recorded` and `test_a_session_that_left_the_running_list_is_closed` pass.

Status: done 2026-12-12 (PR #74)

## IMPL-CC — The tmux window of each session

The window and pane of the process, on the board and in the table (DSGN-CB).

Depends on: IMPL-CB. Blocks: nothing.

Verify: `tests/python/test_dashboard_v2.py` `test_a_running_session_says_which_tmux_pane_it_is_in` passes.

Status: done 2026-12-12 (PR #78)

## IMPL-CD — Questions, prompts, and the 48-hour rule

The question a reply ends with, the user's last prompt, and the limit of ARD-CA (DSGN-CB, DSGN-CC, DSGN-CF).

Depends on: IMPL-CB. Blocks: IMPL-CE, IMPL-CF.

Verify: `tests/python/test_dashboard_v2.py` `test_a_session_silent_for_two_days_is_taken_as_closed` and `tests/analytics/test_hooks.py` `test_the_question_is_recorded_at_stop_and_dropped_when_the_user_answers` pass.

Status: done 2026-12-13 (PR #79)

## IMPL-CE — Both sides' last words, without answer buttons

Claude's and the user's last words in two colors, answers shown with their question, and the removal of the buttons of PR #80 (DSGN-CF, ARD-CB).

Depends on: IMPL-CD. Blocks: nothing.

Verify: `tests/analytics/test_hooks.py` `test_a_choice_dialog_records_its_question_and_answers` and `tests/python/test_dashboard_v2.py` `test_the_sessions_page_watches_the_live_states` pass.

Status: done 2026-12-13 (PR #81)

## IMPL-CF — Ready, the view by state, and the context share

The ready state, the four columns, and how full the context is (DSGN-CC, DSGN-CD, DSGN-CE, DSGN-CG).

Depends on: IMPL-CD. Blocks: nothing.

Verify: `tests/analytics/test_hooks.py` `test_a_reply_that_finishes_the_work_says_what_it_is_ready_for`, `tests/python/test_dashboard_v2.py` `test_a_session_whose_work_is_finished_is_ready` and `test_the_context_of_a_session_is_read_from_the_end_of_its_transcript` pass.

Status: done 2026-12-13 (PR #81)

## IMPL-CG — Read a session's feature, rule files, and spec counts

Find the spec folder a session works on, count its documents, and count the lines of the rule files (DSGN-CH, DSGN-CI, DSGN-CJ).

Depends on: IMPL-CB. Blocks: IMPL-CH, IMPL-CI, IMPL-CK, IMPL-CW, IMPL-DB.

Verify: `tests/python/test_spec_progress.py` passes, and the counts for this feature equal a count by hand.

Status: done 2026-12-13 (PR #82)

## IMPL-CH — Show the feature and its progress on the board

The feature's name, stage, and counts on each row, in both views (DSGN-CE, DSGN-CJ, DSGN-CM).

Depends on: IMPL-CG. Blocks: IMPL-CK, IMPL-CW.

Verify: the page is opened in a browser in both views, and the row of a session that edits a spec shows the counts the server gives.

Status: done 2026-12-13 (PR #82)

## IMPL-CI — Serve the spec pages of a session's checkout

The address `/checkouts/<name>/`, the links on the row, and the note that pages are out of date (DSGN-CK).

Depends on: IMPL-CA, IMPL-CG. Blocks: IMPL-CK.

Verify: `tests/python/test_spec_progress.py` `test_a_checkout_named_by_the_board_has_its_pages` passes, and an address outside the folder of pages is refused.

Status: done 2026-12-13 (PR #82)

## IMPL-CJ — The two marks in the spec standard and the skills

In the repository `the-super-lab`: the document standard names the status line and the Result column, and spec-write, implement, auto-tdd, and spec-publish write them (DSGN-CL).

Depends on: nothing. Blocks: nothing.

Verify: the repository's own spec and skill checks pass, and a task finished with the implement skill is marked done in its plan.

Status: in progress

## IMPL-CL — The look and the left column

The colors, the panels, the groups of the left column, and the split of the Sessions page into Live and Session history (DSGN-CN).

Depends on: nothing. Blocks: IMPL-CK.

Verify: every page is opened in a browser without an error in its console, and `tests/python/test_dashboard_v2.py` `test_the_navigation_groups_the_pages` passes.

Status: done 2026-12-13 (PR #82)

## IMPL-CM — Skills first, and every use of a skill counted

The order of the Tools and skills page, the count of typed skills, and the space between a figure and the column after it (DSGN-CO).

Depends on: nothing. Blocks: IMPL-CK.

Verify: `tests/python/test_dashboard_v2.py` `test_a_skill_counts_when_it_is_typed_and_once_when_resumed` passes, and the counts of the skills typed most equal a count in the transcripts.

Status: done 2026-12-13 (PR #82); the skills never used, the average time, and the folders of the Files page done 2026-12-14

## IMPL-CK — See this feature's own progress

Build this feature's pages, deploy, and look at the row of the session that did the work (the acceptance criterion above).

Depends on: IMPL-CG, IMPL-CH, IMPL-CI, IMPL-CL, IMPL-CM. Blocks: IMPL-CN.

Verify: on the deployed dashboard, the row names `analytics-dashboard`, its link opens these pages, and its counts equal a count by hand.

Status: done 2026-12-13 (PR #82, deployed at `ac18924`)

## IMPL-CN — A browser test for every function of the pages

Start the dashboard on known data, use each page in Chromium, and compare what it shows with figures counted by hand. Run the tests in CI in a job of their own (DSGN-CP).

Depends on: IMPL-CK. Blocks: IMPL-CO.

Verify: `tests/browser` passes, and it fails when one of these is done to the code: a count raised by one, the polling taken out, an address of the interface misspelled, the space between two columns removed.

Status: done 2026-12-13 (PR #83)

## IMPL-CO — What the review and the browser tests of 2026-12-13 found in the code

Give spec pages an origin of their own (DSGN-CK), show unmarked tasks as unmarked and not as undone, read the marks in all forms the spec standard allows (DSGN-CJ), leave the question part of web addresses out (DSGN-CF), tell questions about code from questions about the last step (DSGN-CD), keep a hook's newer event (DSGN-CB), and raise the contrast of the spec panel (DSGN-CN). The browser tests showed that every page was loaded and drawn twice, because its main script stood under two addresses; it now has one.

Depends on: IMPL-CN. Blocks: IMPL-CP, IMPL-CS.

Verify: the tests of TST-CT, TST-DA, TST-DC, TST-DD, and TST-DK pass.

Status: done 2026-12-13 (PR #83)

## IMPL-CP — Tiles for the files and bars for the progress

Draw each file of a row as a tile with the color and the sign of its kind, show a missing file and an outdated page by the tile's edge, put the rule files first and the progress last, split each bar by state, and say the tmux place in words (DSGN-CQ, DSGN-CE).

Depends on: IMPL-CO. Blocks: IMPL-CQ.

Verify: the tests of TST-CZ, TST-DA, TST-DD, and TST-DM to TST-DO pass, and both views are looked at with real sessions.

Status: done 2026-12-14 (PR #84)

## IMPL-CQ — The tiles open the files on the disk

Add the address `/local/<name>/`, which shows a rule file or a Markdown file below `docs` as a page, and link every tile to it (DSGN-CR).

Depends on: IMPL-CP. Blocks: IMPL-CR, IMPL-CT, IMPL-CU, IMPL-CX, IMPL-CY, IMPL-CZ, IMPL-DD.

Verify: the tests of TST-CZ, TST-DP, and TST-DQ pass, and the files of real sessions are opened from the board.

Status: done 2026-12-14 (PR #85)

## IMPL-CR — The left column as a tree

Draw the groups as folders with a band and the pages below them on a line, smaller and moved in (DSGN-CN).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-CT and TST-DR pass, and the column is looked at in a wide and a narrow window.

Status: done 2026-12-14 (PR #87)

## IMPL-CV — A compaction is named

After a compaction the row says so, in place of an empty context share (DSGN-CG).

Depends on: IMPL-CB. Blocks: IMPL-DC.

Verify: the tests of TST-CI pass.

Status: done 2026-12-14 (55b97ad)

## IMPL-CS — A reply is read by sentence, and a statement can wait

Show a session as waiting when its reply says, without a question mark, that the work goes on only after the user's word. Read the last step only from the sentences that ask (DSGN-CC, DSGN-CD). The code is `src/coworker/analytics/hooks/question.py`; a machine gets it with the walter-worker upgrade, which installs the hooks.

Depends on: IMPL-CO. Blocks: nothing.

Verify: the tests of TST-CD and TST-DS pass.

Status: done 2026-12-14 (6f8c6c8)

## IMPL-CW — The board names the work

Name a session's feature by its last change, show a `spec` document, and leave the Markdown marks out of a reply (DSGN-CF, DSGN-CH, DSGN-CJ, DSGN-CQ).

Depends on: IMPL-CG, IMPL-CH. Blocks: nothing.

Verify: the tests of TST-DW pass, and on the real data a session is shown with the feature it changed last.

Status: done 2026-12-14 (ab7d8b9)

## IMPL-CT — One project per repository

Name a session's project by its repository also when it runs in `<repo>-worktrees`, rename the sessions and files recorded under that folder's name, and keep each checkout's folder in the file tree (DSGN-CE).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-DT pass, and no project on the pages of the real data ends in `-worktrees`.

Status: done 2026-12-14 (43e1801)

## IMPL-CU — Sessions of scripts stand apart

Tell the sessions a script ran and the trials in a temporary folder from the user's, and leave them out of the board, the Session history, and every figure under the filters until asked for (DSGN-CS).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-DU pass.

Status: done 2026-12-14 (45ac979)

## IMPL-CX — The Memory page judges what is true now

Count the sessions whose lessons never got through instead of the failed attempts, and read the notes a new session is given from where the hook reads them (DSGN-CT).

Depends on: IMPL-CQ. Blocks: IMPL-DA.

Verify: the tests of TST-DX pass.

Status: done 2026-12-14 (81c90e8)

## IMPL-CY — The Evolution page counts real use

Read the uses of agent-written skills from the sessions, count only undecided drafts, say which skills are not installed, and give the bars their colors back (DSGN-CU).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-DY pass.

Status: done 2026-12-14 (899906a)

## IMPL-CZ — The knowledge graph turns

Draw the graph in space, color it by kind, name its main points, write names as text, and test the functions that had no browser test (DSGN-CV, ARD-CH).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-DZ and TST-EA pass.

Status: done 2026-12-14 (9dd12ad)

## IMPL-DA — Whether asking memory helps

Tell lookups from mentions, keep their answers on import, count what was found, what was enough, and what is missing, compare turns, and show the time of each prompt (DSGN-CW).

Depends on: IMPL-CX. Blocks: nothing.

Verify: the tests of TST-EB pass. `coworker analytics repair` fills in the answers of earlier lookups whose transcript is still there.

Status: done 2026-12-14 (f2d8456)

## IMPL-DB — The figures of the status line

Store what the status line shows, show it on the Live page, work out the context share with its window, and take its cost into the database (DSGN-CX).

Depends on: IMPL-CG. Blocks: nothing.

Verify: the tests of TST-EC pass, and the owner's script prints the same with and without the added line.

Status: done 2026-12-14 (240c8fa)

## IMPL-DC — Summaries by themselves, and offers that can be accepted

Write the summary at the end of a session and for killed ones, and put an accepted offer with the proposed skills (DSGN-CY, DSGN-L).

Depends on: IMPL-CV. Blocks: nothing.

Verify: the tests of TST-ED pass, and those of TST-M in the entry file.

Status: done 2026-12-14 (240c8fa)

## IMPL-DD — Only CLAUDE.local.md

Count and show only that rule file (DSGN-CI).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-CK, TST-DM, and TST-DP pass.

Status: done 2026-12-14 (240c8fa)

## IMPL-DE — A program in the background does not hide a question

Read from Claude Code's own file whether a turn runs or only a program it started, and let the question or the last step of the reply decide the state then (DSGN-CC).

Depends on: IMPL-CF. Blocks: nothing.

Verify: the tests of TST-EE pass.

Status: done 2026-12-14

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-13 | Created with IMPL-CA to IMPL-CM; IMPL-CA to IMPL-CF record finished work |
| 0.2 | 2026-12-13 | IMPL-CK done; IMPL-CN and IMPL-CO added (ARD-CH, ARD-CI) |
| 0.3 | 2026-12-14 | IMPL-CP added (ARD-CJ) |
| 0.4 | 2026-12-14 | IMPL-CQ added (ARD-CK) |
| 0.5 | 2026-12-14 | IMPL-CR added (ARD-CL) |
| 0.6 | 2026-12-14 | IMPL-CV added |
| 0.7 | 2026-12-14 | IMPL-CS added |
| 0.8 | 2026-12-14 | IMPL-CW added |
| 0.9 | 2026-12-14 | IMPL-CT added |
| 0.10 | 2026-12-14 | IMPL-CU added |
| 0.11 | 2026-12-14 | IMPL-CU: the figures too |
| 0.12 | 2026-12-14 | IMPL-CX added |
| 0.13 | 2026-12-14 | IMPL-CM: the later parts of DSGN-CO |
| 0.14 | 2026-12-14 | IMPL-CY added |
| 0.15 | 2026-12-14 | IMPL-CZ added |
| 0.16 | 2026-12-14 | IMPL-DA added |
| 0.17 | 2026-12-14 | IMPL-DB, IMPL-DC, and IMPL-DD added |
| 0.18 | 2026-12-14 | IMPL-DE added |
