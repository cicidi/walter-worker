---
feature: memory-platform
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Where Data Is Stored and Where It Is Sent (Test Plan)

This page is a part of the [memory-platform test plan](memory-platform-test-plan.md). Each case names the requirement from the [data-flows PRD part](../prd/memory-platform-prd-data-flows.md) it covers and the test that implements it at commit `aee499f`. The tests replace mem0 with a stand-in, or use Qdrant stores held in a temporary folder and in memory. None starts a Qdrant server or calls an outside service. The tests were read, not run, when this page was written.

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| TST-Q | PRD-Q | The variable selects the server, no variable keeps the folder, and an explicit folder wins over the variable. The copy moves every point with its vectors and fields, and a second run adds new folder points and keeps points that exist only on the server. | `tests/python/test_mem0_qdrant_url.py` `test_url_env_selects_the_server`, `test_no_env_keeps_the_embedded_store`, `test_explicit_path_wins_over_env`; `tests/python/test_migrate_mem0_to_qdrant_server.py` `test_copies_every_point_with_vectors_and_payload`, `test_rerun_adds_new_local_points_and_keeps_server_only_ones` |
| TST-R | PRD-R | The list of what leaves the machine matches the code | No test; checked by reading the code at `aee499f` (design DSGN-R). Two facts in the list do have tests: capture makes no second model call per lesson (`tests/python/test_capture.py` `test_session_end_lessons_skip_mem0_inference`), and mem0's telemetry is off unless the user opted in (`tests/python/test_mem0_client.py` `TestTelemetryDoesNotOpenDuplicatePostHogClients`: `test_it_is_off_unless_the_user_opted_in`, `test_an_explicit_opt_in_is_left_alone`). |
| TST-S | PRD-S | The duplicate check, the feature-notes search, a listing, and the dashboard's Evolution page do not change use counts | `tests/python/test_capture.py` `test_the_check_does_not_count_as_a_use`, `test_search_skips_use_tracking_when_asked`; `tests/python/test_inject.py` `test_searches_only_the_features_projects_and_does_not_count_as_a_use`; `tests/python/test_mem0_client.py` `TestListEntries`: `test_does_not_update_entries`; `tests/python/test_evolution_mem0_reads.py` `test_overview_counts_every_agent_entry_past_1000`, `test_experiences_list_does_not_search_and_is_newest_first` |

The two migration tests are skipped when the `qdrant_client` package is not installed. Not covered today: a real Qdrant server, a server that is stopped (QUES-U), two processes that use different stores (QUES-U), a server address on another machine (QUES-T), the migration script's command line and exit status, and the going-back step. The open questions are in the [design](../design/memory-platform-design-open-questions.md).

## Test Execution Order

Run `tests/python/test_mem0_qdrant_url.py` and `tests/python/test_migrate_mem0_to_qdrant_server.py` first, because the other tests assume a vector-store client can be built. Then run the use-count tests in any order.

## Expected Pass Threshold

Every test named in a case must pass; the threshold is 100%. A skipped migration test counts as not run, so a run without `qdrant_client` does not verify the copy. TST-R has no test of the whole list, so PRD-R is verified only by review.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-Q | TST-Q |
| PRD-R | TST-R (by review; two partial tests) |
| PRD-S | TST-S |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with TST-Q, TST-R and TST-S, mapped to the tests at `aee499f` |
