---
feature: setup-deploy
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Setup and Deploy — PRD: checkout layout and upgrade

## Overview

This part belongs to the [PRD](setup-deploy-prd.md). It adds the requirements that walter-worker PRs #44, #51, #65, and #69 put into effect between commits `634adf1` and `aee499f`.

The install scripts assumed that the two repositories they work with, walter-worker and the skill source the-super-lab, each sit in one fixed folder. Since `coworker feature start` gives each feature its own worktree (an extra checkout of a repository in another folder), a checkout can also sit in a folder named `<name>-worktrees`. The scripts then found no skill source and still reported success, and an old plugin path stayed registered. The same period also replaced the text of the upgrade procedure, which could no longer be followed step by step. How the scripts and the procedure behave today is in the [design part](../design/setup-deploy-design-layout-and-upgrade.md); terms are in the [design's Terms section](../design/setup-deploy-design.md#terms).

## Goals and Success Metrics

| Goal | Success metric |
|---|---|
| The installer finds the skill source wherever the owner's layout puts it | With the-super-lab only at `~/project/the-super-lab-worktrees/the-super-lab`, an install deploys its skills and does not print "not found" |
| Standards that skills read stay current on the machine | After an install, a standards folder without a `SKILL.md` exists under each tool's skills folder with the source's content |
| OpenCode loads the plugin once, from where it is | After two installs from a moved checkout, the `plugin` list has exactly one walter-worker entry |
| An upgrade can be followed step by step and checked | The upgrade skill names only commands that exist and ends with a comparison of before and after |

## User Stories

As a developer whose checkouts live in a `-worktrees` folder, I want the installer to find the skill source there, so that an install that says it succeeded has really deployed the skills.

As a developer who uses the spec skills, I want the standards those skills read to be installed and refreshed with them, so that a skill never reads a stale hand copy.

As an OpenCode user who moved the walter-worker checkout, I want the old plugin path to leave my configuration, so that OpenCode does not try to load a folder that is gone.

As a developer who asks the agent to upgrade walter-worker, I want it to check both checkouts first, back up, run the real scripts, and show me evidence afterwards, so that an upgrade never installs older skills without my knowing.

## Functional Requirements

| ID | Requirement |
|---|---|
| PRD-L | `install.sh` and `update.sh` find the-super-lab at `~/project/the-super-lab`, and otherwise at `~/project/the-super-lab-worktrees/the-super-lab`. A folder given in `THE_SUPER_LAB_DIR` that exists is used in place of both. |
| PRD-M | A the-super-lab folder that holds markdown files but no `SKILL.md` reaches Claude Code, Cursor, and OpenCode in the same way a skill does, and is refreshed on every run. A folder with neither is not deployed. |
| PRD-N | After registration, the OpenCode `plugin` list holds exactly one entry for walter-worker's analytics plugin, and it names the checkout the installer ran from. Entries of other plugins are kept. |
| PRD-O | `uninstall.sh` replaces `settings.json` in one step, so that an interrupted run leaves the old file or the new one, and the file keeps its permission bits. |
| PRD-P | The upgrade procedure checks both checkouts before it changes anything and stops when an upgrade would merge into a branch that is not the default one or would deploy older skills. It then takes a backup, runs `update.sh` and `coworker upgrade`, and ends with evidence of what changed. It holds no fixed path to either checkout. |

PRD-F in the [PRD](setup-deploy-prd.md) already requires the installer to register its hooks without adding one twice. Two hooks were added under it, on the SessionStart and Notification events; the design part lists them under DSGN-K.

## Out of Scope

Installing the two systemd service files in `setup/dashboard/` and `setup/qdrant/` is not done by any script; the user installs them by hand (DSGN-N and QUES-M in the design part). What those services do belongs to the [analytics dashboard](../../analytics-dashboard/prd/analytics-dashboard-prd.md) and the [memory platform](../../../../memory-platform/prd/memory-platform-prd.md). What the SessionStart and Notification hooks and the OpenCode plugin do belongs to the [analytics listener](../../analytics-listener/prd/analytics-listener-prd.md). Finding the walter-worker checkout itself is not a requirement on the scripts: each script works on the checkout it is run from.

## Resources Needed

Nothing beyond the [PRD](setup-deploy-prd.md#resources-needed). The upgrade procedure also uses `systemctl` when the dashboard service is installed, and `curl` and `md5sum` for its checks; on a machine without them, what the procedure should do is UNKNOWN, because the skill names no substitute. The owner should say whether the procedure must work on macOS.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with PRD-L to PRD-P, from the scripts and the upgrade skill at `aee499f` and PRs #44, #51, #65, and #69 |
