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
| **TST-A** | PRD-A | An invalid name is rejected | `test_features_manager.py::test_create_invalid_name` |
| **TST-B** | PRD-B | A record survives a load and save with unknown keys intact | `test_config.py` `test_load_save_preserves_unknown_keys` |
| **TST-C** | PRD-C | Creating an existing name reports it and exits 0 | `test_features_manager.py::test_create_duplicate`; `test_cli.py` `TestFeatureCreate` |
| **TST-D** | PRD-D | `start` creates, scopes, and activates | `test_cli.py` `TestFeatureStart` |
| **TST-E** | PRD-E | Activating replaces the previous feature's block, and removing one block leaves another | `test_features_manager.py::test_activate_deactivates_previous_first`; `test_local_claude_md.py` `test_inject_feature_replaces_previous`, `test_remove_feature_only_removes_specified` |
| **TST-F** | PRD-E | A project with no block has no active feature | `test_features_manager.py::test_active_name_no_feature_in_file` |
| **TST-G** | PRD-F | Edit options change the record, and archiving sets the status | `test_cli.py` `TestFeatureEdit`, `TestFeatureArchive` |
| **TST-H** | PRD-G | `list` and `show` print without writing | `test_cli.py` `TestFeatureList`, `TestFeatureShow` |
| **TST-I** | PRD-H | Removing an active feature deactivates it first, clears its block in other catalog projects while keeping their other text, and names the documentation folders it kept | `test_features_manager.py::test_remove_deactivates_if_active`; `test_cli.py` `TestFeatureRemove`, `TestFeatureRemoveSweepsOtherProjects::test_the_block_is_cleared_elsewhere_too`, `TestFeatureRemoveReportsKeptDocs::test_the_kept_docs_are_named` |
| **TST-J** | PRD-I | The old placeholder is upgraded and old marker blocks are removed; the `initiative` group mirrors every subcommand | `test_local_claude_md.py` `test_legacy_placeholder_is_read_and_upgraded`, `test_legacy_marker_block_is_removed`; `test_cli.py` `test_alias_mirrors_every_feature_subcommand`; the marker migration (rewrite, backup, second run unchanged, clean file untouched, known files, run by `upgrade`) in `test_marker_migration.py` |
| **TST-K** | PRD-J | `remove` backs up another project's file before clearing its block | No test yet; the sweep test in TST-I does not check the backup |
| **TST-L** | PRD-E | Activating a feature twice and then deactivating it leaves the file byte for byte as it was | No test yet; today the case would fail (QUES-G) |

The cases below also have a result.

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-M** | PRD-K | An edit or commit without a feature is refused; the exceptions pass | `test_feature_gate.py`; `on-pre-tool.bats` | pass 2026-12-14 |
| **TST-N** | PRD-L | The right handoff is shown, stale ones are marked, one is written per feature, the first opens the main issue, a dead process is found at once, a broken reply gets a skeleton | `test_handoff.py`; `on-session-start.bats`, `on-session-end.bats` | pass 2026-12-14 |
| **TST-O** | PRD-M | No key reaches the model or the tracker, and a public repository gets nothing | `test_handoff.py` | pass 2026-12-14 |
| **TST-P** | PRD-K, PRD-L | Refuse, add a feature, edit, close, read in the next session | by hand | pass 2026-12-14 |
| **TST-Q** | PRD-N | Places, people, documents and decisions are given and cut at the limit; worktrees, the folder that holds them, and a removed worktree share one name for notes | `test_facts.py`, `on-session-start.bats` | pass 2026-12-14 |
| **TST-R** | PRD-L | Flags keep their default, save at once, refuse an off skill; the start hook says a handoff was not loaded | `test_flags.py`; `on-session-start.bats` | pass 2026-12-16 |
| **TST-S** | PRD-O | Every reader finds a `WW-FEATURE` block, and it counts before a `FEATURE` block | `test_own_marker.py`; `on-session-start.bats` | pass 2026-12-25 |
| **TST-T** | PRD-O | Activation writes `WW-FEATURE`; an older block of walter-worker's gives way to it, and another harness's `FEATURE` block and the user's own text stay, also through `deactivate` and `purge` | `test_own_marker.py` `test_activation_writes_the_own_marker_and_leaves_another_harness_alone`, `test_switching_features_never_removes_another_harness_block`; `test_purge.py` `test_strip_blocks_leaves_unclosed_and_foreign_markers` | pass 2026-12-25 |
| **TST-U** | PRD-P | A project folder and a folder of checkouts with no `CLAUDE.local.md` are told the parent folder's file by its path and not by its feature; a folder with its own file, and one with none above it, are told nothing | `on-session-start.bats` | pass 2026-12-25 |
| **TST-V** | PRD-Q | The facts have a line for each project in scope with its context and stack, read from both sides of upstream and downstream; a project of which nothing is known has none. The lines keep to their share of the facts, a folder that cannot be scanned costs only its stack, and a project the catalog does not hold is named | `test_facts.py` `test_each_project_in_scope_comes_with_its_context_and_its_stack`, `test_what_another_project_says_of_this_one_counts_too`, `test_a_project_folder_that_cannot_be_scanned_costs_only_its_stack`, `test_the_context_of_many_projects_leaves_room_for_the_rest`; `test_cli.py` `test_start_resolves_project_name_from_catalog` | pass 2026-12-25 |

Not covered by any test today: the backup taken before the cross-project sweep (TST-K), the file staying unchanged across repeated activation (TST-L, QUES-G), the old `initiatives/` folder (QUES-C), an active-feature lookup on an old marker (QUES-B), and how the command line reports an invalid name (QUES-A). These gaps are tracked in the [design](../design/feature-system-design.md#open-questions).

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
| PRD-H | TST-I |
| PRD-I | TST-J |
| PRD-J | TST-K |
| PRD-K | TST-M, TST-P |
| PRD-L | TST-N, TST-P, TST-R |
| PRD-M | TST-O |
| PRD-N | TST-Q |
| PRD-O | TST-S, TST-T |
| PRD-P | TST-U |
| PRD-Q | TST-V |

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
