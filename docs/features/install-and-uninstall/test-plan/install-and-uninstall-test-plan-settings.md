---
feature: install-and-uninstall
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — Test Plan: settings and switches

This is a part of the [test plan](install-and-uninstall-test-plan.md). It tests the [PRD part on settings and switches](../prd/install-and-uninstall-prd-settings.md) and DSGN-M of the [design](../design/install-and-uninstall-design.md). The tasks that made the cases pass are in [part 02 of the implementation plan](../impl-plan/install-and-uninstall-impl-plan-02-settings.md).

**Identifiers go on from the entry file,** which ends at TST-V.

A result of 通过 2026-12-25 means that the tests named in the row passed on that day in a run of the whole suite on commit `aa83cd1`, on Linux: `pytest tests/` (1955 passed) and `bats tests/setup/ tests/hooks/` (78 passed). The tests that existed then also passed in the CI jobs of walter-worker PR #144 and PR #145, on Linux and macOS.

## Test Cases

| ID | Covers | Given | Expect | How it runs | 结果 |
|---|---|---|---|---|---|
| TST-W | PRD-Q | no settings file; then the user's file; then an environment variable; then an older place; then a catalog project's own file, also seen from a worktree of that project; then a project outside the catalog | each setting has its default; the first place in the order of DSGN-M that has a value wins and is named as the source; the file of a project outside the catalog is not read; `python -m coworker.settings <name>` prints one value for a script; the notification hook reads the file with the standard library alone | `tests/python/test_settings.py`: `test_with_no_file_every_setting_has_its_default`, `test_the_users_file_sets_a_value_and_is_named_as_its_source`, `test_the_environment_wins_over_the_file`, `test_the_old_places_still_count_until_the_file_says_otherwise`, `test_a_catalog_projects_file_overrides_the_users`, `test_a_worktree_of_a_catalog_project_counts`, `test_a_project_outside_the_catalog_is_not_read`, `test_a_hook_can_ask_without_the_command_line`; `tests/analytics/test_notification_hook.py` `test_the_settings_file_silences_it` | 通过 2026-12-25 |
| TST-X | PRD-R | a settings file with a good value, a value its setting cannot take, and a file that is not JSON | `coworker config show` lists every setting with its value and source, and says what is wrong in the file; `config get` prints one value and refuses an unknown name; `config set` writes one value, keeps the rest, refuses a value the setting cannot take, and leaves a file it cannot read alone | `tests/python/test_settings.py`: `test_config_show_lists_every_value_and_its_source`, `test_config_show_says_what_is_wrong_in_the_file`, `test_config_get_prints_one_value_and_refuses_an_unknown_key`, `test_a_value_the_key_cannot_take_is_said_and_skipped`, `test_a_file_that_is_not_json_changes_nothing`, `test_config_set_writes_one_value_and_keeps_the_rest`, `test_config_set_refuses_what_the_key_cannot_take`, `test_config_set_leaves_a_file_it_cannot_read_alone` | 通过 2026-12-25 |
| TST-Y | PRD-S | a secret written as plain text in the file; then as a reference to an environment variable, and to a command | the plain text is named as a problem and never used; a reference gives the secret to the code that needs it, and `config show` prints the reference, not the value | `tests/python/test_settings.py`: `test_a_secret_is_a_reference_never_text`, `test_the_dashboard_password_can_be_a_reference_in_the_file`, `test_config_show_lists_every_value_and_its_source` | 通过 2026-12-25 |
| TST-Z | PRD-Q, PRD-C, PRD-I | a catalog project's own file that names a cloud model; a settings file that names a public tracker repository; a catalog project's own file that names a tracker | the project's file cannot switch a cloud model on, set its address or key, or change the profile; a public repository named in a settings file gets nothing, as PRD-I asks; the project's tracker is used for that project only; the user's file is asked after a project's own `tracker:` line and before the global `tracker:` line and the `tracker_repo` option | `tests/python/test_settings.py` `test_a_projects_file_cannot_decide_where_data_goes`; `tests/python/test_tracker.py`: `test_the_users_settings_file_is_asked_before_the_older_places`, `test_a_repository_in_the_settings_file_must_be_private_too`, `test_a_catalog_projects_own_settings_file_decides_for_that_project`, `test_with_no_settings_file_nothing_changed` | 通过 2026-12-25 |
| TST-AA | PRD-T, PRD-H | `llm.provider` is `off`; then `off` with a cloud model in `llm.fallback` whose key is set; then `llm.fallback`, `llm.base_url` and `llm.auth` name a cloud model; then the polish loop runs with a settings file | with `off` the model client asks Haiku and never the cloud model, also where there is no `claude` command; the cloud model, its address and its key come from the file; `scripts/polish-loop-driver.sh` asks the settings file before the `cloud_llm` option | `tests/python/test_settings.py`: `test_llm_provider_off_still_asks_claude`, `test_llm_provider_off_stops_the_fallback_model_too`, `test_the_fallback_model_its_address_and_its_key_come_from_the_file`; `tests/python/test_cloud_switch.py` `test_the_polish_loop_asks_walter_worker_json_first` | 通过 2026-12-25 |
| TST-AB | PRD-U, PRD-C | messages that hold a key, sent through the model client; then a whole session-end memory capture | the text that reaches the model holds no key; the caller's own messages are not changed; the capture sends no secret | `tests/python/test_llm_redaction.py`: `test_the_client_takes_secrets_out_of_what_it_sends`, `test_the_callers_messages_are_not_changed`, `test_session_end_capture_sends_no_secret` | 通过 2026-12-25 |
| TST-AC | PRD-V, PRD-M | the opencode and cursor script on a machine with profile `work`, then `personal`; then run with `--personal`; then on a machine that has the links from before and no profile | the personal skills are linked only with profile `personal`; `--personal` is kept as the profile; the machine with old links is recorded as personal once | `tests/python/test_opencode_cursor_script.py`: `test_personal_skills_follow_the_profile`, `test_personal_on_the_command_line_is_kept_as_the_profile`, `test_links_from_before_the_profile_make_the_machine_personal_once` | 通过 2026-12-25 |
| TST-AD | PRD-W, PRD-L | the edit gate switched off for the machine; for one catalog project; kept on by a project on a machine that has it off; folders in the skip list, also with the gate said to be on; the file of a repository outside the catalog; a scope in the file and another in `coworker.yaml`; a file that cannot be read | an edit without a feature is let through exactly where the gate is off; the file outside the catalog is not asked; the scope in the settings file wins; an unreadable file changes nothing | `tests/python/test_feature_gate.py`: `test_the_gate_can_be_switched_off_for_the_machine`, `test_a_catalog_project_can_switch_the_gate_off_for_itself`, `test_a_projects_own_file_can_also_keep_the_gate_when_the_machine_has_it_off`, `test_folders_named_in_the_skip_list_need_no_feature`, `test_the_skip_list_counts_when_the_gate_is_said_to_be_on`, `test_the_file_of_a_repo_outside_the_catalog_is_not_asked`, `test_the_scope_in_the_settings_file_wins_over_coworker_yaml`, `test_a_settings_file_that_cannot_be_read_changes_nothing` | 通过 2026-12-25 |
| TST-AE | PRD-X | a list in `skills.auto_apply`; no list and an empty one; a session outside the catalog; a catalog project with a list of its own; `memory.feature_notes` in the file | the skills are named to the model before the notes it is given; with no list nothing is said of skills; outside the catalog the user's list is all the model is told; the project's list is used in place of the user's; the setting turns the notes off and on, in the hook and in `coworker memory feature-notes` alike | `tests/hooks/on-session-start.bats`: "the skills the user keeps on are named to the model, before the picked notes", "with no list, or an empty one, nothing is said of skills", "outside the catalog the user's own list is all the model is told", "a catalog project's own list comes before the user's", "the setting memory.feature_notes turns the picked notes off, and on over the file named off"; `tests/python/test_inject.py` `test_the_setting_is_asked_before_the_file_named_off` | 通过 2026-12-25 |
| TST-AF | PRD-Y | a rules file that says a skill needs two others; the skill is called before, between and after them; a refused call; a skill the user typed; another session; a skill with no rule; rules as JSON and under `rules:`; no usable rules | the skill is refused until both have run, and a refused call does not count as a run; a typed skill counts; another session starts with nothing; a skill with no rule runs; both file forms are read; without usable rules nothing is refused | `tests/python/test_skill_flow.py`: `test_a_skill_is_refused_until_what_it_needs_has_run`, `test_a_refused_call_does_not_count_as_a_run`, `test_a_skill_the_user_typed_counts`, `test_another_session_starts_with_nothing`, `test_a_skill_with_no_rule_runs`, `test_the_rules_may_be_json_or_sit_under_rules`, `test_without_usable_rules_nothing_is_refused` | 通过 2026-12-25 |
| TST-AG | PRD-Z, PRD-J | no `coworker` built, and another `coworker` on the `PATH`; a session that was resumed, cleared or compacted; the opencode plugin | the `coworker` on the `PATH` is never called; the session that is not fresh tells the user that `coworker` is not built; the opencode plugin calls only the built one | `tests/hooks/session-start.bats`: "a session that is not fresh says coworker is not built", "a coworker on the PATH is never called"; `tests/hooks/opencode-session-end.bats` "with no coworker built, does nothing, and never calls one on the PATH"; `tests/python/test_plugin_packaging.py` `test_the_opencode_plugin_calls_only_the_built_coworker` | 通过 2026-12-25 |
| TST-AH | PRD-AA, PRD-N | the old uninstall script run with `--restore-pristine`, with and without a manifest; command files of the old install, some claimed by the manifest; `CLAUDE_CONFIG_DIR` set | the saved copy is not put over `settings.json`, and the user is warned; the message names the uninstall script; command files that no manifest claims are listed for the user, and the claimed ones are left to the uninstall script; the files are looked for under `CLAUDE_CONFIG_DIR` | `tests/setup/test_uninstall.bats`: "restore-pristine no longer copies the old snapshot over settings.json", "restore-pristine without a manifest gives the same warning and restores nothing"; `tests/python/test_migrate.py`: `test_message_names_the_uninstall_script`, `test_command_files_of_the_old_install_are_left_to_the_user`, `test_command_files_claimed_by_the_manifest_are_left_to_uninstall`, `test_command_files_are_looked_for_under_claude_config_dir` | 通过 2026-12-25 |
| TST-AI | PRD-Q, PRD-R | the owner's Linux machine after the merge, with the `coworker` the dashboard runs from | `coworker config show` lists every setting with a source; `coworker config set` of a setting in a scratch file writes it, and a plain-text secret is refused | by hand: run `coworker config show`; then, with `COWORKER_CONFIG` naming a scratch file, `coworker config set hooks.sdd_scope all` and `coworker config set llm.auth <text>` | 通过 2026-12-25 |

## Test Execution Order

1. The settings module first: TST-W, TST-X, TST-Y, TST-Z.
2. Then what reads the settings: TST-AA, TST-AB, TST-AC, TST-AD, TST-AE, TST-AF.
3. Then the hook and the script that need no settings: TST-AG, TST-AH.
4. Then the by-hand case on a real machine: TST-AI.

## Expected Pass Threshold

Every case must pass on Linux, and every automated case also in the macOS jobs of the CI. A privacy case (TST-Y, TST-Z, TST-AA, TST-AB) that fails blocks the release, with no exceptions.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-Q | TST-W, TST-Z, TST-AI |
| PRD-R | TST-X, TST-AI |
| PRD-S | TST-Y |
| PRD-T | TST-AA |
| PRD-U | TST-AB |
| PRD-V | TST-AC |
| PRD-W | TST-AD |
| PRD-X | TST-AE |
| PRD-Y | TST-AF |
| PRD-Z | TST-AG |
| PRD-AA | TST-AH |

The cases also cover requirements of the entry file: PRD-C (TST-Z, TST-AB), PRD-H (TST-AA), PRD-I (TST-Z), PRD-J (TST-AG), PRD-L (TST-AD), PRD-M (TST-AC) and PRD-N (TST-AH).

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.2 | 2026-12-25 | TST-AI run by hand with the installed `coworker` after PR #154 was merged: all 29 settings listed with a source; passed |
| 0.1 | 2026-12-25 | First draft, written after walter-worker PR #144 was merged: TST-W to TST-AI |
| 0.2 | 2026-12-25 | TST-AA: `off` still asks Haiku; run again |
