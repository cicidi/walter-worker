---
feature: analytics-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Dashboard — Implementation Plan, part 02 (November and December 2026)

This is a part of the [analytics dashboard implementation plan](analytics-dashboard-impl-plan.md). The entry file holds tasks IMPL-A to IMPL-D, the work that was in the code at commit `634adf1`. This part holds the work merged between `634adf1` and `aee499f`. Every task here is finished and merged; the part is a record of shipped work with the check that shows each task is done.

**Identifiers in this part start at `BA`.** Another session is rewriting the entry files of this folder for tracker ticket 16 and continues their identifier sequence. Every new identifier in the part files written on 2026-12-12 therefore uses a two-letter block starting at `BA`. An identifier with one letter, such as IMPL-D, refers to the entry file.

The design is in three parts: [service and access](../design/analytics-dashboard-design-service-and-access.md), [pages](../design/analytics-dashboard-design-pages.md), and [endpoints](../design/analytics-dashboard-design-endpoints.md). The work tracker ticket 16 adds to the Sessions page is not part of this plan.

## Global Constraints

- The dashboard never listens beyond loopback without a password.
- Every request that changes something carries the header `X-Coworker-Dashboard: 1`; this is unchanged from the entry file.
- A read endpoint answers without a server error on an empty or new database.
- A value that was not recorded is returned as empty and shown as a dash, never as 0.
- Reading the lesson store from the dashboard never counts as a use of a lesson.
- Page modules build the page from text and never parse recorded text as markup.
- The older endpoints under `/api/` keep working unchanged.
- The Verify lines name tests at commit `aee499f`. The tests were read, not run, to write this part. No test opens the page in a browser, so each page task also needs the owner's check by hand: open every page and compare its figures with their sources.

## Acceptance Criteria

The work of this part is done when the tests named in the Verify lines pass and no blocking open question remains. No question raised by the three design parts is marked blocking. Two of them describe a requirement the code does not meet and need the owner's decision before the feature as a whole can be called done: QUES-BA (the page does not refresh itself, which the entry PRD's PRD-F requires) and QUES-BG (the session detail lacks the summary and statistics that PRD-G requires).

## IMPL-BA — Queries that report what the database holds

Correct the older queries: active sessions, zero-filled local calendar days, model totals, skill detail and timeline, failures from the recorded outcome; add `/api/file-summary` (DSGN-BO). Merged in PR #27 (commit `d75fd65`). The importer half of that pull request is IMPL-F of the [analytics listener plan](../../analytics-listener/impl-plan/analytics-listener-impl-plan-02-2026-12.md).

Depends on: nothing. Blocks: IMPL-BE.

Verify: `tests/python/test_dashboard.py` `test_skill_detail_matches_name_in_args`, `test_models_sums_are_not_multiplied_by_tool_calls`, `test_file_summary_counts_every_op`, `test_errors_use_the_error_flag_not_the_text`, and `test_no_get_route_returns_5xx` pass.

## IMPL-BB — Reading the lesson store without counting a use

Make the Evolution overview and the lesson list read the store by listing it (DSGN-BI, DSGN-BO). Merged in PR #29 (commit `125bc0f`).

Depends on: nothing. Blocks: IMPL-BE.

Verify: the three tests of `tests/python/test_evolution_mem0_reads.py` pass.

## IMPL-BC — Port 8099, the service unit, and the optional password

Change the default port, add the systemd user unit, add HTTP Basic Auth for every request, and refuse a non-loopback bind without a password (DSGN-BA, DSGN-BB, DSGN-BD). Merged in PR #30 (commit `7e545bf`). PR #47 (commit `742985a`) made the tests independent of a password in the developer's shell.

Depends on: nothing. Blocks: IMPL-BD.

Verify: `tests/python/test_cli.py` `test_analytics_dashboard_default_port_is_8099` passes, and `tests/python/test_dashboard_auth.py` `test_password_set_rejects_anonymous_with_a_login_prompt`, `test_right_credentials_pass`, `test_websocket_needs_credentials_too`, and `test_refuses_to_listen_publicly_without_a_password` pass. The unit file has no test.

## IMPL-BD — The lockout after wrong passwords

Count wrong passwords per address and answer with status 429 after ten within five minutes; document the separate clone for the service (DSGN-BC, DSGN-BD). Merged in PR #34 (commit `7891f52`).

Depends on: IMPL-BC. Blocks: nothing.

Verify: `tests/python/test_dashboard_auth.py` `test_too_many_wrong_passwords_lock_the_address_out`, `test_the_lockout_ends_after_the_window`, `test_requests_without_credentials_do_not_count_as_guesses`, and `test_a_few_typos_do_not_lock_out` pass.

## IMPL-BE — The rebuilt page and the `/api/v2/` endpoints

Build the page frame with ten pages and one filter bar, the query modules behind `/api/v2/`, the Memory page's evidence, and the page modules that replace the earlier single script; serve page files so that the browser checks them before reuse; build requests from the origin (DSGN-BF to DSGN-BI, DSGN-BK, DSGN-BL, DSGN-BM). Merged in PR #31 (commit `4056147`) and PR #32 (commit `6d8d8eb`).

Depends on: IMPL-BA and IMPL-BB. Blocks: IMPL-BF and IMPL-BG.

Verify: `tests/python/test_dashboard_v2.py` passes, in particular `test_every_v2_route_answers`, `TestPulse::test_error_rate_ignores_calls_without_an_outcome`, `TestMemoryRoi::test_an_unreadable_store_is_reported_not_zeroed`, `TestPageFiles::test_every_import_resolves`, `test_requests_are_built_from_the_origin`, and `test_static_files_must_be_revalidated`.

## IMPL-BF — The Rules page and the rule switch

Add the Rules page, the endpoint that lists the rules, and the endpoint that switches one rule and writes the change into the folders that take the rules (DSGN-BL, DSGN-BN). Merged in PR #35 (commit `d44cac8`) and PR #42 (commit `2784a67`). The rules file and the writing into folders belong to the [standing rules](../../standing-rules/design/standing-rules-design.md) feature.

Depends on: IMPL-BE. Blocks: nothing.

Verify: `tests/python/test_rules.py` `test_the_api_lists_rules_with_counts`, `test_the_api_switches_a_rule`, `test_the_switch_needs_the_dashboard_header`, and `test_switching_an_unknown_rule_is_a_404` pass.

## IMPL-BG — The Sessions table: the Cost column and column widths

Keep a long model name inside a fixed width so that it cannot push the Cost column out of view, and let the user set and reset the column widths of the Sessions table (DSGN-BJ). Merged in PR #71 (commit `0332387`) and PR #72 (commit `59e3922`).

Depends on: IMPL-BE. Blocks: nothing.

Verify: `tests/python/test_dashboard_v2.py` `TestPageFiles::test_a_long_model_id_cannot_widen_the_session_tables` and `TestPageFiles::test_the_sessions_table_has_columns_the_user_can_drag` pass. Both read source text; dragging, saving, and resetting widths are checked by hand in a browser.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created as a record of the work merged between `634adf1` and `aee499f`: IMPL-BA to IMPL-BG |
