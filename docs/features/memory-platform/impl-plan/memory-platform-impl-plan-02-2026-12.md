---
feature: memory-platform
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Memory Platform — Implementation Plan, Part 2: November and December 2026

This page is a part of the [memory-platform implementation plan](memory-platform-impl-plan.md), which holds IMPL-A to IMPL-H. Like that plan, it was written after the code shipped. Tasks IMPL-I to IMPL-O record the work merged between commit `634adf1` and commit `aee499f`, each with the pull request that carried it and the tests that prove it. Tasks IMPL-P and IMPL-Q record four older commands that had no task. Behaviour is defined in the design parts: [feature notes](../design/memory-platform-design-feature-notes.md), [lesson quality](../design/memory-platform-design-lesson-quality.md), [data flows](../design/memory-platform-design-data-flows.md) and [other commands](../design/memory-platform-design-other-commands.md).

## Global Constraints

The constraints of the entry plan still hold: no memory step may stop a session, graph writes are atomic, and skill promotion needs human approval. Three more apply to the tasks below. A lookup that is not a recall must not change a lesson's use count (design DSGN-S). Nothing in these tasks writes `CLAUDE.local.md`; the notes for a feature have their own file (decision ARD-S). The SessionStart hook runs no search and calls no outside service (design DSGN-L).

## Acceptance Criteria

The tasks below are done when their Verify lines pass. The feature as a whole is not done while the blocking open questions of the entry plan are open. None of the questions QUES-Q to QUES-AC in the [open questions part](../design/memory-platform-design-open-questions.md) is blocking; each is fixed or explicitly accepted by the owner before the feature is called done.

## Execution order

IMPL-I, IMPL-J and IMPL-M depend on no other task on this page and can be done in any order. IMPL-K comes before IMPL-L, because the duplicate check exists to replace the merging that IMPL-K removed. IMPL-L comes before IMPL-N, because picking notes uses the search that does not count as a use. IMPL-N comes before IMPL-O, which saves and delivers what IMPL-N picks. IMPL-P and IMPL-Q record commands that shipped before `634adf1` and depend on nothing here. All tasks build on the entry plan's IMPL-A, the vector store and model client; IMPL-I, IMPL-K and IMPL-L also build on its IMPL-C, capture.

## IMPL-I — The audit line gives the reason for a failure

A failed capture appends the exception's type and message to its line in the audit log (DSGN-O, PRD-P). Shipped in PR #25, merged as `67434cf` on 2026-11-24. Depends on: nothing on this page. Blocks: nothing.

Verify: `tests/python/test_capture.py` `TestSessionEndErrorIsAudited` `test_exception_text_reaches_the_audit_log` passes.

## IMPL-J — The Qdrant server setting and the copy script

`COWORKER_QDRANT_URL` selects a Qdrant server; a script copies the folder store to the server; a service file and a setup guide are provided (DSGN-Q, PRD-Q). Shipped in PR #28, merged as `8ddabcf` on 2026-11-25. Depends on: nothing on this page. Blocks: nothing.

Verify: `tests/python/test_mem0_qdrant_url.py` passes (three tests), and `tests/python/test_migrate_mem0_to_qdrant_server.py` passes (two tests, skipped when `qdrant_client` is not installed).

## IMPL-K — Lessons stored as written, and lessons kept from a cut-off reply

Capture stores lessons with mem0's inference off, the extraction requests carry the lesson rules, and a reply that stops in the middle keeps its complete lessons (DSGN-M, DSGN-O, PRD-N, PRD-P). Shipped in PR #37, merged as `3ae48d5` on 2026-12-05. Depends on: nothing on this page. Blocks: IMPL-L.

Verify: `tests/python/test_capture.py` `TestLessonsAreStoredAsWritten` and `TestACutOffReplyKeepsItsCompleteLessons` pass.

## IMPL-L — The duplicate check, and a search that does not count as a use

Capture skips a lesson whose closest stored lesson scores 0.97 or more and records the session on the stored lesson. The vector-store search gains a setting that leaves use counts alone (DSGN-N, DSGN-S, PRD-O, PRD-S). Shipped in PR #41, merged as `756f1e5` on 2026-12-05. Depends on: IMPL-K. Blocks: IMPL-N.

Verify: `tests/python/test_capture.py` `TestDuplicateCheck` passes (six tests).

## IMPL-M — The search hint at session start

The SessionStart hook adds one paragraph that says how to search earlier notes, when capture has ever run on the machine. The `memory` skill forms the search from the task (DSGN-L, PRD-M). Shipped in PR #50, merged as `6619363` on 2026-12-05. Depends on: nothing on this page. Blocks: nothing.

Verify: `tests/hooks/on-session-start.bats` "says how to search earlier sessions when notes were captured" and "does not mention the notes on a machine that never captured any" pass.

## IMPL-N — Picking notes for a feature, and the preview command

`coworker memory feature-notes FEATURE` picks notes from the feature's projects, keeps what the user said, skips repeats, and prints the block without writing (DSGN-J, DSGN-K, PRD-K, PRD-L). Shipped in PR #53, merged as `c84f3ab`, and PR #54, merged as `ccdaab7`, both on 2026-12-05. Depends on: IMPL-L. Blocks: IMPL-O.

Verify: `tests/python/test_inject.py` `TestNotesForAFeature` passes (ten tests).

## IMPL-O — The notes file, the background refresh, and the notes at session start

`--write` saves the block to the feature's notes file in one step; `feature activate` and `feature start` run that in a detached process; the SessionStart hook gives up to five saved notes to the session; a file named `off` turns it off (DSGN-K, DSGN-L, PRD-K, PRD-M). Shipped in PR #55, merged as `36b678b` on 2026-12-05. Depends on: IMPL-N. Blocks: nothing.

Verify: `tests/python/test_inject.py` `TestNotesFile` and `TestFeatureNotesCommand` pass; `tests/python/test_cli.py` `TestFeatureActivate` and `tests/python/test_feature_worktree.py` `test_feature_start_activates_in_the_worktree` pass; and the five bats cases about picked notes in `tests/hooks/on-session-start.bats`, listed in TST-M, pass.

## IMPL-P — Record of `memory stats` and `memory metrics`

The two reporting commands exist at `aee499f` and had no task (DSGN-U, PRD-T, PRD-U). No pull request in this period changed them. Depends on: nothing on this page. Blocks: nothing.

Verify: `tests/python/test_cli.py` `TestMemoryMetricsCommand` and `tests/python/test_metrics.py` pass. `memory stats` has no test of its output (TST-T), so its half is verified only by reading the code.

## IMPL-Q — Record of `memory train` and `memory validate`

The two experimental commands exist at `aee499f` and had no task (DSGN-V, DSGN-W, PRD-V, PRD-W). No pull request in this period changed them. Depends on: nothing on this page. Blocks: nothing.

Verify: `tests/python/test_train.py` and `tests/python/test_validate.py` pass.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with IMPL-I to IMPL-O for PRs #25, #28, #37, #41, #50, #53, #54 and #55, and IMPL-P and IMPL-Q for four commands that had no task; commit `aee499f` |
