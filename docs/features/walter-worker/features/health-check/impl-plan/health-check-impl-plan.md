---
feature: health-check
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Health Check — Implementation Plan

This plan was written after the code shipped. Each task records a unit of work that exists at commit `aee499f`, what it depends on, what it blocks, and the test that proves it. One task, the schedule, exists only as lines the owner added by hand on one machine. Behavior is defined in the [design](../design/health-check-design.md).

## Global Constraints

A check reports only what it looked at: it is skipped where it does not apply, and it never repairs or edits what it checks. Everything must work in cron's environment, where the search path is `/usr/bin:/bin` and `systemctl --user` cannot be used (ARD-B). A result never holds the output of pytest or ruff (ARD-G). A passing result adds no words to what the model reads at session start (ARD-F). The session-start hook's program is one single-quoted shell string, so the code added to it contains no single quote (the comment at `src/coworker/analytics/hooks/on-session-start.sh:38-39`).

## Acceptance Criteria

No open question of this feature is blocking. The feature is done when the tasks below are done, the pytest and bats cases in their Verify lines pass, and each open question in the [design](../design/health-check-design.md#open-questions) is fixed or explicitly accepted by the owner. PRD-L, the schedule, is met on a machine only after IMPL-E has been done there by hand (QUES-A).

## Execution order

IMPL-A and IMPL-B first; they depend on nothing and can proceed in parallel. IMPL-C joins them into the command and writes the result files. IMPL-D and IMPL-E both need those files to exist and can proceed in parallel after IMPL-C.

## IMPL-A — The quick checks

The four checks, each a function of the home folder that answers pass, fail, or does not apply: dashboard, hooks, session data, and Claude Code state (DSGN-B to DSGN-E). Depends on: nothing. Blocks: IMPL-C.

Verify: `tests/python/test_cli_check.py` `test_dashboard_port_comes_from_the_drop_in`, `test_dashboard_that_asks_for_a_password_is_up`, `test_hooks_fail_when_an_installed_machine_lists_none`, `test_session_data_passes_after_days_without_a_session`, `test_session_data_fails_when_transcripts_run_ahead_of_the_database`, and `test_claude_state_fails_when_only_mcp_servers_are_left` pass.

## IMPL-B — The test run

Run ruff and pytest in the source checkout with time limits, and reduce the outcome to the commit, the counts, and a verdict (DSGN-F). Depends on: nothing. Blocks: IMPL-C.

Verify: `tests/python/test_cli_check.py` `test_test_run_records_counts_and_never_the_output` and `test_test_run_that_times_out_is_a_failure` pass.

## IMPL-C — The command and the result files

Register `coworker check` and `coworker check --tests`, print one line per check, write each result by rename to its own file under `~/.coworker/status/`, and exit with status 1 on a failure (DSGN-A). Depends on: IMPL-A and IMPL-B. Blocks: IMPL-D and IMPL-E.

Verify: `tests/python/test_cli_check.py` `test_check_writes_the_result_and_exits_1_on_a_failure` and `test_check_exits_0_when_nothing_applies_or_all_pass` pass.

## IMPL-D — The session-start report

Read the two result files in the session-start hook and say one of four things: all passed, which checks failed, that the check stopped running, or that a result could not be read (DSGN-G). Depends on: IMPL-C. Blocks: nothing.

Verify: in `tests/hooks/on-session-start.bats`, the cases "says nothing about the harness check when it never ran", "a passing harness check is one line for the user and no words for the model", "a failing harness check names the checks and says it is not about this project", "a harness check that stopped running is reported as stopped, not as passed", and "an unreadable harness result does not lose the rest of the message" pass.

## IMPL-E — The schedule

Run the quick checks every half hour and the test run twice a day (DSGN-H). This task is not in the repository: on the owner's machine it is two crontab lines added by hand, and whether the installer should own it is QUES-A. Depends on: IMPL-C. Blocks: nothing.

Verify: no automated test. By hand, as the adversarial review's section 6 describes: run each line once with only `HOME` and `PATH=/usr/bin:/bin` set, and confirm that the file under `~/.coworker/status/` has a new time. PR #52 records one such run of both forms.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Written as a record of shipped work at `aee499f`, with Verify lines (ARD-I) |
