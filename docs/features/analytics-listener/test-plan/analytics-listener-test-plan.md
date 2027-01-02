---
feature: analytics-listener
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Analytics Listener — Test Plan

Each case names the requirement from the [PRD](../prd/analytics-listener-prd.md) it covers and the test that implements it at commit `634adf1`. Hook tests run the scripts with sample payloads against a temporary home directory; importer tests use temporary databases.

## Test Cases

A result of pass 2026-12-25 means that every test the row names passed on that day, on Linux, on the code of commit `66ae380`.

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-A | A submitted prompt is recorded, and content and working folders with quotes stay valid JSON and YAML | `tests/analytics/test_hooks.py` `test_user_prompt_is_recorded`, `test_prompt_content_is_json_escaped`, `test_session_yaml_is_valid_when_cwd_contains_a_quote` | pass 2026-12-25 |
| **TST-B** | PRD-B | Each `on-*.sh` file contains the text `python3 -c` at most once, and the stop hook stays quiet with no message files. The text count ignores the interpreters started by `common.sh` and `record.py`, and no test checks that a hook exits successfully when it cannot write | `tests/analytics/test_hooks.py` `test_each_hook_starts_at_most_one_interpreter`; `tests/hooks/on-stop.bats` "stays quiet when the session has no message files" | pass 2026-12-25 |
| **TST-C** | PRD-C | `once` does not import directories whose names start with `_`. `import` is the same pass. No test covers the hook-side quarantine (QUES-L) | `tests/python/test_auto_import.py` `test_run_once_hooks_skips_dot_and_underscore_dirs` | pass 2026-12-25 |
| **TST-D** | PRD-D | Hook sessions, Claude Code transcripts, and OpenCode metadata are imported, before and after tool records are paired, and creating the schema twice works; a transcript re-import adds no duplicates. Only TST-N re-runs a hook-directory import | `tests/python/test_import_data.py` `test_import_session_basic`, `test_import_session_pre_and_post_merge`; `tests/python/test_auto_import.py` `test_import_claude_jsonl_basic`, `test_import_opencode_skips_unchanged_and_reimports_updated`, `test_import_claude_jsonl_reimport_appends_without_double_counting`, `test_cli_import_session_reads_hook_payload`, `test_import_claude_jsonl_stores_what_the_user_typed_while_claude_worked`; `tests/analytics/test_e2e_setup.py` `test_db_idempotent` | pass 2026-12-25 |
| **TST-E** | PRD-E | A fresh database has the full schema, and migrations are repeatable; the first opening waits while another process makes the database | `tests/python/test_db_migration.py` `test_fresh_database_has_token_columns`, `test_rename_migration_is_idempotent`, `test_the_first_open_waits_for_another_process`, `test_a_database_that_stays_locked_is_still_an_error` | pass 2026-12-28 |
| **TST-F** | PRD-F | A correction writes a draft trace | `tests/python/test_correction_detector.py` `test_correction_detected`; the tests run the hook at its real path since PR #51 (QUES-G) | pass 2026-12-25 |
| **TST-G** | PRD-G | Secrets are not stored in plain text | No test; not implemented (QUES-A) | n/a: not implemented, no test (QUES-A) |
| **TST-H** | PRD-H | A directory whose session id is in the database and that is older than 30 days is pruned; a recent one and one the database never saw are kept. No test checks that the directory itself was imported (QUES-K) | `tests/python/test_curator.py` `test_an_imported_old_session_is_pruned`, `test_an_imported_recent_session_is_kept`, `test_a_session_the_database_never_saw_is_kept` | pass 2026-12-25 |
| **TST-I** | PRD-D | A transcript whose typed prompt is a plain string stores that prompt | `tests/python/test_auto_import.py` `test_import_claude_jsonl_stores_typed_prompt_string`, `test_import_claude_jsonl_typed_prompt_without_prompt_source` | pass 2026-12-25 |
| **TST-J** | PRD-A | A newline in a payload field and parallel tool calls give valid lines with unique numbers; no test sends a non-JSON payload or a null duration | `tests/analytics/test_hooks.py` `test_tool_id_with_newline_keeps_fields_in_place`, `test_parallel_tool_calls_get_valid_unique_seqs` | pass 2026-12-25 |
| **TST-K** | PRD-D | The end of a session imports a turn the user interrupted, including one in another session whose terminal was closed; a session unknown to the database stays out, and one in which nothing happened is not stored | `tests/python/test_auto_import.py` `test_the_end_of_a_session_catches_up_on_interrupted_turns`, `test_a_session_in_which_nothing_happened_is_not_stored`, `test_run_once_leaves_out_hook_dirs_of_sessions_that_did_nothing`; `tests/hooks/on-session-end.bats` | pass 2026-12-25 |
| **TST-M** | PRD-D | The tool calls, tokens and files of a sub-agent count in its session and turn, its instructions are not counted as a prompt, and only a sub-agent that has continued is read again | `tests/python/test_auto_import.py` `test_what_a_sub_agent_did_counts_in_its_session`, `test_import_opencode_full_session` | pass 2026-12-25 |
| **TST-L** | PRD-D | A tool call from a transcript has the time from the call to its result; a reply has its model, under its own name, and its cost | `tests/python/test_auto_import.py` `test_import_claude_jsonl_records_tool_errors`, `test_import_claude_jsonl_ignores_replayed_tool_calls`, `test_import_opencode_full_session`; `tests/python/test_analytics_normalize.py` `test_a_model_has_its_own_name` | pass 2026-12-25 |
| **TST-N** | PRD-D | Hook records: each skill call counts once, even after a second import | `tests/python/test_import_data.py` `test_import_session_counts_every_skill_call`, `test_import_session_again_adds_only_new_skill_calls` | pass 2026-12-25 |
| **TST-O** | PRD-I | The state follows the events | `tests/analytics/test_hooks.py` `test_the_live_state_follows_the_events` | pass 2026-12-26 |
| **TST-P** | PRD-J | The project of a folder | `test_analytics_normalize.py` `test_project_from_cwd` | pass 2026-12-26 |
| **TST-Q** | PRD-M | A repair keeps what it cannot import again: an OpenCode hook session (named or unnamed, with a stored folder or project compared when known) is removed only when its project and folder, or an empty one as unknown, agree with one native session family whose root is stored with the matched calls, and every call matches that family's call by id, time, tool and arguments, all held by both sides; equal id at a different time, an extra call, a call missing tool or arguments, a call with an empty id, a concurrent session with the same call id but missing fields, calls split across two native families, equal messages, an empty stored native row, a failed import, and OpenCode support off keep the session, its messages and calls. Two repairs in the same second report distinct backups with their respective pre-repair Codex data. A failed backup is removed, the connection is closed, and repair leaves the source rows unchanged. | `test_analytics_normalize.py` `test_repair_removes_seed_and_duplicates_and_keeps_orphans`, `test_opencode_hook_duplicates_need_corroborating_identity`, `test_opencode_hook_duplicates_keep_independent_concurrent_sessions`, `test_opencode_hook_duplicates_keep_matching_messages_without_shared_call`, `test_repair_keeps_independent_session_with_same_two_rounds_of_text`, `test_opencode_hook_duplicates_keep_call_with_missing_fields`, `test_repair_keeps_concurrent_session_with_same_call_id_without_fields`, `test_opencode_hook_duplicates_keep_same_call_id_at_different_time`, `test_repair_keeps_independent_session_with_same_call_id_at_different_time`, `test_repair_keeps_session_with_extra_call_the_native_one_lacks`, `test_opencode_hook_duplicates_keep_legacy_calls_split_across_native_sessions`, `test_repair_keeps_legacy_session_with_calls_split_across_native_sessions`, `test_opencode_hook_duplicates_treat_empty_cwd_as_unknown`, `test_opencode_hook_duplicates_keep_copy_when_native_not_stored`, `test_repair_keeps_session_when_opencode_support_is_off`, `test_opencode_hook_duplicates_accept_native_session_whose_root_is_stored`, `test_opencode_hook_duplicates_keep_other_project_with_same_call`, `test_repair_keeps_unnamed_session_in_other_folder`, `test_repair_keeps_hook_session_when_stored_native_row_is_empty`, `test_repair_removes_hook_duplicate_after_import_fills_empty_native_row`, `test_opencode_hook_duplicates_keep_session_with_empty_call_id`, `test_repair_removes_hook_copy_with_calls_of_root_and_subagent`, `test_opencode_hook_duplicates_treat_empty_arguments_as_neutral`, `test_repairs_in_the_same_second_preserve_both_codex_backups`, `test_failed_repair_backup_leaves_codex_data_unchanged` | pass 2027-01-02 |
| **TST-R** | PRD-P | The cost comes from the status line | `test_status_line.py` `test_the_cost_of_a_session_comes_from_the_status_line` | pass 2026-12-26 |
| **TST-S** | PRD-I | The state file holds no text of a command or of its output, at the prompt, before, during and after a call that waits for permission; for a call with a description it holds that description | `tests/analytics/test_hooks.py` `test_the_live_state_holds_no_text_of_a_command` | pass 2026-12-26 |
| **TST-T** | PRD-R | The alert names folder and message, comes once in 30 seconds, and each switch stops it | `tests/analytics/test_notification_hook.py`, all tests | pass 2026-12-26 |
| **TST-U** | PRD-S | One form of time, one tool name | `test_analytics_normalize.py` `test_utc_iso_accepts_every_stored_format`, `test_canonical_tool_and_minutes` | pass 2026-12-26 |
| **TST-V** | PRD-S | Hook records with a local time and its offset are stored in UTC, including a file operation and the use of a skill; a text that is not a time stays as it is; `repair` corrects rows stored before and leaves the others | `test_import_data.py` `test_the_calls_of_hook_records_are_stored_in_utc`; `test_analytics_normalize.py` `test_repair_moves_local_hook_times_to_utc` | pass 2026-12-26 |
| **TST-W** | PRD-D | An OpenCode session with a prompt, a tool call and a compaction leaves nothing under `~/.ww/analytics/`, and the compaction still asks for the state file | `tests/hooks/opencode-record.bats` | pass 2026-12-26 |
| **TST-X** | PRD-E | A transcript with a line cut inside a character, a line cut short, lines that are not a JSON object, or half an emoji is imported with all its other messages | `tests/python/test_session_search.py` `test_a_damaged_line_does_not_hide_the_rest_of_the_transcript`, `test_half_an_emoji_does_not_hide_the_transcript` | pass 2026-12-27 |
| **TST-Y** | PRD-D | A damaged hook record or OpenCode entry affects only itself; an OpenCode session that fails leaves nothing and is tried again; undone parts are removed and their tokens stay; `CLAUDE_CONFIG_DIR` and `XDG_DATA_HOME` are followed; a session without a folder gets no branch | `test_auto_import.py` `test_a_damaged_entry_of_opencode_keeps_no_session_out`, `test_an_opencode_session_that_fails_leaves_nothing_and_is_tried_again`, `test_what_was_undone_in_opencode_is_taken_out_and_its_tokens_stay`, `test_the_sources_are_looked_for_where_the_programs_keep_them`; `test_import_data.py` `test_a_damaged_line_of_the_hook_records_costs_only_itself`, `test_a_session_without_a_folder_gets_no_branch_or_feature_of_the_current_one` | pass 2026-12-27 |
| **TST-Z** | PRD-T | Everything PRD-T names is stored once, also after a second import; a sub-agent counts in its session; what Codex does for itself, a broken file and an empty session are left out; the hook, `once` and the end of a session know Codex. The hook importer uses named and empty start snapshots, preserves historical feature attribution after a checkout switches features, and keeps metadata and statistics saved by another importer before fallback | `test_codex_sessions.py`, `test_import_data.py`, `test_auto_import.py`; by hand, the two real sessions on the owner's machine | automated pass 2027-01-02; manual pass 2026-12-28 |
| **TST-AA** | PRD-U | The records name the agent; a permission makes the session wait and an interrupt makes it idle; it is open while its process runs; its context, handoff, lessons and summary come from its file | `test_hooks.py`, `test_notification_hook.py`, `test_live_teams.py`, `test_codex_sessions.py`, `test_plugin_packaging.py`; BYHAND | pass 2026-12-28 |
| **TST-AB** | PRD-D | A late timer of an earlier window does not import inside a newer gap, the window imports once, and quit imports an owed turn at once | `tests/hooks/opencode-session-end.bats` "a late timer of an earlier window does not import inside a newer gap, and the window imports once", "quit starts an owed turn at once, before its gap ends" | pass 2027-01-02 |
| **TST-AC** | PRD-V | A turn that ends starts an import and the session reaches the database; a subagent's turn and a never-used session start nothing, and a deleted session gets no summary; turns that end together share one import; a still owed turn is imported at once when OpenCode quits; with the support off nothing is imported; with no program built, or when the start of an import throws, the plugin's own work still runs and the next turn starts an import at once | `tests/hooks/opencode-session-end.bats`; `tests/python/test_auto_import.py` `test_cli_import_session_imports_opencode_after_a_turn` | pass 2027-01-02 |

TST-Z also checks Codex 0.180 exec polling. A unique terminal poll assigns one
native duration and result to the launch across two imports, including a
completion recorded before the only or final poll and output delivered in
multiple chunks. An interleaved wrapper can match its own completion by
literal command or helper result while the running command's completion
stays reserved for the poll. Ambiguous,
conflicting or out-of-scope evidence leaves the rows unchanged. `test_exec_polling_attributes_the_native_completion_once` and
`test_yielded_exec_polling_uses_the_matching_wait` in
`tests/python/test_codex_sessions.py` cover direct and yielded results,
including repeated waits, cell IDs with colons, waits without a namespace, a yielded intermediate or terminal poll, and
conflicting records appended after the first import.

`test_a_yielded_launch_can_return_a_finished_shell_without_a_handle` checks
shell completions before and after the first yield, successful and failed
shells, mismatched results, overlapping calls, and replay after a conflicting
wait result. `test_a_terminal_wait_preserves_an_interleaved_exec_result`
checks that another command keeps its own failure and duration on first
import and replay, with the yielded shell finishing before or after its yield.

`test_exec_grouped_poll_keeps_shell_results_with_their_own_calls` checks that
a terminal poll in a `Promise.allSettled` group attributes only the confirmed
shell result to its launch, including a launch that yielded. It covers both
helper positions, indexed and loop printing, duplicate and conflicting
results, and replay. The neighboring command keeps its own failure and
duration when its literal command matches the single unreserved completion,
including when the group output cannot confirm the poll. A later standalone
terminal poll still attributes the launch after a readable running result or
an unreadable silent group. Missing chunks or duplicate group replies keep
the launch unattributed (#546).

TST-Z also checks that an explicit exec wrapper failure without a shell
completion has unknown duration, and a successful retry can print the same
failure text. Two imports keep one row for each call. See
`test_exec_script_failure_is_counted_without_a_shell_completion` in
`tests/python/test_codex_sessions.py` (#509).

The following behavior is not covered by any test today:

- The redaction that PRD-G asks for (QUES-A).
- Re-running a hook-directory import, except for its skill counts, which TST-N covers (QUES-E).
- Hook records from a payload that is not JSON, or with a null duration (QUES-J).
- The hook-side quarantine (QUES-L).
- A hook whose write fails (QUES-B).

The open questions are in the [design](../design/analytics-listener-design.md#open-questions).

## Test Execution Order

Run `test_db_migration.py` first, then the hook tests, then the importer tests, then `test_curator.py`, then `test_e2e_setup.py`, which runs the whole pipeline.

## Expected Pass Threshold

Every case with a passing test must pass; the threshold is 100%. TST-G has no test, so PRD-G is not verified by automation. TST-J covers two of its cases, so PRD-A is verified only in part.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A, TST-J |
| PRD-B | TST-B |
| PRD-C | TST-C |
| PRD-D | TST-D, TST-I, TST-K, TST-L, TST-M, TST-N, TST-W, TST-Y, TST-AB |
| PRD-E | TST-E, TST-X |
| PRD-F | TST-F |
| PRD-G | TST-G |
| PRD-H | TST-H |
| PRD-I | TST-O, TST-S |
| PRD-J | TST-P |
| PRD-K | TST-K |
| PRD-L | TST-K |
| PRD-M | TST-Q |
| PRD-N | TST-L |
| PRD-O | TST-M |
| PRD-P | TST-R |
| PRD-Q | TST-N |
| PRD-R | TST-T |
| PRD-S | TST-U, TST-V |
| PRD-T | TST-Z |
| PRD-U | TST-AA |
| PRD-V | TST-AC |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten with one case per requirement, mapped to tests, untested behavior listed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: TST-B, TST-C, and TST-D state what their tests check; TST-H cites the curator tests; TST-I and TST-J added for QUES-I and QUES-J (ARD-E) |
| 0.4 | 2026-11-24 | Tests from walter-worker PRs #22 and #23 cited in TST-D, TST-I, and TST-J; commit `634adf1` |
| 0.5 | 2026-12-14 | TST-D covers a prompt sent while Claude was working |
| 0.6 | 2026-12-14 | TST-K added |
| 0.7 | 2026-12-14 | TST-L added |
| 0.8 | 2026-12-14 | TST-L: the model and cost of a reply |
| 0.9 | 2026-12-14 | TST-M added |
| 1.0 | 2026-12-25 | TST-N added: skill calls of hook records; TST-D names it |
| 1.1 | 2026-12-25 | One table with a Result for every case, each run on that day; TST-F passes (QUES-G answered); TST-D names a renamed test |
| 1.2 | 2026-12-26 | Traceability of PRD-I to PRD-Q; TST-O to TST-R added |
| 1.3 | 2026-12-26 | TST-S added: the state file holds no command |
| 1.4 | 2026-12-26 | TST-T and TST-U added; TST-C and the threshold corrected |
| 1.5 | 2026-12-26 | TST-V and TST-W added (QUES-R, QUES-S) |
| 1.6 | 2026-12-27 | TST-X added: damaged lines of a transcript |
| 1.7 | 2026-12-27 | TST-Y added: damaged records, undone parts, moved folders |
| 1.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 1.7.2 | 2026-12-27 | QUES-R left the list of untested behavior, because TST-V covers it; Traceability names TST-Y for PRD-D |
| 1.8.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 1.9.0 | 2026-12-28 | TST-Z added: sessions of Codex |
| 1.10.0 | 2026-12-28 | TST-AA added: a running and an ended session of Codex |
| 1.10.1 | 2026-12-28 | TST-E: several processes that open a new database at once |
| 1.10.2 | 2027-01-02 | TST-Q: check same-second backup paths and contents (#490) |
| 1.10.3 | 2027-01-02 | TST-Q: unnamed folders, session family calls, empty call ids, empty arguments, stored root holding calls (cicidi/walter-worker#420) |
| 1.10.4 | 2027-01-02 | TST-Z: check exec wrapper failure and its successful retry (#509) |
| 1.10.5 | 2027-01-02 | TST-AB added: the OpenCode import gap timer (#520) |
| 1.11.0 | 2027-01-02 | TST-AC added: the import after an OpenCode turn (cicidi/walter-worker#336) |
| 1.11.1 | 2027-01-02 | TST-Z: check yielded launches and polls, as well as ambiguous cell and shell identities (#527). |
| 1.11.2 | 2027-01-02 | TST-Z: check grouped polls, standalone continuation and independent helper attribution on replay (#546). |
