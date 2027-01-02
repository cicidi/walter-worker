---
feature: web-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Web Dashboard — Test Plan

Each case names the requirement from the [PRD](../prd/web-dashboard-prd.md) it covers and the test that implements it; TST-A to TST-F were written at commit `a0f4ce0`, and TST-J on 2026-12-14. The server is tested in process with FastAPI's test client against a shared in-memory SQLite database that the fixtures fill with sample rows, and the pages in a real browser (DSGN-CP).

This plan holds the cases of the site as a whole. The others are in its parts: [live sessions](web-dashboard-test-plan-live-sessions.md), [live cards](web-dashboard-test-plan-live-cards.md), [answers](web-dashboard-test-plan-live-answers.md), [sessions of OpenCode](web-dashboard-test-plan-live-opencode.md), [session history](web-dashboard-test-plan-session-history.md), [search](web-dashboard-test-plan-session-search.md) and [usage and graphs](web-dashboard-test-plan-usage-graphs.md). A case named under Traceability can be in another of these plans. TST-GB to TST-GZ are in the plan of [terminal-dashboard](../../terminal-dashboard/test-plan/terminal-dashboard-test-plan.md).

## Test Cases

| ID | Covers | Case | Pytest test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-A | The default host is loopback, an explicit host is honoured with a warning, and `--db` points the run at another database and restores the old setting afterwards | `tests/python/test_cli.py` `test_the_default_host_is_loopback`, `test_an_explicit_host_is_honoured_and_warned_about`, `test_analytics_dashboard_with_db`, `test_analytics_dashboard_restores_previous_db` | pass 2026-12-13 |
| **TST-B** | PRD-B | Endpoints answer through the full pipeline. The pages themselves are covered by TST-CT to TST-DI | `tests/analytics/test_e2e_setup.py` `test_dashboard_api` | pass 2026-12-25 |
| **TST-C** | PRD-C | Against the seeded test database, no read endpoint without a path parameter returns a server error, and an unknown session returns an empty record with 200. A new database is TST-O. | `tests/python/test_dashboard.py` `test_no_get_route_returns_5xx`, `test_returns_200_with_null_session_for_missing_id` | pass 2026-12-13 |
| **TST-D** | PRD-D | A write request without the header is refused, and the page's own script sends it | `tests/python/test_dashboard.py` `test_a_bare_post_is_refused`, `test_the_dashboards_own_js_sends_the_header` | pass 2026-12-25 |
| **TST-E** | PRD-E | A figure with no data behind it is shown as missing, a counted 0 as 0, and a total that only some sessions have says so | `tests/browser/test_pages.py` `test_a_figure_that_was_not_recorded_is_not_shown_as_zero`, `test_a_total_that_only_some_sessions_have_says_so` | pass 2026-12-14 |
| **TST-F** | PRD-F | The Overview refreshes itself while it is open, holds still while a row is open, keeps its figures when the server is away, and stops when the page is left | `tests/browser/test_pages.py` `test_the_overview_follows_the_work_while_it_is_open` | pass 2026-12-14 |
| **TST-J** | PRD-C | The design names every endpoint of the code, and none that the code lacks, except those marked as planned | `tests/python/test_dashboard_spec.py` | pass 2026-12-14 |
| **TST-N** | PRD-D | Without a password, only a local name is answered, for reads and writes; with a password, any name is answered after the login; no WebSocket opens | `tests/python/test_dashboard_auth.py` `test_without_a_password_only_a_local_name_is_answered`, `test_with_a_password_any_name_is_answered_after_the_login`, `test_no_websocket_is_offered` | pass 2026-12-14 |
| **TST-O** | PRD-C | Every read endpoint answers on a new database; a limit below 1 is refused; a draft that fails the safety check gives the reasons | `tests/python/test_dashboard.py` `test_every_route_answers_on_a_new_database`, `test_a_limit_below_one_is_refused`, `test_a_draft_that_fails_the_safety_check_says_so` | pass 2026-12-25 |
| **TST-CA** | PRD-CA | The home page leads to both parts, old addresses lead on, and a spec page gets the way back | `tests/python/test_web_site.py` | pass 2026-12-13 |
| **TST-CQ** | PRD-CQ | By hand in a browser: every page has the colors of the theme. TST-DD measures the contrast | By hand on a local port | pass 2026-12-13 |
| **TST-CR** | PRD-CR | The groups and their order are those of DSGN-CN (the test reads the source text; TST-CT uses the column) | `tests/python/test_dashboard_v2.py` `test_the_navigation_groups_the_pages` | pass 2026-12-13 |
| **TST-CT** | PRD-B, PRD-CR | Each page opens at two window widths without an error and is loaded and drawn once, and the left column leads to every one | `tests/browser/test_pages.py` `test_every_page_opens`, `test_a_page_is_drawn_once`, `test_the_left_column_leads_to_every_page` | pass 2026-12-13 |
| **TST-CU** | PRD-C | A page whose data cannot be loaded says so and can be tried again; a memory store that cannot be read is named and not shown as zero | `tests/browser/test_pages.py` `test_a_page_whose_data_fails_says_so`, `test_a_lesson_store_that_fails_is_said_and_not_shown_as_zero` | pass 2026-12-13 |
| **TST-CV** | PRD-CA | The home page leads to the dashboard and the specs, and an address from before leads on | `tests/browser/test_pages.py` `test_the_home_page_leads_to_both_parts` | pass 2026-12-13 |
| **TST-CW** | PRD-B, PRD-E | The Overview shows the figures of the known data; a filter narrows every page and can be cleared | `tests/browser/test_pages.py` `test_the_overview_shows_the_recorded_figures`, `test_a_filter_narrows_every_page_and_can_be_cleared` | pass 2026-12-13 |
| **TST-DD** | PRD-CQ | Every text on the board has a contrast of at least 4.5 to 1 | `tests/browser/test_pages.py` `test_the_row_of_a_session_can_be_read_on_its_ground` | pass 2026-12-13 |
| **TST-DG** | PRD-B | A figure and the text beside it have a gap, so that 16 sessions, last used 5 months ago, cannot be read as 165 months | `tests/browser/test_pages.py` `test_a_figure_and_the_next_column_never_read_as_one`, `test_no_two_columns_touch` | pass 2026-12-13 |
| **TST-DH** | PRD-B, PRD-D | The file tree opens down to a file, a project opens its sessions, the health page gives each share over the last 30 days and over all time, and a switched rule is written to the file; a folder an agent listed still opens (`test_a_folder_an_agent_listed_still_opens`) | `tests/browser/test_pages.py` `test_the_file_tree_opens_down_to_a_file`, `test_a_project_opens_its_sessions_and_filters_every_page`, `test_data_health_gives_the_share_of_each_field`, `test_a_rule_is_switched_and_the_file_follows` | pass 2026-12-13 |
| **TST-DI** | PRD-B, PRD-D | Insights and Memory show the recorded figures, tokens and cost stand under the model that gave each reply, a lesson is found, a skill changes its state, and a draft is approved or rejected | `tests/python/test_dashboard_v2.py` `test_tokens_stand_under_the_model_that_used_them`; `tests/browser/test_pages.py` `test_the_insights_show_the_recorded_figures`, `test_memory_shows_its_stages_and_finds_a_lesson`, `test_a_skill_changes_state_and_a_draft_is_decided` | pass 2026-12-13 |
| **TST-DJ** | PRD-CT | On a copy of the real database every page opens, and the totals at its head equal a plain count | `tests/browser/test_pages.py` `test_the_pages_hold_on_a_copy_of_the_real_data` | pass 2026-12-13 |
| **TST-DR** | PRD-CR | In the left column a group is larger than its pages and has a band; its pages start further right and hang on a line that ends at the last one; a narrow window has no lines | `tests/browser/test_pages.py` `test_the_left_column_is_drawn_as_a_tree` | pass 2026-12-14 |
| **TST-ES** | PRD-CA | A project's spec page, a checkout's page, and a file page each have the bar at the top with Home, All specs, and Dashboard | `tests/python/test_web_site.py` `test_every_kind_of_spec_page_has_the_bar_on_top` | pass 2026-12-26 |
| **TST-ET** | PRD-CA | `/specs/` lists a project that got pages after the server started and drops one that is gone, and its card opens | `tests/python/test_web_site.py` `test_the_list_of_specs_is_made_when_it_is_opened` | pass 2026-12-26 |
| **TST-HF** | PRD-FG | A resumed session with a new id holds the old lines: calls, prompts, tokens and cost count once, whichever file is read first; `repair` corrects a database with copies | `tests/python/test_forked_session.py`; `tests/python/test_status_line.py` `test_the_first_figure_of_a_session_is_kept`; `tests/python/test_analytics_normalize.py` `test_repair_removes_seed_and_duplicates_and_keeps_orphans` | pass 2026-12-26 |
| **TST-HG** | PRD-GC | A lead and its teammate, two sessions of one feature at the same time, and a review: the three kinds are stored once each; a subagent is not a session. A review of a file is joined to the session that wrote it last, and to none when that is the reviewer or unknown | `tests/python/test_session_relations.py` | pass 2026-12-27 |
| **TST-HH** | PRD-GA, PRD-EA | A script's session is in every figure and in the search; "Only mine" leaves it out on each page, says how many it leaves out, and stays in the address; without it no transcript is read. The terminal does the same | `tests/python/test_dashboard_v2.py` `TestWhatAScriptRan`; `tests/browser/test_pages.py` `test_every_page_counts_what_a_script_ran_and_only_mine_leaves_it_out`; `tests/tui/test_tui.py`, same name | pass 2026-12-26 |
| **TST-HI** | PRD-FN | Each page with a total of tokens or cost says how many sessions the total comes from, and says nothing when it comes from all of them | `tests/browser/test_pages.py` and `tests/tui/test_tui.py` `test_a_total_that_only_some_sessions_have_says_so` | pass 2026-12-26 |
| **TST-HJ** | PRD-FW | The server stops: the Live page and the search say why and show the button; when the server comes back, one press loads them | `tests/browser/test_pages.py` `test_the_live_page_says_why_and_since_when_it_is_old_and_loads_again`, `test_the_live_page_never_takes_a_failure_for_no_session`, `test_a_search_that_fails_says_why_and_is_tried_again` | pass 2026-12-26 |
| **TST-HK** | PRD-GB | Each switch on the page changes the place its command reads; the PR mode has none; what a project, a variable or an unreadable file decides is shown; the three new settings stop what they name | `tests/python/test_switches.py`; `tests/browser/test_settings_in_browser.py` `test_every_switch_of_the_flags_page_is_here_and_changes_its_own_file`, `test_a_held_file_offers_to_try_again_and_a_broken_one_names_itself`; `tests/tui/test_settings_in_terminal.py` `test_the_switches_of_the_flags_page_are_here`; `tests/python/test_cloud_switch.py` `test_memory_capture_switched_off_asks_nobody_and_drops_what_waits`; `tests/python/test_handoff.py` `test_switched_off_no_handoff_is_written_and_none_is_promised`; `tests/python/test_session_start_peers.py` `test_switched_off_it_says_nothing_at_the_start_and_nothing_at_a_message`; `tests/hooks/on-session-start.bats` | pass 2026-12-28 |
| **TST-HL** | PRD-GD | No password, a wrong one, ten wrong ones, the right one meanwhile and later | `tests/python/test_dashboard_auth.py` | pass 2026-12-26 |
| **TST-HT** | PRD-GD, PRD-FT | A password whose command fails, is slow or fails only sometimes, whose variable is not set, that stands as text, or whose file is damaged; a request from the network that names `localhost`; the start in each case. Every request gets 503 with the reason, or 403 without a password; nothing else changes without one | `tests/python/test_dashboard_auth.py` `test_a_password_that_cannot_be_read_*`, `test_the_start_*`, `test_without_a_password_the_network_*`; by hand with a server on a free port | pass 2026-12-28 |
| **TST-HM** | PRD-I, PRD-E | The stored notes of a session are on its page and have a row of their own in Data health; active time leaves long gaps out on every way into the database, and old rows are corrected once | `tests/python/test_dashboard_v2.py` `TestSessionNotes`; `tests/python/test_active_minutes.py` | pass 2026-12-27 |
| **TST-HN** | PRD-CB | walter-worker's own calls of `claude -p` are not on the board | `tests/python/test_live_quick.py` | pass 2026-12-27 |

The open questions are in the [design](../design/web-dashboard-design.md#open-questions).

## Test Execution Order

Run `test_dashboard.py` first, then the launch tests in `test_cli.py`, then `test_e2e_setup.py`, which depends on the whole analytics pipeline.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. TST-CQ is done by hand, because taste cannot be computed. TST-DJ runs before a release, with `WW_CHECK_DB` set to a copy of the database.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B, TST-CT, TST-CW, TST-DG, TST-DH, TST-DI |
| PRD-C | TST-C, TST-CU, TST-J, TST-O |
| PRD-D | TST-D, TST-N, TST-DC, TST-DH, TST-DI |
| PRD-E | TST-E, TST-CW |
| PRD-F | TST-F |
| PRD-CA | TST-CA, TST-CV, TST-ES, TST-ET |
| PRD-CQ | TST-CQ, TST-DD |
| PRD-CR | TST-CR, TST-CT, TST-DR |
| PRD-CT | TST-CT to TST-DJ |
| PRD-FN | TST-E, TST-HI |
| PRD-FQ | TST-DU, TST-HH |
| PRD-FR | TST-CA, TST-CV |
| PRD-FS | TST-ET |
| PRD-FT | TST-N, TST-HT |
| PRD-FU | TST-DC, TST-DV |
| PRD-FV | TST-DZ, TST-DQ, TST-Q |
| PRD-FW | TST-CU, TST-HJ |
| PRD-FX | TST-O |
| PRD-FY | TST-DH; `test_dashboard_v2.py` `test_health_tells_an_open_gap_from_an_old_one` |
| PRD-GA | TST-HH |
| PRD-GB | TST-HK |
| PRD-GD | TST-HL, TST-HT |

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
| 0.24 | 2026-12-26 | Three sub-features (ARD-DO): their cases moved there; the cases of the site and its look came from the parts on live sessions and live cards |
| 0.25 | 2026-12-26 | The part on the terminal is linked |
| 0.26 | 2026-12-26 | Moved from `docs/features/analytics-dashboard/`; the former sub-features are parts, and the terminal is a sub-feature of `ui` (ARD-DV) |
| 0.27 | 2026-12-26 | Traceability of PRD-FN, PRD-FQ to PRD-FY; TST-ET run |
| 0.28 | 2026-12-26 | TST-HF to TST-HK added |
| 0.29 | 2026-12-26 | TST-ES names its test and its result |
| 0.30 | 2026-12-26 | TST-HL added (PRD-GD) |
| 0.31 | 2026-12-26 | TST-HF and TST-HG are automated and pass |
| 0.32 | 2026-12-26 | TST-HH and TST-HI name their tests and passed; PRD-FQ: TST-HH |
| 0.33 | 2026-12-26 | TST-HJ and TST-HK name their tests and are run |
| 0.33.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.33.2 | 2026-12-27 | PRD-CA has one row in the traceability; the introduction says when TST-J was written |
| 0.34.0 | 2026-12-27 | TST-HG: a review of a file |
| 0.35.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.36.0 | 2026-12-27 | TST-HM and TST-HN added |
| 0.37.0 | 2026-12-28 | TST-HT added (from IMPL-U of cicidi/walter-worker#302) |
| 0.37.1 | 2026-12-28 | TST-CT without a fixed number of pages |
| 0.38.0 | 2026-12-28 | The part on sessions of OpenCode, TST-IA to TST-IZ, is named among the parts |
| 0.39.0 | 2026-12-28 | TST-HK on the page Settings (core-cli IMPL-X) |
