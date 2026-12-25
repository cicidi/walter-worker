---
feature: setup-deploy
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Setup and Deploy — Design: checkout layout and upgrade

This part belongs to the [design](setup-deploy-design.md). It specifies what walter-worker PRs #30, #33, #44, #51, #61, #65, #67, #68, and #69 changed in the install, update, and uninstall scripts and in the upgrade procedure between commits `634adf1` and `aee499f`. Most of the changes have one cause: since `coworker feature start` gives each feature its own worktree ([feature system, worktrees part](../../feature-system/design/feature-system-design-worktrees.md)), the owner's checkouts no longer sit at the fixed paths the scripts assumed. The requirements are PRD-L to PRD-P in the [PRD part](../prd/setup-deploy-prd-layout-and-upgrade.md), and the decisions are ARD-F to ARD-J in the [decision history part](../decision-history/setup-deploy-decision-history-02-2026-12.md). Every statement below was read from the scripts, the skill, and the tests at commit `aee499f`; a statement that is an inference says so. Terms are in the [design's Terms section](setup-deploy-design.md#terms).

## Design

### DSGN-I — Where the-super-lab is found

The skill source is a checkout of the the-super-lab repository (DSGN-A). `install.sh` and `update.sh` find it by the same three-step rule.

| Step | Rule |
|---|---|
| 1 | The folder named by the `THE_SUPER_LAB_DIR` environment variable, when the variable is set |
| 2 | Otherwise `~/project/the-super-lab` |
| 3 | When the folder from step 1 or 2 does not exist and `~/project/the-super-lab-worktrees/the-super-lab` does, that folder is used instead |

Before PR #65 there was no step 3. On a machine where the checkout sat in the `-worktrees` folder, the installer printed "the-super-lab not found", deployed none of its skills, and still exited with status 0. Step 3 is also applied when `THE_SUPER_LAB_DIR` was set to a folder that does not exist, so a mistyped variable is replaced without a message (QUES-N). When no folder is found, the behavior is as before: a warning, no the-super-lab skills, exit status 0 (DSGN-H).

The two maintenance skills no longer have a path typed into them. `walter-worker-upgrade` works out the the-super-lab folder by these three steps, and both it and `walter-worker-fix` take the walter-worker folder from the place the `coworker` package is installed from. This implements PRD-L. Source: `setup/install.sh:20-26`, `setup/update.sh:14-20`, `skills/walter-worker-upgrade/SKILL.md`, and `skills/walter-worker-fix/SKILL.md` at `aee499f`; PR #65, which fixes issues #57 and #58.

A comment beside this rule in both scripts says `coworker feature start` "moves a main checkout" into the `-worktrees` folder. The command does not move a checkout; it adds a worktree and leaves the original where it is (feature-system DSGN-G). The rule itself does not depend on the comment.

### DSGN-J — Shared folders of standards

A folder under the-super-lab's `skills/` or `personal-skills/` that holds a `SKILL.md` is a skill (DSGN-C). Since PR #65 the installer also deploys a folder that holds no `SKILL.md` but holds at least one `.md` file at its top level. Such a folder carries standards that several skills read, for example `spec-html-standard/`. It is deployed exactly like a skill: a directory copy to `~/.claude/skills/<name>/` and `~/.cursor/skills/<name>/`, and a symlink under the OpenCode skills folder. A folder with neither a `SKILL.md` nor a `.md` file is skipped. The step reports `Deployed <n> the-super-lab skill(s) and <m> shared folder(s) to Claude, Cursor, and OpenCode.` Each later run copies the files again, so the installed standard follows the source. This implements PRD-M.

The manifest step still lists only folders that hold a `SKILL.md`. A shared folder is therefore written but not claimed: the prune never removes it when the source drops it, and uninstall leaves it behind. PRD-G is not met for these folders (QUES-L). Source: `setup/install.sh:559-585,797-808` at `aee499f`; PR #65.

### DSGN-K — Hooks registered

The design (DSGN-D) lists six hook commands. At `aee499f` the installer registers eight: the six, and two more.

| Event | Command | Registered with | Added by |
|---|---|---|---|
| SessionStart | `~/.coworker/analytics/hooks/on-session-start.sh` | An empty matcher | PR #33 |
| Notification | `~/.coworker/analytics/hooks/on-notification.sh` | The matcher `idle_prompt\|permission_prompt\|elicitation_dialog\|elicitation_url_dialog\|agent_needs_input` and a timeout of 10 seconds | PR #61 |

A matcher limits a hook to some kinds of an event. This one keeps the Notification hook to the kinds that mean Claude Code is waiting for the user, so a notice about a successful login does not run it. What the two scripts do belongs to the [analytics listener](../../analytics-listener/design/analytics-listener-design-session-hooks.md) (its DSGN-F and DSGN-G). Both are added by the same rule as the others: only when no entry for that event already has the command. Both live under `~/.coworker/analytics/hooks/`, which is how the manifest and `uninstall.sh` recognize walter-worker's hook commands, so uninstall removes them too.

Every script named `on-*` that the installer copies into the hooks folder is now registered on an event, and a test fails when one is shipped without a registration. This implements PRD-F for the two new hooks. Source: `setup/install.sh:665-729` at `aee499f`.

### DSGN-L — The OpenCode plugin entry

The OpenCode analytics plugin is the folder `.opencode/coworker-analytics` in the walter-worker checkout. It is tracked in the repository again since PR #67; for a time it was not, which is why DSGN-D says the installer registers it only when the folder exists. What the plugin does, including the session summary it runs when OpenCode quits, belongs to the analytics listener (its DSGN-H). That summary answers the OpenCode half of QUES-B by a plugin, not by a hook; Cursor still receives nothing.

Registration writes the plugin's full path into the `plugin` list of `~/.config/opencode/config.json`. Since PR #69, registration first removes every other entry of that list whose path ends in `/.opencode/coworker-analytics`, and then adds the current path when it is missing. After the walter-worker checkout moved, the old path had stayed in the list beside the new one and pointed at a folder that was gone. Entries of other plugins are kept, in their order. After any number of runs the list holds exactly one entry for this plugin. This implements PRD-N. The config file is still written in place, without a backup (QUES-O). Source: `setup/install.sh:737-757` at `aee499f`; PRs #67 and #69.

### DSGN-M — How uninstall rewrites `settings.json`

The second pass of `uninstall.sh` strips walter-worker's hook commands from `~/.claude/settings.json` (DSGN-G). Since PR #51 it writes the result to a temporary file in the same folder and renames it over the settings file, and the new file keeps the permission bits of the old one. When `settings.json` is a symbolic link, the file it points at is replaced and the link stays. Before, the pass wrote the file in place: an interrupted run left it empty, and a file the user had made private came back readable by everyone. This implements PRD-O.

`install.sh` still writes `settings.json` in place when it registers hooks (QUES-O). Source: `setup/uninstall.sh:170-178` at `aee499f`.

### DSGN-N — Service files the installer does not install

The repository ships two service files for systemd, the Linux service manager: `setup/dashboard/coworker-dashboard.service`, which keeps the analytics dashboard running on port 8099 outside any AI session (PR #30), and `setup/qdrant/coworker-qdrant.service`, which runs the Qdrant server that the memory store can use (PR #28). What the two services do belongs to the [analytics dashboard](../../analytics-dashboard/design/analytics-dashboard-design.md) and the [memory platform](../../../../memory-platform/design/memory-platform-design.md).

The install step is manual. None of the three scripts mentions either file. The user copies a file to `~/.config/systemd/user/` and enables it with `systemctl --user enable --now <name>`, as the comment at the top of the dashboard file and `setup/qdrant/README.md` describe. Consequences that follow from this, by reading the scripts: the manifest does not claim the two installed files, `update.sh` does not refresh them when the repository's copy changes, and `uninstall.sh` neither stops the services nor removes the files. Whether the installer should take this step over is QUES-M. Source: `setup/dashboard/coworker-dashboard.service`, `setup/qdrant/README.md`, and a search of `setup/*.sh` at `aee499f`.

### DSGN-O — The upgrade procedure

`walter-worker-upgrade`, version 0.2.0, is a skill: an instruction text the AI agent follows when the user asks to update the installation. PR #44 rewrote it, because the earlier text pulled a branch that does not exist and installed skills with its own loop of deletes and links. It now runs what exists, in six phases.

| Phase | What the agent does | When it stops |
|---|---|---|
| 1. Look | Finds the two checkouts by the rule in DSGN-I, fetches both, and prints each one's branch, uncommitted changes, and the commits it lacks from the remote's default branch | walter-worker is not on its default branch or has uncommitted changes to tracked files; or the-super-lab is on a branch that lacks commits from its remote default branch. It tells the user and asks. |
| 2. Back up | Copies `settings.json`, the global `CLAUDE.md`, `coworker.yaml`, and the hooks folder to `~/.coworker/backups/pre-upgrade-<date>-<time>/`, with a list of the installed skills and a checksum of each | — |
| 3. Update | Runs `setup/update.sh` with no input and with `THE_SUPER_LAB_DIR` set to the folder found in phase 1 (DSGN-F) | The log says the-super-lab was not found |
| 4. Merge | Runs `coworker upgrade --dry-run`, shows the plan, and then runs `coworker upgrade --yes` (core-cli DSGN-G). It uses `--force` only when the user says so. | The plan changes nothing |
| 5. Restart | Restarts the `coworker-dashboard` service when that service is enabled | The service does not exist |
| 6. Verify | Compares the skill list with the one from phase 2, checks that the walter-worker checkout has no new uncommitted change, runs the dry run again, and requests the dashboard's page, which must answer 200, or 401 when a password is set | — |

The reason for the first stop is that `update.sh` merges the remote default branch into whatever is checked out. The reason for the second is that the installer deploys the the-super-lab branch that is checked out, not the remote's default branch, so a branch that is behind installs older skills. The skill also states where each installed part comes from, in a table, and that the copy of a skill under `~/.coworker/skills/` is never the place to edit it (core-cli DSGN-M in the [core CLI file safety part](../../core-cli/design/core-cli-design-file-safety.md)).

This implements PRD-P. The skill is a text, so nothing enforces the phases; the only automated checks are the frontmatter check and a test that fails when any skill contains `$` followed by a digit, because the AI tool replaces such text with the skill's arguments. The backup folder of phase 2 does not have the name form that `coworker restore` accepts (core-cli DSGN-N), so it is restored by copying files by hand; the skill does not say this. In phase 4 the skill says the dry run lists marker files under "Would rewrite old INITIATIVE markers", while the command prints `Old INITIATIVE markers to rewrite as FEATURE in <n> file(s):` (core-cli DSGN-P). Source: `skills/walter-worker-upgrade/SKILL.md` at `aee499f`; PRs #44, #65, and #68. How skills are shipped and checked is in the [skill commands design](../../skill-commands/design/skill-commands-design.md).

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| The installer finds no skill source and reports success | The second default location (DSGN-I); the warning and exit status 0 remain when neither exists |
| A standards folder on the machine goes stale | It is deployed on every run (DSGN-J); it is not pruned or uninstalled (QUES-L) |
| OpenCode loads a plugin path that no longer exists | Stale entries of this plugin are dropped on registration (DSGN-L) |
| An interrupted uninstall empties `settings.json` | The file is replaced by rename (DSGN-M); install still writes in place (QUES-O) |
| An upgrade deploys older skills or merges into a feature branch | The upgrade skill stops in phase 1 and asks (DSGN-O); not enforced by a script |

## Open Questions

These rows continue the tracker in the [design](setup-deploy-design.md#open-questions).

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-L | Shared folders (DSGN-J) are copied to three tools but are not listed in the manifest, so they are never pruned and uninstall leaves them. PRD-G says every written path is recorded. Claim them? | Read in `setup/install.sh:797-808` at `aee499f`: the name lists for the manifest require a `SKILL.md`. Not reproduced. The same class of gap as QUES-G. | cicidi | no |
| QUES-M | Should the installer install, refresh, and uninstall the two systemd service files, or do they stay a manual step? Today a changed service file in the repository reaches no machine by `update.sh`. | Read at `aee499f`: no script names the files (DSGN-N). The files are for Linux with systemd; what macOS should get is UNKNOWN. | cicidi | no |
| QUES-N | When `THE_SUPER_LAB_DIR` is set to a folder that does not exist, the installer silently uses `~/project/the-super-lab-worktrees/the-super-lab` when that exists. Should an explicit value that is wrong stop the install, or at least be reported? | Read in `setup/install.sh:24-26` at `aee499f`. The test "THE_SUPER_LAB_DIR still overrides both default locations" covers only a folder that exists. | cicidi | no |
| QUES-O | `install.sh` writes `~/.claude/settings.json` and `~/.config/opencode/config.json` in place and without a backup, while `uninstall.sh` (DSGN-M) and `coworker sync` (core-cli DSGN-K) replace their files by rename. Should the installer write the same way? | Read in `setup/install.sh:729,752` at `aee499f`. The pristine snapshot covers only the first install (DSGN-B). | cicidi | no |

## Reversibility

The location rule and the plugin clean-up change nothing that the earlier design did not already write. A shared folder is removed by deleting its three copies by hand, because the manifest does not claim it (QUES-L). The two service files are removed by hand with `systemctl --user disable --now <name>` and by deleting the file. An upgrade run by the skill is undone from the `pre-upgrade` folder of phase 2, by hand, and from the backup that `coworker upgrade` takes.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the scripts and the upgrade skill at `aee499f`: DSGN-I to DSGN-O for PRs #30, #33, #44, #51, #61, #65, #67, #68, and #69; QUES-L to QUES-O |
