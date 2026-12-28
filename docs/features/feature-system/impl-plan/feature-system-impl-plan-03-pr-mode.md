---
feature: feature-system
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Feature System — Implementation Plan, part 03 (the PR mode)

This is a part of the [implementation plan](feature-system-impl-plan.md). It records the tasks that built the [PRD part on the PR mode](../prd/feature-system-prd-pr-mode.md). Identifiers continue from [part 02](feature-system-impl-plan-02-standing-rules.md), which ends at IMPL-P.

## Global Constraints

- The hooks use only Python's standard library.
- Nothing about the mode is written into a repository (PRD-AJ).
- No command of walter-worker switches the mode; only the user does (ARD-S).

## Acceptance Criteria

All three tasks are done, and every case of the [test plan part](../test-plan/feature-system-test-plan-pr-mode.md) passes. QUES-T to QUES-Z are answered and built.

## Execution order

IMPL-Q came first. IMPL-R widened what its gate finds, and IMPL-T closed the gaps known after that.

## IMPL-Q The PR mode

Status: done 2026-12-26 (walter-worker PR #177, commit `6a54d076`)

`pr_mode.py` keeps the modes, carries out `/pr-mode` and judges the calls. The two hooks call it, the status line shows the mode, and the skill `pr-mode` makes the command known (DSGN-Q to DSGN-U). The skill `walter-worker-fix` follows the mode.

Depends on: none.

Blocks: IMPL-R.

Verify: TST-AO to TST-AW pass, and TST-AX by hand.

## IMPL-R More forms of the call are found

Status: done 2026-12-26 (walter-worker PR #180, commit `78426bab`)

Shell scripts are read before they run, in the forms DSGN-T names. Calls through a pipe into a shell, a here-document or a program that starts another one are found, and so are more ways of switching the mode (DSGN-S, DSGN-T).

Depends on: IMPL-Q.

Blocks: IMPL-T.

Verify: TST-AO, TST-AP, TST-AQ and TST-AU pass.

## IMPL-T The known gaps of the PR mode

Status: done 2026-12-26 (PR #198)

This task builds what the answers to QUES-T to QUES-Z in the [design](../design/feature-system-design.md#open-questions) say (cicidi/agent-job-tracker#135 to #142).

Depends on: IMPL-R.

Blocks: none.

Verify: TST-BF passes.

## IMPL-W The two checks in Codex

Status: done 2026-12-27 (959d8901)

The feature gate reads the patches of Codex, and the PR mode refuses there what it asks in Claude Code (DSGN-G, DSGN-S, ARD-Y; cicidi/walter-worker#251).

Depends on: none.

Blocks: IMPL-X.

Verify: TST-BN passes.

## IMPL-X The two checks in OpenCode

Status: done 2026-12-28 (54886121, 03032b36)

The two hook scripts know a call of OpenCode, and the plugin of OpenCode calls them (DSGN-G, DSGN-R, DSGN-S, ARD-Z; cicidi/walter-worker#273).

Depends on: IMPL-W.

Blocks: walter-worker IMPL-V.

Verify: TST-BO passes.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Record of the shipped work of PRs #177 and #180 |
| 0.2 | 2026-12-26 | IMPL-T added |
| 0.3 | 2026-12-26 | IMPL-T is done |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.4.0 | 2026-12-27 | IMPL-W added and done |
| 0.5.0 | 2026-12-28 | IMPL-X added |
| 0.5.1 | 2026-12-28 | IMPL-X is done |
