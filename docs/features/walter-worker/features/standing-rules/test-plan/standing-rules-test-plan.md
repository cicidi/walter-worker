---
feature: standing-rules
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Standing Rules — Test Plan

Each case names the requirement from the [PRD](../prd/standing-rules-prd.md) it covers and the pytest test that implements it at commit `aee499f`. All the tests are in `tests/python/test_rules.py`. They run against a rules file and a project catalog in a temporary folder, and the dashboard requests go through FastAPI's test client (design DSGN-G).

## Test Cases

| ID | Covers | Case | Pytest test |
|---|---|---|---|
| **TST-A** | PRD-A | A missing rules file means no rules, and rules survive a save and a load with their order and flags | `test_a_missing_file_means_no_rules`, `test_rules_survive_a_save_and_load` |
| **TST-B** | PRD-B | The block holds only the enabled rules, activation writes it beside the feature block and reports the count, and with no rules file no block is written | `test_the_block_holds_only_enabled_rules`, `test_activating_a_feature_writes_the_enabled_rules`, `test_no_rules_file_leaves_the_local_md_without_a_block` |
| **TST-C** | PRD-C | Activating twice keeps one block with the same text, and switching every rule off removes the block while the feature block stays | `test_activating_twice_keeps_one_block`, `test_switching_every_rule_off_removes_the_block` |
| **TST-D** | PRD-D | The read request returns the rules in file order with the total, the enabled count, and the file's path | `test_the_api_lists_rules_with_counts` |
| **TST-E** | PRD-D | The Rules page shows the groups, the count, the file's path, and the empty state | No test yet; opened in a browser by hand for PRs #35 and #42 |
| **TST-F** | PRD-E | A switch writes the flag to the file, both through the function and through the request, in both directions | `test_set_enabled_writes_the_file`, `test_the_api_switches_a_rule` |
| **TST-G** | PRD-E | An unknown rule is refused as not found, a request without the dashboard header is refused, and the file is unchanged | `test_set_enabled_rejects_an_unknown_rule`, `test_switching_an_unknown_rule_is_a_404`, `test_the_switch_needs_the_dashboard_header` |
| **TST-H** | PRD-F | A switch is written into the project and its worktree and the reply names both files; the last rule switched off and on again still reaches the folder | `test_a_switch_is_written_into_the_project_and_its_worktree`, `test_switching_the_last_rule_off_and_on_again_still_reaches_the_folder` |
| **TST-I** | PRD-F | A catalog folder without a feature or a rules block, and a catalog path that does not exist, are left alone; a switch that changes no text reports no folder | `test_a_folder_without_a_feature_is_left_alone`, `test_a_switch_that_changes_nothing_reports_no_folder` |
| **TST-J** | PRD-G | A comment and an unknown key in the rules file survive a switch, or the file is backed up first | No test yet; fails today (QUES-A) |
| **TST-K** | PRD-G | Text after a rules START marker that has no END marker survives activation and a switch | No test yet; fails today (QUES-B) |
| **TST-L** | PRD-G | A switch backs up each `CLAUDE.local.md` it changes in another project | No test yet; fails today (QUES-D) |
| **TST-M** | PRD-B | With a rules file that cannot be read, activation prints a one-line error and the folder keeps its active feature | No test yet; fails today (QUES-C) |
| **TST-N** | PRD-H | Every test runs with its own rules file and project catalog | The fixtures `_isolate_rules_file` and `_isolate_project_catalog` in `tests/python/conftest.py`; checked by reading them, and `test_a_missing_file_means_no_rules` would fail without the first |

Not covered today: the Rules page in a browser (TST-E); a folder that was deactivated and still holds a rules block, and what happens to it after every rule is switched off and one is switched on again (QUES-E); a catalog project that is not a git checkout; a file that carries only the old `INITIATIVE` marker; a hand edit of the rules file followed by a switch of another rule (QUES-F); two rules with the same id (QUES-C); and a switch request without the `enabled` value. The open questions are in the [design](../design/standing-rules-design.md#open-questions).

## Test Execution Order

The file runs in any order, because every test builds its own rules file and folders. Read from top to bottom, it goes from the rules file, to the block and activation, to the two dashboard requests, and last to the folder sweep, which needs git to make a worktree.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. TST-E has no automated test, so the page's layout is verified only by hand. TST-J, TST-K, TST-L, and TST-M have no test and would fail today; TST-J and TST-K are tied to the blocking open questions QUES-A and QUES-B, and TST-L and TST-M to the non-blocking QUES-D and QUES-C.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A |
| PRD-B | TST-B, TST-M |
| PRD-C | TST-C |
| PRD-D | TST-D, TST-E |
| PRD-E | TST-F, TST-G |
| PRD-F | TST-H, TST-I |
| PRD-G | TST-J, TST-K, TST-L |
| PRD-H | TST-N |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Written with one or more cases per requirement, mapped to the pytest tests at `aee499f`; untested behavior listed (ARD-F) |
