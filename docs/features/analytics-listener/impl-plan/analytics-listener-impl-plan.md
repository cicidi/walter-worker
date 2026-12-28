---
feature: analytics-listener
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Analytics Listener — Implementation Plan

This plan was written after the code shipped. Each task records a unit of work that exists at commit `634adf1`, what it depends on, what it blocks, and the test that proves it. Behavior is defined in the [design](../design/analytics-listener-design.md).

## Global Constraints

A hook must not stop or noticeably slow a session; its writes ignore failure. Nothing leaves the machine. The database schema is created and migrated on every connection, so readers never handle a missing database.

## Acceptance Criteria

The feature is not done while any blocking open question is open: QUES-A (secret redaction), QUES-I (hook tool results never reach the database), and QUES-K (pruning hook data that was never imported). Beyond that, it is done when the tasks below are done, their Verify lines pass, and every other open question is fixed or explicitly accepted by the owner.

## Execution order

IMPL-A, IMPL-C, and IMPL-E depend on nothing and can proceed in parallel; IMPL-A goes first among the hook work, because every hook writes through it. IMPL-D comes next, because it depends on IMPL-A and IMPL-C: it reads what the hooks wrote into the schema IMPL-C defines. IMPL-C does not use the hook files, so it does not wait for IMPL-A. IMPL-B comes last: it depends on IMPL-A, and its stop hook runs the importer from IMPL-D. IMPL-F and IMPL-G, later fixes, depend on IMPL-D.

## IMPL-A — Session files

Create the session directory and `session.yaml`, keep the sequence counter under a lock, quarantine records without a session id, and append JSON lines that ignore write failures (DSGN-A, DSGN-B). Depends on: nothing. Blocks: IMPL-B and IMPL-D.

Verify: `tests/analytics/test_hooks.py` `test_session_yaml_is_valid_when_cwd_contains_a_quote`, `test_prompt_content_is_json_escaped`, and `test_parallel_tool_calls_get_valid_unique_seqs` pass.

## IMPL-B — Event hooks

The prompt, before-tool, after-tool, and stop hooks with their payload parsing; the stop hook and the session-end hook also import the transcript (DSGN-A, DSGN-C). Depends on: IMPL-A and IMPL-D. Blocks: nothing.

Verify: `tests/analytics/test_hooks.py` `test_user_prompt_is_recorded` and `test_each_hook_starts_at_most_one_interpreter` pass, and `tests/hooks/on-stop.bats` and `tests/hooks/on-session-end.bats` pass. The interpreter test only counts the text `python3 -c` in each `on-*.sh` file, so it counts neither the interpreter `common.sh` starts nor `record.py` (DSGN-B).

## IMPL-C — Database and migrations

The schema, the path override, and the migrations including the `initiative` to `feature` rename (DSGN-C). Depends on: nothing. Blocks: IMPL-D.

Verify: `tests/python/test_db_migration.py` `test_rename_migrates_column_and_preserves_rows`, `test_rename_migration_is_idempotent`, and `test_fresh_database_has_token_columns` pass.

## IMPL-D — Importers

Hook-directory import, Claude Code transcript import, OpenCode metadata import, and the `once` and `daemon` loops (DSGN-C). Depends on: IMPL-A and IMPL-C. Blocks: IMPL-B, IMPL-F, IMPL-G, IMPL-H and the [analytics dashboard](../../ui/features/web-dashboard/impl-plan/web-dashboard-impl-plan.md), which reads the database.

Verify: `tests/python/test_import_data.py` `test_import_session_basic` and `test_import_session_pre_and_post_merge` pass, and `tests/python/test_auto_import.py` `test_import_claude_jsonl_basic`, `test_import_claude_jsonl_reimport_appends_without_double_counting`, `test_run_once_hooks_skips_dot_and_underscore_dirs`, `test_run_daemon_one_iteration`, `test_the_end_of_a_session_catches_up_on_interrupted_turns`, and `test_a_session_in_which_nothing_happened_is_not_stored` pass.

## IMPL-E — Correction detector

Score prompts and write draft traces (DSGN-D). Depends on: nothing. Blocks: nothing.

Verify: TST-F. `tests/python/test_correction_detector.py` `test_correction_detected` passes, and the negative tests run the detector, since PR #51 (`78f0335`) fixed the hook path the tests ran (QUES-G).

## IMPL-F — Skill calls of hook records

Status: done 2026-12-25 (walter-worker PR #144, commit `99b4fbe`)

The hook importer reads a skill's name from the field Claude Code sends, and counts each skill call once across imports (DSGN-C). Depends on: IMPL-D. Blocks: nothing.

Verify: TST-N passes.

## IMPL-G — UTC for tool calls of hooks, and no folder of OpenCode

Status: done 2026-12-26 (PR #201)

The answers to QUES-R and QUES-S. Depends on: IMPL-D. Blocks: nothing.

Files: `src/coworker/analytics/import_data.py`, `.opencode/coworker-analytics/`

Verify: TST-V and TST-W pass.

## IMPL-H — Sessions of Codex

Status: done 2026-12-28 (cicidi/walter-worker#251)

The importer of DSGN-G, and the command that resumes such a session. Depends on: IMPL-D. Blocks: IMPL-I.

Files: `src/ww/analytics/codex.py`, `src/ww/analytics/auto_import.py`, `src/ww/cli_analytics.py`, `src/ww/dashboard/resume.py`

Verify: TST-Z passes.

## IMPL-I — Codex on the Live page, in summaries, handoffs and lessons

Status: done 2026-12-28 (cicidi/walter-worker#251)

DSGN-H. Depends on: IMPL-H. Blocks: nothing.

Files: `hooks/codex.json`, `.codex-plugin/plugin.json`, `src/ww/analytics/hooks/`, `src/ww/dashboard/live.py`, `src/ww/handoff.py`, `src/ww/memory/capture.py`, `src/ww/analytics/outcome.py`

Verify: TST-AA passes.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten as a record of shipped work with Verify lines; added Acceptance Criteria (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: one dependency for IMPL-C, IMPL-A's Blocks list corrected, IMPL-E added to the order, blocking questions QUES-I to QUES-K added to Acceptance Criteria, test limits stated (ARD-E) |
| 0.4 | 2026-11-24 | PRs #22 and #23: counter lock, stop-hook import (IMPL-B now depends on IMPL-D), new tests; QUES-J left the done bar; QUES-P added; commit `634adf1`; Depends on and Blocks labels |
| 0.5 | 2026-12-14 | IMPL-B and IMPL-D: import at the end of a session |
| 0.6 | 2026-12-25 | IMPL-F: skill calls of hook records (walter-worker PR #144) |
| 0.7 | 2026-12-25 | IMPL-E Verify: the detector's tests pass since PR #51 |
| 0.8 | 2026-12-26 | IMPL-G added and done |
| 0.8.1 | 2026-12-27 | Acceptance Criteria: QUES-P is closed and no longer blocks |
| 0.9.0 | 2026-12-28 | IMPL-H added and done |
| 0.10.0 | 2026-12-28 | IMPL-I added and done |
