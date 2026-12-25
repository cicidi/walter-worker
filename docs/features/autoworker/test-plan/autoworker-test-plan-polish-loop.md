---
feature: autoworker
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Auto-worker — The Polish-Loop Scripts (Test Plan)

This page is a part of the [auto-worker test plan](autoworker-test-plan.md). It lists one case for each requirement of the [polish-loop PRD part](../prd/autoworker-prd-polish-loop.md). At commit `aee499f` neither script has a test: a search of `tests/` for `polish-loop` finds nothing. Each case therefore says what a test would have to show. The repository's other shell scripts are tested with bats, a test tool for shell scripts, under `tests/hooks/`; the cases below assume the same tool.

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| TST-G | PRD-G | With a stand-in for the `opencode` command and an interval of 0, the driver stops at the cycle cap; stops before the next cycle when the stop file exists; stops when the state file holds the halt marker; cuts off a cycle that outlasts its time limit; and writes each cycle's start, end and exit status to the log | No test yet |
| TST-H | PRD-H | In a temporary repository with a base branch, the gate exits 0 on a clean change with passing tests; exits non-zero when a test fails; exits 2 when a commit removes a `PROTECTED:` marker line from a Markdown file, and 0 when a new file adds one; and exits 3 when a commit adds a line that looks like a secret | No test yet |

Not covered by these cases, because the behaviour is an open question and not a requirement: a missing prompt file (QUES-K), a missing base branch (QUES-L), uncommitted changes (QUES-M), the clash of exit statuses (QUES-N), and the driver's own exit status (QUES-P). The open questions are in the [design part](../design/autoworker-design-polish-loop.md#open-questions). TST-H cannot be written against the script as it is without creating a branch named `fix/fix-plan-round1` in the temporary repository, because the base branch is fixed in the script.

## Test Execution Order

The two cases are independent and can run in either order. Neither needs a model, a key or a network.

## Expected Pass Threshold

When the tests exist, both must pass; the threshold is 100%. Today there is no test, so PRD-G and PRD-H are not verified by automation. They were checked only by reading the scripts.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-G | TST-G (no test yet) |
| PRD-H | TST-H (no test yet) |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with TST-G and TST-H; no test exists at `aee499f` |
