---
feature: analytics-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Dashboard — Test Plan: findings and access

This is a part of the [analytics dashboard test plan](analytics-dashboard-test-plan.md). The entry file holds cases TST-A to TST-G for requirements PRD-A to PRD-G. This part holds the cases for the requirements PRD-BA to PRD-BJ of the [PRD part](../prd/analytics-dashboard-prd-findings-and-access.md).

**Identifiers in this part start at `BA`.** Another session is rewriting the entry files of this folder for tracker ticket 16 and continues their identifier sequence. Every new identifier in the part files written on 2026-12-12 therefore uses a two-letter block starting at `BA`.

Each case names the tests that exist at commit `aee499f`. The test names were read from the test files; the tests were not run to write this document. Server tests call the dashboard application inside the test process against a temporary database. Page tests read the source text of the page files. No test opens the page in a browser.

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| TST-BA | PRD-BA | The default port is 8099 and the default host is loopback; a given host is used; the start is refused on another address without a password and allowed with one; `--db` points the run at another database and the earlier setting comes back afterwards. | `tests/python/test_cli.py`: `test_analytics_dashboard_default_port_is_8099`, `test_the_default_host_is_loopback`, `test_an_explicit_host_is_honoured_and_warned_about`, `test_analytics_dashboard_with_db`, `test_analytics_dashboard_restores_previous_db`. `tests/python/test_dashboard_auth.py`: `test_refuses_to_listen_publicly_without_a_password`, `test_listens_publicly_with_a_password` |
| TST-BB | PRD-BB | Without a password no login is asked for. With one, a request without a login gets status 401 and a login prompt; a wrong password or user name is rejected; the right pair passes; the WebSocket needs the login too. | `tests/python/test_dashboard_auth.py`: `test_no_password_configured_means_no_prompt`, `test_password_set_rejects_anonymous_with_a_login_prompt`, `test_wrong_password_and_wrong_user_are_rejected`, `test_right_credentials_pass`, `test_websocket_needs_credentials_too` |
| TST-BC | PRD-BB | Ten wrong passwords lock the address out with status 429, also for the right password; the lockout ends after the window; requests without a login never lock anyone out; three wrong passwords do not lock out. | `tests/python/test_dashboard_auth.py`: `test_too_many_wrong_passwords_lock_the_address_out`, `test_the_lockout_ends_after_the_window`, `test_requests_without_credentials_do_not_count_as_guesses`, `test_a_few_typos_do_not_lock_out` |
| TST-BD | PRD-BC | The service unit starts the dashboard on loopback port 8099 and restarts it after a failure. | No test. The unit file is not read or run by any test at `aee499f`. |
| TST-BE | PRD-BD | The filters narrow the figures of an endpoint; every filtered endpoint answers. No test checks that the page puts the filters into its address. | `tests/python/test_dashboard_v2.py`: `TestPulse::test_filters_narrow_the_figures`, `TestFriction::test_filter_applies`, `test_every_v2_route_answers` |
| TST-BF | PRD-BE | Failure rates and immediate retries per tool; failure reasons grouped across paths and numbers; the share of sessions per capability and its list of sessions; prompt habits and sessions grouped by opening prompt; files, cost, and session shape; tool groups. | `tests/python/test_dashboard_v2.py`: `TestFriction::test_rates_and_immediate_retries`, `TestFriction::test_reasons_group_across_paths_and_numbers`, `TestAdoption::test_share_of_sessions_per_feature`, `TestAdoption::test_sessions_drilldown_and_unknown_key`, `TestPrompts::test_habits`, `TestPrompts::test_sessions_grouped_by_opening_prompt`, `TestOtherPages::test_files_and_cost_and_shape`, `TestOtherPages::test_tool_families` |
| TST-BG | PRD-BF | Only prompts a person typed are counted; the failure rate leaves out calls without an outcome; the per-day series has an entry for every day and ends today; the coverage of each field is reported; the older endpoints count from recorded values. | `tests/python/test_dashboard_v2.py`: `TestPulse::test_counts_only_prompts_a_person_typed`, `TestPulse::test_error_rate_ignores_calls_without_an_outcome`, `TestPulse::test_daily_series_is_zero_filled_and_ends_today`, `TestOtherPages::test_health_reports_coverage`. `tests/python/test_dashboard.py`: `test_skill_detail_matches_name_in_args`, `test_models_sums_are_not_multiplied_by_tool_calls`, `test_file_summary_counts_every_op`, `test_errors_use_the_error_flag_not_the_text`, `test_no_get_route_returns_5xx` |
| TST-BH | PRD-BG | Capture figures come from the audit log; the four bars and the recall figures are right; a placeholder in the memory block counts as no lesson and a filled block is counted; summary coverage is reported; an unreadable store is reported and not shown as zero; browsing filters lessons and never searches the store; the evolution figures count past 1,000 lessons without searching. | `tests/python/test_dashboard_v2.py`: `TestMemoryRoi::test_capture_comes_from_the_audit_log`, `test_funnel_and_recall`, `test_a_placeholder_block_counts_as_no_lessons`, `test_a_filled_block_is_counted`, `test_summaries_coverage`, `test_an_unreadable_store_is_reported_not_zeroed`, `test_browse_filters_and_never_searches`, and `test_memory_routes_use_the_injected_store`. `tests/python/test_evolution_mem0_reads.py`: `test_overview_counts_every_agent_entry_past_1000`, `test_experiences_list_does_not_search_and_is_newest_first`, `test_experiences_list_filters_by_state` |
| TST-BI | PRD-BH | The server sorts sessions by failures and falls back to newest for an unknown order; the style sheet keeps a long model name inside a fixed width; the page code for draggable columns is present. No test drags a column, checks the saved widths, sorts in the browser, or opens a session. | `tests/python/test_dashboard_v2.py`: `TestOtherPages::test_sessions_sorted_by_failures`, `TestOtherPages::test_an_unknown_sort_falls_back_instead_of_reaching_sql`, `TestPageFiles::test_a_long_model_id_cannot_widen_the_session_tables`, `TestPageFiles::test_the_sessions_table_has_columns_the_user_can_drag` |
| TST-BJ | PRD-BI | The rules endpoint lists the rules with counts; a switch changes a rule; the switch needs the dashboard header; an unknown rule gives status 404. | `tests/python/test_rules.py`: `test_the_api_lists_rules_with_counts`, `test_the_api_switches_a_rule`, `test_the_switch_needs_the_dashboard_header`, `test_switching_an_unknown_rule_is_a_404` |
| TST-BK | PRD-BJ | The page loads its entry module and style sheet; every module import resolves; requests are built from the origin; page files are sent with a header that forces a check before reuse; page modules never parse recorded text as markup; the page's own write requests carry the dashboard header. | `tests/python/test_dashboard_v2.py`: `TestPageFiles::test_index_loads_the_module_entry_and_stylesheet`, `test_every_import_resolves`, `test_requests_are_built_from_the_origin`, `test_static_files_must_be_revalidated`, `test_pages_never_parse_recorded_text_as_markup`. `tests/python/test_dashboard.py`: `test_the_dashboards_own_js_sends_the_header` |

The following behavior of this part is not covered by any test at `aee499f`:

- Everything the page does in a browser: drawing a page, changing a filter, sorting a table, resizing and resetting columns, opening a row, the dash for a missing value (QUES-BL).
- The service unit file (TST-BD).
- The warning line for `--host localhost` without a password (QUES-BD).
- The lockout when the dashboard runs behind a proxy (QUES-BC).
- The knowledge graph view `graph.html`; the test that forbids parsing recorded text as markup reads only the modules in `static/app/` (QUES-BK).
- The Evolution figures "Sessions that reused one" and "Drafts awaiting review" against their labels (QUES-BF).
- The older endpoints beyond "does not answer with a server error" and the four regression tests named in TST-BG.

The open questions are in the three design parts: [service and access](../design/analytics-dashboard-design-service-and-access.md#open-questions), [pages](../design/analytics-dashboard-design-pages.md#open-questions), and [endpoints](../design/analytics-dashboard-design-endpoints.md#open-questions).

## Test Execution Order

Run `tests/python/test_dashboard_auth.py` and the dashboard cases of `tests/python/test_cli.py` first, because every other case assumes the server answers without a login. Then run `tests/python/test_dashboard_v2.py`, then `tests/python/test_dashboard.py`, `tests/python/test_evolution_mem0_reads.py`, and `tests/python/test_rules.py`. The shared test setup removes `COWORKER_DASHBOARD_PASSWORD` and `COWORKER_DASHBOARD_USER` from the environment before every test, so a password in the developer's shell does not change a result.

After any change to the page, the owner's rule in the global instructions asks for a check by hand: start the dashboard on the port the owner uses, open every page in a browser, and compare the figures with their sources. That check is not automated (QUES-BL).

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. TST-BD has no test, so PRD-BC is not verified by automation. TST-BE and TST-BI cover only the server side of their requirements, so the page behaviour of PRD-BD and PRD-BH is verified only by hand.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-BA | TST-BA |
| PRD-BB | TST-BB, TST-BC |
| PRD-BC | TST-BD |
| PRD-BD | TST-BE |
| PRD-BE | TST-BF |
| PRD-BF | TST-BG |
| PRD-BG | TST-BH |
| PRD-BH | TST-BI |
| PRD-BI | TST-BJ |
| PRD-BJ | TST-BK |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the tests at `aee499f`: TST-BA to TST-BK |
