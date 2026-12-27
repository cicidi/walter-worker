---
feature: web-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-13
---

# Web Dashboard — Implementation Plan, part 02 (live sessions)

This document holds the tasks for the [board](../design/web-dashboard-design-live-board.md). The tasks for the cards are in [part 03](web-dashboard-impl-plan-03-live-cards.md), and those for answers in [part 04](web-dashboard-impl-plan-04-live-answers.md).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

Each task has a status line in the form DSGN-CL gives. This plan is the first to use it. A task named under Depends on or Blocks, or in the order below, can stand in the plan of the [site](web-dashboard-impl-plan.md), of [session-history](web-dashboard-impl-plan-05-session-history.md) or of [usage-graphs](web-dashboard-impl-plan-07-usage-graphs.md).

## Global Constraints

- A hook never fails and never prints anything into a session.
- No request of the dashboard acts on a session.
- A value that was not recorded is shown as missing, never as zero.
- The command a tool runs and the text given to a subagent are never shown on the board.
- Spec documents are only read. The dashboard never writes one.
- A change of a page comes with its browser test and with the change of the test plan (PRD-CT).

## Acceptance Criteria

The part is done when every task is marked done, every test of the [test plan part](../test-plan/web-dashboard-test-plan-live-sessions.md) has passed, and the owner can see this feature's own progress on the row of the session that builds it.

## Execution order

IMPL-CA to IMPL-CI are built, in this order, because IMPL-CH and IMPL-CI show what IMPL-CG reads. IMPL-CL and IMPL-CM do not depend on them. IMPL-CN and IMPL-CO follow the review of 2026-12-13. IMPL-CP changes the look of the row, IMPL-CQ opens its files, and IMPL-CR draws the left column as a tree. IMPL-CJ is in another repository and can proceed in parallel.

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

Status: done 2026-12-26 (the-super-lab PR #57: its IMPL-AQ, where the finished task is IMPL-BE)

## IMPL-CK — See this feature's own progress

Build this feature's pages, deploy, and look at the row of the session that did the work (the acceptance criterion above).

Depends on: IMPL-CG, IMPL-CH, IMPL-CI, IMPL-CL, IMPL-CM. Blocks: IMPL-CN.

Verify: on the deployed dashboard, the row names `analytics-dashboard`, its link opens these pages, and its counts equal a count by hand.

Status: done 2026-12-13 (PR #82, deployed at `ac18924`)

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

## IMPL-DB — The figures of the status line

Store what the status line shows, show it on the Live page, work out the context share with its window, and store its cost in the database (DSGN-CX).

Depends on: IMPL-CG. Blocks: nothing.

Verify: the tests of TST-EC pass, and the owner's script prints the same with and without the added line.

Status: done 2026-12-14 (240c8fa)

## IMPL-DD — Only CLAUDE.local.md

Count and show only that rule file (DSGN-CI).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-CK, TST-DM, and TST-DP pass.

Status: done 2026-12-14 (240c8fa)

## IMPL-EF — A program in the background does not hide a question

Read from Claude Code's own file whether a turn runs or only a program it started, and let the question or the last step of the reply decide the state then (DSGN-CC).

Depends on: IMPL-CF. Blocks: nothing.

Verify: the tests of TST-HE pass.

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
| 0.19 | 2026-12-26 | Moved from part 03 of the analytics-dashboard implementation plan (ARD-DO); the tasks of the site, of the summary and of the usage pages went to their own plans |
| 0.20 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.21 | 2026-12-26 | IMPL-DE of this part is IMPL-EF, and TST-EE is TST-HE: the numbers were taken twice |
| 0.21.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.21.2 | 2026-12-27 | The part numbers of live cards (03) and live answers (04) match their files |
| 0.22.0 | 2026-12-27 | IMPL-CJ is done: the standard and the four skills have the two marks |
