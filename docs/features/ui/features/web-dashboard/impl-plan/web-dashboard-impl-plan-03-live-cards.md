---
feature: web-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Web Dashboard — Implementation Plan, part 03 (live cards)

This is a part of the [implementation plan](web-dashboard-impl-plan-02-live-sessions.md). It holds the tasks for the [design part on cards](../design/web-dashboard-design-live-cards.md). Tracker ticket 74 in `cicidi/agent-job-tracker` follows them. IMPL-DI, the way back on spec pages, is in the plan of the [site](web-dashboard-impl-plan.md).

## Global Constraints

- The constraints of the entry plan hold: no request of the dashboard acts on a session, and a value that was not recorded is shown as missing, never as zero.
- Every movement stops for a user who asked for reduced motion.
- The card's text keeps the contrast the existing browser test measures.
- A change of the card comes with its browser test and with the change of the [test plan part](../test-plan/web-dashboard-test-plan-live-cards.md) in the same pull request.

## Acceptance Criteria

The part is done when every task is marked done and every case of the test plan part has passed. The last of them, TST-EP, is tried by hand with Playwright on the owner's dashboard at port 8099, with screenshots and a browser console without errors.

## Execution order

IMPL-DE is built. IMPL-DF fixes a fault the owner saw and goes first. IMPL-DG and IMPL-DH change the same card. IMPL-DH waits for both: it moves the items of the status block that IMPL-DF makes wrap, and it folds the boxes that IMPL-DG draws.

## IMPL-DE — Glide, order, and the status block

**状态：** 已完成 2026-12-15（PR #124）

The cards glide to a new place (DSGN-DA) and are ordered by name (DSGN-CZ). Each card ends with a status block of the items of DSGN-DB, in an earlier order, with project, feature, tmux place, and start on the first line and tool calls outside the block. The status line hook keeps the two times, and the live sessions endpoint gives each session's folder and branch.

**依赖：** 无

**挡住：** IMPL-DF, IMPL-DG

**完成标准：** TST-EE, TST-EF, TST-EH, and TST-EI pass.

## IMPL-DF — Long values stay inside the card, and times count every run

**状态：** 已完成 2026-12-15（PR #125）

An item of the status block may wrap and break inside a word, so that no folder path, branch, or name reaches past the card (DSGN-DB). The status line hook adds the elapsed time and the model time of earlier runs, as it does for the cost (ARD-CX). Add the unit test of the branch reader that IMPL-DE left out.

**依赖：** IMPL-DE

**挡住：** IMPL-DH

**完成标准：** TST-EJ, TST-EK, and TST-EQ pass.

## IMPL-DG — The two sunken boxes

**状态：** 已完成 2026-12-15（PR #125）

The prompt and the reply each get a box with its own background and an inner shadow (DSGN-DC).

**依赖：** IMPL-DE

**挡住：** IMPL-DH

**完成标准：** TST-EL passes.

## IMPL-DH — The folded card and the open card

**状态：** 已完成 2026-12-26（PR #125；主人看过滑动和延时，认可）

The status block takes the order of DSGN-DB, with the tool calls on its first line, and the tmux place moves to the name line. The card folds and opens as DSGN-DD says: the name becomes a disclosure button, a resting pointer opens it after 200 milliseconds and leaving folds it after 300, a tap opens and folds it on a touch screen, Escape folds it, and an open card is not moved by a redraw.

The folded card hides the files of a card, so these existing browser tests open the card before they look at the files: `test_each_file_is_a_tile_of_its_own_look`, `test_each_tile_opens_the_file_on_the_disk`, `test_the_bar_has_a_stretch_for_each_state`, `test_what_has_no_mark_is_not_shown_as_undone`, `test_a_running_session_shows_its_figures_and_its_feature`, and `test_a_row_shows_what_the_status_line_shows`. The cases of the [live sessions test plan](../test-plan/web-dashboard-test-plan-live-sessions.md) that run them go back to `not run` in the same pull request and are run again.

**依赖：** IMPL-DF, IMPL-DG

**挡住：** 无

**完成标准：** TST-EM, TST-EN, TST-EO, and TST-ER pass, the changed tests above pass, TST-EG and TST-EP pass by hand on port 8099, and the change is deployed there.

## IMPL-DJ — The tmux label

**状态：** 已完成 2026-12-26（PR #144）

The card shows the tmux session's name as a label whose background color is worked out from the name (DSGN-DB, ARD-CZ); the window and screen follow as plain text. The tests that read "tmux main" read the label instead.

**依赖：** 无

**挡住：** 无

**完成标准：** TST-EU passes, and the contrast test `test_the_row_of_a_session_can_be_read_on_its_ground` still passes.

## IMPL-DK — The file panel

**状态：** 已完成 2026-12-26（PR #144）

A plain click on a tile opens its file in the side panel of DSGN-CR, in a frame that may run nothing; the server leaves the bar of DSGN-CA out of a file page that is requested for the panel. The tests that waited for a new window look in the panel.

**依赖：** IMPL-DI

**挡住：** 无

**完成标准：** TST-EV passes, and on port 8099 the panel opens and closes on real cards with no error in the console.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-15 | Created with IMPL-DE to IMPL-DH, with the owner's answers to the spec review (ARD-CX) |
| 0.2 | 2026-12-15 | IMPL-DI: the way back on spec pages (ARD-CY) |
| 0.3 | 2026-12-15 | IMPL-DJ, the tmux label (ARD-CZ), and IMPL-DK, the file panel (ARD-DA) |
| 0.4 | 2026-12-25 | IMPL-DI: the list is made by `src/coworker/dashboard/link_specs.py`, moved in walter-worker PR #144 |
| 0.5 | 2026-12-26 | Moved from part 04 of the analytics-dashboard implementation plan (ARD-DO); IMPL-DI is in the plan of the site |
| 0.6 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.7 | 2026-12-26 | IMPL-DH, IMPL-DJ and IMPL-DK are done |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
