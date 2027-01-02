---
feature: install-and-uninstall
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Install and Uninstall — Test Plan: the health check

This is a part of the [test plan](install-and-uninstall-test-plan.md). It tests the [PRD part on the health check](../prd/install-and-uninstall-prd-health-check.md) and the [design part](../design/install-and-uninstall-design-health-check.md). Identifiers continue from the part [settings and switches](install-and-uninstall-test-plan-settings.md); the last one used was TST-AI.

Three test files hold most automated cases: `tests/python/test_cli_check.py` (called "check" below), `tests/python/test_service.py` ("service") and `tests/hooks/on-session-start.bats` ("bats"). A pass on 2026-12-25 means that the named tests, or the steps by hand, passed that day on Linux at `07fe388`. The runs by hand used a temporary home folder.

## Test Cases

| ID | Covers | Given | Expect | How it runs | Result |
|---|---|---|---|---|---|
| TST-AJ | PRD-AB, PRD-AH | one failing check; then nothing to check | `FAILED` and the check's name are printed, the result holds only the checks that ran, the exit status is 1; then it is 0 | check: `test_check_writes_the_result_and_exits_1_on_a_failure`, `test_check_exits_0_when_nothing_applies_or_all_pass` | pass 2026-12-25 |
| TST-AK | PRD-AC | no service file; a port in an override file; a dashboard that answers 401; one that does not answer; one that answers 503; the service files of `ww service install` | skipped; that port is asked; up; down; fails with its reason; port 8099 is found on Linux and macOS | check: `test_a_closed_dashboard_says_why`, `test_dashboard_is_skipped_without_a_unit`, `test_dashboard_port_comes_from_the_drop_in`, `test_dashboard_that_asks_for_a_password_is_up`, `test_dashboard_that_does_not_answer_is_down`; service: `test_check_reads_the_port_of_the_new_services` | pass 2026-12-25 |
| TST-AL | PRD-AD | every listed file exists; one is gone; an installed machine lists none; a machine that never installed; the plugin's hooks, then with one script gone | pass; fail; fail; skipped; pass, then fail with the script's name | check: `test_hooks_pass_when_every_listed_file_exists`, `test_hooks_fail_when_a_listed_file_is_gone`, `test_hooks_fail_when_an_installed_machine_lists_none`, `test_hooks_are_skipped_on_a_machine_that_never_installed`; `tests/python/test_migrate.py` `test_check_finds_the_plugin_hooks` | pass 2026-12-25 |
| TST-AM | PRD-AE | no transcripts; a week without a session; a session only opened, a reply still running, a script's session, a reply that ended a minute ago; a finished reply missing for five hours; no database | skipped; pass; pass for all four; fail; fail | check: `test_session_data_is_skipped_without_transcripts`, `test_session_data_passes_after_days_without_a_session`, `test_session_data_passes_when_nothing_was_finished_since`, `test_session_data_fails_when_a_finished_reply_is_not_stored`, `test_session_data_fails_without_a_database` | pass 2026-12-25 |
| TST-AN | PRD-AF | only MCP servers left; a file that does not parse; Claude Code's own keys; no file | fail; fail; pass; skipped | check: `test_claude_state_fails_when_only_mcp_servers_are_left`, `test_claude_state_fails_on_a_file_that_does_not_parse`, `test_claude_state_passes_with_claude_codes_own_keys`, `test_claude_state_is_skipped_without_the_file` | pass 2026-12-25 |
| TST-AO | PRD-AG | a test run whose output holds a secret; output of `uv` after the summary; a run that takes too long; an installed package with and without a named checkout; a Python without the test tools, with and without `uv` | the result has the counts and no secret; the counts are found; failure; the named checkout is tested, or the message says how to name one; `uv` starts the tools with ruff as the CI pins it, or the failure says that `uv` is missing | check: `test_test_run_records_counts_and_never_the_output`, `test_test_run_finds_the_summary_before_what_uv_prints_after_it`, `test_test_run_that_times_out_is_a_failure`, `test_an_installed_package_tests_the_checkout_the_setting_names`, `test_an_installed_package_without_the_setting_says_how_to_name_a_checkout`, `test_a_named_folder_without_tests_is_no_checkout`, `test_without_pytest_uv_starts_the_tools_with_ruff_as_ci_pins_it`, `test_without_pytest_and_without_uv_the_test_run_is_a_failure_that_says_why` | pass 2026-12-25 |
| TST-AP | PRD-AG | `ww check --tests` with the real tools on a clean checkout | `git status --short` there is still empty | by hand | not run |
| TST-AQ | PRD-AH, PRD-AL | only `HOME` and `PATH=/usr/bin:/bin` set, besides what starts the Python of the test; a `harness-tests.json` already there | `ww check` works, writes its own file and leaves the other as it was | by hand; only the Claude state check applied in that home folder | pass 2026-12-25 |
| TST-AR | PRD-AI | no result; two recent passes | nothing; one line for the user, no words for the model | bats: "says nothing about the harness check when it never ran", "a passing harness check is one line for the user and no words for the model" | pass 2026-12-25 |
| TST-AS | PRD-AJ | a failed quick check and a failed test run; a failure in a session that also gets notes | both are named, a passed check is not, and the reminder is there; the notes come last | bats: "a failing harness check names the checks and says it is not about this project", "the picked notes come last, so a failing harness check is not glued onto a note" | pass 2026-12-25 |
| TST-AT | PRD-AK | an old quick result, on a machine that was awake, off or asleep, on Linux and with a Mac's boot time; a file that does not parse | "has not run since" only when the machine was awake for longer than the limit; the unreadable file is reported and the rest of the message stays | bats: "a harness check that stopped running is reported as stopped, not as passed", "a machine that was off is no harness check that stopped, and an old result is not news", "a machine that slept is no harness check that stopped", "a harness check that stopped is reported on a machine that slept too", "a result from before the last start counts the time awake since that start", "a result without the awake clock counts the time awake since the start", "without /proc/uptime a Mac that was off is no harness check that stopped", "without /proc/uptime a harness check that stopped is still reported", "an unreadable harness result does not lose the rest of the message" | pass 2026-12-25 |
| TST-AU | PRD-AJ | only the test run failed, and both results are recent | the sentence has the test run's time | bats: "a failed test run has its own time, not that of the quick checks" | pass 2026-12-26 |
| TST-AV | PRD-AK, PRD-AJ | the quick result cannot be read, and the test run failed | both are reported | bats: "a result that cannot be read does not hide a failure in the other one" | pass 2026-12-26 |
| TST-AW | PRD-AK | a stopped check, then an unreadable result, in a folder outside the catalog | the user is told | bats: "a stopped check and an unreadable result are told to the user outside the catalog too" | pass 2026-12-26 |
| TST-AX | PRD-AM | a named checkout; the setting cleared; a named folder without tests; `ww service remove` | the test run is scheduled at 06:15 and 18:15; it and its last result are removed; the install fails and writes nothing; every service is removed | service: `test_the_test_run_units_start_check_tests_twice_a_day`, `test_linux_install_schedules_the_test_run_when_a_checkout_is_named`, `test_linux_remove_takes_the_test_run_too`, `test_macos_install_schedules_and_removes_the_test_run`, `test_a_named_checkout_without_tests_fails_install_and_writes_nothing`. The half-hourly schedule is `test_systemd_units_run_the_absolute_coworker` and TST-U | pass 2026-12-25 |
| TST-BH | PRD-AY | a `PATH` with the stand-in for `rm` | the services do not get it | `test_service.py` `test_the_rm_stand_in_of_a_claude_session_stays_out_of_the_services_path` | pass 2026-12-26 |
| TST-FN | PRD-AB, PRD-AI, PRD-AJ, PRD-AK | each case of QUES-H to QUES-N in a temporary home folder | the sentence has the right time, both failures are named, a run in which nothing was checked is not called passed, a settings file that may not be read is a failed check, and a stopped check is reported outside the catalog too | check: `test_a_skipped_check_is_named_and_nothing_checked_is_no_pass`, `test_a_check_that_breaks_is_a_failed_check_and_the_others_still_run`, `test_the_checks_follow_claude_config_dir`, `test_test_run_says_what_happened_to_ruff`, `test_test_run_keeps_no_error_text_of_git_as_the_commit`, `test_a_tool_that_is_missing_is_no_python_error`; service: `test_the_services_look_in_the_claude_folder_of_the_shell_that_installed_them`; bats: the tests of TST-AU to TST-AW, "a failing harness check names the checks and says it is not about this project", "a run in which nothing was checked is not called passed", "a test run that stopped is named as such, with its own time" | pass 2026-12-26 |
| TST-FP | PRD-AC, PRD-AD, PRD-AE, PRD-AG | the dashboard is down and a proxy answers; the plugin is turned off, or `disableAllHooks` is set; a reply is missing and OpenCode or a prompt stored something newer; a run that is given up had started another process | fail; fail; fail; no process is left | check: `test_a_proxy_does_not_answer_for_the_dashboard`, `test_hooks_that_claude_code_does_not_run_are_no_pass`, `test_session_data_is_not_judged_by_another_tool_or_a_prompt`, `test_a_run_that_is_given_up_leaves_no_process` | pass 2026-12-27 |
| TST-FQ | PRD-BC | OpenCode was used with the plugin; after its mark; without any mark; with a damaged mark; started for the first time; with a session older than the update; with a clock that was ahead; OpenCode not installed, or its support off; the plugin not installed, or in another checkout; a file, link, pipe or folder in the place of the mark; a damaged `coworker.yaml` | pass; fail; fail; the mark's time counts and its text does not; skipped in the next cases; the install command, or the advice to update that checkout; replaced, and a folder is named; skipped. The mark holds only the version, and nothing stops when it cannot be written | check: the tests whose name begins with `test_opencode_plugin_`; `opencode-rules.bats`: the three tests about a mark; by hand with OpenCode 1.19.5: loaded, a wrong path, a plugin that throws, `--pure`, support off | pass 2026-12-28 |
| TST-FR | PRD-BD | the clone is older than `ww`, or newer; the plugin is also not loaded; OpenCode was not used since; the parts OpenCode uses are the same; `ww` from a checkout of the user's own; no `build.json` | fail, with the script's `update` in the message; one message for both; quiet in all other cases | check: `test_opencode_of_another_version_*`; by hand: a clone at an older commit, a build from a plugin folder and OpenCode 1.19.5, then the `update` | pass 2026-12-28 |
| TST-FS | PRD-BD | the commands of the README, on a new machine, with only `~/.coworker`, and after the move | each works, and after `update` the clone and `ww` are at one commit and a new skill is linked | `test_opencode_cursor_script.py` `test_the_commands_of_the_readme_work_with_both_folder_names` | pass 2026-12-28 |
| TST-GA | PRD-BI | a session of OpenCode that stopped changing more than two hours ago and is missing; changed after what is stored; a session that changed within the two hours; a later session stored while an earlier one is missing; never imported and used for days; a `closed_at` written in local time without an offset; the support for OpenCode off, a damaged `coworker.yaml`, or no `opencode.db` | fail and name the session and `ww analytics once`; fail; pass while it may be in a turn; fail; fail; pass; skipped in the last three cases | check: `test_opencode_data_*` | pass 2027-01-02 |

Not covered: a write that is interrupted (PRD-AH, by reading only), and whether Claude Code displays the line for the user (QUES-G).

## Test Execution Order

Any order. The test files share no state.

## Expected Pass Threshold

Every automated case must pass on the system the work is done on, Linux or macOS (walter-worker ARD-N).

## Traceability

| Requirement | Cases |
|---|---|
| PRD-AB | TST-AJ, TST-FN |
| PRD-AC | TST-AK, TST-FP |
| PRD-AD | TST-AL, TST-FP |
| PRD-AE | TST-AM, TST-FP |
| PRD-AF | TST-AN |
| PRD-AG | TST-AO, TST-AP, TST-FP |
| PRD-AH | TST-AJ, TST-AQ |
| PRD-AI | TST-AR, TST-FN |
| PRD-AJ | TST-AS, TST-AU, TST-AV, TST-FN |
| PRD-AK | TST-AT, TST-AV, TST-AW, TST-FN |
| PRD-AL | TST-AQ |
| PRD-AM | TST-AX, TST-U |
| PRD-AY | TST-BH |
| PRD-BC | TST-FQ |
| PRD-BD | TST-FR, TST-FS |
| PRD-BI | TST-GA |

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | First version: TST-AJ to TST-AX, from the draft in walter-worker PR #141, run again at `07fe388` |
| 0.2 | 2026-12-26 | Traceability of PRD-AY; TST-BH added |
| 0.3 | 2026-12-26 | New cases for the faults of the review of 2026-12-25 |
| 0.4 | 2026-12-26 | TST-AU, TST-AV, TST-AW and TST-FN pass (IMPL-AF) |
| 0.5 | 2026-12-27 | TST-FP added (ARD-AL) |
| 0.5.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.6.0 | 2026-12-28 | TST-FQ added (cicidi/walter-worker#285) |
| 0.6.1 | 2026-12-28 | TST-FQ passes |
| 0.6.2 | 2026-12-28 | TST-FQ: the cases of a review; passes |
| 0.7.0 | 2026-12-28 | TST-FR and TST-FS added (cicidi/walter-worker#297) |
| 0.7.1 | 2026-12-28 | TST-AK: a dashboard that is closed (from IMPL-U of cicidi/walter-worker#302) |
| 0.8.0 | 2027-01-02 | TST-GA added: the check `opencode data` (cicidi/walter-worker#336) |
