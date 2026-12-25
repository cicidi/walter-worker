---
feature: core-cli
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Core CLI — Test Plan: file safety

This part belongs to the [test plan](core-cli-test-plan.md). It lists the cases for the requirements in the [PRD part](../prd/core-cli-prd-file-safety.md), each with the pytest test that implements it at commit `aee499f`. The tests live in `tests/python/`. They run against a temporary home directory; since PR #51 the test files also pass the `ruff` linter in CI.

## Test Cases

| ID | Covers | Case | Pytest test |
|---|---|---|---|
| TST-S | PRD-L | `sync` keeps every other key of `~/.claude.json`, does not write when the server list is unchanged, leaves a file that is not a JSON object untouched, and treats a `null` server list as empty | `test_claude_adapter.py` `test_sync_mcp_keeps_the_other_keys_of_the_file`, `test_sync_mcp_does_not_write_when_the_servers_are_unchanged`, `test_sync_mcp_leaves_an_unreadable_file_untouched`, `test_sync_mcp_treats_a_null_server_list_as_empty` |
| TST-T | PRD-L | `restore` puts back only the server list of `~/.claude.json`, removes a list the backup did not have, leaves a live file that does not parse alone, copies the file whole when it is gone, and lists it as "mcpServers only" | `test_backup.py` `test_restore_puts_back_only_the_mcp_servers_of_claude_state`, `test_restore_removes_the_server_list_the_snapshot_did_not_have`, `test_restore_leaves_claude_state_alone_when_it_does_not_parse`, `test_restore_copies_claude_state_whole_when_it_is_gone`; `test_cli.py` `test_claude_state_is_listed_as_server_list_only` |
| TST-U | PRD-M | A settings write keeps the file's permission bits and writes through a symbolic link; the OpenCode adapter copies the old file first, does not write a second time when nothing is new, and leaves a one-word `permission` alone | `test_claude_adapter.py` `test_write_json_atomic_keeps_the_mode_and_writes_through_a_symlink`; `test_opencode_adapter.py` `TestSyncWritesSafely::test_the_old_file_is_copied_before_it_changes`, `test_a_second_sync_with_nothing_new_does_not_write`, `test_the_file_mode_and_a_symlink_are_kept`, `test_a_one_word_permission_is_left_alone` |
| TST-V | PRD-M | The record of written servers survives a failed write, is readable by its owner only, and is not saved when the settings write fails | `test_claude_adapter.py` `test_managed_record_survives_a_failed_write`, `test_managed_record_is_private`; `test_gemini_adapter.py` `test_the_record_is_not_saved_when_the_file_write_fails` |
| TST-W | PRD-D | The last server walter-worker wrote is removed when the `mcp` list is emptied, in all three adapters, and with no record the MCP file is left alone | `test_claude_adapter.py` `test_sync_retires_the_last_server_when_the_list_is_emptied`, `test_sync_with_no_servers_and_none_recorded_leaves_the_mcp_file_alone`; `test_gemini_adapter.py` `test_the_last_server_is_retired_when_the_list_is_emptied`; `test_opencode_adapter.py` `test_the_last_server_we_shipped_is_retired_when_the_list_is_emptied` |
| TST-X | PRD-N | A skill whose installed folder is a symbolic link is left alone | `test_claude_adapter.py` `test_sync_leaves_a_linked_skill_alone` |
| TST-Y | PRD-O | A skill the repository ships is installed in the repository's version, and a skill it does not ship is installed as it is | `test_claude_adapter.py` `test_sync_installs_the_repo_version_of_its_own_skill`, `test_sync_installs_a_skill_the_repo_does_not_ship_as_it_is` |
| TST-Z | PRD-P | `restore` refuses a folder that no snapshot made, such as `pristine`, and writes nothing | `test_backup.py` `test_restore_refuses_a_folder_snapshot_did_not_make`; `test_cli.py` `test_a_hand_made_folder_is_refused` |
| TST-AA | PRD-Q | `restore` copies the files it is about to overwrite into a backup first | `test_backup.py` `test_restore_copies_what_it_overwrites_first` |
| TST-AB | PRD-R | The marker migration rewrites markers, heading, and placeholder; backs up, changes nothing on a second run, and leaves clean files unwritten; writes nothing in a dry run; covers the home folder and every catalog checkout; is run by `upgrade`; and an interactive `upgrade` asks first | `test_marker_migration.py` `test_rewrites_markers_heading_and_placeholder`, `test_matches_the_form_the_code_writes`, `test_loose_spacing_and_duplicate_placeholder`, `test_backup_then_rewrite_idempotent_and_leaves_clean_files`, `test_dry_run_writes_nothing`, `test_known_files_are_home_and_every_catalog_checkout`, `test_upgrade_runs_the_migration`, `test_interactive_upgrade_asks_before_rewriting` |

Not covered by any test today: a user's own skill that has the same name as a repository skill (QUES-Y), a backed-up `~/.claude.json` that is not valid JSON (QUES-Z), a project outside the catalog that holds old markers (QUES-AA), and an `upgrade` of a file made from the template before PR #39 (QUES-AB). No test runs a global `sync` against a file that Claude Code is writing at the same moment; TST-S checks the unreadable-file rule with a fixed file. These questions are in the [design part](../design/core-cli-design-file-safety.md#open-questions).

## Test Execution Order

Run `test_backup.py` first, because `sync` and `upgrade` take their backups through it. Then run the three adapter suites, `test_claude_adapter.py`, `test_gemini_adapter.py`, and `test_opencode_adapter.py`, then `test_marker_migration.py`, and `test_cli.py` last. The cases are independent of each other inside a file.

## Expected Pass Threshold

Every case must pass; the threshold is 100%. Each case guards a behavior that lost or could lose a user's data before its PR, so a failing case is a regression and not a flaky test.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-D | TST-W |
| PRD-L | TST-S, TST-T |
| PRD-M | TST-U, TST-V |
| PRD-N | TST-X |
| PRD-O | TST-Y |
| PRD-P | TST-Z |
| PRD-Q | TST-AA |
| PRD-R | TST-AB |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with TST-S to TST-AB for PRD-L to PRD-R and the empty-list case of PRD-D, from the tests at `aee499f` |
