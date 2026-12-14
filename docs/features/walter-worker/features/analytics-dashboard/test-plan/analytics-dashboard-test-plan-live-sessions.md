---
feature: analytics-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-13
---

# Analytics Dashboard — Test Plan: live sessions

This is a part of the [test plan](analytics-dashboard-test-plan.md). It holds the cases for PRD-CA to PRD-CS of the [PRD part](../prd/analytics-dashboard-prd-live-sessions.md).

**Identifiers in this part start at `CA`.** The entry file uses one-letter identifiers, and the parts written for tracker ticket 30 use the block that starts at `BA`. An identifier with one letter, such as TST-G, refers to the entry file.

The Result column has the form DSGN-CL of the [design part](../design/analytics-dashboard-design-live-sessions.md) gives. A result is written only after the case was run.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-CA** | PRD-CA | The home page leads to both parts, old addresses lead on, and a spec page gets the way back | `tests/python/test_web_site.py` | pass 2026-12-13 |
| **TST-CB** | PRD-CB | The running list decides who is open; a session that left it is closed with the time it closed | `tests/python/test_dashboard_v2.py` `test_a_session_that_left_the_running_list_is_closed` | pass 2026-12-13 |
| **TST-CC** | PRD-CC | A session without an event for 48 hours is left out, whether it runs or not | `tests/python/test_dashboard_v2.py` `test_a_session_silent_for_two_days_is_taken_as_closed` | pass 2026-12-13 |
| **TST-CD** | PRD-CD | Real replies, shortened, give the right kind of ready or none; a busy session is working whatever its last reply said | `tests/analytics/test_hooks.py` `test_a_reply_that_finishes_the_work_says_what_it_is_ready_for`; `tests/python/test_dashboard_v2.py` `test_a_session_whose_work_is_finished_is_ready` | pass 2026-12-13 |
| **TST-CE** | PRD-CE | By hand in a browser: both views hold the same sessions, the four columns stand in order, and the view survives a reload | By hand on a local port with real sessions | pass 2026-12-13 |
| **TST-CF** | PRD-CF | The window, the turn, and the counts of a running session are right | `tests/python/test_dashboard_v2.py` `test_a_running_session_says_which_tmux_pane_it_is_in`, `test_live_sessions_add_what_happened_since_the_last_stop` | pass 2026-12-13 |
| **TST-CG** | PRD-CG | The question with its answers, the last reply, and the last prompt are recorded and kept; a message of Claude Code's own does not replace the prompt | `tests/analytics/test_hooks.py` `test_the_live_state_keeps_the_last_prompt`, `test_a_choice_dialog_records_its_question_and_answers` | pass 2026-12-13 |
| **TST-CH** | PRD-CH | The part of the page that draws the sessions sends no request that changes anything | `tests/python/test_dashboard_v2.py` `test_the_sessions_page_watches_the_live_states` | pass 2026-12-13 |
| **TST-CI** | PRD-CI | The context share follows the last reply, leaves subagents out, and is empty after a compaction | `tests/python/test_dashboard_v2.py` `test_the_context_of_a_session_is_read_from_the_end_of_its_transcript` | pass 2026-12-13 |
| **TST-CJ** | PRD-CJ | The spec edited last wins over the folder's marker; with neither there is no feature | `tests/python/test_spec_progress.py` `test_the_spec_edited_last_names_the_feature`; `tests/analytics/test_hooks.py` `test_the_live_state_keeps_the_spec_written_last` | pass 2026-12-13 |
| **TST-CK** | PRD-CK | The lines of both rule files are those of the checkout the session works in; a missing file is missing, not 0 | `tests/python/test_spec_progress.py` `test_the_rule_files_are_those_of_the_checkout` | pass 2026-12-13 |
| **TST-CL** | PRD-CL | Documents, decisions, and questions are counted with struck rows, parts, and both languages | `tests/python/test_spec_progress.py` `test_documents_decisions_and_questions_are_counted` | pass 2026-12-13 |
| **TST-CM** | PRD-CM | Tasks and tests are counted by their marks, and unmarked ones are told apart from undone ones | `tests/python/test_spec_progress.py` `test_tasks_and_tests_are_counted_by_their_marks` | pass 2026-12-13 |
| **TST-CN** | PRD-CN | Each stage follows from the counts | `tests/python/test_spec_progress.py` `test_the_stage_follows_from_the_counts` | pass 2026-12-13 |
| **TST-CO** | PRD-CO | An uncommitted change of a document changes the counts at the next request, and the pages are then out of date | `tests/python/test_spec_progress.py` `test_a_change_shows_at_the_next_request` | pass 2026-12-13 |
| **TST-CP** | PRD-CP | In a trial run the implement skill marks a finished task done | By hand, after IMPL-CJ | not run |
| **TST-CQ** | PRD-CQ | By hand in a browser: every page has the colors of the theme, and text can be read on every ground | By hand on a local port | pass 2026-12-13 |
| **TST-CR** | PRD-CR | The groups and their order are those of DSGN-CN, and an old address still opens its page | `tests/python/test_dashboard_v2.py` `test_the_navigation_groups_the_pages` | pass 2026-12-13 |
| **TST-CS** | PRD-CS | A typed skill and a loaded one are added, a command that is no skill is left out, and a resumed session's copy counts once | `tests/python/test_dashboard_v2.py` `test_a_skill_counts_when_it_is_typed_and_once_when_resumed` | pass 2026-12-13 |

## Test Execution Order

Run `tests/analytics/test_hooks.py` first, because the page shows what the hooks record. Then run `tests/python/test_dashboard_v2.py`, `tests/python/test_spec_progress.py`, and `tests/python/test_web_site.py`. The cases done by hand come last, on a dashboard that runs the new code.

## Expected Pass Threshold

Every case must pass. TST-CE, TST-CP, and TST-CQ are done by hand, because the test suite opens no browser and runs no skill.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-CA | TST-CA |
| PRD-CB | TST-CB |
| PRD-CC | TST-CC |
| PRD-CD | TST-CD |
| PRD-CE | TST-CE |
| PRD-CF | TST-CF |
| PRD-CG | TST-CG |
| PRD-CH | TST-CH |
| PRD-CI | TST-CI |
| PRD-CJ | TST-CJ |
| PRD-CK | TST-CK |
| PRD-CL | TST-CL |
| PRD-CM | TST-CM |
| PRD-CN | TST-CN |
| PRD-CO | TST-CO |
| PRD-CP | TST-CP |
| PRD-CQ | TST-CQ |
| PRD-CR | TST-CR |
| PRD-CS | TST-CS |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-13 | Created with TST-CA to TST-CS |
