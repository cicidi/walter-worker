---
feature: feature-system
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Feature System — Test Plan: the standing rules

This is a part of the [test plan](feature-system-test-plan.md). It tests the [PRD part on the standing rules](../prd/feature-system-prd-standing-rules.md). Identifiers continue from the entry file, which ends at TST-Y.

The automated tests are in `tests/python/test_rules.py`, except the one named in TST-AD. They ran on 2026-12-25 against commit `07fe388`. The cases that say "by hand" were run on the same day with a script and scratch files in a temporary home folder.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| TST-Z | PRD-U | A missing file means no rules; the rules are read with their order and flags | `test_a_missing_file_means_no_rules`, `test_the_rules_are_read_in_the_order_of_the_file` | pass 2026-12-25 |
| TST-AA | PRD-V | The block holds only the enabled rules; activation writes it beside the feature's block and says how many; without a rules file there is no block | `test_the_block_holds_only_enabled_rules`, `test_activating_a_feature_writes_the_enabled_rules`, `test_no_rules_file_leaves_the_local_md_without_a_block` | pass 2026-12-25 |
| TST-AB | PRD-W | Activating twice keeps one block with the same text; with every rule off the block is removed and the feature's block stays | `test_activating_twice_keeps_one_block`, `test_switching_every_rule_off_removes_the_block` | pass 2026-12-25 |
| TST-AC | PRD-X | The read request gives the rules in the order of the file, the two numbers and the path | `test_the_api_lists_rules_with_counts` | pass 2026-12-25 |
| TST-AD | PRD-X, PRD-Y | In a browser, a click on a switch changes the count and the file, and the count holds after a reload | `tests/browser/test_pages.py` `test_a_rule_is_switched_and_the_file_follows` | pass 2026-12-25 |
| TST-AE | PRD-Y | A switch writes the flag to the file, on and off | `test_set_enabled_writes_the_file`, `test_the_api_switches_a_rule` | pass 2026-12-25 |
| TST-AF | PRD-Y | An unknown rule is not found, and a request without the dashboard's header is refused and changes nothing | `test_set_enabled_rejects_an_unknown_rule`, `test_switching_an_unknown_rule_is_a_404`, `test_the_switch_needs_the_dashboard_header` | pass 2026-12-25 |
| TST-AG | PRD-Z | A switch is written into the project and its worktree, and the reply names both files; the last rule switched off and on again still reaches the folder | `test_a_switch_is_written_into_the_project_and_its_worktree`, `test_switching_the_last_rule_off_and_on_again_still_reaches_the_folder` | pass 2026-12-25 |
| TST-AH | PRD-Z | A folder without a feature or a rules block, and a catalog path that does not exist, are left alone; a switch that changes no text names no file | `test_a_folder_without_a_feature_is_left_alone`, `test_a_switch_that_changes_nothing_reports_no_folder` | pass 2026-12-25 |
| TST-AI | PRD-AA | A comment and an unknown key in the rules file survive a switch, and the file is backed up first | `test_a_switch_changes_only_the_line_of_its_rule`, `test_a_switch_is_backed_up_and_one_to_the_same_value_writes_nothing` | pass 2026-12-26 |
| TST-AJ | PRD-AA | Text after a rules START marker without an END marker survives an activation and a switch | `test_a_file_without_the_end_marker_is_left_and_named_by_an_activation`, `test_a_switch_skips_a_file_without_the_end_marker_and_names_it` | pass 2026-12-26 |
| TST-AK | PRD-AA | A switch backs up each `CLAUDE.local.md` it changes in another project, all in one backup | `test_a_switch_makes_one_backup_of_all_it_changes` | pass 2026-12-26 |
| TST-AL | PRD-V | With a rules file that cannot be read, activation says so in one line and the folder keeps its active feature | `test_an_activation_reads_the_rules_before_it_changes_anything` | pass 2026-12-26 |
| TST-AM | PRD-AB | Every test has its own rules file and project catalog | by hand: read the fixtures `_isolate_rules_file` and `_isolate_project_catalog` in `tests/python/conftest.py` | pass 2026-12-25 |
| TST-AN | PRD-V, PRD-W | A rule whose text has a backslash is written unchanged by a second activation too | `test_a_rule_is_written_as_its_text_stands_every_time` | pass 2026-12-26 |

No test covers the groups, the path and the empty state of the Rules page; the setting `hooks.rules_file` in the settings file, which was tried by hand on 2026-12-25 and works; and a catalog project that is not a git checkout.

## Test Execution Order

TST-Z to TST-AF first, because the folder sweep of TST-AG and TST-AH builds on the file, the block and the switch. TST-AD needs Playwright with a browser.

## Expected Pass Threshold

Every case must pass.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-U | TST-Z |
| PRD-V | TST-AA, TST-AL, TST-AN |
| PRD-W | TST-AB, TST-AN |
| PRD-X | TST-AC, TST-AD |
| PRD-Y | TST-AD, TST-AE, TST-AF |
| PRD-Z | TST-AG, TST-AH, TST-BG |
| PRD-AA | TST-AI, TST-AJ, TST-AK |
| PRD-AB | TST-AM |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Written with one or more cases per requirement, starting from the draft in walter-worker PR #141 |
| 0.2 | 2026-12-26 | TST-AI, TST-AJ and TST-AN have tests and pass (IMPL-S) |
| 0.3 | 2026-12-26 | TST-AK and TST-AL have tests and pass (IMPL-U) |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
