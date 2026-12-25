---
feature: setup-deploy
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Setup and Deploy — Test Plan: checkout layout and upgrade

This part belongs to the [test plan](setup-deploy-test-plan.md). It lists the cases for the requirements in the [PRD part](../prd/setup-deploy-prd-layout-and-upgrade.md), each with the test that implements it at commit `aee499f`. The bats cases (bats is the test runner for shell scripts) run the real script against a temporary home directory, with `git` and the `coworker` command replaced by mocks, as in the test plan itself.

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| TST-O | PRD-L | With the-super-lab only in the `-worktrees` folder, the installer finds it and deploys its skills; a `THE_SUPER_LAB_DIR` that exists is used in place of both default locations | `tests/setup/test_install.bats` "finds the-super-lab in the <name>-worktrees layout (#57)", "THE_SUPER_LAB_DIR still overrides both default locations" |
| TST-P | PRD-M | A folder with markdown files and no `SKILL.md` reaches all three tools and is refreshed by the next install; a folder with neither is not deployed | `tests/setup/test_install.bats` "deploys a shared folder of standards that has no SKILL.md" |
| TST-Q | PRD-F | The SessionStart hook is registered once across two installs; the Notification hook is registered with a matcher that includes `idle_prompt` and excludes `auth_success`; no shipped `on-*` script is left without a registration | `tests/setup/test_install.bats` "registers the feature check on SessionStart, once", "no shipped on-* hook is left unregistered"; `tests/analytics/test_notification_hook.py` `test_installer_registers_notification_hook` |
| TST-R | PRD-N | After two installs, the plugin entry of an earlier checkout location is gone, the current one is listed once, and another plugin's entry is kept | `tests/setup/test_install.bats` "drops the plugin entry of an earlier checkout location" |
| TST-S | PRD-O | Uninstall replaces `settings.json` by rename, keeps its permission bits, keeps the user's other keys, and leaves no temporary file | `tests/setup/test_uninstall.bats` "uninstall rewrites settings.json through a temp file and keeps its mode" |
| TST-T | PRD-P | No skill contains `$` followed by a digit, which the AI tool would replace with the skill's arguments | `tests/python/test_skill_frontmatter.py` `test_no_positional_parameters` |

TST-T guards one way the upgrade procedure broke before PR #65, a shell snippet that used `$1` and `$2`; it does not test the procedure. The procedure is a text an agent follows, and no test runs its phases. Also not covered by any test today: the location rule in `update.sh`, which has its own copy of the lines TST-O tests in `install.sh`; a `THE_SUPER_LAB_DIR` that names a missing folder (QUES-N); a shared folder after uninstall or after the source drops it (QUES-L); and the timeout of the Notification hook. The questions are in the [design part](../design/setup-deploy-design-layout-and-upgrade.md#open-questions).

## Test Execution Order

Run `tests/setup/test_install.bats` first, then `tests/setup/test_uninstall.bats`, because uninstall reverses what install wrote. `tests/analytics/test_notification_hook.py` runs the installer once into a temporary home directory for its own cases, and `tests/python/test_skill_frontmatter.py` reads files only; both can run at any point. The cases inside each file are independent.

## Expected Pass Threshold

Every case must pass; the threshold is 100%. PRD-P is checked by a test only on that one point, so the rest of it is checked by reading the skill.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-F | TST-Q |
| PRD-L | TST-O |
| PRD-M | TST-P |
| PRD-N | TST-R |
| PRD-O | TST-S |
| PRD-P | TST-T |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with TST-O to TST-T for PRD-L to PRD-P and the two new hooks of PRD-F, from the tests at `aee499f` |
