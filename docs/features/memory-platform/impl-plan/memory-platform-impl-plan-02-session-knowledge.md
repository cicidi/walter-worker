---
feature: memory-platform
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Memory Platform — Implementation Plan, part 02 (the knowledge commands)

This is a part of the [implementation plan](memory-platform-impl-plan.md). It splits IMPL-G there into the pieces of work that built the [PRD part on the knowledge commands](../prd/memory-platform-prd-session-knowledge.md), all of them shipped. Identifiers continue from the entry file, which ends at IMPL-S.

## Global Constraints

- The commands run only on request, never from a hook.
- No test sends a request: each test puts a stand-in in place of the model and uses a temporary database.

## Acceptance Criteria

The tasks are done and their Verify lines pass. QUES-X, a long session sent without its instruction, was closed by IMPL-X of the [entry file](memory-platform-impl-plan.md).

## Execution order

IMPL-T first, then IMPL-U and IMPL-V, which build on its module, and IMPL-W last, which changed what both of them had built.

## IMPL-T — Read a session and store its notes

**Status:** done 2026-06-12 (commit `5aa3871`)

The module that reads a session from the analytics database, lists the sessions of a window, and stores notes and cards (DSGN-L, DSGN-N, ARD-U).

**Depends on:** nothing
**Blocks:** IMPL-U, IMPL-V

Verify: TST-AD passes.

## IMPL-U — No card twice for a session

**Status:** done 2026-07-08 (commit `8cf4204`, PR #5)

The three-stage check for duplicate cards (DSGN-N, ARD-V).

**Depends on:** IMPL-T
**Blocks:** IMPL-W

Verify: TST-AF passes.

## IMPL-V — The two commands

**Status:** done 2026-09-25 (commit `9ad28ac`, PR #11)

`ww knowledge summarize` and `ww knowledge analyze`, a prompt that holds the session's text within a bound, and a `--since` value that is refused when it is not understood (DSGN-L, DSGN-M, DSGN-O, ARD-W).

**Depends on:** IMPL-T
**Blocks:** IMPL-W

Verify: TST-AA, TST-AB, TST-AH and TST-AL pass.

## IMPL-W — One model client and a shared row

**Status:** done 2026-12-16 (commits `9e23370` and `ca3db8e` of 2026-12-14, and `88a85aa`)

The duplicate question goes through the model client and no longer straight to DeepSeek. The commands say when no model may be asked. The notes no longer replace the whole row, which now also holds the outcome summary (DSGN-N, DSGN-O, ARD-J).

**Depends on:** IMPL-U, IMPL-V
**Blocks:** nothing

Verify: TST-AD, TST-AH and TST-AJ pass.

## IMPL-Y — The knowledge commands do what they say

QUES-T to QUES-V and QUES-Y to QUES-AB: the window uses real times, sessions with notes are skipped, the link of a card is stored, only stored cards are counted, and the skill describes the commands as they are.

Depends on: IMPL-X. Blocks: nothing.

Files: `src/coworker/analytics/knowledge.py`, `src/coworker/analytics/cli_knowledge.py`, `skills/knowledge/SKILL.md`

Verify: TST-AQ passes.

Status: done 2026-12-26 (PR #196)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created from the backfilled session-knowledge plan; its seven tasks are folded into the four pieces that the commits show |
| 0.2 | 2026-12-26 | IMPL-Y added |
| 0.3 | 2026-12-26 | QUES-X closed |
| 0.4 | 2026-12-26 | IMPL-Y done |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
