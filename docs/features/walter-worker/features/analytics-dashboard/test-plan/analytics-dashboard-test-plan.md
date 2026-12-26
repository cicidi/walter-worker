---
feature: analytics-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Analytics Dashboard — Test Plan

Each case names the requirement from the [PRD](../prd/analytics-dashboard-prd.md) it covers and the pytest test that implements it at commit `a0f4ce0`. The server is tested in process with FastAPI's test client against a shared in-memory SQLite database that the fixtures fill with sample rows.

TST-CA to TST-ED, among them every browser test, are in the part [live sessions](analytics-dashboard-test-plan-live-sessions.md). TST-EE to TST-EV are in the part [live cards](analytics-dashboard-test-plan-live-cards.md). TST-EW to TST-FI are in the part [live answers](analytics-dashboard-test-plan-live-answers.md). TST-FJ to TST-FQ and TST-FW to TST-GA are in the part [session search](analytics-dashboard-test-plan-session-search.md). TST-FR to TST-FV are in the part [graphs and periods](analytics-dashboard-test-plan-graphs-and-periods.md). TST-GB to TST-GN are in the part [terminal](analytics-dashboard-test-plan-terminal.md).

## Test Cases

| ID | Covers | Case | Pytest test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-A | The default host is loopback, an explicit host is honoured with a warning, and `--db` points the run at another database and restores the old setting afterwards | `tests/python/test_cli.py` `test_the_default_host_is_loopback`, `test_an_explicit_host_is_honoured_and_warned_about`, `test_analytics_dashboard_with_db`, `test_analytics_dashboard_restores_previous_db` | pass 2026-12-13 |
| **TST-B** | PRD-B | Endpoints answer through the full pipeline. The pages themselves are covered by TST-CT to TST-DI | `tests/analytics/test_e2e_setup.py` `test_dashboard_api` | pass 2026-12-25 |
| **TST-C** | PRD-C | Against the seeded test database, no read endpoint without a path parameter returns a server error, and an unknown session returns an empty record with 200. A new database is TST-O. | `tests/python/test_dashboard.py` `test_no_get_route_returns_5xx`, `test_returns_200_with_null_session_for_missing_id` | pass 2026-12-13 |
| **TST-D** | PRD-D | A write request without the header is refused, and the page's own script sends it | `tests/python/test_dashboard.py` `test_a_bare_post_is_refused`, `test_the_dashboards_own_js_sends_the_header` | pass 2026-12-25 |
| **TST-E** | PRD-E | A figure with no data behind it is shown as missing, a counted 0 as 0, and a total that only some sessions have says so | `tests/browser/test_pages.py` `test_a_figure_that_was_not_recorded_is_not_shown_as_zero`, `test_a_total_that_only_some_sessions_have_says_so` | pass 2026-12-14 |
| **TST-F** | PRD-F | The Overview refreshes itself while it is open, holds still while a row is open, keeps its figures when the server is away, and stops when the page is left | `tests/browser/test_pages.py` `test_the_overview_follows_the_work_while_it_is_open` | pass 2026-12-14 |
| **TST-G** | PRD-G | One session's detail and its merged timeline are returned in time order | `tests/python/test_dashboard.py` `test_returns_200_with_full_detail`, `test_returns_200_with_interleaved_timeline`, `test_returns_interleaved_timeline`, `test_ordered_by_ts_and_seq` | pass 2026-12-13 |
| **TST-H** | PRD-K | The command goes to the folder the transcript belongs to, also after the checkout moved; a folder name cannot add a command; a session without a transcript or folder gives the reason; an OpenCode session is opened by OpenCode, also when its folder is gone; another agent's session has none | `tests/python/test_resume.py` | pass 2026-12-14 |
| **TST-I** | PRD-K | The button of a row copies the command, with and without the browser's clipboard object; a running session has no button; the opened row shows the command or the reason | `tests/browser/test_pages.py` `test_a_session_gives_the_command_that_resumes_it`, `test_the_command_is_copied_without_a_clipboard_object` | pass 2026-12-14 |
| **TST-J** | PRD-C | The design names every endpoint of the code, and none that the code lacks, except those marked as planned | `tests/python/test_dashboard_spec.py` | pass 2026-12-14 |
| **TST-N** | PRD-D | Without a password only a local name is answered, for reads and writes; with one any name is, after the login; no WebSocket opens | `tests/python/test_dashboard_auth.py` `test_without_a_password_only_a_local_name_is_answered`, `test_with_a_password_any_name_is_answered_after_the_login`, `test_no_websocket_is_offered` | pass 2026-12-14 |
| **TST-O** | PRD-C | Every read endpoint answers on a new database; a limit below 1 is refused; a draft that fails the safety check gives the reasons | `tests/python/test_dashboard.py` `test_every_route_answers_on_a_new_database`, `test_a_limit_below_one_is_refused`, `test_a_draft_that_fails_the_safety_check_says_so` | pass 2026-12-25 |
| **TST-P** | PRD-G | A request given to a skill, a pasted text, and a prompt sent while Claude was working count as prompts and are shown as typed; a compaction summary, a setting, a notice, local output, and a model's name sent by a launcher do not | `tests/python/test_dashboard_v2.py` `TestWhatTheUserSaid`; `tests/python/test_auto_import.py` `test_import_claude_jsonl_stores_what_the_user_typed_while_claude_worked` | pass 2026-12-14 |
| **TST-Q** | PRD-G | The name the user gave a session wins over the agent's, an OpenCode session without a name of its own has none, and the lists show the name as text over the opening prompt | `tests/python/test_auto_import.py` `test_import_claude_jsonl_stores_the_session_name`, `test_import_opencode_stores_the_session_name`; `tests/browser/test_pages.py` `test_the_overview_shows_the_recorded_figures`, `test_the_history_lists_sorts_and_opens_sessions` | pass 2026-12-14 |
| **TST-R** | PRD-G | With more than 200 sessions the history lists them all, sorts them all by a column, and keeps an opened session open when more are shown | `tests/browser/test_pages.py` `test_the_history_reaches_the_oldest_of_many_sessions` | pass 2026-12-14 |
| **TST-K** | PRD-I | The model gets every prompt whole and one sentence of each reply, without keys or Claude Code's own notes, and only an allowed model is asked; the row shows the outcome | `tests/python/test_outcome.py`; `tests/browser/test_pages.py` `test_a_session_gets_a_summary_of_what_it_did` | pass 2026-12-14 |
| **TST-L** | PRD-J | A new summary replaces the old; each failure gives its status and leaves the old one; a second press during the first is refused | `tests/python/test_outcome.py` `test_a_new_one_replaces_the_old_with_its_offers`, `test_a_failure_leaves_the_stored_summary`, `test_the_answers_of_the_endpoint`, `test_a_second_press_is_refused_while_the_first_runs` | pass 2026-12-14 |
| **TST-M** | PRD-M | Offers are stored with the summary. An accepted one waits with the proposed skills and is not active, also when the button is pressed twice; it says what became of it; the draft of another session is not replaced; its name cannot lead out of the folder | `tests/python/test_outcome.py` `test_an_accepted_offer_waits_for_approval`, `test_an_offer_does_not_replace_the_draft_of_another_session`, `test_the_name_of_an_offer_stays_in_the_folder_of_drafts`, `test_the_limit_on_automatic_drafts_does_not_bind_the_user`; `tests/browser/test_pages.py` `test_a_session_gets_a_summary_of_what_it_did` | pass 2026-12-14 |

The open questions are in the [design](../design/analytics-dashboard-design.md#open-questions).

## Test Execution Order

Run `test_dashboard.py` first, then the launch tests in `test_cli.py`, then `test_e2e_setup.py`, which depends on the whole analytics pipeline.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B, TST-CT, TST-CW, TST-DG, TST-DH, TST-DI |
| PRD-C | TST-C, TST-CU, TST-J, TST-O |
| PRD-D | TST-D, TST-N, TST-DC, TST-DH, TST-DI |
| PRD-E | TST-E, TST-CW |
| PRD-F | TST-F |
| PRD-G | TST-G, TST-P, TST-Q, TST-R, TST-DE |
| PRD-H | TST-EC |
| PRD-I | TST-K, TST-ED |
| PRD-J | TST-L |
| PRD-K | TST-H, TST-I |
| PRD-M | TST-M |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten with one case per requirement, mapped to pytest tests, untested behavior listed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: TST-C states what its test proves; TST-F marked untested because the page polls instead of using the WebSocket; TST-A covers `--db`; TST-G added for PRD-G (ARD-E) |
| 0.4 | 2026-12-13 | Linked the part on live sessions; added the Result column and ran the cases |
| 0.5 | 2026-12-13 | Linked the browser tests; TST-F reworded (ARD-CH) |
| 0.6 | 2026-12-14 | TST-H and TST-I added for PRD-K, and TST-J for the endpoints |
| 0.7 | 2026-12-14 | TST-N and TST-O added |
| 0.8 | 2026-12-14 | TST-P added for the user's own words |
| 0.9 | 2026-12-14 | TST-P: a model's name sent by a launcher |
| 0.10 | 2026-12-14 | TST-Q added for the session's name |
| 0.11 | 2026-12-14 | TST-R added for a long history |
| 0.12 | 2026-12-14 | TST-K, TST-L, and TST-M added for PRD-I, PRD-J, and PRD-M |
| 0.13 | 2026-12-14 | TST-F has a test |
| 0.14 | 2026-12-14 | TST-E has tests |
| 0.15 | 2026-12-14 | PRD-H has a test; TST-M covers an accepted offer |
| 0.16 | 2026-12-15 | The live cards part is linked |
| 0.17 | 2026-12-16 | The live answers part is linked |
| 0.18 | 2026-12-25 | TST-H and TST-I: an OpenCode session |
| 0.19 | 2026-12-25 | The session search part is linked |
| 0.20 | 2026-12-25 | TST-B, TST-D, and TST-O run again after their tests lost the removed endpoints (ARD-DL) |
| 0.21 | 2026-12-25 | The part on usage by period and two graphs is linked |
| 0.22 | 2026-12-25 | TST-FW is in the session search part |
| 0.23 | 2026-12-25 | TST-K: the model is Claude Haiku, or a cloud model the user allowed (memory-platform ARD-J) |
| 0.24 | 2026-12-26 | The part on the terminal is linked; TST-FX to TST-GA are in the session search part |
