---
feature: setup-deploy
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Setup and Deploy — Decision History, part 2: December 2026

This part belongs to the [decision history](setup-deploy-decision-history.md). It records the decisions that walter-worker PRs merged between commits `634adf1` and `aee499f` put into effect for the install, update, and uninstall scripts and for the upgrade procedure. Newest first. Each decision has an entry in the Evidence Appendix with its reason and the options it rejected; an option the evidence does not show is written UNKNOWN. Behavior is in the [design part](../design/setup-deploy-design-layout-and-upgrade.md).

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-J | 2026-12-07 | When the installer registers the OpenCode analytics plugin, it removes every other entry for that plugin, so one entry remains and it names the current checkout. |
| ARD-I | 2026-12-07 | A the-super-lab folder that holds markdown files but no `SKILL.md` is deployed beside the skills. |
| ARD-H | 2026-12-07 | The scripts and the two maintenance skills find the-super-lab in the `-worktrees` layout as well as at its old default path, and the skills hold no typed-out path to either checkout. |
| ARD-G | 2026-12-05 | `uninstall.sh` replaces `settings.json` by a temporary file and a rename, keeping the file's permission bits. |
| ARD-F | 2026-12-05 | The upgrade procedure runs the scripts that exist (`update.sh`, `coworker upgrade`, a restart of the dashboard service), stops before changing anything when a checkout is on the wrong branch, and ends with a before-and-after comparison. |

## Evidence Appendix

### ARD-J

Registration only added the current checkout's plugin path. After the checkout moved to `~/project/walter-worker-worktrees/walter-worker`, the old path stayed in the OpenCode configuration beside the new one and pointed at a folder that no longer exists. Only walter-worker's own plugin folder name is matched, so other plugins are kept. Rejected: UNKNOWN; the commit names no alternative. Evidence: walter-worker commit `df795c5`, merged in PR #69; the bats test "drops the plugin entry of an earlier checkout location" at `aee499f`.

### ARD-I

The folder `spec-html-standard/` in the-super-lab holds a standard that the spec skills read, and it has no `SKILL.md`, so the installer skipped it and the installed copy was a hand copy that went stale. Deploying it with the skills keeps it current. Rejected: UNKNOWN; the commit names no alternative, such as giving the folder a `SKILL.md`. Evidence: walter-worker commit `271e684`, merged in PR #65; the bats test "deploys a shared folder of standards that has no SKILL.md" at `aee499f`. The manifest was not changed with it, which QUES-L in the design part records.

### ARD-H

With the-super-lab at `~/project/the-super-lab-worktrees/the-super-lab`, the installer printed "not found", deployed no the-super-lab skills, and still exited 0 (issue #57). The two maintenance skills had the old paths typed into them (issue #58); they now take the walter-worker folder from where the `coworker` package is installed, and the upgrade skill takes the-super-lab from the installer's rule. The same PR removed `$1` and `$2` from a shell snippet in the upgrade skill, because the AI tool replaces such text with the skill's arguments, and added a test that fails on any `$` followed by a digit in a skill. Rejected: UNKNOWN; the commit names no alternative, such as asking git where the original checkout is. Evidence: walter-worker commit `271e684`, merged in PR #65, which fixes issues #57 and #58.

### ARD-G

The hook pass of uninstall wrote `settings.json` in place. An interrupted run left the file empty, and a file the user had made private came back readable by everyone. The same PR made `coworker sync` write its record of written servers by rename (core-cli ARD-K). Rejected: UNKNOWN; the commit names no alternative. Evidence: walter-worker PR #51 (`78f0335`); the comment at `setup/uninstall.sh:170-171` and the bats test "uninstall rewrites settings.json through a temp file and keeps its mode" at `aee499f`.

### ARD-F

The earlier upgrade skill could not be followed: it pulled a branch named `main` although both repositories use `master`, read the `CLAUDE.md` template out of `install.sh` although `coworker upgrade` merges it from the template module, looked for the-super-lab under the OpenCode skills folder, and installed skills with its own loop of `rm -rf` and `ln -s`. The rewrite runs what exists and states where each installed part comes from. It stops when the-super-lab is on a branch that lacks commits from its remote default branch, because the installer deploys the branch that is checked out. Rejected: the skill's own install loop, in favor of the scripts. Evidence: walter-worker PR #44 (`c2dad71`); PR #68 (`d279d4b`) added the marker migration to phase 4.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with ARD-F to ARD-J, from PRs #44, #51, #65, #68, and #69 |
