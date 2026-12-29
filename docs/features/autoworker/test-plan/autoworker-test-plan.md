---
feature: autoworker
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Auto-worker — Test Plan

Each case names the requirement from the [PRD](../prd/autoworker-prd.md) it covers and the pytest test that implements it at commit `a0f4ce0`. Agent starts are tested with the subprocess replaced, so no real Claude Code session runs.

## Test Cases

| ID | Covers | Case | Pytest test |
|---|---|---|---|
| **TST-A** | PRD-A | `run` without `--loop` does nothing | `tests/python/test_autoworker_engine.py` `test_without_loop_nothing_happens` |
| **TST-B** | PRD-B | The loop stops on its time budget and round cap | `tests/python/test_autoworker_engine.py` `test_the_loop_stops_at_its_round_cap`, `test_no_time_at_all_is_no_failure` |
| **TST-C** | PRD-C (partial) | The agent is started headless, in the given folder, with the time limit | `tests/python/test_autoworker_engine.py` `test_uses_the_headless_print_invocation` |
| **TST-D** | PRD-D | A missing `claude` command and a result marked as an error are failures with their reason; a failed round is recorded in the state file; a run whose rounds all failed exits 1, and one with a good round exits 0 | `tests/python/test_autoworker_engine.py` `test_missing_cli_does_not_report_success`, `test_the_reason_names_the_missing_cli`, `test_an_error_result_is_a_failure_with_its_reason`, `test_a_failed_round_is_recorded_and_all_failed_exits_non_zero`, `test_one_good_round_is_enough_to_exit_zero` |
| **TST-E** | PRD-E | An unknown phase is an error, failing tests exit non-zero, a clean run exits zero, a different project reads its own documents, and an unknown project is reported as having no PRD files instead of another project being read | `tests/python/test_cli.py` `test_unknown_phases_are_an_error`, `test_failing_tests_exit_non_zero`, `test_a_clean_run_exits_zero`, `test_a_different_project_reads_its_own_docs`, `test_an_unknown_project_says_so_rather_than_reading_another` |
| **TST-F** | PRD-F | Critical wrong-history entries reach the agent before the first round | No test yet |
| **TST-G** | PRD-C | Every run keeps its reports: a second run on the same day, a run past midnight, and a report that contains the word `in_progress` | `tests/python/test_autoworker_engine.py` `test_a_second_run_on_the_same_day_keeps_its_reports`, `test_a_run_over_midnight_stays_in_one_file`, `test_what_the_agent_wrote_is_not_changed` |
| **TST-H** | PRD-E | An empty `--phases` is an error; tests that do not end are reported | `tests/python/test_cli.py` `test_no_phase_at_all_is_an_error`, `test_tests_that_do_not_end_are_reported` |
| **TST-I** | PRD-C, PRD-E | Neither command writes into the project; two projects with one folder name have a file each; the agent is told the full path and may read it; the file has the date of this machine | `tests/python/test_autoworker_engine.py` `test_nothing_is_written_into_the_project`, `test_two_projects_with_one_folder_name_have_a_file_each`, `test_the_agent_is_told_where_the_file_is_and_may_read_it`, `test_the_file_has_the_date_of_this_machine`; `tests/python/test_cli.py` `test_without_output_the_report_is_in_the_home_folder` |

TST-C is partial. It checks only the command line, the working folder, and the time limit. It does not test that the specifications and the prior state reach the agent as context; that clause of PRD-C is met only partly (QUES-C).

Not covered today: the injection of the wrong-history (TST-F). `tests/python/test_autoworker_rules.py` and `test_autoworker_state.py` test code no command calls (QUES-F). The open questions are in the [design](../design/autoworker-design.md#open-questions).

## Test Execution Order

Run `test_autoworker_engine.py` first, then the `find-issues` classes in `test_cli.py`. The order does not matter for correctness; each test is independent.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. TST-F has no test and TST-C is partial, so PRD-F and the context clause of PRD-C are not verified by automation.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B |
| PRD-C | TST-C (partial); TST-G; TST-I |
| PRD-D | TST-D |
| PRD-E | TST-E; TST-H; TST-I |
| PRD-F | TST-F (no test yet) |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten with one case per requirement, mapped to pytest tests, untested behavior listed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: TST-C and TST-D marked partial with their untested clauses named; PRD-C and PRD-D listed as not verified by automation; Traceability shows coverage status (ARD-E) |
| 0.4 | 2026-12-26 | TST-A, TST-B and TST-D have tests; TST-G and TST-H added |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-28 | TST-I added: where the files of both commands are (ARD-F) |
