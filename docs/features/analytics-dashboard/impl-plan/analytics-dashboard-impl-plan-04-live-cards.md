---
feature: analytics-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Analytics Dashboard — Implementation Plan, part 04 (live cards)

This is a part of the [implementation plan](analytics-dashboard-impl-plan.md). It holds the tasks for the [design part on live cards](../design/analytics-dashboard-design-live-cards.md). Tracker ticket 74 in `cicidi/agent-job-tracker` follows them.

**Identifiers go on from part 03,** which ends at IMPL-DD.

## Global Constraints

- The constraints of part 03 hold: no request of the dashboard acts on a session, and a value that was not recorded is shown as missing, never as zero.
- Every movement stops for a user who asked for reduced motion.
- The card's text keeps the contrast the existing browser test measures.
- A change of the card comes with its browser test and with the change of the [test plan part](../test-plan/analytics-dashboard-test-plan-live-cards.md) in the same pull request.

## Acceptance Criteria

The part is done when every task is marked done and every case of the test plan part has passed. The last of them, TST-EP, is tried by hand with Playwright on the owner's dashboard at port 8099, with screenshots and a browser console without errors.

## Execution order

IMPL-DE is built. IMPL-DF fixes a fault the owner saw and goes first. IMPL-DG and IMPL-DH change the same card. IMPL-DH waits for both: it moves the items of the status block that IMPL-DF makes wrap, and it folds the boxes that IMPL-DG draws.

## IMPL-DE — Glide, order, and the status block

**状态：** 已完成 2026-12-15（PR #124）

The cards glide to a new place (DSGN-DA) and are ordered by name (DSGN-CZ). Each card ends with a status block of the items of DSGN-DB, in an earlier order: project, feature, tmux place, and start on the first line, and tool calls outside the block. The status line hook keeps the two times, and the live sessions endpoint gives each session's folder and branch.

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

The prompt and the reply each get a box with its own ground and an inner shadow (DSGN-DC).

**依赖：** IMPL-DE

**挡住：** IMPL-DH

**完成标准：** TST-EL passes.

## IMPL-DH — The folded card and the open card

**状态：** 进行中：PR #125 已合并并部署到 8099；2026-12-15 在 11 张真实卡片上试过 TST-EP 的规则、顺序、边缘和控制台，都对；只剩主人判断 TST-EG 和两个延时的手感

The status block takes the order of DSGN-DB, with the tool calls on its first line, and the tmux place moves to the name line. The card folds and opens as DSGN-DD says: the name becomes a disclosure button, a resting pointer opens it after 200 milliseconds and leaving folds it after 300, a tap opens and folds it on a touch screen, Escape folds it, and an open card is not moved by a redraw.

The folded card hides the files of a card, so these existing browser tests open the card before they look at the files: `test_each_file_is_a_tile_of_its_own_look`, `test_each_tile_opens_the_file_on_the_disk`, `test_the_bar_has_a_stretch_for_each_state`, `test_what_has_no_mark_is_not_shown_as_undone`, `test_a_running_session_shows_its_figures_and_its_feature`, and `test_a_row_shows_what_the_status_line_shows`. The cases of the [live sessions test plan](../test-plan/analytics-dashboard-test-plan-live-sessions.md) that run them go back to `not run` in the same pull request and are run again.

**依赖：** IMPL-DF, IMPL-DG

**挡住：** 无

**完成标准：** TST-EM, TST-EN, TST-EO, and TST-ER pass, the changed tests above pass, TST-EG and TST-EP pass by hand on port 8099, and the change is deployed there.

## IMPL-DI — The way back on spec pages

**状态：** 进行中（tracker #75）

The server puts a thin bar at the top of every page it serves from a project's spec pages, a checkout's pages, and a file of a tile (DSGN-CA, DSGN-CR), in place of the links in the lower right corner. It makes the list at `/specs/` each time the list is asked for, with `src/coworker/dashboard/link_specs.py` (in `web/` until walter-worker PR #144), so a project that got pages, moved, or went away shows as it is now.

**依赖：** 无

**挡住：** IMPL-DK

**完成标准：** TST-ES and TST-ET pass, TST-CA still passes, and on port 8099 every kind of spec page has the bar and the list shows every project.

## IMPL-DJ — The tmux label

**状态：** 进行中（tracker #75）

The card shows the tmux session's name as a label whose ground color is worked out from the name (DSGN-DB, ARD-CZ); the window and screen follow as plain text. The tests that read "tmux main" read the label instead.

**依赖：** 无

**挡住：** 无

**完成标准：** TST-EU passes, and the contrast test `test_the_row_of_a_session_can_be_read_on_its_ground` still passes.

## IMPL-DK — The file panel

**状态：** 进行中（tracker #75）

A plain click on a tile opens its file in the side panel of DSGN-CR, in a frame that may run nothing; the server leaves the bar of DSGN-CA out of a file page asked for the panel. The tests that waited for a new window look in the panel.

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
