---
feature: autoworker
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Auto-worker — Implementation Plan, Part 2: The Polish-Loop Scripts

This page is a part of the [auto-worker implementation plan](autoworker-impl-plan.md), which holds IMPL-A to IMPL-C. Like that plan, it was written after the code shipped. IMPL-D and IMPL-E record two scripts that exist at commit `aee499f` and had no task. Behaviour is defined in the [polish-loop design part](../design/autoworker-design-polish-loop.md).

Between commit `634adf1` and commit `aee499f` one merged change touched this feature's behaviour: walter-worker PR #24, merged as `8a83dc3`, changed the driver's default model (decision ARD-F). It is recorded under IMPL-D. The Python code of `coworker run` and `coworker find-issues` did not change in that period.

## Global Constraints

The driver must stop on its cycle cap, and each cycle has a time limit. The test gate is a plain script: its answer does not depend on a model. Neither script creates commits, branches or pushes.

## Acceptance Criteria

The two tasks are done when their Verify lines pass. Both Verify lines name tests that are still to be written, so neither task is verified today. None of the open questions QUES-K to QUES-Q in the design part is blocking; each is fixed or explicitly accepted by the owner before the polish loop is called done. If the owner decides to remove the scripts (QUES-Q), both tasks are withdrawn.

## Execution order

IMPL-D and IMPL-E depend on nothing and on no task of the entry plan. They can be done in either order.

## IMPL-D — The polish-loop driver

`scripts/polish-loop-driver.sh`: one OpenCode manager session per cycle, the interval, the cycle cap, the stop file, the halt marker, the per-cycle time limit, and the log (DSGN-E, PRD-G). First shipped in commit `c26e4ab` on 2026-07-08; the time limit in `02b8799`; the default checkout in `640d173` (ARD-G); the default model in PR #24, merged as `8a83dc3` (ARD-F). Depends on: nothing. Blocks: nothing.

Verify: a bats test, still to be written as TST-G, passes. It puts a stand-in `opencode` command first on the path, sets `POLISH_REPO` to a temporary folder and `POLISH_INTERVAL` to 0, and checks that the driver stops at `POLISH_MAX_CYCLES`, stops when `.polish-loop-stop` exists, stops when the state file holds `LOOP-HALT: no actionable tasks`, and logs `rc=` for each cycle.

## IMPL-E — The polish-loop test gate

`scripts/polish-loop-qa.sh`: pytest, the protected-marker check and the secret check, each with its exit status (DSGN-F, PRD-H). First shipped in commit `c26e4ab` on 2026-07-08; the protected-marker check narrowed to removed lines in `abc3c5b` (ARD-H). Depends on: nothing. Blocks: nothing.

Verify: a bats test, still to be written as TST-H, passes. In a temporary repository with a branch named `fix/fix-plan-round1`, it checks exit status 0 for a clean change, a non-zero status for a failing test, 2 for a commit that removes a `PROTECTED:` marker line from a Markdown file, and 3 for a commit that adds a line such as `api_key = "abcdefgh1234"`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with IMPL-D and IMPL-E for the polish-loop scripts at `aee499f`; PR #24 recorded |
