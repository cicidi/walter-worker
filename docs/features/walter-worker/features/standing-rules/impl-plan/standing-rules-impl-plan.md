---
feature: standing-rules
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Standing Rules — Implementation Plan

This plan was written after the code shipped. Each task records a unit of work that exists at commit `aee499f`, what it depends on, what it blocks, and the test that proves it. Behavior is defined in the [design](../design/standing-rules-design.md).

## Global Constraints

Only rules that are switched on reach a project folder. A write to a `CLAUDE.local.md` changes the rules block and nothing else the user wrote, and a write to the rules file changes one flag (PRD-G). The switch is refused without the dashboard header (ARD-C). No test reads the developer's own rules file or writes into a real project folder (ARD-E). The code at `aee499f` does not yet meet the second constraint everywhere; the exceptions are QUES-A, QUES-B, and QUES-D in the [design](../design/standing-rules-design.md#open-questions).

## Acceptance Criteria

The feature is not done while a blocking open question is open: QUES-A or QUES-B. Beyond that, it is done when the tasks below are done, the pytest cases in their Verify lines pass, and every other open question is fixed or explicitly accepted by the owner.

## Execution order

IMPL-A first, because every other task reads the rules file. IMPL-B, IMPL-C, and IMPL-F depend only on IMPL-A and can proceed in parallel. IMPL-D needs the read interface of IMPL-C, and IMPL-E comes last because it joins the block writer of IMPL-B to the switch of IMPL-D.

## IMPL-A — The rules file

Read the rules from `~/.coworker/rules.yaml` or the path in `COWORKER_RULES_FILE`, treat a missing file as no rules, and save through a temporary file (DSGN-A). Depends on: nothing. Blocks: IMPL-B, IMPL-C, IMPL-D, and IMPL-F.

Verify: `tests/python/test_rules.py` `test_a_missing_file_means_no_rules` and `test_rules_survive_a_save_and_load` pass.

## IMPL-B — The rules block on activation

Build the block from the enabled rules and apply it when a feature is started or activated: replace an existing block, add a missing one, and remove the block when no rule is enabled (DSGN-B, DSGN-C). Depends on: IMPL-A. Blocks: IMPL-E.

Verify: `tests/python/test_rules.py` `test_the_block_holds_only_enabled_rules`, `test_activating_a_feature_writes_the_enabled_rules`, `test_activating_twice_keeps_one_block`, `test_switching_every_rule_off_removes_the_block`, and `test_no_rules_file_leaves_the_local_md_without_a_block` pass.

## IMPL-C — The read interface and the Rules page

Serve the rules with their counts and the file's path, and show them on the Rules page in groups by category (DSGN-D). Depends on: IMPL-A. Blocks: IMPL-D.

Verify: `tests/python/test_rules.py` `test_the_api_lists_rules_with_counts` passes. The page has no automated test; PR #35 records that it was opened in a browser by hand.

## IMPL-D — The switch

Set one rule's flag through the dashboard request, refuse a request without the dashboard header, and answer not found for an unknown id (DSGN-E). Depends on: IMPL-A and IMPL-C. Blocks: IMPL-E.

Verify: `tests/python/test_rules.py` `test_set_enabled_writes_the_file`, `test_set_enabled_rejects_an_unknown_rule`, `test_the_api_switches_a_rule`, `test_the_switch_needs_the_dashboard_header`, and `test_switching_an_unknown_rule_is_a_404` pass.

## IMPL-E — A switch reaches the folders that take the rules

After a switch, rewrite the block in each catalog project checkout and worktree that has an active feature or a rules block, and return the files written (DSGN-F). Depends on: IMPL-B and IMPL-D. Blocks: nothing.

Verify: `tests/python/test_rules.py` `test_a_switch_is_written_into_the_project_and_its_worktree`, `test_switching_the_last_rule_off_and_on_again_still_reaches_the_folder`, `test_a_folder_without_a_feature_is_left_alone`, and `test_a_switch_that_changes_nothing_reports_no_folder` pass.

## IMPL-F — Test isolation

Give every test its own rules file and project catalog (DSGN-G). Depends on: IMPL-A. Blocks: nothing.

Verify: the fixtures `_isolate_rules_file` and `_isolate_project_catalog` in `tests/python/conftest.py` apply to every test without being requested, and `test_a_missing_file_means_no_rules` passes on a machine whose own rules file holds rules.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Written as a record of shipped work at `aee499f`, with Verify lines (ARD-F) |
