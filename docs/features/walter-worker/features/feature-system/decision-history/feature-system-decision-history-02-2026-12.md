---
feature: feature-system
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Feature System — Decision History, part 2: December 2026

This part belongs to the [decision history](feature-system-decision-history.md). It records the decisions that walter-worker PRs merged between commits `634adf1` and `aee499f` put into effect for `coworker feature`. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected; an option the evidence does not show is written UNKNOWN. Behavior is in the [worktrees design part](../design/feature-system-design-worktrees.md).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-I | 2026-12-07 | Without `--branch`, `start` records the project with the branch checked out in the folder where the feature is activated, not with `main`. |
| ARD-H | 2026-12-05 | The `feature` skill moves the session into the feature's worktree after creating or activating a feature, and takes the path from the command's output or from git, never by building it. |
| ARD-G | 2026-12-05 | `start` gives each feature its own git worktree beside the original checkout, on the branch `feat/<feature>`, and activates the feature there. The original checkout is left as it is, and `--no-worktree` keeps the earlier behavior. |

## Evidence Appendix

### ARD-I

`--branch` defaulted to `main`, so every feature recorded the branch `main` for its project, also in a repository that has no `main` branch, and the "Projects in scope" table in `CLAUDE.local.md` showed it. The branch is now read from the folder the feature is activated in. Rejected: keeping a fixed default. Evidence: walter-worker commit `1244306`, merged in PR #63, which fixes issue #59; the tests `test_feature_start_records_the_worktree_branch` and the four tests after it in `tests/python/test_feature_worktree.py` at `aee499f`.

### ARD-H

`start` makes the worktree and activates the feature there, but `coworker` is a child process of the AI tool and cannot move the session, so the session stayed in the original checkout and kept editing there. The skill now tells the agent to switch. Rejected: only reporting the path, or telling the user to open a new session; the skill's text says this "is not enough when the session can switch". Building the path by hand was also rejected, in the skill's words because "the layout can change". Evidence: walter-worker PR #56 (`e16878c`); `skills/feature/SKILL.md` at `aee499f`, section "Move the session into the feature's worktree".

### ARD-G

Sessions that share one checkout switch branches under each other. A worktree per feature gives every piece of work its own folder, its own branch, and its own `CLAUDE.local.md`, while paths that point at the original checkout keep working. Rejected: UNKNOWN; the commit and the module's header name no other design, such as a second clone. The earlier behavior was kept as an option, `--no-worktree`, and is not the default. Evidence: walter-worker PR #36 (`9f5f740`); the header of `src/coworker/features/worktree.py` at `aee499f`. The decision that a new session is told its own folder's feature is ARD-I of the analytics listener, in its [decision history part 2](../../analytics-listener/decision-history/analytics-listener-decision-history-02-2026-12.md).

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-G to ARD-I, from PRs #36, #56, and #63 |
