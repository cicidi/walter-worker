---
feature: feature-system
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Feature System — Implementation Plan, part 2: December 2026

This part belongs to the [implementation plan](feature-system-impl-plan.md). Like the plan itself, it was written after the code shipped. Each task records a unit of work that was merged between commits `634adf1` and `aee499f`, what it depends on, what it blocks, and the tests that prove it. Behavior is defined in the [worktrees design part](../design/feature-system-design-worktrees.md). Tasks IMPL-A to IMPL-E are in the plan itself.

## Global Constraints

The constraints of the [implementation plan](feature-system-impl-plan.md#global-constraints) apply. Three were added by this work. First, `start` never changes the original checkout: not its files, not its branch, and not its `CLAUDE.local.md`. Second, a failure of git never stops `start`; it reports the reason and activates in the given folder. Third, a worktree's place is worked out from the original checkout only, so a worktree is never created inside another worktree.

## Acceptance Criteria

The work in this part is done when the tasks below are done and the tests in their Verify lines pass at `aee499f`. IMPL-H has no test, because it changes a text that an agent follows. None of the open questions this work raised (QUES-L to QUES-O in the [design part](../design/feature-system-design-worktrees.md#open-questions)) is marked blocking.

## Execution order

IMPL-F comes first. IMPL-G and IMPL-H both build on it and are independent of each other. In the repository, IMPL-F was merged in PR #36, IMPL-H in PR #56, and IMPL-G in PR #63.

## IMPL-F — A worktree per feature in `start`

Add the worktree functions and the `--worktree` and `--no-worktree` options, and activate the feature in the worktree (DSGN-G). Depends on: IMPL-C in the implementation plan, and no task in this part. Blocks: IMPL-G, IMPL-H.

Verify: `tests/python/test_feature_worktree.py` `test_the_worktree_sits_beside_the_project_on_its_own_branch`, `test_started_from_a_worktree_the_new_one_belongs_to_the_original`, `test_feature_start_activates_in_the_worktree`, `test_feature_start_no_worktree_keeps_the_old_behaviour`, and `test_feature_start_falls_back_when_git_refuses` pass.

## IMPL-G — Record the checked-out branch

Remove the fixed `main` default of `--branch` and record the branch checked out where the feature is activated (DSGN-H). Depends on: IMPL-F. Blocks: nothing.

Verify: `tests/python/test_feature_worktree.py` `test_feature_start_records_the_worktree_branch`, `test_feature_start_reusing_the_worktree_records_its_branch`, `test_feature_start_without_worktree_records_the_checked_out_branch`, `test_feature_start_outside_git_records_no_branch`, and `test_feature_start_given_branch_wins` pass.

## IMPL-H — The skill moves the session

Tell the agent, in the `feature` skill, to find the worktree, activate an existing feature there, switch the session into it, and check the result (DSGN-K). Depends on: IMPL-F. Blocks: nothing.

Verify: no automated test. `skills/feature/SKILL.md` at `aee499f` has the section "Move the session into the feature's worktree" with the four steps of DSGN-K, and `tests/python/test_skill_frontmatter.py` passes for the skill.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with IMPL-F to IMPL-H as a record of the work merged in PRs #36, #56, and #63 |
