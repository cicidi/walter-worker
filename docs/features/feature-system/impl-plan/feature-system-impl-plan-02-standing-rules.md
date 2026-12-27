---
feature: feature-system
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Feature System — Implementation Plan, part 02 (the standing rules)

This is a part of the [implementation plan](feature-system-impl-plan.md). It records the tasks that built the [PRD part on the standing rules](../prd/feature-system-prd-standing-rules.md). Identifiers continue from the entry file, which ends at IMPL-N.

## Global Constraints

- Only rules that are switched on reach a project folder.
- A write to a `CLAUDE.local.md` changes only the rules block, and a write to the rules file only one flag (PRD-AA). IMPL-S of the [entry file](feature-system-impl-plan.md) closed the gaps.
- No test reads the developer's rules file or writes into a real project folder (DSGN-P).

## Acceptance Criteria

Both tasks are done. The questions about the standing rules are closed: QUES-M, QUES-N and QUES-S by IMPL-S, QUES-O to QUES-R by IMPL-U.

## Execution order

IMPL-O came first, because the folder sweep of IMPL-P uses its rules file, block and switch.

## IMPL-O The rules file, the block and the Rules page

Status: done 2026-12-05 (walter-worker PR #35, commit `d44cac8`)

`src/coworker/rules.py` reads and saves the rules, sets one flag, and builds the block. Activation writes the block. The dashboard lists the rules and switches one (DSGN-L, DSGN-M, DSGN-N). Every test gets its own rules file (DSGN-P). The setting `hooks.rules_file` came later, with IMPL-N of the [core CLI](../../core-cli/impl-plan/core-cli-impl-plan-02-settings.md).

Depends on: IMPL-B.

Blocks: IMPL-P.

Verify: TST-Z to TST-AC, TST-AE and TST-AF pass.

## IMPL-P A switch reaches the folders that take the rules

Status: done 2026-12-05 (walter-worker PR #42, commit `2784a67`)

After a switch, `sync_rules` in `src/coworker/adapters/claude.py` writes the block again in each checkout and worktree that takes the rules, and the page says how many folders were written (DSGN-O). Every test gets its own project catalog (DSGN-P).

Depends on: IMPL-O.

Blocks: none.

Verify: TST-AG and TST-AH pass.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Record of the shipped work of PRs #35 and #42, starting from the draft in PR #141 |
| 0.2 | 2026-12-26 | IMPL-S closed QUES-M, QUES-N and QUES-S |
| 0.3 | 2026-12-26 | IMPL-U closed QUES-O to QUES-R |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
