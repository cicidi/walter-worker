---
feature: feature-system
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Feature System — Test Plan

Each case names the requirement from the [PRD](../prd/feature-system-prd.md) it covers and the pytest test that implements it at commit `a0f4ce0`. Tests run against a temporary home directory and project folder.

## Test Cases

| ID | Covers | Case | Pytest test |
|---|---|---|---|
| **TST-A** | PRD-A | An invalid name is rejected by every command, in one clear line and with a status that is not 0 | `test_features_manager.py::test_create_invalid_name`; `test_cli.py` `test_a_bad_name_is_one_clear_line` |
| **TST-B** | PRD-B | A record survives a load and save with unknown keys intact | `test_config.py` `test_load_save_preserves_unknown_keys` |
| **TST-C** | PRD-C | Creating an existing name reports it and exits 0 | `test_features_manager.py::test_create_duplicate`; `test_cli.py` `TestFeatureCreate` |
| **TST-D** | PRD-D | `start` creates, scopes, and activates | `test_cli.py` `TestFeatureStart` |
| **TST-E** | PRD-E | Activating replaces the previous feature's block, and removing one block leaves another | `test_features_manager.py::test_activate_deactivates_previous_first`; `test_local_claude_md.py` `test_inject_feature_replaces_previous`, `test_remove_feature_only_removes_specified` |
| **TST-F** | PRD-E | A project with no block has no active feature | `test_features_manager.py::test_active_name_no_feature_in_file` |
| **TST-G** | PRD-F | Edit options change the record, a decision is stored in its four parts, archiving sets the status, and a refused option leaves the record as it was | `test_cli.py` `TestFeatureEdit`, `TestFeatureEditEdgeCases`, `TestFeatureArchive` |
| **TST-H** | PRD-G | `list` and `show` write nothing and print the text as it is stored | `test_cli.py` `TestFeatureList`, `TestFeatureShow` |
| **TST-I** | PRD-H | Removing an active feature deactivates it first, clears its block in other catalog projects while keeping their other text, and names the documentation folders it kept | `test_features_manager.py::test_remove_deactivates_if_active`; `test_cli.py` `TestFeatureRemove`, `TestFeatureRemoveSweepsOtherProjects::test_the_block_is_cleared_elsewhere_too`, `TestFeatureRemoveReportsKeptDocs::test_the_kept_docs_are_named` |
| **TST-J** | PRD-I | The old placeholder is upgraded and old marker blocks are removed; the `initiative` group mirrors every subcommand | `test_local_claude_md.py` `test_legacy_placeholder_is_read_and_upgraded`, `test_legacy_marker_block_is_removed`; `test_cli.py` `test_alias_mirrors_every_feature_subcommand`; the marker migration (rewrite, backup, second run unchanged, clean file untouched, known files, run by `upgrade`) in `test_marker_migration.py` |
| **TST-K** | PRD-J | `remove` backs up another project's file before clearing its block | No test yet; the sweep test in TST-I does not check the backup |
| **TST-L** | PRD-E | Activating a feature twice and then deactivating it leaves the file byte for byte as it was | No test yet; today the case would fail (QUES-G) |

The cases below also have a result.

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-M** | PRD-K | An edit or commit without a feature is refused; the exceptions pass; every commit of a shell command is checked in its own folder, and text that names one is not a commit; a handoff that cannot be read costs only the handoff | `test_feature_gate.py`; `on-pre-tool.bats` | pass 2026-12-27 |
| **TST-N** | PRD-L | The right handoff is shown, stale ones are marked, one is written per feature, the first opens the main issue, a dead process is found at once, a broken reply gets a skeleton. Pushed and merged work is not called unpushed, and commits on no branch are named | `test_handoff.py`; `on-session-start.bats`, `on-session-end.bats` | pass 2026-12-14 |
| **TST-O** | PRD-M | No key reaches the model or the tracker, and a public repository gets nothing | `test_handoff.py` | pass 2026-12-14 |
| **TST-P** | PRD-K, PRD-L | Refuse, add a feature, edit, close, read in the next session | by hand | pass 2026-12-14 |
| **TST-Q** | PRD-N | Places, people, documents and decisions are given and cut at the limit; worktrees, the folder that holds them, and a removed worktree share one name for notes | `test_facts.py`, `on-session-start.bats` | pass 2026-12-14 |
| **TST-R** | PRD-L | Flags keep their default, are saved at once, even several at one moment, and refuse a skill that is off; a damaged file is reported and kept; a skill without a folder can be switched on again; an unknown name ends with 2; the start hook says a handoff was not loaded | `test_flags.py`; `on-session-start.bats` | pass 2026-12-27 |
| **TST-S** | PRD-O | Every reader finds a `WW-FEATURE` block, and it counts before a `FEATURE` block | `test_own_marker.py`; `on-session-start.bats` | pass 2026-12-25 |
| **TST-T** | PRD-O | Whatever feature block a file has, of each of the three words, or two blocks: activation leaves one `FEATURE` block and the user's own text, and `deactivate` takes it away; `purge` removes a closed block and leaves an open one | `test_own_marker.py` `test_activation_writes_feature_and_replaces_every_older_block`; `test_purge.py` `test_strip_blocks_leaves_unclosed_and_foreign_markers`, `test_strip_blocks_old_initiative_marker` | pass 2026-12-25 |
| **TST-U** | PRD-P | A project folder and a folder of checkouts with no `CLAUDE.local.md` are told the parent folder's file by its path and not by its feature; a folder with its own file, and one with none above it, are told nothing | `on-session-start.bats` | pass 2026-12-25 |
| **TST-V** | PRD-Q | The facts have a line for each project in scope with its context and stack, read from both sides of upstream and downstream; a project of which nothing is known has none. The lines keep to their share of the facts, a folder that cannot be scanned costs only its stack, and a project the catalog does not hold is named | `test_facts.py` `test_each_project_in_scope_comes_with_its_context_and_its_stack`, `test_what_another_project_says_of_this_one_counts_too`, `test_a_project_folder_that_cannot_be_scanned_costs_only_its_stack`, `test_the_context_of_many_projects_leaves_room_for_the_rest`; `test_cli.py` `test_start_resolves_project_name_from_catalog` | pass 2026-12-25 |
| **TST-W** | PRD-R, install-and-uninstall PRD-L | Given the edit gate switched off for the machine; for one catalog project; kept on by a project on a machine that has it off; folders in the skip list, even with the gate said to be on; the file of a repository outside the catalog; a scope in the file and another in `coworker.yaml`; a file that cannot be read: an edit without a feature is let through exactly where the gate is off; the file outside the catalog is not consulted; the scope in the settings file wins; an unreadable file changes nothing | `tests/python/test_feature_gate.py`: `test_the_gate_can_be_switched_off_for_the_machine`, `test_a_catalog_project_can_switch_the_gate_off_for_itself`, `test_a_projects_own_file_can_also_keep_the_gate_when_the_machine_has_it_off`, `test_folders_named_in_the_skip_list_need_no_feature`, `test_the_skip_list_counts_when_the_gate_is_said_to_be_on`, `test_the_file_of_a_repo_outside_the_catalog_is_not_asked`, `test_the_scope_in_the_settings_file_wins_over_coworker_yaml`, `test_a_settings_file_that_cannot_be_read_changes_nothing` | pass 2026-12-27 |
| **TST-X** | PRD-S | Given a list in `skills.auto_apply`; no list and an empty one; a session outside the catalog; a catalog project with a list of its own; `memory.feature_notes` in the file: the skills are named to the model before the notes it is given; with no list nothing is said of skills; outside the catalog the user's list is all the model is told; the project's list is used in place of the user's; the setting turns the notes off and on, in the hook and in `ww memory feature-notes` alike | `tests/hooks/on-session-start.bats`: "the skills the user keeps on are named to the model, before the picked notes", "with no list, or an empty one, nothing is said of skills", "outside the catalog the user's own list is all the model is told", "a catalog project's own list comes before the user's", "the setting memory.feature_notes turns the picked notes off, and on over the file named off"; `tests/python/test_inject.py` `test_the_setting_is_asked_before_the_file_named_off` | pass 2026-12-25 |
| **TST-Y** | PRD-T | Given a rules file that says a skill needs two others; the skill is called before, between and after them; a refused call; a skill the user typed; another session; a skill with no rule; rules as JSON and under `rules:`; no usable rules: the skill is refused until both have run, and a refused call does not count as a run; a typed skill counts; another session starts with nothing; a skill with no rule runs; when a needed skill is switched off, the refusal sends the session to the user; both file forms are read; without usable rules nothing is refused | `tests/python/test_skill_flow.py`: `test_a_skill_is_refused_until_what_it_needs_has_run`, `test_a_refused_call_does_not_count_as_a_run`, `test_a_skill_the_user_typed_counts`, `test_another_session_starts_with_nothing`, `test_a_skill_with_no_rule_runs`, `test_a_needed_skill_that_is_switched_off_goes_to_the_user`, `test_the_rules_may_be_json_or_sit_under_rules`, `test_without_usable_rules_nothing_is_refused` | pass 2026-12-27 |
| **TST-AY** | PRD-AP | The start note counts open tickets | `tests/hooks/on-session-start.bats` "reports the wayfinder map, open tickets and unfinished todo lines" | pass 2026-12-26 |
| **TST-AZ** | PRD-AQ | People and dependencies are recorded once | `test_facts.py` `test_edit_records_people_and_dependencies_once`; `test_feature_worktree.py` `test_the_main_issue_is_in_the_block_and_goes_with_the_feature` | pass 2026-12-26 |
| **TST-BA** | PRD-AR | Other checkouts are named | `test_facts.py` `test_the_other_checkouts_are_named_and_only_those_of_the_feature_when_there_are_many` | pass 2026-12-26 |
| **TST-BB** | PRD-AS | A new worktree takes the feature | `test_feature_gate.py` `test_a_new_worktree_takes_the_feature_the_session_used_in_that_repo` | pass 2026-12-26 |
| **TST-BC** | PRD-AT | `activate` creates a new name | `test_feature_worktree.py` `test_activate_create_registers_a_new_name_and_copies_the_notes` | pass 2026-12-26 |
| **TST-BD** | PRD-AV | Where the worktree stands | `test_feature_worktree.py` `test_an_original_in_its_worktrees_folder_gets_features_beside_it` | pass 2026-12-26 |
| **TST-BE** | PRD-AX | A comment and an extra key stay after a switch, with a backup; a file without the end marker is unchanged and named; a rule with `\d` and `C:\new` is written twice as it stands | `tests/python/test_rules.py`, the tests below "Nothing of the user's is lost"; `tests/browser/test_pages.py` `test_a_switch_names_the_folder_it_left_alone` | pass 2026-12-26 |
| **TST-BG** | PRD-V, PRD-Z, PRD-AA | A rule without text, an unquoted date, invalid YAML: activation says so in one line, the folder keeps its active feature, and the page answers without an error 500; a switch over three folders leaves one backup with all their files; a folder keeps the rules and the switches when its feature ends | `tests/python/test_rules.py` `test_an_activation_reads_the_rules_before_it_changes_anything`, `test_the_page_says_what_is_wrong_in_the_file`, `test_a_switch_makes_one_backup_of_all_it_changes`, `test_a_folder_that_cannot_be_read_stops_the_switch_before_it_changes_anything`, `test_a_folder_that_cannot_be_written_is_named_with_the_way_back`, `test_a_folder_keeps_the_rules_and_the_switches_when_its_feature_ends`; `tests/browser/test_pages.py` `test_the_rules_page_says_what_is_wrong_in_the_file_and_when_an_edit_counts` | pass 2026-12-26 |
| **TST-BH** | PRD-AZ | The branch that is recorded | `test_feature_worktree.py` `test_feature_start_records_the_worktree_branch`, `test_feature_start_outside_git_records_no_branch` | pass 2026-12-26 |
| **TST-BI** | PRD-AY | A worktree of its own, used again; `--no-worktree`; git refuses; a branch another machine pushed, one deleted on the remote, no network; a folder deleted by hand | `test_feature_worktree.py` `test_feature_start_activates_in_the_worktree`, `test_asking_twice_reuses_the_worktree`, `test_feature_start_no_worktree_keeps_the_old_behaviour`, `test_feature_start_falls_back_when_git_refuses`, `test_a_branch_pushed_from_another_machine_is_taken_up`, `test_a_branch_deleted_on_the_remote_does_not_come_back`, `test_without_the_network_the_branch_known_here_is_taken`, `test_a_worktree_folder_deleted_by_hand_is_made_again` | pass 2026-12-26 |
| **TST-BJ** | PRD-H | `remove` run elsewhere, in the original and in the worktree: the block in the worktree is gone, another feature's stays, the worktree and the branch are still there, and the printed commands remove them; a branch without a worktree is named; with nothing left nothing is said; a worktree of another branch that had the block is named without that branch | `test_feature_worktree.py`, the five tests that start with `test_remove_` | pass 2026-12-26 |

TST-Z to TST-AN are in the part [the standing rules](feature-system-test-plan-standing-rules.md). TST-AO to TST-AX, TST-BF and TST-BK are in the part [the PR mode](feature-system-test-plan-pr-mode.md).

Not covered by any test today: the backup taken before the cross-project sweep (TST-K), the file staying unchanged across repeated activation (TST-L, QUES-G), and the old `initiatives/` folder (QUES-C). These gaps are tracked in the [design](../design/feature-system-design.md#open-questions).

## Test Execution Order

Run `test_config.py` and `test_features_manager.py` first, because they check the record layer the commands build on. Then `test_local_claude_md.py`, then the feature classes in `test_cli.py`.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. TST-K and TST-L have no test, so PRD-J and the "text outside the block is never changed" part of PRD-E are not yet verified.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B |
| PRD-C | TST-C |
| PRD-D | TST-D |
| PRD-E | TST-E, TST-F, TST-L |
| PRD-F | TST-G |
| PRD-G | TST-H |
| PRD-H | TST-I, TST-BJ |
| PRD-I | TST-J |
| PRD-J | TST-K |
| PRD-K | TST-M, TST-P, TST-BN |
| PRD-L | TST-N, TST-P, TST-R |
| PRD-M | TST-O |
| PRD-N | TST-Q |
| PRD-O | TST-S, TST-T |
| PRD-P | TST-U |
| PRD-Q | TST-V |
| PRD-R | TST-W |
| PRD-S | TST-X |
| PRD-T | TST-Y |
| PRD-AK | TST-W |
| PRD-AL | TST-N |
| PRD-AM | TST-N |
| PRD-AN | TST-R |
| PRD-AO | TST-N |
| PRD-AP | TST-AY |
| PRD-AQ | TST-AZ |
| PRD-AR | TST-BA |
| PRD-AS | TST-BB |
| PRD-AT | TST-BC |
| PRD-AU | TST-G |
| PRD-AV | TST-BD |
| PRD-AW | TST-R |
| PRD-AX | TST-BE |
| PRD-AY | TST-BI |
| PRD-AZ | TST-BH |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft as `initiative-system` (never committed) |
| 0.2 | 2026-11-24 | Rewritten with one case per requirement, mapped to pytest tests, untested behavior listed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: the sweep and kept-docs tests mapped to TST-I; TST-K narrowed to the backup; TST-L added for byte stability (ARD-D, ARD-E) |
| 0.4 | 2026-12-07 | TST-J covers the marker migration (ARD-F) |
| 0.5 | 2026-12-14 | TST-M to TST-P: the feature gate and the handoff (ARD-G) |
| 0.6 | 2026-12-14 | TST-Q: the fixed facts (ARD-H) |
| 0.7 | 2026-12-14 | TST-N: the first handoff opens the main issue (ARD-H) |
| 0.8 | 2026-12-14 | TST-Q: the folder of the worktrees |
| 0.9 | 2026-12-14 | TST-N: a dead process is found at once |
| 1.0 | 2026-12-16 | TST-N: skeleton handoff; TST-R: feature flags |
| 1.1 | 2026-12-25 | TST-S and TST-T: the marker of its own (ARD-I) |
| 1.2 | 2026-12-25 | TST-U: a `CLAUDE.local.md` loaded from a parent folder is named |
| 1.3 | 2026-12-25 | TST-V: the context of each project in scope (PRD-Q) |
| 1.4 | 2026-12-25 | TST-T: written and passed |
| 1.5 | 2026-12-25 | TST-W to TST-Y moved here from install-and-uninstall (TST-AD to TST-AF); all three passed on 2026-12-25 |
| 1.6 | 2026-12-25 | TST-T: `FEATURE` is written again (ARD-K) |
| 1.7 | 2026-12-25 | TST-Z to TST-AN: the standing rules, in a part of their own |
| 1.8 | 2026-12-26 | TST-A, TST-G and TST-H: every command and a bad name, a refused option, square brackets |
| 1.9 | 2026-12-26 | TST-AO to TST-AX: the PR mode, in a part of their own |
| 1.10 | 2026-12-26 | Traceability of PRD-AK to PRD-AW; TST-AY to TST-BD added |
| 1.11 | 2026-12-26 | TST-BE added |
| 1.12 | 2026-12-26 | New cases for the faults of the review of 2026-12-25 |
| 1.13 | 2026-12-26 | TST-BE has tests and passes |
| 1.14 | 2026-12-26 | TST-BH and TST-BI added (PRD-AY, PRD-AZ) |
| 1.15 | 2026-12-26 | TST-BJ added (QUES-AA) |
| 1.16 | 2026-12-26 | TST-BG names its tests and passes |
| 1.17 | 2026-12-26 | TST-N: pushed and unpushed work |
| 1.18 | 2026-12-26 | TST-BI: a branch from another machine, a deleted folder |
| 1.19 | 2026-12-27 | TST-R: a damaged file, switches at one moment, a skill without a folder, an unknown name |
| 1.20 | 2026-12-27 | TST-M: commits told from text that names one, each in its own folder |
| 1.20.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 1.20.2 | 2026-12-27 | TST-Y: a needed skill that is switched off |
| 1.20.3 | 2026-12-27 | TST-W to TST-Y have a result (TST-X: the run of 2026-12-25); QUES-A is covered by TST-A, and QUES-B by `test_own_marker.py`; TST-BF and TST-BK are named in the pointer to the PR mode |
| 1.20.4 | 2026-12-27 | PRD-K is covered by TST-BN too |
