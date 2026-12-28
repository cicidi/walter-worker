---
feature: web-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Web Dashboard — Test Plan: live cards

This is a part of the [test plan](web-dashboard-test-plan-live-sessions.md). It holds the cases for PRD-CV, PRD-CY to PRD-DC and PRD-EN of the [PRD](../prd/web-dashboard-prd-live-sessions.md), whose behavior is in the [design part on cards](../design/web-dashboard-design-live-cards.md). A result is written only after the case was run.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-EE** | PRD-CZ | Cards stand in alphabetical order, upper and lower case alike, and a renamed card takes its new place | `tests/browser/test_pages.py` `test_cards_go_by_name_and_glide_to_a_new_place` | pass 2026-12-15 |
| **TST-EF** | PRD-CY | A card that moves is marked as gliding, its outlines appear, and they are taken away after it lands | `tests/browser/test_pages.py` `test_cards_go_by_name_and_glide_to_a_new_place` | pass 2026-12-15 |
| **TST-EG** | PRD-CY | The glide is slow and smooth, follows an arc, and a card that changes column flies across from its old place | By hand on port 8099 with real sessions: rename a session, let one change state in the view by state, and watch | pass 2026-12-26, judged by the owner |
| **TST-EH** | PRD-DA | The status block shows each item with its sign; effort, elapsed, avg_api, cost, and feature take their stage colors; a session that handed over nothing shows no model | `tests/browser/test_pages.py` `test_a_row_shows_what_the_status_line_shows` | pass 2026-12-15 |
| **TST-EI** | PRD-DA | The hook keeps the elapsed time and the time spent on the model | `tests/python/test_status_line.py` `test_the_figures_of_the_script_come_before_those_of_claude_code` | pass 2026-12-15 |
| **TST-EJ** | PRD-DA | The branch is read in a plain checkout, in a worktree, and where no branch is checked out, and a folder outside git has none | `tests/python/test_dashboard_v2.py`, `test_the_branch_is_read_from_the_checkout` | pass 2026-12-15 |
| **TST-EK** | PRD-DA | A long folder path, a long branch, and a long session name stay inside the card in a narrow window | `tests/browser/test_pages.py`, `test_long_values_stay_inside_the_card` | pass 2026-12-15 |
| **TST-EL** | PRD-DB | Each box has an inner shadow and a background other than the card's and the other box's, an empty side has no box, and the text reaches the contrast of DSGN-CN | `tests/browser/test_pages.py`, `test_each_side_of_the_talk_is_a_sunken_box` and `test_the_row_of_a_session_can_be_read_on_its_ground` | pass 2026-12-28 |
| **TST-EM** | PRD-DC | A folded card shows the state, the time in it, the name, the tmux place, both boxes, the project, what it is doing, and status line 1, and hides the files and status lines 2 and 3 | `tests/browser/test_pages.py`, `test_a_folded_card_shows_where_to_go_next` | pass 2026-12-15 |
| **TST-EN** | PRD-DC | A pointer that rests on a card opens it and folds it by leaving, and a pointer that passes over it opens nothing; the name button says whether it is open, Enter and Space toggle it, Escape folds it and returns the focus, and Tab does not reach a folded card's hidden links; a tap opens it, a second tap or a tap elsewhere folds it, and a tap on a link of an open card follows it | `tests/browser/test_pages.py`, `test_a_card_opens_by_pointer_keyboard_and_touch` | pass 2026-12-15 |
| **TST-EO** | PRD-DC, PRD-CY | With reduced motion a card opens at once and nothing glides | `tests/browser/test_pages.py`, `test_with_reduced_motion_a_card_opens_at_once` | pass 2026-12-15 |
| **TST-EP** | PRD-CY to PRD-DC | On port 8099 with Playwright every rule of DSGN-DC and DSGN-DD is tried and captured in screenshots, the two delays feel right, the console has no error, and the glide and the order still work, even while a card is open | By hand, screenshots kept with the pull request | pass 2026-12-26, judged by the owner |
| **TST-EQ** | PRD-DA | A resumed run whose times start again from zero keeps the times of the run before, and avg_api and the start stay right | `tests/python/test_status_line.py`, `test_the_times_of_earlier_runs_are_kept` | pass 2026-12-15 |
| **TST-ER** | PRD-DC, PRD-CY | A card open by hover or focus is not moved when it is renamed or changes state; once left, it glides to its new place | `tests/browser/test_pages.py`, `test_an_open_card_holds_its_place` | pass 2026-12-15 |
| **TST-EU** | PRD-DA, PRD-EN | The tmux session's name is a label; the cards of one tmux session share its color, and another tmux session has a different one | `tests/browser/test_pages.py`, `test_the_tmux_place_is_said_in_words` | pass 2026-12-26 |
| **TST-EV** | PRD-CV | A tile opens its file in a panel over the right half; Escape, its button, or a click beside it closes it and the focus goes back; a click with Ctrl opens a window | `tests/browser/test_pages.py`, `test_each_tile_opens_the_file_on_the_disk` | pass 2026-12-26 |

## Test Execution Order

The automated cases run with the rest: `python -m pytest tests/python tests/browser`. TST-EG and TST-EP are tried by hand last, after the change is deployed to port 8099.

## Expected Pass Threshold

Every case passes. A case that fails stops the delivery of its task.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-CV | TST-EV (and the cases of the part live sessions) |
| PRD-CY | TST-EF, TST-EG, TST-EO, TST-EP, TST-ER |
| PRD-CZ | TST-EE, TST-EP |
| PRD-DA | TST-EH, TST-EI, TST-EJ, TST-EK, TST-EP, TST-EQ, TST-EU |
| PRD-DB | TST-EL, TST-EP |
| PRD-DC | TST-EM, TST-EN, TST-EO, TST-EP, TST-ER |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-15 | Created with TST-EE to TST-ER, with the owner's answers to the spec review (ARD-CX) |
| 0.2 | 2026-12-15 | TST-ES and TST-ET for the way back on spec pages (ARD-CY) |
| 0.3 | 2026-12-15 | TST-EU, the tmux label, and TST-EV, the file panel |
| 0.4 | 2026-12-26 | Moved from a part of the analytics-dashboard test plan (ARD-DO); TST-ES and TST-ET, the way back on spec pages, are in the plan of the site |
| 0.5 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.6 | 2026-12-26 | TST-EU and TST-EV run |
| 0.7 | 2026-12-26 | TST-EG and TST-EP: the owner accepted the glide and the delays |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.7.2 | 2026-12-27 | The introduction and TST-EU name PRD-CV and PRD-EN |
| 0.8.0 | 2026-12-28 | TST-EL: each box has a background of its own (ui ARD-E) |
| 0.8.1 | 2026-12-28 | TST-EL run |
