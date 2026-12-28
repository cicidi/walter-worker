---
feature: core-cli
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Core CLI — Test Plan: the settings file

This is a part of the [test plan](core-cli-test-plan.md). It tests the [PRD part on the settings file](../prd/core-cli-prd-settings.md) and DSGN-K of the [design part](../design/core-cli-design-settings.md). The cases were TST-W to TST-Z and TST-AI of install-and-uninstall until 2026-12-25. Identifiers continue from the entry file, which ends at TST-V.

A result of 通过 2026-12-25 means that the tests named in the row passed on that day in a run of the whole suite on commit `aa83cd1`, on Linux: `pytest tests/` (1955 passed) and `bats tests/setup/ tests/hooks/` (78 passed). The tests that existed then also passed in the CI jobs of walter-worker PR #144 and PR #145, on Linux and macOS.

## Test Cases

| ID | Covers | Given | Expect | How it runs | 结果 |
|---|---|---|---|---|---|
| TST-W | PRD-O | no settings file; then the user's file; then an environment variable; then an older place; then a catalog project's own file, also seen from a worktree of that project; then a project outside the catalog | each setting has its default; the first place in the order of DSGN-K that has a value wins and is named as the source; the file of a project outside the catalog is not read; `python -m ww.settings <name>` prints one value for a script; the notification hook reads the file with the standard library alone | `tests/python/test_settings.py`: `test_with_no_file_every_setting_has_its_default`, `test_the_users_file_sets_a_value_and_is_named_as_its_source`, `test_the_environment_wins_over_the_file`, `test_the_old_places_still_count_until_the_file_says_otherwise`, `test_a_catalog_projects_file_overrides_the_users`, `test_a_worktree_of_a_catalog_project_counts`, `test_a_project_outside_the_catalog_is_not_read`, `test_a_hook_can_ask_without_the_command_line`; `tests/analytics/test_notification_hook.py` `test_the_settings_file_silences_it` | 通过 2026-12-25 |
| TST-X | PRD-P | a settings file with a good value, a value its setting cannot take, and a file that is not JSON | `ww config show` lists every setting with its value and source, and says what is wrong in the file; `config get` prints one value and refuses an unknown name; `config set` writes one value, keeps the rest, refuses a value the setting cannot take, and leaves a file it cannot read alone | `tests/python/test_settings.py`: `test_config_show_lists_every_value_and_its_source`, `test_config_show_says_what_is_wrong_in_the_file`, `test_config_get_prints_one_value_and_refuses_an_unknown_key`, `test_a_value_the_key_cannot_take_is_said_and_skipped`, `test_a_file_that_is_not_json_changes_nothing`, `test_config_set_writes_one_value_and_keeps_the_rest`, `test_config_set_refuses_what_the_key_cannot_take`, `test_config_set_leaves_a_file_it_cannot_read_alone` | 通过 2026-12-25 |
| TST-Y | PRD-Q | a secret written as plain text in the file; then as a reference to an environment variable, and to a command | the plain text is named as a problem and never used; a reference gives the secret to the code that needs it, and `config show` prints the reference, not the value | `tests/python/test_settings.py`: `test_a_secret_is_a_reference_never_text`, `test_the_dashboard_password_can_be_a_reference_in_the_file`, `test_config_show_lists_every_value_and_its_source` | 通过 2026-12-25 |
| TST-Z | PRD-O, install-and-uninstall PRD-C, install-and-uninstall PRD-I | a catalog project's own file that names a cloud model; a settings file that names a public tracker repository; a catalog project's own file that names a tracker | the project's file cannot switch a cloud model on, set its address or key, or change the profile; a public repository named in a settings file gets nothing, as install-and-uninstall PRD-I asks; the project's tracker is used for that project only; the user's file is asked after a project's own `tracker:` line and before the global `tracker:` line and the `tracker_repo` option | `tests/python/test_settings.py` `test_a_projects_file_cannot_decide_where_data_goes`; `tests/python/test_tracker.py`: `test_the_users_settings_file_is_asked_before_the_older_places`, `test_a_repository_in_the_settings_file_must_be_private_too`, `test_a_catalog_projects_own_settings_file_decides_for_that_project`, `test_with_no_settings_file_nothing_changed` | 通过 2026-12-25 |
| TST-AA | PRD-O, PRD-P | the owner's Linux machine after the merge, with the `ww` the dashboard runs from | `ww config show` lists every setting with a source; `ww config set` of a setting in a scratch file writes it, and a plain-text secret is refused | by hand: run `ww config show`; then, with `WW_CONFIG` naming a scratch file, `ww config set hooks.sdd_scope all` and `ww config set llm.auth <text>` | 通过 2026-12-25 |
| TST-AY | PRD-O, PRD-P | a value under its dotted name, as a word that means off, as text with commas, in capitals; a settings file that is a link; a word that is neither true nor false | the notification hook, the edit gate, the skill gate and the session-start hook do what `ww config show` says; `config set` replaces the old value, keeps the link and refuses the word | `tests/python/test_settings.py`, from `test_the_notification_hook_agrees_with_config_show` on; `tests/hooks/on-session-start.bats` | 通过 2026-12-26 |
| TST-BA | PRD-O | no language chosen; then a language chosen; then a prompt in the code that names a language | a prompt asks for the language of the user's messages, or for the one chosen; the headings of a handoff follow; a project's file cannot set it; the test names the prompt | `tests/python/test_language.py`; `tests/python/test_handoff.py` `test_the_headings_are_in_the_language_of_the_text_or_the_one_chosen`; `tests/python/test_outcome.py` `test_the_summary_and_the_method_of_an_offer_are_in_the_language_chosen` | 通过 2026-12-27 |

## Test Execution Order

TST-W to TST-Z first, because every other test of a setting builds on them, then the by-hand case TST-AA on a real machine.

## Expected Pass Threshold

Every case must pass on the system the work is done on, Linux or macOS (walter-worker ARD-N). A privacy case (TST-Y, TST-Z) that fails blocks the release, with no exceptions.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-O | TST-W, TST-Z, TST-AA, TST-AY, TST-BA |
| PRD-P | TST-X, TST-AA, TST-AY |
| PRD-Q | TST-Y |

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | Moved from install-and-uninstall (parent ARD-C) |
| 0.2 | 2026-12-26 | The program is called `ww` (walter-worker PRD-X) |
| 0.3 | 2026-12-26 | TST-AY added |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.4.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.5.0 | 2026-12-27 | TST-BA added: the language of generated text |
