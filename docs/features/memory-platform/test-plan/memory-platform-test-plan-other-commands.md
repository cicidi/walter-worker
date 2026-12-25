---
feature: memory-platform
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Reporting, Training and Validation Commands (Test Plan)

This page is a part of the [memory-platform test plan](memory-platform-test-plan.md). Each case names the requirement from the [other-commands PRD part](../prd/memory-platform-prd-other-commands.md) it covers and the test that implements it at commit `aee499f`. The tests named below replace the vector store, the language model and the `claude` command with stand-ins, so they start no real session and need no key. The tests were read, not run, when this page was written.

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| TST-T | PRD-T | `memory stats` prints the graph's size and edge health | No test of its output. `tests/python/test_cli.py` `TestMemorySubcommands`: `test_all_documented_commands_are_registered` and `test_each_command_has_help` check only that the command exists and prints help. |
| TST-U | PRD-U | `memory metrics` prints the report, a machine with no data scores 0, and the score comes from the analytics database and not from the metrics file | `tests/python/test_cli.py` `TestMemoryMetricsCommand`: `test_metrics_prints_the_report`; `tests/python/test_metrics.py` `TestMetricsReport`: `test_report_generates`; `TestAScoreWithNoDataIsZero`: `test_no_data_scores_zero`, `test_recorded_metrics_no_longer_drive_the_score` |
| TST-V | PRD-V | An empty database processes nothing, sessions that already have lessons are skipped, the limit is respected, a database error is handled, a staged skill names its source session and can be approved, and staging respects the daily limit | `tests/python/test_train.py` `TestTrainingPipeline`: `test_empty_db_returns_zero`, `test_skip_existing_entries`, `test_limit_respected`, `test_db_error_handled`; `TestTrainingStagesApprovableSkills`: `test_staged_skill_carries_source_session`, `test_staged_skill_can_be_approved`, `test_training_respects_the_circuit_breaker`; `tests/python/test_cli.py` `TestMemorySubcommands`: `test_train_is_reachable_by_name` |
| TST-W | PRD-W | Each run uses the headless form of the `claude` command, and a failed run gives an inconclusive verdict and not a comparison | `tests/python/test_validate.py` `TestAgentInvocation`: `test_uses_the_headless_print_invocation`, `test_a_failed_agent_run_is_not_reported_as_a_verdict`; `TestRunValidation`: `test_basic_run` |

`test_training_respects_the_circuit_breaker` is also named by TST-F of the entry test plan. `tests/python/test_engine.py` tests the extraction step that training uses; two of its tests call DeepSeek and the real store and are skipped without a key, so no case here relies on them.

Not covered today: the output of `memory stats` (TST-T has no test), the report file and the exit status of `memory train`, the options that have no effect (QUES-AA), the seven rates of `memory metrics` (QUES-Y), and a real comparison by `memory validate`. The open questions are in the [design](../design/memory-platform-design-open-questions.md).

## Test Execution Order

The cases are independent and can run in any order.

## Expected Pass Threshold

Every test named in a case must pass; the threshold is 100%. TST-T has no test of the command's output, so PRD-T is not verified by automation.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-T | TST-T (no test of the output) |
| PRD-U | TST-U |
| PRD-V | TST-V |
| PRD-W | TST-W |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with TST-T to TST-W, mapped to the tests at `aee499f` |
