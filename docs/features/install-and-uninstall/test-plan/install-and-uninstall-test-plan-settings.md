---
feature: install-and-uninstall
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — Test Plan: settings and switches

This is a part of the [test plan](install-and-uninstall-test-plan.md). It tests the [PRD part on settings and switches](../prd/install-and-uninstall-prd-settings.md) and the [design](../design/install-and-uninstall-design.md). The tasks that made the cases pass are in [part 02 of the implementation plan](../impl-plan/install-and-uninstall-impl-plan-02-settings.md).

**Identifiers go on from the entry file,** which ends at TST-V. This part now holds TST-AC, TST-AG and TST-AH; the other cases moved with their requirements on 2026-12-25 ([Moved requirements](../prd/install-and-uninstall-prd-settings.md#moved-requirements)).

A result of 通过 2026-12-25 means that the tests named in the row passed on that day in a run of the whole suite on commit `aa83cd1`, on Linux: `pytest tests/` (1955 passed) and `bats tests/setup/ tests/hooks/` (78 passed). The tests that existed then also passed in the CI jobs of walter-worker PR #144 and PR #145, on Linux and macOS.

## Test Cases

| ID | Covers | Given | Expect | How it runs | 结果 |
|---|---|---|---|---|---|
| TST-AC | PRD-V, PRD-M | the opencode and cursor script on a machine with profile `work`, then `personal`; then run with `--personal`; then on a machine that has the links from before and no profile | the personal skills are linked only with profile `personal`; `--personal` is kept as the profile; the machine with old links is recorded as personal once | `tests/python/test_opencode_cursor_script.py`: `test_personal_skills_follow_the_profile`, `test_personal_on_the_command_line_is_kept_as_the_profile`, `test_links_from_before_the_profile_make_the_machine_personal_once` | 通过 2026-12-25 |
| TST-AG | PRD-Z, PRD-J | no program built, and another `ww` on the `PATH`; a session that was resumed, cleared or compacted; the opencode plugin | the program on the `PATH` is never called; the session that is not fresh tells the user that the program is not built; the opencode plugin calls only the built one | `tests/hooks/session-start.bats`: "a session that is not fresh says the program is not built", "a coworker on the PATH is never called"; `tests/hooks/opencode-session-end.bats` "with no coworker built, does nothing, and never calls one on the PATH"; `tests/python/test_plugin_packaging.py` `test_the_opencode_plugin_calls_only_the_built_coworker` | 通过 2026-12-25 |
| TST-AH | PRD-AA, PRD-N | the old uninstall script run with `--restore-pristine`, with and without a manifest; command files of the old install, some claimed by the manifest; `CLAUDE_CONFIG_DIR` set | the saved copy is not put over `settings.json`, and the user is warned; the message names the uninstall script; command files that no manifest claims are listed for the user, and the claimed ones are left to the uninstall script; the files are looked for under `CLAUDE_CONFIG_DIR` | `tests/setup/test_uninstall.bats`: "restore-pristine no longer copies the old snapshot over settings.json", "restore-pristine without a manifest gives the same warning and restores nothing"; `tests/python/test_migrate.py`: `test_message_names_the_uninstall_script`, `test_command_files_of_the_old_install_are_left_to_the_user`, `test_command_files_claimed_by_the_manifest_are_left_to_uninstall`, `test_command_files_are_looked_for_under_claude_config_dir` | 通过 2026-12-25 |

## Test Execution Order

Any order; the three cases do not depend on each other.

## Expected Pass Threshold

Every case must pass on the system the work is done on, Linux or macOS (walter-worker ARD-N).

## Traceability

| Requirement | Cases |
|---|---|
| PRD-V | TST-AC |
| PRD-Z | TST-AG |
| PRD-AA | TST-AH |

The cases also cover requirements of the entry file: PRD-J (TST-AG), PRD-M (TST-AC) and PRD-N (TST-AH).

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.4 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 0.3 | 2026-12-25 | TST-W to TST-AB, TST-AD to TST-AF and TST-AI moved to other features (parent ARD-C) |
| 0.2 | 2026-12-25 | TST-AI run by hand with the installed `coworker` after PR #154 was merged: all 29 settings listed with a source; passed |
| 0.1 | 2026-12-25 | First draft, written after walter-worker PR #144 was merged: TST-W to TST-AI |
| 0.2 | 2026-12-25 | TST-AA: `off` still asks Haiku; run again |
| 0.3.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
