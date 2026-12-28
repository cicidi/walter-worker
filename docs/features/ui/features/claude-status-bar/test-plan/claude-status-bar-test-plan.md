---
feature: claude-status-bar
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Claude Status Bar — Test Plan

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-A, PRD-B, PRD-C, PRD-D, PRD-E, PRD-G | The bar shows the session and keeps the figures; a prompt is counted once; a routed model is priced at its own rate, each reply once, and measured by its own window; no item is split in a narrow terminal; bad input never fails; no control character is printed, and the index of git stays as it was; `on` and `off` change only that setting, after a backup, and a bar of the user's own is kept. It was core-cli TST-V | `tests/python/test_draw_status.py`, `tests/python/test_status_line.py` | pass 2026-12-25 |
| **TST-B** | PRD-A | On the same input the owner's script and the program print the same items with the same values | By hand: both in a temporary home folder with one prepared document, colors taken out | pass 2026-12-26 |
| **TST-C** | PRD-F, PRD-E | Setup switches the bar on when no status line is set, changes nothing when it is this one, and with `--yes` keeps another one and says so; when it asks and the answer is yes, it replaces that one after a backup | `tests/python/test_setup.py` | pass 2026-12-26 |
| **TST-D** | PRD-F | On the owner's machine the setting names walter-worker's bar, and the bar is drawn under a real prompt | By hand | pass 2026-12-26: the setting runs `~/.coworker/bin/ww statusline draw`, and the bar with the build 608ea00 stood under the prompt of 12 running sessions |
| **TST-E** | PRD-H | The bar says `true` for a session with the name of a lead, with a teammate or with the mark, and `false` for any other, also without a database and for a teammate. The mark is left when Claude or the user calls a skill for leads, and by no other skill, prompt or subagent. The Live page marks such a session as a lead, and never a teammate | `test_it_says_whether_the_session_is_a_lead`, `test_a_session_that_used_a_skill_of_a_lead_is_one_before_it_has_a_teammate`, `on-pre-tool.bats`, `on-user-prompt.bats` | pass 2026-12-28 |

## Test Execution Order

TST-A, TST-C, then TST-B and TST-D by hand.

## Expected Pass Threshold

Every case passes.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-A | TST-A, TST-B |
| PRD-B | TST-A |
| PRD-C | TST-A |
| PRD-D | TST-A |
| PRD-E | TST-A, TST-C |
| PRD-F | TST-C, TST-D |
| PRD-G | TST-A |
| PRD-H | TST-E |


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | TST-D passes |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.2.2 | 2026-12-27 | TST-A: replies counted once, control characters, the index of git |
| 0.3.0 | 2026-12-28 | TST-E added |
