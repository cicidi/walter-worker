---
feature: setup-deploy
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Setup and Deploy — Implementation Plan, part 2: December 2026

This part belongs to the [implementation plan](setup-deploy-impl-plan.md). Like the plan itself, it was written after the work shipped. Each task records a unit of work that was merged between commits `634adf1` and `aee499f`, what it depends on, what it blocks, and the tests that prove it. Behavior is defined in the [design part](../design/setup-deploy-design-layout-and-upgrade.md). Tasks IMPL-A to IMPL-F are in the plan itself.

## Global Constraints

The constraints of the [implementation plan](setup-deploy-impl-plan.md#global-constraints) apply. Two were added by this work. First, no script and no skill holds a typed-out path to a checkout other than the two default locations of the-super-lab in DSGN-I. Second, a skill's shell snippets contain no `$` followed by a digit, because the AI tool replaces such text with the skill's arguments. One write at `aee499f` does not meet the manifest constraint of the plan: shared folders are written but not claimed (QUES-L in the design part).

## Acceptance Criteria

The work in this part is done when the tasks below are done and the tests in their Verify lines pass at `aee499f`. None of the open questions this work raised (QUES-L to QUES-O in the [design part](../design/setup-deploy-design-layout-and-upgrade.md#open-questions)) is marked blocking. QUES-F in the design stays blocking for the feature as a whole, as the implementation plan states.

## Execution order

The tasks do not depend on each other, except that IMPL-K uses the location rule of IMPL-G. In the repository they were merged in this order: PR #33 (first half of IMPL-I), PR #44 (IMPL-K), PR #51 (IMPL-J), PR #61 (second half of IMPL-I), PR #65 (IMPL-G and IMPL-H, and the path rule in IMPL-K), PR #68 (the marker migration text in IMPL-K), and PR #69 (the plugin clean-up in IMPL-I).

## IMPL-G — Find the-super-lab in either layout

Add the second default location to `install.sh` and `update.sh` (DSGN-I). Depends on: IMPL-C in the implementation plan, and no task in this part. Blocks: IMPL-K.

Verify: `tests/setup/test_install.bats` "finds the-super-lab in the <name>-worktrees layout (#57)" and "THE_SUPER_LAB_DIR still overrides both default locations" pass.

## IMPL-H — Deploy shared folders of standards

Deploy a the-super-lab folder that holds markdown files and no `SKILL.md` in the same way as a skill, and count it in the step's message (DSGN-J). Depends on: IMPL-C in the implementation plan, and no task in this part. Blocks: nothing.

Verify: `tests/setup/test_install.bats` "deploys a shared folder of standards that has no SKILL.md" passes.

## IMPL-I — Register the new hooks and one plugin entry

Register `on-session-start.sh` on SessionStart and `on-notification.sh` on Notification with its matcher and timeout, and drop plugin entries of earlier checkout locations (DSGN-K, DSGN-L). Depends on: IMPL-D in the implementation plan, and no task in this part. Blocks: nothing.

Verify: `tests/setup/test_install.bats` "registers the feature check on SessionStart, once", "no shipped on-* hook is left unregistered", and "drops the plugin entry of an earlier checkout location" pass, and `tests/analytics/test_notification_hook.py` `test_installer_registers_notification_hook` passes.

## IMPL-J — Uninstall replaces `settings.json` by rename

Write the stripped settings to a temporary file, copy the permission bits, and rename it over the settings file (DSGN-M). Depends on: IMPL-F in the implementation plan, and no task in this part. Blocks: nothing.

Verify: `tests/setup/test_uninstall.bats` "uninstall rewrites settings.json through a temp file and keeps its mode" passes.

## IMPL-K — Rewrite the upgrade procedure

Rewrite `walter-worker-upgrade` as six phases over the existing scripts, take both checkout paths by rule, and describe the marker migration (DSGN-O). Depends on: IMPL-G, and IMPL-E in the implementation plan. Blocks: nothing.

Verify: `tests/python/test_skill_frontmatter.py` passes, including `test_no_positional_parameters`. No test runs the procedure; `skills/walter-worker-upgrade/SKILL.md` at `aee499f` has the six phases of DSGN-O.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with IMPL-G to IMPL-K as a record of the work merged in PRs #33, #44, #51, #61, #65, #68, and #69 |
