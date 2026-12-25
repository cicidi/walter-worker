---
feature: core-cli
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Core CLI — Implementation Plan, part 2: December 2026

This part belongs to the [implementation plan](core-cli-impl-plan.md). Like the plan itself, it was written after the code shipped. Each task records a unit of work that was merged between commits `634adf1` and `aee499f`, what it depends on, what it blocks, and the tests that prove it. Behavior is defined in the design parts [file safety](../design/core-cli-design-file-safety.md) and [templates](../design/core-cli-design-templates.md). Tasks IMPL-A to IMPL-I are in the plan itself.

## Global Constraints

The constraints of the [implementation plan](core-cli-impl-plan.md#global-constraints) apply. Two were added by this work. First, in a file that another program owns, a command changes only the keys walter-worker manages; for `~/.claude.json` that is `mcpServers` (ARD-I, ARD-J). Second, a settings file and the record of written servers are replaced by a temporary file and a rename, never written in place (ARD-K). One write at `aee499f` does not meet the backup constraint of ARD-C: the refresh of a skill copy under `~/.coworker/skills/` (QUES-Y in the design part).

## Acceptance Criteria

The work in this part is done when the tasks below are done and the tests in their Verify lines pass at `aee499f`. None of the open questions this work raised (QUES-Y, QUES-Z, QUES-AA, and QUES-AB in the [file safety design part](../design/core-cli-design-file-safety.md#open-questions)) is marked blocking; each is to be fixed or explicitly accepted by the owner.

## Execution order

IMPL-J comes before IMPL-M, because `restore` treats `~/.claude.json` by the rule that `sync` set first. IMPL-K, IMPL-L, IMPL-N, and IMPL-O depend on no task in this part and can proceed in parallel. In the repository the work was merged in this order: PR #39 (IMPL-O), PRs #40 and #45 (IMPL-L), PR #46 (IMPL-J), PRs #47 and #48 (IMPL-O), PRs #49 and #51 (IMPL-K and IMPL-M), and PR #64 (IMPL-N).

## IMPL-J — `sync` changes one key of `~/.claude.json`

Read the whole file, change only `mcpServers`, skip the write when the list is unchanged, and leave a file that is not a JSON object untouched with a warning (DSGN-J). Depends on: IMPL-D in the implementation plan, and no task in this part. Blocks: IMPL-M.

Verify: `tests/python/test_claude_adapter.py` `test_sync_mcp_keeps_the_other_keys_of_the_file`, `test_sync_mcp_does_not_write_when_the_servers_are_unchanged`, and `test_sync_mcp_leaves_an_unreadable_file_untouched` pass.

## IMPL-K — One safe write for every adapter

Route the OpenCode adapter through the shared write, keep permission bits and symbolic links, save the record of written servers by rename and after the settings file, and run the MCP step for an empty list when the record holds servers (DSGN-K, DSGN-L). Depends on: IMPL-B and IMPL-D in the implementation plan, and no task in this part. Blocks: nothing.

Verify: `tests/python/test_opencode_adapter.py` `TestSyncWritesSafely` passes, and `tests/python/test_claude_adapter.py` `test_write_json_atomic_keeps_the_mode_and_writes_through_a_symlink`, `test_managed_record_survives_a_failed_write`, and `test_sync_retires_the_last_server_when_the_list_is_emptied` pass.

## IMPL-L — Skill folders

Leave a linked skill folder alone, and refresh the copy of a repository skill before installing it (DSGN-M). Depends on: IMPL-D in the implementation plan, and no task in this part. Blocks: nothing.

Verify: `tests/python/test_claude_adapter.py` `test_sync_leaves_a_linked_skill_alone`, `test_sync_installs_the_repo_version_of_its_own_skill`, and `test_sync_installs_a_skill_the_repo_does_not_ship_as_it_is` pass.

## IMPL-M — `restore` that can be undone

Accept only folders with the snapshot name form, copy the files about to be overwritten to a `pre-restore` backup, and put back only the server list of `~/.claude.json` (DSGN-N, DSGN-O). Depends on: IMPL-J, and IMPL-H in the implementation plan. Blocks: nothing.

Verify: `tests/python/test_backup.py` `test_restore_refuses_a_folder_snapshot_did_not_make`, `test_restore_copies_what_it_overwrites_first`, and `test_restore_puts_back_only_the_mcp_servers_of_claude_state` pass, and `tests/python/test_cli.py` `test_a_hand_made_folder_is_refused` passes.

## IMPL-N — Marker migration in `upgrade`

Rewrite old `INITIATIVE` markers in the known files after a backup, listing them first and asking in an interactive run (DSGN-P). Depends on: IMPL-G in the implementation plan, and no task in this part. Blocks: nothing.

Verify: `tests/python/test_marker_migration.py` passes, including `test_upgrade_runs_the_migration` and `test_interactive_upgrade_asks_before_rewriting`.

## IMPL-O — Template text

Change the Golden Rule and the fix-flow section of the global template, and the `State:` line of the local template (DSGN-Q). Depends on: nothing. Blocks: nothing.

Verify: `tests/setup/test_install.bats` "creates global CLAUDE.md when missing" passes, and `tests/python/test_templates.py` `test_state_points_at_the_todo_file_session_start_reads` passes.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with IMPL-J to IMPL-O as a record of the work merged in PRs #39, #40, #45, #46, #47, #48, #49, #51, and #64 |
