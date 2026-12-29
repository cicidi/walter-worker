---
feature: core-cli
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Core CLI — Implementation Plan

This plan was written after the code shipped. Each task records a unit of work that exists at commit `634adf1`, what it depends on, what it blocks, and the test that proves it. Behavior is defined in the [design](../design/core-cli-design.md).

## Global Constraints

No configuration command makes a network call. A command that overwrites a user-visible file takes a backup first (ARD-C). Settings files are merged, never replaced, and entries the user wrote are never removed (ARD-B). The code at `a0f4ce0` does not yet meet these constraints everywhere; the exceptions are open questions in the [design](../design/core-cli-design.md#open-questions), among them QUES-K and QUES-T.

## Acceptance Criteria

The feature is not done while any blocking open question is open: QUES-T or QUES-X. Beyond that, it is done when the tasks below are done, the pytest suites in their Verify lines pass, and every other open question is fixed or explicitly accepted by the owner.

## Execution order

IMPL-A and IMPL-B first, because every other command reads the configuration and writes through backups. IMPL-C and IMPL-D depend on both of them, IMPL-E and IMPL-F depend only on IMPL-A, and IMPL-G and IMPL-H depend only on IMPL-B; these six can proceed in parallel once their dependencies are done. IMPL-I depends on nothing and can run at any time. IMPL-J depends on IMPL-E.

## IMPL-A — Configuration model and merge

Load, validate, and merge the global and project files (DSGN-B). Depends on: nothing. Blocks: IMPL-C, IMPL-D, IMPL-E, and IMPL-F.

Verify: `tests/python/test_config.py` `test_project_overrides_global_mcp_same_name`, `test_project_skills_dedup_by_name`, and `test_project_empty_permissions_do_not_override` pass.

## IMPL-B — Backups

Snapshot files before overwriting, keep twenty per label, never prune `pristine` (ARD-C, DSGN-H). Depends on: nothing. Blocks: IMPL-C, IMPL-D, IMPL-G, and IMPL-H.

Verify: `tests/python/test_backup.py` `test_invalid_label_rejected` and `test_deliberate_snapshots_and_pristine_survive` pass.

## IMPL-C — `init`

Global and project initialization with the scan and confirmation (DSGN-A). Depends on: IMPL-A and IMPL-B. Blocks: nothing.

Verify: `tests/python/test_init_command.py` `test_init_project_creates_coworker_dir`, `test_init_project_idempotent`, and `test_init_over_handwritten_claude_md_backs_up` pass.

## IMPL-D — `sync` adapters

The Claude Code, Gemini, and OpenCode adapters with managed MCP pruning (DSGN-C). Depends on: IMPL-A and IMPL-B. Blocks: nothing.

Verify: `tests/python/test_adapter_sync_safety.py` `test_permissions_user_entries_survive`, `test_foreign_hook_survives_sync`, and `test_identical_write_is_a_noop` pass, and `tests/python/test_gemini_adapter.py` `test_the_users_server_is_never_removed` passes.

## IMPL-E — `status` and `project`

The read-only summary and the catalog commands (DSGN-D, DSGN-E). Depends on: IMPL-A. Blocks: IMPL-J.

Verify: `tests/python/test_cli.py` `TestStatus::test_status`, `test_project_add_duplicate`, and `test_project_sync` pass.

## IMPL-F — `skill` and the review queue

Listing, scaffolding, and the approve and reject flow with its safety check (DSGN-F). Depends on: IMPL-A. Blocks: IMPL-K and IMPL-O.

Verify: `tests/python/test_cli.py` `test_skill_new_duplicate` passes, and `tests/python/test_pending.py` `test_approve`, `test_reject`, and `test_promote_writes_to_both` pass.

## IMPL-G — `upgrade`

The rewriting of old markers with its list, dry run, confirmation and backup, and the closing note on the rules template (DSGN-G). Depends on: IMPL-B. Blocks: nothing.

Verify: `tests/python/test_upgrade_command.py` `test_upgrade_leaves_the_global_claude_md_alone`, `test_upgrade_creates_no_global_claude_md`, and `test_upgrade_names_the_template_to_copy_by_hand` pass, and `tests/python/test_marker_migration.py` passes.

## IMPL-H — `restore`

Resolve a backup by path, folder, or label and copy it back after confirmation (DSGN-H). Depends on: IMPL-B. Blocks: nothing.

Verify: `tests/python/test_cli.py` `test_it_restores_by_label` and `test_an_unknown_backup_is_an_error` pass.

## IMPL-I — `state-update`

The managed-project gate and the daily state file (DSGN-I). Depends on: nothing. Blocks: nothing.

Verify: `tests/python/test_state_update.py` passes, and `tests/python/test_cli.py` `test_writes_to_the_root_not_the_cwd` passes.

## IMPL-J — Who owns a project and where it runs

Status: done 2026-12-25 (commits `0033511`, `c4e6f85`)

The owners, on-call and deploy fields of a catalog entry, and the `project edit` options that set and remove them (DSGN-E).

Depends on: IMPL-E. Blocks: nothing.

Verify: TST-S and TST-T pass.

## IMPL-K — Importing skills

Status: done 2026-12-25 (commits `690bc4d`, `05b378d`)

`skill_import.py` and the command `skill import` (DSGN-F).

Depends on: IMPL-F. Blocks: nothing.

Verify: TST-U passes.

## IMPL-L — The status line

Status: done 2026-12-25 (commits `686df31`, `05b378d`)

Moved on 2026-12-26 to [claude-status-bar IMPL-A](../../ui/features/claude-status-bar/impl-plan/claude-status-bar-impl-plan.md).

Depends on: nothing. Blocks: nothing.

Verify: claude-status-bar TST-A passes.

IMPL-M and IMPL-N are in [part 02, the settings file](core-cli-impl-plan-02-settings.md).

IMPL-O to IMPL-Q, IMPL-S and IMPL-T are in [part 03, the shipped skills](core-cli-impl-plan-03-skills.md).

IMPL-U to IMPL-AG are in [part 04, one settings file and its page](core-cli-impl-plan-04-settings-page.md).

## IMPL-R — One wrong entry, and names of skills

Read each project of the catalog by itself and keep a wrong entry in the file (PRD-AA). Check the name of a skill (PRD-AG).

Depends on: nothing. Blocks: IMPL-S.

Files: `src/coworker/config.py`, `models.py`, the skill commands

Verify: TST-AP and TST-AQ pass.

Status: done 2026-12-26 (PR #190)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten as a record of shipped work with Verify lines; added Acceptance Criteria (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: execution order matches each task's dependencies; all blocking open questions listed; IMPL-F verifies approve and reject instead of the staging limit (ARD-F) |
| 0.5 | 2026-11-24 | Commit `634adf1`; IMPL-G names the three-way merge and its test; QUES-X added to the done bar; Depends on and Blocks labels |
| 0.6 | 2026-12-25 | IMPL-J: owners, on-call and deploy facts (PRD-L) |
| 0.7 | 2026-12-25 | IMPL-K: importing skills; IMPL-L: the status line |
| 0.8 | 2026-12-25 | Part 02 added: IMPL-M and IMPL-N, moved from install-and-uninstall |
| 0.9 | 2026-12-25 | Part 03 added: IMPL-O to IMPL-Q, the shipped skills |
| 0.10 | 2026-12-25 | IMPL-C, IMPL-G follow the design: no `CLAUDE.md` is written |
| 0.11 | 2026-12-26 | IMPL-L moved to claude-status-bar (ui ARD-A) |
| 0.12 | 2026-12-26 | IMPL-R added |
| 0.13 | 2026-12-26 | IMPL-R is done |
| 0.13.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.13.2 | 2026-12-27 | QUES-E and QUES-S are answered and no longer listed as open; IMPL-R blocks IMPL-S; the pointer to part 03 names IMPL-S and IMPL-T |
| 0.13.3 | 2026-12-27 | QUES-O is answered and no longer blocks |
| 0.14.0 | 2026-12-28 | Part 04 added: IMPL-U to IMPL-AG (cicidi/walter-worker#302) |
