---
feature: core-cli
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Core CLI — Test Plan

Each case names the requirement from the [PRD](../prd/core-cli-prd.md) it covers and the pytest test that implements it at commit `634adf1`. Most command tests use Click's test runner and a temporary home directory; some use the real one (design QUES-X).

## Test Cases

| ID | Covers | Case | Pytest test |
|---|---|---|---|
| **TST-A** | PRD-A | `init --global` creates the global configuration and does not overwrite it | No test yet |
| **TST-B** | PRD-B | `init --project` creates the project configuration, writes no `CLAUDE.md`, and keeps an existing configuration and the user's text in `CLAUDE.local.md` | `test_init_command.py` `test_init_project_creates_coworker_dir`, `test_init_project_writes_no_claude_md`, `test_init_leaves_a_handwritten_claude_md_alone`, `test_a_second_init_keeps_the_users_own_config`; `test_cli.py` `test_user_text_survives_a_second_init` |
| **TST-C** | PRD-C | Project servers replace same-named global ones, global skills win a clash, and empty project permissions do not override | `test_config.py` `test_project_overrides_global_mcp_same_name`, `test_project_skills_dedup_by_name`, `test_project_empty_permissions_do_not_override` |
| **TST-D** | PRD-D | Sync keeps the user's permissions, hooks, and MCP servers, adds no state-update hook and removes an old one, writes MCP to `~/.claude.json`, and skips identical writes | `test_adapter_sync_safety.py` `test_permissions_user_entries_survive`, `test_foreign_hook_survives_sync`, `test_sync_adds_no_state_update_hook`, `test_claude_adapter.py` `test_sync_removes_existing_state_update_hook`, `test_adapter_sync_safety.py` `test_mcp_written_to_claude_json_not_settings`, `test_identical_write_is_a_noop` |
| **TST-E** | PRD-D | A retired server walter-worker wrote is removed and the user's server never is | `test_gemini_adapter.py` `test_our_retired_server_is_removed`, `test_the_users_server_is_never_removed` |
| **TST-F** | PRD-D | An adapter failure is reported and the command still finishes | `test_cli.py` `test_sync_adapter_error`, `test_failure_is_the_last_thing_said` |
| **TST-G** | PRD-E | No configuration command makes a network call | No test yet; checked by reading the code |
| **TST-H** | PRD-F | `status` prints and reads the configured analytics database | `test_cli.py` `TestStatus::test_status`, `test_the_scan_reads_the_resolved_path` |
| **TST-I** | PRD-G | Catalog commands reject duplicates and unknown names, and `project sync` writes the static block | `test_cli.py` `test_project_add_duplicate`, `test_project_remove_missing`, `test_project_show_missing`, `test_project_sync` |
| **TST-J** | PRD-H | `skill new` refuses to overwrite; approval promotes the skill to both command folders, in a file whose header can be read and whose text holds the description, and rejection marks the item rejected | `test_cli.py` `test_skill_new_duplicate`; `test_pending.py` `test_approve`, `test_reject`, `test_promote_writes_to_both`, `test_the_file_can_be_read_and_says_the_method` |
| **TST-K** | PRD-I | `upgrade` leaves `~/.claude/CLAUDE.md` alone, creates none, names the template, and has no `--force`; old markers are rewritten with a backup, and a dry run writes nothing | `test_upgrade_command.py` `test_upgrade_leaves_the_global_claude_md_alone`, `test_upgrade_creates_no_global_claude_md`, `test_upgrade_names_the_template_to_copy_by_hand`, `test_upgrade_has_no_force_option`; `test_marker_migration.py` |
| **TST-L** | PRD-J | Restore by label works, an unknown backup is an error, declining leaves the file alone, a label does not match a longer one, snapshots of the same file in one second all survive across processes, a later copy remains newest when an earlier copy is slow or the local clock goes back, pruning keeps that new copy, disjoint paths from different runs keep their own backups, the backups of one run are restored together even when the second changes during the run, an interrupted merge or unavailable directory exchange leaves the existing snapshot whole, and a restore can be undone at once | `test_backup.py`; `test_cli.py` `test_it_restores_by_label`, `test_an_unknown_backup_is_an_error`, `test_declining_leaves_the_file_alone` |
| **TST-M** | PRD-K | State update is silent in a folder with no marker up to a home folder that has no `.ww/`, writes one file for two stops, and writes at the project root | `test_state_update.py` `test_state_update_noop_outside_coworker`, `test_two_stops_one_file`; `test_cli.py` `test_writes_to_the_root_not_the_cwd` |
| **TST-N** | PRD-K | State update writes nothing from an unmanaged repository under a home folder that has `~/.ww/`, writes the summary into a new file, and stays in its folder for a task with a slash | `test_state_update.py` `test_the_home_folder_is_no_project`, `test_the_first_summary_is_written_too`, `test_a_slash_in_the_task_makes_no_folder` |
| **TST-O** | none; the merge is not used by a command (DSGN-G) | With a merge base, a section both sides changed is a conflict and keeps the user's text | `test_semantic_merge.py` `test_both_changed_is_a_conflict`, `test_conflict_merge_keeps_the_users_section` |
| **TST-P** | PRD-D | Sync keeps or migrates a user's `mcpServers` block found in Claude Code's `settings.json` | No test yet; fails today (QUES-O) |
| **TST-Q** | PRD-G | `project sync` leaves the user's text after a START marker that has no END marker | `test_claude_adapter.py` `test_project_sync_leaves_a_file_without_the_end_marker_and_names_it`, `test_a_block_without_its_end_marker_is_refused` |
| **TST-R** | PRD-G | `project add`, `edit`, and `remove` keep the catalog's comments and unknown keys, or back the file up first | No test yet; fails today (QUES-T) |

The cases below also have a result.

| ID | Covers | Case | Pytest test | Result |
|---|---|---|---|---|
| **TST-S** | PRD-L | `project edit` records team, owners, on-call, Slack channels and deploy facts once each, and `show` prints them | `tests/python/test_cli.py` `test_project_edit_records_who_owns_it_and_where_it_runs`, `test_project_edit_takes_a_deploy_fact_away_and_refuses_one_without_a_name`, `test_owners_on_call_and_deploy_facts_are_not_written_by_project_sync` | pass 2026-12-25 |
| **TST-T** | PRD-L | `project edit` drops spaces and empty items, removes an owner, a channel and the on-call name, and refuses a deploy fact that looks like a secret; a catalog written by hand still loads | `tests/python/test_cli.py` `test_project_edit_cleans_what_it_is_given`, `test_project_edit_takes_a_person_a_channel_and_the_on_call_away`, `test_project_edit_refuses_a_deploy_fact_that_looks_like_a_secret`, `test_a_catalog_written_by_hand_still_loads` | pass 2026-12-25 |
| **TST-U** | PRD-M | The skills of a folder become the plugin `coworker`; a second import updates what changed there and keeps what was edited here; a dry run writes nothing; a skill that a plugin has is left out unless named; `.env` and links out of the skill are not copied; skill-factory is found through the catalog and in a usual place; a folder made by someone else is not touched | `tests/python/test_skill_import.py`, all tests; by hand: 26 skills imported into a scratch folder, and `claude plugin details coworker` listed all 26 | pass 2026-12-25 |
| **TST-V** | PRD-N | Moved on 2026-12-26 to [claude-status-bar TST-A](../../ui/features/claude-status-bar/test-plan/claude-status-bar-test-plan.md) | see there | n/a: moved |
| **TST-AN** | PRD-AB | A path is stored in full | `test_cli.py` `test_a_path_is_stored_in_full` | pass 2026-12-26 |
| **TST-AO** | PRD-AE | Sessions are found from a worktree | `test_cli.py` `test_the_sessions_are_found_from_a_worktree_too` | pass 2026-12-26 |
| **TST-AP** | PRD-AA | Each field wrong once: the other projects are listed, the message names project and field, and a save keeps the wrong entry; for a file that is not YAML, the message names the line | `tests/python/test_catalog.py`, all tests | pass 2026-12-26 |
| **TST-AQ** | PRD-AG | `../x`, `a/b` and `foo: bar` are refused as names of a new, a proposed and an approved skill; no ID leads out of the queue; `init` and `sync` install nothing outside the skills folder | `tests/python/test_skill_names.py`, all tests; `test_outcome.py` `test_an_offer_named_in_another_script_can_be_kept` | pass 2026-12-26 |
| **TST-AR** | PRD-D, PRD-H, PRD-J, PRD-S, PRD-V | A rejected skill is not approved, and the command says why; `restore` refuses a folder outside the backups; a skill of the global list is found from a project, and one of the project from the global `sync`; every shipped skill meets the schema, and a subcommand that does not exist is found in a skill | `test_pending.py` `test_a_rejected_skill_is_not_approved_later`; `test_backup.py` `test_restore_takes_only_a_folder_under_the_backups`; `test_claude_adapter.py` `test_a_skill_is_looked_for_beside_the_file_that_names_it`; `test_settings.py` `test_a_tracker_setting_that_nothing_read_is_gone`; the rest are TST-AD, TST-AF and TST-AH | pass 2026-12-26 |
| **TST-AS** | PRD-AH | A restore puts back only the servers | `test_backup.py` `test_restore_puts_back_only_the_mcp_servers_of_claude_state`, `test_restore_leaves_claude_state_alone_when_it_does_not_parse` | pass 2026-12-26 |
| **TST-AT** | PRD-AI | One step, a backup first, permissions and link kept | `test_claude_adapter.py` `test_write_json_atomic_keeps_the_mode_and_writes_through_a_symlink`; `test_opencode_adapter.py`; `test_gemini_adapter.py` | pass 2026-12-26 |
| **TST-AU** | PRD-AJ | Links, and the version installed | `test_claude_adapter.py` `test_sync_leaves_a_linked_skill_alone`, `test_sync_installs_the_repo_version_of_its_own_skill` | pass 2026-12-26 |
| **TST-AV** | PRD-AK | A folder made by hand is refused | `test_backup.py` `test_restore_refuses_a_folder_snapshot_did_not_make`; `test_cli.py` `test_a_hand_made_folder_is_refused` | pass 2026-12-26 |
| **TST-AW** | PRD-AH | Other keys stay; a file that is not a JSON object stays as it is | `test_claude_adapter.py` `test_sync_mcp_keeps_the_other_keys_of_the_file`, `test_sync_mcp_leaves_an_unreadable_file_untouched` | pass 2026-12-26 |
| **TST-AX** | PRD-D | In a checkout, after `sync`, a backup folder holds the user's edited copy of a shipped skill, and only the file that differs; a second `sync` makes no backup | `test_claude_adapter.py` `test_sync_copies_an_edited_skill_before_it_replaces_it` | pass 2026-12-26 |
| **TST-AZ** | PRD-D | A skill `sync` installed is removed, with a backup, when it is dropped, switched off or gone from its source; a personal one, one of another project, one whose source is away, a link, and files the user added stay. Servers in `settings.json` move to `~/.claude.json`, and stay while that file cannot be read | `test_adapter_sync_safety.py`, the six tests that use `sync_home` | pass 2026-12-27 |
| **TST-BB** | PRD-G | A write that stops half way leaves the file as it was; links, permissions and group stay; two writers do not meet; what a killed run left is private and is removed | `tests/python/test_written_whole.py`, all tests | pass 2026-12-28 |

TST-W to TST-AA are in the part [the settings file](core-cli-test-plan-settings.md).

TST-AB to TST-AM are in the part [the shipped skills](core-cli-test-plan-skills.md).

TST-BC to TST-CC are in the part [the settings page](core-cli-test-plan-settings-page.md).

Not covered today: `init --global` (TST-A), an invalid configuration (QUES-C), and `status` with an active feature beyond a smoke test. Also untested: keys outside `extra` in the per-tool sections and the unused `claude` section (QUES-P), and, of `skill pending --approve-all`, the printed count with a failing item and the `--type` filter (QUES-R). The open questions are in the [design](../design/core-cli-design.md#open-questions).

## Test Execution Order

Run `test_config.py` and `test_backup.py` first, because every command builds on them. Then the adapter suites, then `test_init_command.py`, `test_upgrade_command.py`, `test_state_update.py`, `test_pending.py`, and finally `test_cli.py`.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. TST-A and TST-G have no test, so PRD-A and PRD-E are not yet verified by automation. TST-N, TST-P, and TST-R have no test and would fail today. TST-P and TST-R are tied to blocking open questions, and TST-N to the non-blocking QUES-L.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B |
| PRD-C | TST-C |
| PRD-D | TST-D, TST-E, TST-F, TST-P, TST-AR, TST-AX, TST-AZ |
| PRD-E | TST-G |
| PRD-F | TST-H |
| PRD-G | TST-I, TST-Q, TST-R, TST-BB |
| PRD-H | TST-J, TST-AR |
| PRD-I | TST-K |
| PRD-J | TST-L, TST-AR |
| PRD-K | TST-M, TST-N |
| PRD-L | TST-S, TST-T |
| PRD-M | TST-U |
| PRD-N | TST-V |
| PRD-Z | TST-T |
| PRD-AA | TST-T, TST-AP |
| PRD-AB | TST-AN |
| PRD-AC | TST-L |
| PRD-AD | TST-L |
| PRD-AE | TST-AO |
| PRD-AG | TST-AQ |
| PRD-AH | TST-AW, TST-AS |
| PRD-AI | TST-AT |
| PRD-AJ | TST-AU |
| PRD-AK | TST-AV |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten with one case per requirement, mapped to pytest tests, untested behavior listed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: TST-J no longer cites the staging-limit test; TST-K says "stops without writing"; TST-N to TST-R added for the blocking gaps; untested behavior extended (ARD-F) |
| 0.4 | 2026-11-24 | Commit `634adf1`; TST-O matches its tests; threshold and pinned-test notes corrected; QUES-X noted |
| 0.5 | 2026-12-14 | TST-J: what the file of an approved skill holds |
| 0.6 | 2026-12-25 | TST-S, TST-T: owners, on-call, Slack channels and deploy facts (PRD-L) |
| 0.7 | 2026-12-25 | TST-U: importing skills; TST-V: the status line |
| 0.8 | 2026-12-25 | Part on the settings file added: TST-W to TST-AA, moved from install-and-uninstall |
| 0.9 | 2026-12-25 | Part on the shipped skills added: TST-AB to TST-AM |
| 0.10 | 2026-12-25 | TST-B, TST-K, TST-O follow the code: no `CLAUDE.md` is written |
| 0.11 | 2026-12-26 | TST-V moved to claude-status-bar (ui ARD-A) |
| 0.12 | 2026-12-26 | TST-L: exact labels, backups in one second, undoing a restore |
| 0.13 | 2026-12-26 | TST-V: the installed version |
| 0.14 | 2026-12-26 | Traceability of PRD-Z to PRD-AE; TST-AN, TST-AO added |
| 0.15 | 2026-12-26 | TST-AP and TST-AQ added |
| 0.16 | 2026-12-26 | New cases for the faults of the review of 2026-12-25 |
| 0.17 | 2026-12-26 | TST-Q has a test and passes |
| 0.18 | 2026-12-26 | TST-AP and TST-AQ have tests and pass |
| 0.19 | 2026-12-26 | TST-AS to TST-AW added (PRD-AH to PRD-AK) |
| 0.20 | 2026-12-26 | TST-AR names its tests and passes |
| 0.21 | 2026-12-26 | TST-AX added (QUES-AJ) |
| 0.22 | 2026-12-27 | TST-L: a run over the end of a second |
| 0.22.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.22.2 | 2026-12-27 | A skill folder with a subfolder is no longer listed as untested: `test_adapter_sync_safety.py` tests it (QUES-J). Nor are the commands `skill pending`, `approve` and `reject`: `test_pending.py` runs them |
| 0.23.0 | 2026-12-27 | TST-AZ added: dropped skills and servers in `settings.json` (ARD-P, QUES-O) |
| 0.24.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.25.0 | 2026-12-27 | TST-N has tests now (QUES-H, QUES-L) |
| 0.26.0 | 2026-12-28 | TST-BB added: files written whole |
| 0.27.0 | 2026-12-28 | Part on the settings page added: TST-BC to TST-CC (cicidi/walter-worker#302) |
| 0.27.1 | 2027-01-02 | TST-L covers concurrent same-second backups and restore ordering (cicidi/walter-worker#480) |
