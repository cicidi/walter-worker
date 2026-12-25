---
feature: feature-system
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Feature System — Design: worktrees

This part belongs to the [design](feature-system-design.md). It specifies what walter-worker PRs #33, #36, #56, and #63 changed between commits `634adf1` and `aee499f`: `coworker feature start` gives each feature its own git worktree, the project is recorded with the branch that is really checked out, a new session is told which feature its folder has, and the `feature` skill moves the session into the worktree. The requirements are PRD-K to PRD-M in the [PRD part](../prd/feature-system-prd-worktrees.md), and the decisions are ARD-G to ARD-I in the [decision history part](../decision-history/feature-system-decision-history-02-2026-12.md). Every statement below was read from the code at commit `aee499f`; a statement that is an inference says so.

## Terms

| Term | Meaning |
|---|---|
| Checkout | A folder that holds the working files of a git repository |
| Worktree | An extra checkout of the same repository in another folder, on its own branch. Git creates it with `git worktree add`, and all worktrees share one history. |
| Original checkout | The checkout the repository was cloned into, as opposed to its worktrees |
| Session | One run of an AI coding tool, such as Claude Code, in one folder |

## Design

### DSGN-G — A worktree per feature

`start` has a new pair of options, `--worktree` and `--no-worktree`, and `--worktree` is the default. The name is checked first, so a bad name never reaches git (DSGN-A; the exit status is still 0, QUES-A).

With `--worktree`, the command decides from the project folder, which is the folder given with `-p` or else the current one.

| The project folder is | What `start` does |
|---|---|
| The top folder of a git checkout that has at least one commit. It may be the original checkout or one of its worktrees. | Uses the feature's worktree, creating it when it does not exist |
| A subfolder of a larger repository | No worktree; the feature is activated in the folder itself |
| Not in a git repository, or in a repository with no commit yet | No worktree; the feature is activated in the folder itself |

The worktree is the folder `<original folder name>-worktrees/<feature>` beside the original checkout, on the branch `feat/<feature>`. For an original checkout at `~/project/app` and a feature `billing`, that is `~/project/app-worktrees/billing`. The place is always worked out from the original checkout, also when `start` runs inside another worktree, so worktrees never nest.

| State before | Result |
|---|---|
| The worktree folder already holds a checkout | It is reused. The command prints `worktree already at <path>`. |
| The branch `feat/<feature>` exists and no worktree does | The worktree is created with that branch checked out. The branch is not created again or moved. |
| Neither exists | The branch is created together with the worktree. It starts from the default branch of the remote named `origin`, after one quiet fetch that is given up after 30 seconds. When there is no such remote, or its default branch is not known locally, it starts from what the original checkout has checked out. The command prints `created worktree <path> on branch feat/<feature>`. |
| Git refuses, for example because the branch is checked out in another folder | The command prints `No worktree (<git's reason>); activating in <folder>.` and carries on in the project folder |

A new worktree gets a copy of the original checkout's `CLAUDE.local.md` when the original has one and the worktree does not. Git does not track that file, so without the copy the project notes in it would be missing from the worktree. A reused worktree is not given a copy.

Everything `start` did before now happens in the worktree: `docs/features/<feature>/` is scaffolded there when the record is new, and the feature's block is written into the worktree's `CLAUDE.local.md` (DSGN-C, DSGN-D). The original checkout is not changed: its files, its branch, and its `CLAUDE.local.md` stay as they were. The project is added to the feature's scope under the original checkout's folder name, not the worktree's folder name, and only when it is not in scope already (the catalog lookup still fails as QUES-F describes). When the feature ends up active in a folder other than the one the command was given, the last line printed is `Open sessions for this feature in <path>`.

With `--no-worktree`, `start` behaves as DSGN-C in the design describes: it activates in the given folder and creates no worktree and no branch. This implements PRD-K. Source: `src/coworker/features/worktree.py` and the `start` command in `src/coworker/cli.py` at `aee499f`; PR #36.

### DSGN-H — The recorded branch

Each project in a feature's scope is stored with a list of branches (DSGN-B), and the block shows them in its "Projects in scope" table. Before PR #63, `start` recorded `main` whenever `--branch` was not given, also in a repository with no `main` branch.

| How `start` was called | Branches recorded for the project |
|---|---|
| With `-b`, a comma-separated list | That list |
| Without `-b`, activated in a worktree, new or reused | `feat/<feature>` |
| Without `-b`, with `--no-worktree` or after git refused | The branch checked out in the project folder |
| Without `-b`, outside git, or with no branch checked out (a detached HEAD) | None; the list is empty |

The branch is recorded only when `start` adds the project to the scope. A project that is already in scope keeps the branches it has. This implements PRD-L. Source: the `start` command in `src/coworker/cli.py` at `aee499f`; PR #63, which fixes issue #59.

### DSGN-I — The other commands and worktrees

Only `start` knows about worktrees. The other commands act on the folder they are given.

`activate NAME -p DIR` writes the block into `DIR` and does not look for the feature's worktree. To activate a feature in its worktree, the caller passes the worktree's path, which is what the `feature` skill does (DSGN-K). `deactivate` likewise changes only the folder it is given.

`remove` deletes the record and clears the feature's block from the current project and from the folder of every catalog project (DSGN-E). It does not remove the feature's worktree or the branch `feat/<feature>`, and it does not look into worktrees, so the block stays in the worktree's `CLAUDE.local.md` unless `remove` was run from inside that worktree (QUES-L).

`coworker upgrade` does look into worktrees: its marker migration covers every checkout of every catalog project (DSGN-F; core-cli DSGN-P in the [core CLI file safety part](../../core-cli/design/core-cli-design-file-safety.md)).

### DSGN-J — What a new session is told

A Claude Code session that starts in a folder is told which feature that folder has. The message is produced by the SessionStart hook, which the [analytics listener](../../analytics-listener/design/analytics-listener-design-session-hooks.md) owns and specifies in its clause DSGN-F; the feature system depends on three points of it.

First, the hook reads only the `CLAUDE.local.md` of the session's own project folder, which is the top folder of the git checkout the session is in, or the session's folder outside git. The comment in the hook explains why: before PR #33 a folder under the home folder with no file of its own took on the feature in the home folder's `CLAUDE.local.md`, which belongs to another project. With one worktree per feature, each worktree has its own file, and the hook reports that worktree's feature.

Second, when the folder has no feature block, the message tells the agent to ask the user before any other work, and names the two commands of this feature: `coworker feature start <name> -p <folder>` for a new feature and `coworker feature activate <name> -p <folder>` for an existing one.

Third, the message says that `start` "makes a worktree at `<folder>-worktrees/<name>`". That is true when the session's folder is an original checkout. When the session's folder is itself a worktree, DSGN-G puts the new worktree beside the original checkout, so the path in the message is wrong (QUES-N).

### DSGN-K — The `feature` skill moves the session

`coworker` runs as a child process of the AI tool, so it cannot change the folder the session works in. After `start`, the feature is active in its worktree while the session is still in the original checkout. The `feature` skill, version 0.3.0, is the instruction text that tells the agent how to use these commands; since PR #56 it tells the agent to move the session.

1. The agent takes the worktree's path from the line `Open sessions for this feature in <path>` that `start` prints. For an existing feature it looks for the branch `feat/<name>` in the output of `git worktree list`. It does not build the path by hand.
2. For an existing feature that has a worktree, it runs `coworker feature activate <name> -p <path>`.
3. When the session is not in that folder, it switches into it. In Claude Code it calls the `EnterWorktree` tool with that path, also when the worktree existed before.
4. It checks the result with `pwd` and `git branch --show-current`, and tells the user which folder and branch the session is in.

The agent stays where it is when there is no worktree: the project is not a git checkout, `--no-worktree` was given, or `start` printed `No worktree (...)`. This implements PRD-M. The skill is a text the agent follows, so nothing enforces these steps. Source: `skills/feature/SKILL.md` at `aee499f`; PR #56. How the skill is shipped and checked is in the [skill commands design](../../skill-commands/design/skill-commands-design.md), its clause DSGN-A.

### What activation also triggers

Two things happen on `start` and `activate` that other features own. Activation also writes the standing-rules block into the same `CLAUDE.local.md`, outside the feature's markers, as the [standing rules design](../../standing-rules/design/standing-rules-design.md) specifies (PRs #35 and #42; QUES-M below records what this means for PRD-E). After activation the command starts `coworker memory feature-notes --write` in the background, which picks notes from earlier sessions for the feature; that is specified in the [memory platform's feature notes part](../../../../memory-platform/design/memory-platform-design-feature-notes.md).

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Two sessions in one checkout switch branches under each other | Each feature works in its own worktree on its own branch (DSGN-G) |
| `start` fails because git cannot make the worktree | It reports git's reason and activates in the given folder (DSGN-G) |
| The session keeps working in the original checkout after `start` | The command prints where to open sessions, and the skill moves the session (DSGN-K); not enforced |
| Worktrees and branches of removed features pile up | Not mitigated today (QUES-L) |

## Open Questions

These rows continue the tracker in the [design](feature-system-design.md#open-questions).

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-L | `remove` leaves the feature's worktree, its branch `feat/<name>`, and the feature block in the worktree's `CLAUDE.local.md`. By inference, a session opened there later is still told the removed feature is active. Should `remove` clear the block in the worktree, and offer to remove a worktree that has no uncommitted work? | Read in `src/coworker/features/manager.py` and `src/coworker/cli.py` at `aee499f`; not reproduced. No command of walter-worker removes a worktree. | cicidi | no |
| QUES-M | PRD-E says text outside the feature's block is never changed. Since PRs #35 and #42, activation also writes the standing-rules block outside the feature's markers. Should PRD-E name that block as an exception? | Behavior is specified in the standing rules design (its DSGN-C). The owner decides the wording of PRD-E. | cicidi | no |
| QUES-N | The session-start message names `<session folder>-worktrees/<name>` as the place of the new worktree. From inside a worktree the real place is beside the original checkout (DSGN-G). Should the message leave the path out, as the `feature` skill does? | Read in `src/coworker/analytics/hooks/on-session-start.sh` at `aee499f`; the hook is specified in analytics-listener DSGN-F. | cicidi | no |
| QUES-O | A reused worktree is not given the original checkout's `CLAUDE.local.md`, and a worktree made by hand at the same path is reused as it is, on whatever branch it has. `start` then records that branch. Should `start` check that a reused worktree is on `feat/<name>`? | Read in `src/coworker/features/worktree.py` at `aee499f`. `test_feature_start_reusing_the_worktree_records_its_branch` covers a worktree `start` made itself. | cicidi | no |

## Reversibility

A worktree that `start` made is removed with git itself: `git worktree remove <path>` and, when the branch is not wanted, `git branch -d feat/<name>`. Nothing in the original checkout was changed, so nothing there needs to be undone. To keep working the old way, pass `--no-worktree`.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the code at `aee499f`: DSGN-G to DSGN-K for PRs #33, #36, #56, and #63; QUES-L to QUES-O |
