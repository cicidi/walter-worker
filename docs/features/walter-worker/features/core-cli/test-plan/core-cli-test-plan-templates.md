---
feature: core-cli
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Core CLI — Test Plan: templates

This part belongs to the [test plan](core-cli-test-plan.md). It lists the cases that check the template text described in the [design part](../design/core-cli-design-templates.md), with the test that implements each at commit `aee499f`. The requirements they cover, PRD-B and PRD-I, are in the [PRD](../prd/core-cli-prd.md).

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| TST-AC | PRD-I | A global `CLAUDE.md` created from the template contains the sentence "Act when you are over 80% confident" | `tests/setup/test_install.bats` "creates global CLAUDE.md when missing" |
| TST-AD | PRD-B | The local template's `State:` line names `docs/state/todo.md`, the file the session-start hook reads | `tests/python/test_templates.py` `TestLocalTemplate::test_state_points_at_the_todo_file_session_start_reads` |

Not covered by any test today: the wording of the "Fix walter-worker Itself" section after PR #47, and what `upgrade` does to an existing file whose Golden Rule section still has the heading from before PR #39 (QUES-AB in the [file safety design part](../design/core-cli-design-file-safety.md#open-questions)).

## Test Execution Order

The two cases are independent. TST-AC is a bats case (bats is the test runner for shell scripts) that runs the real installer against a temporary home directory; TST-AD is a pytest case that reads the template in memory. Either can run first.

## Expected Pass Threshold

Both cases must pass; the threshold is 100%.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-B | TST-AD |
| PRD-I | TST-AC |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with TST-AC and TST-AD for the template text of PRs #39 and #48, from the tests at `aee499f` |
