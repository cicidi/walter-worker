---
feature: core-cli
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Core CLI — Implementation Plan, part 03 (the shipped skills)

This is a part of the [implementation plan](core-cli-impl-plan.md). It records the work behind the [PRD part on the shipped skills](../prd/core-cli-prd-skills.md), written after the code. Identifiers continue from [part 02](core-cli-impl-plan-02-settings.md), which ends at IMPL-N.

## Global Constraints

No check runs a skill, asks a model or uses the network. A check that needs a checkout of the-super-lab is skipped without one, and does not fail.

## Acceptance Criteria

The five tasks are done, and the cases they name pass. No open question of this part blocks.

## Execution order

IMPL-O came first, because the schema decides the shape of every skill and of the file `skill new` writes. IMPL-Q depends on neither of the others.

## IMPL-O — The schema, its test and the scaffold

Status: done 2026-07-07 (commit `3c04eda`)

`skills/SCHEMA.md`, the test of the required fields, and `ww skill new` in the shape of the schema (DSGN-M, DSGN-O).

Depends on: IMPL-F. Blocks: IMPL-P.

Verify: TST-AC and TST-AI pass.

## IMPL-P — The shipped skills and the checks on their text

Status: done 2026-12-25 (commits `7c3ad43`, `cffd203`, `170f530`, `6da17ab`, `271e684`, `b40eaa4`, `27dc281`)

The skills in `skills/`, the tests of what their text names, and the tests of the-super-lab's skills (DSGN-L, DSGN-M, DSGN-N). The last commit added `tech-lead` and `worktree-lead`.

Depends on: IMPL-O. Blocks: nothing.

Verify: TST-AB, TST-AE, TST-AG and TST-AL pass.

## IMPL-Q — The record of a proposed and of an approved skill

Status: done 2026-12-14 (commits `789f005`, `363d13a`, `e8e2575`, `f87ce8b`)

The fields and status changes of a proposal, and the files of an approved skill (DSGN-P). The commands that use them are IMPL-F.

Depends on: nothing. Blocks: nothing.

Verify: TST-J and TST-AK pass.

## IMPL-S — The faults left in skills, sync and restore

The answers of QUES-Q, QUES-U, QUES-V, QUES-Y to QUES-AD and QUES-AF to QUES-AI.

Depends on: IMPL-R. Blocks: nothing.

Files: `src/coworker/cli.py`, `backup.py`, `config.py`, `models.py`, `settings.py`, `adapters/claude.py`, `memory/pending.py`, `dashboard/app.py`, `skills/SCHEMA.md`, `tests/python/`

Verify: TST-AR passes.

Status: done 2026-12-26 (PR #203)

## IMPL-T — A backup before a skill is refreshed

The answer to QUES-AJ.

Depends on: nothing. Blocks: nothing.

Files: `src/coworker/adapters/claude.py`

Verify: TST-AX passes.

Status: done 2026-12-26 (PR #201)

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | IMPL-O to IMPL-Q, a record of shipped work |
| 0.2 | 2026-12-26 | IMPL-S added |
| 0.3 | 2026-12-26 | IMPL-S is done |
| 0.4 | 2026-12-26 | IMPL-T added and done |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.4.2 | 2026-12-27 | Acceptance Criteria: five tasks, with IMPL-T |
