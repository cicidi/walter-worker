---
feature: feature-system
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Feature System — Test Plan: worktrees

This part belongs to the [test plan](feature-system-test-plan.md). It lists the cases for the requirements in the [PRD part](../prd/feature-system-prd-worktrees.md), each with the pytest test that implements it at commit `aee499f`. All tests named here are in `tests/python/test_feature_worktree.py`. They create real git repositories in a temporary folder and never touch a real project.

## Test Cases

| ID | Covers | Case | Pytest test |
|---|---|---|---|
| TST-M | PRD-K | A folder outside git, a subfolder of a repository, and a repository without a commit get no worktree | `test_a_folder_outside_git_gets_no_worktree`, `test_a_subfolder_of_a_repo_gets_no_worktree`, `test_a_repo_without_commits_gets_no_worktree` |
| TST-N | PRD-K | The worktree sits beside the project on its own branch; asking twice reuses it; an existing branch is checked out and not created again; started from a worktree, the new one belongs to the original checkout | `test_the_worktree_sits_beside_the_project_on_its_own_branch`, `test_asking_twice_reuses_the_worktree`, `test_an_existing_branch_is_checked_out_not_recreated`, `test_started_from_a_worktree_the_new_one_belongs_to_the_original` |
| TST-O | PRD-K | The untracked `CLAUDE.local.md` of the original checkout is carried into a new worktree | `test_the_untracked_local_md_is_carried_over` |
| TST-P | PRD-K | `start` activates the feature in the worktree and leaves the original checkout alone; `--no-worktree` keeps the earlier behavior | `test_feature_start_activates_in_the_worktree`, `test_feature_start_no_worktree_keeps_the_old_behaviour` |
| TST-Q | PRD-K | When git refuses, because the branch is checked out elsewhere, the refusal is reported and `start` activates in the given folder; a bad name is rejected before git is touched | `test_a_branch_checked_out_elsewhere_is_reported`, `test_feature_start_falls_back_when_git_refuses`, `test_feature_start_rejects_a_bad_name_before_touching_git` |
| TST-R | PRD-L | Without `--branch` the recorded branch is the worktree's branch for a new and for a reused worktree, the checked-out branch with `--no-worktree`, and none outside git; a given `--branch` wins | `test_feature_start_records_the_worktree_branch`, `test_feature_start_reusing_the_worktree_records_its_branch`, `test_feature_start_without_worktree_records_the_checked_out_branch`, `test_feature_start_outside_git_records_no_branch`, `test_feature_start_given_branch_wins` |
| TST-S | PRD-M | The `feature` skill moves the session into the feature's worktree after create and activate | No test. The skill is a text an agent follows; the only automated checks on it are the frontmatter and command-reference checks of the skill commands feature. |

Not covered by any test today: starting a new branch from the remote's default branch, because no test repository has a remote; the fetch that times out; `remove` with a worktree present (QUES-L); and a reused worktree that is on another branch (QUES-O). The session-start message is covered by the analytics listener's cases TST-K and TST-L, in `tests/hooks/on-session-start.bats`; its case "points a new feature at its worktree" checks the sentence that QUES-N questions. The questions are in the [design part](../design/feature-system-design-worktrees.md#open-questions).

## Test Execution Order

The cases are independent; each builds its own repository. The file runs in the order written: the worktree functions first (TST-M to TST-O, and the first test of TST-Q), then the `start` command (TST-P to TST-R). Git must be installed on the machine that runs them.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. TST-S has no test, so PRD-M is checked by reading the skill, not by a test run.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-K | TST-M, TST-N, TST-O, TST-P, TST-Q |
| PRD-L | TST-R |
| PRD-M | TST-S |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with TST-M to TST-S for PRD-K to PRD-M, from the tests at `aee499f` |
