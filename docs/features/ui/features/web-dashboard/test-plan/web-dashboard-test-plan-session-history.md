---
feature: web-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Test Plan: session history

This part holds the cases for the [PRD](../prd/web-dashboard-prd-session-history.md). The cases for the search are in the part [search](web-dashboard-test-plan-session-search.md). A result is written only after the case was run.

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-G** | PRD-G | One session's detail and its merged timeline are returned in time order | `tests/python/test_dashboard.py` `test_returns_200_with_full_detail`, `test_returns_200_with_interleaved_timeline`, `test_returns_interleaved_timeline`, `test_ordered_by_ts_and_seq` | pass 2026-12-13 |
| **TST-H** | PRD-K | The command goes to the folder the transcript belongs to, even after the checkout moved; a folder name cannot add a command; a session without a transcript or folder gives the reason; an OpenCode session is opened by OpenCode, even when its folder is gone; a session of Codex has its own command; another agent's session has none | `tests/python/test_resume.py`, `test_codex_sessions.py` | pass 2026-12-14 |
| **TST-I** | PRD-K | The button of a row copies the command, with and without the browser's clipboard object; a running session has no button; the opened row shows the command or the reason | `tests/browser/test_pages.py` `test_a_session_gives_the_command_that_resumes_it`, `test_the_command_is_copied_without_a_clipboard_object` | pass 2026-12-14 |
| **TST-K** | PRD-I | The model gets every prompt whole and one sentence of each reply, without keys or Claude Code's own notes, and only an allowed model is asked; the row shows the outcome | `tests/python/test_outcome.py`; `tests/browser/test_pages.py` `test_a_session_gets_a_summary_of_what_it_did` | pass 2026-12-14 |
| **TST-L** | PRD-J | A new summary replaces the old; each failure gives its status and leaves the old one; a second press during the first is refused in the same process. With a concurrent save and an import, Regenerate can return the stored summary and leave the current input due. A concurrent save covering the previously stored input still lets Regenerate publish its answer | `tests/python/test_outcome.py` `test_a_new_one_replaces_the_old_with_its_offers`, `test_a_failure_leaves_the_stored_summary`, `test_the_answers_of_the_endpoint`, `test_a_second_press_is_refused_while_the_first_runs`, `test_regenerate_resolves_a_concurrent_save_when_both_snapshots_are_stale` | pass 2027-01-02 |
| **TST-M** | PRD-M | Offers are stored with the summary. An accepted one waits with the proposed skills and is not active, even when the button is pressed twice; the offer says what became of it; the draft of another session is not replaced; its name cannot lead out of the folder | `tests/python/test_outcome.py` `test_an_accepted_offer_waits_for_approval`, `test_an_offer_does_not_replace_the_draft_of_another_session`, `test_the_name_of_an_offer_stays_in_the_folder_of_drafts`, `test_the_limit_on_automatic_drafts_does_not_bind_the_user`; `tests/browser/test_pages.py` `test_a_session_gets_a_summary_of_what_it_did` | pass 2026-12-14 |
| **TST-P** | PRD-G | A request given to a skill, a pasted text, and a prompt sent while Claude was working count as prompts and are shown as typed; a compaction summary, a setting, a notice, local output, a model's name sent by a launcher, the note of a stopped turn, and a message of another session do not. Typed text with a bracket stays | `tests/python/test_dashboard_v2.py` `TestWhatTheUserSaid`; `tests/python/test_completion.py` `test_what_claude_code_wrote_itself_is_never_offered`; `tests/python/test_auto_import.py` `test_import_claude_jsonl_stores_what_the_user_typed_while_claude_worked` | pass 2026-12-28 |
| **TST-Q** | PRD-G | The name the user gave a session wins over the agent's, an OpenCode session without a name of its own has none, and the lists show the name as text over the opening prompt | `tests/python/test_auto_import.py` `test_import_claude_jsonl_stores_the_session_name`, `test_import_opencode_stores_the_session_name`; `tests/browser/test_pages.py` `test_the_overview_shows_the_recorded_figures`, `test_the_history_lists_sorts_and_opens_sessions` | pass 2026-12-14 |
| **TST-R** | PRD-G | With more than 200 sessions the history lists them all, sorts them all by a column, and keeps an opened session open when more are shown | `tests/browser/test_pages.py` `test_the_history_reaches_the_oldest_of_many_sessions` | pass 2026-12-14 |
| **TST-DE** | PRD-G | The history lists, sorts, and opens sessions, and a column keeps the width it is dragged to | `tests/browser/test_pages.py` `test_the_history_lists_sorts_and_opens_sessions`, `test_a_column_keeps_the_width_it_is_dragged_to` | pass 2026-12-13 |
| **TST-ED** | PRD-I | A session that ends is summarised once, and again when it went on; this includes a session that a script ran, but not an empty one; a missing key only leaves a line; the chosen model is asked; a killed session gets its summary, but not one that is still running, one whose process is not known, or an old one | `tests/python/test_outcome.py` `test_a_session_that_ends_gets_its_summary_once`, `test_a_session_a_script_ran_in_a_temporary_folder_gets_its_summary`, `test_no_summary_for_a_session_nobody_wrote_in`, `test_without_a_key_the_end_of_a_session_only_says_so`, `test_the_chosen_model_is_asked`, `test_a_killed_session_gets_its_summary_when_another_ends`; `tests/hooks/on-session-end.bats` | pass 2026-12-26 |
| **TST-HB** | PRD-EX | A long model name does not widen the tables | `test_dashboard_v2.py` `test_a_long_model_id_cannot_widen_the_session_tables` | pass 2026-12-26 |
| **TST-HC** | PRD-FE | The timeline marks calls of a sub-agent | `tests/browser/test_pages.py` `test_the_history_lists_sorts_and_opens_sessions` | pass 2026-12-26 |
| **TST-HD** | PRD-FZ | What is the first sentence of a reply | `test_outcome.py` `test_the_first_sentence_of_a_reply`, `test_the_model_reads_every_prompt_whole_and_one_sentence_of_each_reply` | pass 2026-12-26 |

## Test Execution Order

TST-ED also covers imports during generation, completion in a different order from generation, old summaries without input hashes and retries superseded by a new queue request. The regressions in `tests/python/test_outcome.py` are `test_codex_messages_added_during_summary_stay_due`, `test_a_late_summary_cannot_overwrite_a_newer_snapshot_saved_by_another_process`, `test_legacy_summary_keeps_its_time_check_until_regenerated`, `test_summary_retry_stays_queued_when_codex_messages_arrive_during_generation` and `test_summary_retry_keeps_a_new_request_after_the_final_due_check`.

Run `tests/python/test_outcome.py` and `tests/python/test_resume.py` first, then `tests/python/test_dashboard.py` and `tests/python/test_dashboard_v2.py`, then `tests/browser`.

## Expected Pass Threshold

Every case must pass; the threshold is 100%.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-G | TST-G, TST-P, TST-Q, TST-R, TST-DE |
| PRD-I | TST-K, TST-ED |
| PRD-J | TST-L |
| PRD-K | TST-H, TST-I |
| PRD-M | TST-M |
| PRD-EX | TST-HB |
| PRD-EY | TST-DE |
| PRD-EZ | TST-H, TST-I |
| PRD-FA | TST-P, TST-K |
| PRD-FB | TST-Q |
| PRD-FC | TST-R |
| PRD-FD | TST-R |
| PRD-FE | TST-HC |
| PRD-FZ | TST-HD |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with the cases for PRD-G, PRD-I, PRD-J, PRD-K and PRD-M, moved from the analytics-dashboard test plan (ARD-DO) |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.3 | 2026-12-26 | Traceability of PRD-EX to PRD-FZ; TST-HB, TST-HC, TST-HD added |
| 0.4 | 2026-12-26 | TST-ED: a script's session is summarised too |
| 0.5 | 2026-12-26 | TST-ED: the test of a script's session, which IMPL-X of memory-platform built |
| 0.5.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.6.0 | 2026-12-28 | TST-H: a session of Codex |
| 0.7.0 | 2026-12-28 | TST-P: the note of a stopped turn, a message of another session |
| 0.8.0 | 2027-01-02 | TST-L covers the concurrent Regenerate response; TST-ED covers input snapshots and queue retries (#446). |
