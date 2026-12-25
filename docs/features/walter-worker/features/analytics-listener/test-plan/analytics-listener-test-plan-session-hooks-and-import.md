---
feature: analytics-listener
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Listener — Test Plan: session hooks and import

This is a part of the [analytics listener test plan](analytics-listener-test-plan.md). The entry file holds cases TST-A to TST-J for requirements PRD-A to PRD-H. This part holds cases TST-K to TST-T. They cover the requirements PRD-I to PRD-Q of the [PRD part](../prd/analytics-listener-prd-session-hooks-and-import.md), and one case (TST-T) records that a requirement of the entry file, PRD-F, now has a passing test.

Each case names the tests that exist at commit `aee499f`. The test names were read from the test files; the tests were not run to write this document. Hook tests run the scripts with sample payloads against a temporary home folder. Importer tests use temporary databases. The bats suites are shell test files run by the bats tool.

## Test Cases

| ID | Covers | Case | Test |
|---|---|---|---|
| TST-K | PRD-I | A starting session is registered. Its message names the feature from the marker in the project folder's own `CLAUDE.local.md`, also when the session starts in a subfolder and when the marker uses the older `INITIATIVE` spelling. Without a file or a marker, the message tells the agent to ask the user and points a new feature at its worktree. The installer registers the hook once. | `tests/hooks/on-session-start.bats`: "registers the session", "reports the FEATURE marker", "reads the git root from a subfolder", "reports the feature of a not yet migrated INITIATIVE marker, as a feature", "asks for a feature when the folder has no CLAUDE.local.md", "asks when CLAUDE.local.md has no marker", "points a new feature at its worktree". `tests/setup/test_install.bats`: "registers the feature check on SessionStart, once" |
| TST-L | PRD-J | The message reports the wayfinder map, the tickets not done, and the unfinished todo lines, and says nothing about progress when there is none. A git checkout is asked to keep `todo.md` current. The note-search sentence appears only on a machine that captured notes. Up to five picked notes are appended last, and are left out when the file is absent, switched off, or the feature name is not a plain file name. A passing harness check is one line for the user only; a failing, stopped, or unreadable one is told to the model. | `tests/hooks/on-session-start.bats`: "reports the wayfinder map, open tickets and unfinished todo lines", "says nothing about progress when there is none", "asks a git checkout to keep todo.md current", "says how to search earlier sessions when notes were captured", "does not mention the notes on a machine that never captured any", "gives the session the notes picked for its feature, five at most", "the picked notes come last, so a failing harness check is not glued onto a note", "says nothing about picked notes when the file is absent, empty of notes, or for another feature", "a file named off turns the picked notes off", "a feature name that is not a plain file name reads no notes file", "says nothing about the harness check when it never ran", "a passing harness check is one line for the user and no words for the model", "a failing harness check names the checks and says it is not about this project", "a harness check that stopped running is reported as stopped, not as passed", "an unreadable harness result does not lose the rest of the message" |
| TST-M | PRD-K | A notification carries the folder name and the message; shell characters in the message arrive unchanged; the off file and the environment switch silence it; a missing notifier and a bad payload end silently with status 0; a second notification within 30 seconds is dropped; a terminal with its own alerts is skipped; the title names the tmux session; the installer registers the hook. | `tests/analytics/test_notification_hook.py`: `test_notifies_with_folder_and_message`, `test_message_with_shell_characters_arrives_unchanged`, `test_off_switch_file_silences_it`, `test_env_switch_silences_it`, `test_no_notifier_installed_is_silent_success`, `test_bad_json_is_silent_success`, `test_second_alert_within_cooldown_is_dropped`, `test_terminal_with_its_own_alerts_is_skipped`, `test_title_names_the_tmux_session`, `test_installer_registers_notification_hook` |
| TST-N | PRD-L | Every stored time format becomes the one UTC format; a project is named from the working directory or from the transcript folder name; OpenCode's tool names get Claude Code's spelling; the hook-directory importer replaces a folder-name project with the real name. No test checks that message and tool-call times from a hook directory are in UTC, and they are not (QUES-W). | `tests/python/test_analytics_normalize.py`: `test_utc_iso_accepts_every_stored_format`, `test_project_from_cwd`, `test_project_from_slug`, `test_canonical_tool_and_minutes`. `tests/python/test_import_data.py`: `test_import_session_replaces_a_slug_project_with_the_cwd_name` |
| TST-O | PRD-M | A transcript import keeps every prompt the user wrote and skips entries Claude Code inserted; replayed tool calls are not counted; a failed tool call is flagged with its error text; the project is the same for every row; the model falls back to the request entries. | `tests/python/test_auto_import.py`: `test_import_claude_jsonl_keeps_every_prompt_the_user_wrote`, `test_import_claude_jsonl_skips_injected_entries`, `test_import_claude_jsonl_ignores_replayed_tool_calls`, `test_import_claude_jsonl_records_tool_errors`, `test_import_claude_jsonl_project_for_ops_before_cwd_is_seen`, `test_import_claude_jsonl_project_from_folder_slug_when_no_cwd`, `test_import_claude_jsonl_model_from_api_request`, `test_import_claude_jsonl_assistant_model_wins_over_api_request`. `tests/python/test_import_data.py`: `test_import_session_keeps_queued_prompt` |
| TST-P | PRD-N | An OpenCode session is imported with its messages, tool calls, tokens, and cost; a sub-agent session is counted inside its parent; an unchanged session is skipped and an updated one is imported again without duplicate tool calls. | `tests/python/test_auto_import.py`: `test_import_opencode_full_session`, `test_import_opencode_skips_unchanged_and_reimports_updated` |
| TST-Q | PRD-O | One pass imports a transcript again when its file changed, skips the OpenCode plugin's hook directories, and skips directories whose name starts with a dot or an underscore. No test checks that `coworker analytics import` runs every importer: the one test of the command replaces a function the command no longer calls. | `tests/python/test_auto_import.py`: `test_run_once_reimports_changed_transcript`, `test_run_once_skips_opencode_hook_dirs`, `test_run_once_hooks_skips_dot_and_underscore_dirs`. `tests/python/test_cli.py`: `test_analytics_import_body` (checks only that the command exits with status 0) |
| TST-R | PRD-P | Repair writes a backup, removes demonstration rows and duplicate OpenCode sessions, keeps a session whose transcript is gone, and renames folder-name projects in file operations. | `tests/python/test_analytics_normalize.py`: `test_repair_removes_seed_and_duplicates_and_keeps_orphans`, `test_repair_renames_slug_projects_in_file_ops` |
| TST-S | PRD-Q | When OpenCode quits, each session that finished a turn is exported, captured, and closed, in that order and once; the plugin returns before the summary finishes; sub-agent, deleted, and never-used sessions are skipped; no temporary files remain. The installer registers the plugin only when its folder exists and drops an entry of an earlier checkout location. | `tests/hooks/opencode-session-end.bats`: "on quit, exports the session, runs capture on it, then close", "returns before the summary finishes", "summarises each session once", "skips subagent, deleted and never-used sessions", "leaves no temporary files behind". `tests/setup/test_install.bats`: "does not register an OpenCode plugin path that does not exist", "still registers the OpenCode plugin when it is present", "drops the plugin entry of an earlier checkout location" |
| TST-T | PRD-F | A correction writes a draft trace. Since PR #51 (commit `78f0335`) the four tests run the real hook file and `test_correction_detected` is no longer marked expected-to-fail. This replaces what the entry file says in its row TST-F. | `tests/python/test_correction_detector.py`: `test_correction_detected`, `test_plain_no_does_not_fire`, `test_slash_command_skipped`, `test_normal_prompt_no_trace` |

The following behavior of this part is not covered by any test at `aee499f`:

- The stale-result limits of the harness check as numbers: the tests show that an old result is reported as stopped, but the 2-hour and 36-hour limits were read from the hook, not from a test.
- A notification on macOS through `osascript`; the tests use a stand-in for `notify-send`.
- The OpenCode plugin's recording of messages and tool calls into hook directories, and its behaviour when OpenCode compacts a session (QUES-R).
- `coworker analytics import` and `coworker analytics repair` as commands; the tests call the functions behind them.
- The token sums of a transcript import beyond the one case in `tests/python/test_auto_import.py` that checks input, output, and cache-read tokens.

The open questions are in the two design parts: [session hooks](../design/analytics-listener-design-session-hooks.md#open-questions) and [import](../design/analytics-listener-design-import.md#open-questions).

## Test Execution Order

Run `tests/python/test_analytics_normalize.py` first, because the importers depend on the normalization rules. Then run `tests/python/test_auto_import.py` and `tests/python/test_import_data.py`. Then run the hook suites: `tests/hooks/on-session-start.bats`, `tests/analytics/test_notification_hook.py`, and `tests/hooks/opencode-session-end.bats`. Run `tests/setup/test_install.bats` last, because it runs the installer against a temporary home folder and takes the longest.

## Expected Pass Threshold

Every case must pass; the threshold is 100%. The five cases of `tests/hooks/opencode-session-end.bats` are skipped on a machine without the `bun` runtime, and on such a machine PRD-Q is verified only by the installer cases of TST-S.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-I | TST-K |
| PRD-J | TST-L |
| PRD-K | TST-M |
| PRD-L | TST-N |
| PRD-M | TST-O |
| PRD-N | TST-P |
| PRD-O | TST-Q |
| PRD-P | TST-R |
| PRD-Q | TST-S |
| PRD-F | TST-T |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created from the tests at `aee499f`: TST-K to TST-T |
