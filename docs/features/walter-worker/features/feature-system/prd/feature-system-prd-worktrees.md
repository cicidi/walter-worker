---
feature: feature-system
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Feature System — PRD: worktrees

## Overview

This part belongs to the [PRD](feature-system-prd.md). It adds the requirements that walter-worker PRs #36, #56, and #63 put into effect between commits `634adf1` and `aee499f`.

Until then a feature was activated in the project's one checkout, the folder that holds the working files of its git repository. Several AI sessions working on different features shared that folder, and one session switching the branch changed the files under the others. `coworker feature start` now gives each feature a worktree: an extra checkout of the same repository in its own folder, on its own branch. Each feature then has its own files, its own branch, and its own `CLAUDE.local.md`. How the commands behave today is in the [design part](../design/feature-system-design-worktrees.md).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| Sessions on different features do not disturb each other | After `coworker feature start` in a git checkout, the original checkout's branch and files are unchanged, and the feature is active in a folder of its own |
| The record tells the truth about branches | The "Projects in scope" table of a feature started without `--branch` shows the branch that is checked out where the feature is active |
| The session works where the feature is | After the `feature` skill has created or activated a feature that has a worktree, the session's folder is that worktree |

## User Stories

As a developer running several AI sessions on one repository, I want each feature to have its own folder and branch, so that one session never switches the branch under another.

As a developer reading a feature's block, I want the branch shown there to be the branch the work is really on, so that I do not look for the work on `main`.

As a developer who asks the agent to start a feature, I want the session itself to move into the feature's folder, so that the next edit lands on the feature's branch and not in the original checkout.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-K | In a git checkout, `start` gives the feature its own worktree on its own branch, beside the original checkout, and activates the feature there. It reuses a worktree the feature already has. The original checkout is left as it is. `--no-worktree` turns this off. When no worktree can be made, `start` says why and activates in the given folder. |
| PRD-L | When `--branch` is not given, `start` records the project with the branch that is checked out in the folder where the feature is activated, and with no branch when there is none. A given `--branch` wins. |
| PRD-M | After the `feature` skill has created or activated a feature that has a worktree, the session works in that worktree, and the agent has told the user which folder and branch the session is in. |

PRD-D in the [PRD](feature-system-prd.md) still holds: `start` creates the feature if needed, adds the project to its scope, and activates it, in one command. PRD-K says where.

That a new session is told which feature its folder has is a requirement of the analytics listener (its PRD-I, in the [session hooks and import part](../../analytics-listener/prd/analytics-listener-prd-session-hooks-and-import.md)), because that feature owns the hook.

## Out of Scope

Removing a feature's worktree or branch is not done by any command (QUES-L in the [design part](../design/feature-system-design-worktrees.md#open-questions)). Moving a session from the command line is not possible, because `coworker` runs as a child process; PRD-M is therefore a requirement on the skill's text. The standing-rules block that activation also writes belongs to [standing rules](../../standing-rules/design/standing-rules-design.md).

## Resources Needed

Git must be installed, in a version that supports `git worktree` and `git rev-parse --path-format=absolute`. The lowest version that works is UNKNOWN: no document or test names one, and the owner should say which version walter-worker supports. Creating a branch from the remote's default branch needs network access for one fetch; without it, `start` goes on after at most 30 seconds.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with PRD-K to PRD-M, from the code at `aee499f` and PRs #36, #56, and #63 |
