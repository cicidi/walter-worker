---
feature: analytics-listener
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Analytics Listener — Implementation Plan, part 02 (November and December 2026)

This is a part of the [analytics listener implementation plan](analytics-listener-impl-plan.md). The entry file holds tasks IMPL-A to IMPL-E, the work that was in the code at commit `634adf1`. This part holds tasks IMPL-F to IMPL-K, the work merged between `634adf1` and `aee499f`. Every task here is finished and merged; the part is a record of shipped work with the check that shows each task is done. The design is in two parts: [session hooks](../design/analytics-listener-design-session-hooks.md) and [import](../design/analytics-listener-design-import.md).

## Global Constraints

- A hook never blocks, delays, or changes a session by failing. It ends with status 0 whatever happens (PRD-B in the entry PRD).
- The SessionStart hook prints exactly one JSON object. The Notification hook prints nothing.
- An importer can run again on the same source without adding a second copy of any row.
- An importer opens the OpenCode database read-only.
- A task in this part may depend on a task of the entry file. Those tasks are finished, and their Blocks lines in the entry file were not changed to name tasks of this part.
- The Verify lines name tests at commit `aee499f`. The tests were read, not run, to write this part.

## Acceptance Criteria

The work of this part is done when the tests named in the Verify lines pass and no blocking open question remains. No question raised by this part is blocking: QUES-R to QUES-T in the session hooks design and QUES-V to QUES-Y in the import design are all marked not blocking. The blocking questions of the entry file still apply to the feature as a whole.

## IMPL-F — One stored shape and the importer rewrite

Normalize times, project names, tool names, and AI tool names in every importer; read tool calls only from assistant entries; store tool outcomes, token counts, and active minutes; import OpenCode sessions in full from OpenCode's database; make one pass import every source and re-import a changed transcript (DSGN-I, DSGN-J, DSGN-K, DSGN-L). Merged in PR #25 (commit `67434cf`), PR #27 (commit `d75fd65`), and PR #34 (commit `7891f52`).

Depends on: IMPL-C and IMPL-D of the entry file. Blocks: IMPL-G.

Verify: `tests/python/test_analytics_normalize.py` `test_utc_iso_accepts_every_stored_format` and `test_project_from_slug` pass, and `tests/python/test_auto_import.py` `test_import_claude_jsonl_ignores_replayed_tool_calls`, `test_import_claude_jsonl_records_tool_errors`, `test_import_opencode_full_session`, `test_run_once_reimports_changed_transcript`, and `test_run_once_skips_opencode_hook_dirs` pass.

## IMPL-G — The repair command

`coworker analytics repair`: back up, remove rows that are not real sessions, normalize what is left, force one import pass, recompute statistics, and rebuild the skills table (DSGN-M). Merged in PR #27 (commit `d75fd65`) and extended in PR #34 (commit `7891f52`).

Depends on: IMPL-F. Blocks: nothing.

Verify: `tests/python/test_analytics_normalize.py` `test_repair_removes_seed_and_duplicates_and_keeps_orphans` and `test_repair_renames_slug_projects_in_file_ops` pass.

## IMPL-H — The SessionStart hook

Register the session and tell it its feature, where the last session stopped, how to search earlier notes, the harness check result, and the notes picked for its feature (DSGN-F). Merged in PR #33 (commit `7463c22`), PR #36 (commit `9f5f740`), PR #50 (commit `6619363`), PR #52 (commit `8dc4afa`), PR #55 (commit `36b678b`), and PR #64 (commit `4bff338`).

Depends on: IMPL-A of the entry file. Blocks: nothing.

Verify: all 22 cases of `tests/hooks/on-session-start.bats` pass, and `tests/setup/test_install.bats` "registers the feature check on SessionStart, once" passes.

## IMPL-I — The Notification hook

Raise one desktop notification when Claude Code waits for the user, with the off switches and the 30-second limit per session (DSGN-G). Merged in PR #61 (commit `fa8219e`).

Depends on: nothing. Blocks: nothing.

Verify: all ten tests of `tests/analytics/test_notification_hook.py` pass.

## IMPL-J — The OpenCode plugin and its session summary

Track the plugin in the repository again, start the session summary when OpenCode quits, and register the plugin only from the checkout that holds it (DSGN-H). Merged in PR #67 (commits `1e09176` and `6afaf5b`) and PR #69 (commit `df795c5`).

Depends on: nothing. Blocks: nothing.

Verify: the five cases of `tests/hooks/opencode-session-end.bats` pass on a machine with the `bun` runtime, and `tests/setup/test_install.bats` "does not register an OpenCode plugin path that does not exist" and "drops the plugin entry of an earlier checkout location" pass.

## IMPL-K — Correction detector tests repaired

Make the four correction detector tests run the real hook file and remove the expected-to-fail mark. This finishes the check that IMPL-E of the entry file lacked and answers QUES-G of the entry design. Merged in PR #51 (commit `78f0335`).

Depends on: IMPL-E of the entry file. Blocks: nothing.

Verify: the four tests of `tests/python/test_correction_detector.py` pass, and none is marked expected-to-fail.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created as a record of the work merged between `634adf1` and `aee499f`: IMPL-F to IMPL-K |
