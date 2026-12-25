---
feature: health-check
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Health Check — Test Plan

Each case names the requirement from the [PRD](../prd/health-check-prd.md) it covers and the test that implements it at commit `aee499f`. The pytest tests are in `tests/python/test_cli_check.py`; they give each check a temporary folder in place of the home folder. The bats tests (bats is a test tool for shell scripts) are in `tests/hooks/on-session-start.bats`; they run the session-start hook with a temporary home folder and result files of a chosen age.

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| **TST-A** | PRD-A | With one failing check the command prints `FAILED` with the check's name, writes the result with only the checks that ran, and exits 1; with nothing to check it exits 0 | pytest `test_check_writes_the_result_and_exits_1_on_a_failure`, `test_check_exits_0_when_nothing_applies_or_all_pass` |
| **TST-B** | PRD-B | The dashboard check is skipped without a service file, reads the port from a drop-in, counts a 401 reply as up, and fails when nothing answers | pytest `test_dashboard_is_skipped_without_a_unit`, `test_dashboard_port_comes_from_the_drop_in`, `test_dashboard_that_asks_for_a_password_is_up`, `test_dashboard_that_does_not_answer_is_down` |
| **TST-C** | PRD-C | The hooks check passes when every listed file exists, fails when a listed file is gone, fails on an installed machine that lists none, and is skipped on a machine that never installed | pytest `test_hooks_pass_when_every_listed_file_exists`, `test_hooks_fail_when_a_listed_file_is_gone`, `test_hooks_fail_when_an_installed_machine_lists_none`, `test_hooks_are_skipped_on_a_machine_that_never_installed` |
| **TST-D** | PRD-D | The session-data check is skipped without transcripts, passes when the transcript and the stored message are both a week old, fails when the transcript is five hours ahead, and fails without a database | pytest `test_session_data_is_skipped_without_transcripts`, `test_session_data_passes_after_days_without_a_session`, `test_session_data_fails_when_transcripts_run_ahead_of_the_database`, `test_session_data_fails_without_a_database` |
| **TST-E** | PRD-E | The state check fails when only MCP servers are left and when the file does not parse, passes with Claude Code's own keys, and is skipped without the file | pytest `test_claude_state_fails_when_only_mcp_servers_are_left`, `test_claude_state_fails_on_a_file_that_does_not_parse`, `test_claude_state_passes_with_claude_codes_own_keys`, `test_claude_state_is_skipped_without_the_file` |
| **TST-F** | PRD-F | The test run records the commit, the ruff verdict, and the counts, a secret in pytest's output does not appear in the result, and a run that times out is a failure | pytest `test_test_run_records_counts_and_never_the_output`, `test_test_run_that_times_out_is_a_failure` |
| **TST-G** | PRD-F | `coworker check --tests` finds its checkout, refuses a folder without `tests`, runs the real tools, and changes no source file | No test yet; the two tests of TST-F replace the commands with canned results |
| **TST-H** | PRD-G | The quick run writes `harness-check.json` with a time within a minute of now | pytest `test_check_writes_the_result_and_exits_1_on_a_failure` |
| **TST-I** | PRD-G | An interrupted write leaves the old result readable, `--tests` writes `harness-tests.json`, and neither form changes the other's file | No test yet; checked by reading `src/coworker/cli_check.py:190-226` |
| **TST-J** | PRD-H | With no result file the hook says nothing about the check; with two fresh passing results the user gets one line and the model gets no words | bats "says nothing about the harness check when it never ran", "a passing harness check is one line for the user and no words for the model" |
| **TST-K** | PRD-I | A failure names the failed quick check and `tests`, leaves out a check that passed, and carries the reminder that it is not about this project; the sentence comes before the picked notes | bats "a failing harness check names the checks and says it is not about this project", "the picked notes come last, so a failing harness check is not glued onto a note" |
| **TST-L** | PRD-J | A quick result three hours old is reported as stopped and shows no pass line; a result file that does not parse yields the could-not-be-read sentence and keeps the rest of the message | bats "a harness check that stopped running is reported as stopped, not as passed", "an unreadable harness result does not lose the rest of the message" |
| **TST-M** | PRD-I | When only the test run failed, the sentence carries the test run's time | No test yet; fails today (QUES-E) |
| **TST-N** | PRD-J | When one result file cannot be read and the other holds a failure, the failure is still named | No test yet; fails today, by reading the code (QUES-F) |
| **TST-O** | PRD-D | A reply that runs longer than two hours does not fail the session-data check | No test yet; fails today, by reading the code (QUES-C) |
| **TST-P** | PRD-K | Both forms of the command work with only `HOME` and `PATH=/usr/bin:/bin` set | No automated test; run once by hand for PR #52 |
| **TST-Q** | PRD-L | The quick checks run every half hour and the test run twice a day without the user starting them | No test; nothing in the repository schedules the check (QUES-A) |

Not covered today: the command path of `--tests` (TST-G); a test result older than 36 hours; one file stale while the other holds a fresh failure; a result file that holds valid JSON which is not an object; a skipped check and a machine where every check is skipped being shown as passed (QUES-D); a dashboard service file whose port is written as `--port=N`; a hook path written with `~` or `$HOME`; ruff missing or timing out, and `git` failing (QUES-G); an unexpected error inside a check (QUES-I); and whether Claude Code displays the pass line (QUES-B). The open questions are in the [design](../design/health-check-design.md#open-questions).

## Test Execution Order

Run `tests/python/test_cli_check.py` first: the four checks, then the command, then the test run. Then run `tests/hooks/on-session-start.bats`, which needs the `bats` command. The two suites share no state, so either can also run alone. The scheduled test run of this feature executes the pytest suite only, so the bats cases are checked by continuous integration and by hand, not by the schedule.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. TST-G, TST-I, TST-P, and TST-Q have no automated test: PRD-K and PRD-L are verified only by hand, and PRD-L is not met by the repository itself (QUES-A). TST-M, TST-N, and TST-O have no test and would fail today; they are tied to the non-blocking QUES-E, QUES-F, and QUES-C.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B |
| PRD-C | TST-C |
| PRD-D | TST-D, TST-O |
| PRD-E | TST-E |
| PRD-F | TST-F, TST-G |
| PRD-G | TST-H, TST-I |
| PRD-H | TST-J |
| PRD-I | TST-K, TST-M |
| PRD-J | TST-L, TST-N |
| PRD-K | TST-P |
| PRD-L | TST-Q |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Written with one or more cases per requirement, mapped to the pytest and bats tests at `aee499f`; untested behavior listed (ARD-I) |
