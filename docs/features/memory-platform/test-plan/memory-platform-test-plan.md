---
feature: memory-platform
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Memory Platform — Test Plan

Each case names the requirement from the [PRD](../prd/memory-platform-prd.md) it covers and the test that implements it. The automated tests named below are mocked: the language model and mem0 are replaced, so they make no outside call and need no key. Only the steps by hand of TST-AO use the network. Some of the same files also hold key-gated tests. Tests marked `real` ask a real model and run only with `-m real`. Tests marked `integration` use the real mem0 store under the user's home folder and are skipped when mem0 is not configured. No case below relies on a key-gated test.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-A | Capture without a configured key stays quiet, empty input is an error, the skill threshold is configurable, and memories carry the real project | `tests/python/test_cli.py` `test_empty_stdin_is_an_error_not_a_silent_pass`; `tests/python/test_capture_failures.py` `test_a_machine_that_is_not_set_up_leaves_no_line`; `tests/python/test_capture.py` `TestSkillThresholdIsConfigurable`, `TestMemoriesAreTaggedWithTheRealProject`; `tests/hooks/on-session-end.bats` "imports the chat, then runs capture with the payload, then close", "returns before the summary finishes" | pass 2026-12-27; the bats file pass 2026-12-25 (analytics-listener TST-K) |
| **TST-B** | PRD-B | Nodes are folded, edges are weighted, writes are atomic, and a named session merges only its own dump. Facts lie under their real session, edges of a folded node are kept, a repeated fact is stored once, a bad dump stops nothing, and sessions that end together lose nothing | `tests/memory/test_graph_core.py` `TestFactsKeepTheirSession`; `tests/memory/test_graph_core.py` `TestNodeDedup`, `TestEdgeEnrichment`, `TestAtomicWrite`; `tests/python/test_cli.py` `test_a_named_session_processes_only_that_dump` | pass 2026-12-27 |
| **TST-C** | PRD-C | Queries respect the budget and the minimum score, vector search works without a graph, and code does not take the places of facts. A search in the folder of the checkouts counts as a search in its project, and a project without notes is reported as such. A failed search is not reported as an empty one, a damaged graph is named, and brackets in a note are printed as text | `tests/python/test_memory_answers.py`; `tests/python/test_cli.py` `TestSearchInAProject`; `tests/memory/test_query_quality.py` `test_code_does_not_take_the_places_of_the_facts`; `tests/memory/test_query_quality.py` `test_budget_zero_returns_nothing`, `TestMinScoreFiltering`; `tests/python/test_cli.py` `TestQueryVectorDoesNotNeedAGraph` | pass 2026-12-27 |
| **TST-D** | PRD-D | The due check works, decay runs, imported old sessions are pruned but a resumed one is not, every memory is looked at, a memory that is used again becomes active again, a store that does not answer leaves `MEMORY.md` as it is, and the hook path stays quiet | `tests/python/test_curator.py` `TestDueCheck`, `TestDecayActuallyRuns`, `test_an_imported_old_session_is_pruned`, `test_a_session_resumed_after_a_month_is_kept`, `test_a_store_that_does_not_answer_leaves_the_last_export`; `tests/python/test_cli.py` `test_curate_stays_quiet_on_the_hook_path` | pass 2026-12-27 |
| **TST-E** | PRD-E | Blocks for different projects keep separate markers | `tests/python/test_inject.py` `test_different_project_markers` | pass 2026-12-27 |
| **TST-F** | PRD-F | Staging trips after the limit, a damaged counter is handled, and training respects the limit | `tests/python/test_safety.py` `test_trips_after_limit`, `test_corrupt_state_file`; `tests/python/test_train.py` `test_training_respects_the_circuit_breaker` | pass 2026-12-27 |
| **TST-G** | PRD-G | A summary is written, and a nonsense `--since` is rejected | `tests/python/test_knowledge.py` `test_summarize_session_writes_the_summary`, `test_get_all_sessions_since_rejects_nonsense` | pass 2026-12-27 |
| **TST-H** | PRD-H | Keys are read from the environment only, and a memory can be deleted | No test; deleting a memory is not implemented (QUES-D) | n/a: no test (QUES-D) |
| **TST-I** | PRD-I | `init` refuses to overwrite a populated graph, and Graphify sync imports nodes and edges while keeping existing weights. A scan replaces the code, keeps the facts, reads no untracked file, gives no key away, changes nothing when it fails, and is repeated for the same repository | `tests/memory/test_graph_core.py` `TestScan`; `tests/python/test_cli.py` `test_refuses_to_overwrite_a_populated_graph`; `tests/memory/test_graph_core.py` `TestGraphifySync`, `TestGraphifyEdgeCases` | pass 2026-12-27 |
| **TST-J** | PRD-J | Wrong-history entries keep their continuation lines; they are written in the home folder and read from every folder, and entries a project has committed are still read | `tests/python/test_wrong_history.py` `test_the_continuation_is_kept`, `TestRecordEntry` | pass 2026-12-27 |
| **TST-X** | PRD-F | The two prompts that write a skill draft ask for a Chinese description, and the training run stages a Chinese one (ARD-T) | `tests/python/test_capture.py` `test_a_skill_draft_is_described_in_chinese_under_an_english_name`; `tests/python/test_outcome.py` `test_the_method_of_an_offer_is_asked_for_in_chinese`; `tests/python/test_train.py` `test_staged_skill_is_described_in_chinese` | pass 2026-12-25 |
| **TST-Y** | PRD-K, install-and-uninstall PRD-H | Given `llm.provider` is `off`; then `off` with a cloud model in `llm.fallback` whose key is set; then `llm.fallback`, `llm.base_url` and `llm.auth` name a cloud model: with `off` the model client asks Haiku and never the cloud model, even where there is no `claude` command; the cloud model, its address and its key come from the file | `tests/python/test_settings.py`: `test_llm_provider_off_still_asks_claude`, `test_llm_provider_off_stops_the_fallback_model_too`, `test_the_fallback_model_its_address_and_its_key_come_from_the_file` | 通过 2026-12-25 |
| **TST-Z** | PRD-L, install-and-uninstall PRD-C | Given messages that hold a key, sent through the model client; then a whole session-end memory capture: the text that reaches the model holds no key; the caller's own messages are not changed; the capture sends no secret | `tests/python/test_llm_redaction.py`: `test_the_client_takes_secrets_out_of_what_it_sends`, `test_the_callers_messages_are_not_changed`, `test_session_end_capture_sends_no_secret`; an `@path` and a leading `/`: `test_llm.py` `test_no_file_named_in_a_text_is_read_and_no_command_in_it_is_run` | 通过 2026-12-28 |
| **TST-AM** | PRD-AB | A job is tried three times, then dropped | `test_cloud_switch.py` `test_tst_g_a_job_is_retried_on_three_days_without_an_answer_then_dropped_with_one_line` | pass 2026-12-27 |
| **TST-AN** | PRD-Z | The transcript of a script's session, including one in a temporary folder, is captured and summarised; walter-worker's own calls of `claude` are not, and no model is asked for them | `tests/python/test_cli.py` `test_a_session_of_a_script_or_in_a_temporary_folder_teaches_too`; `tests/python/test_outcome.py` `test_a_session_a_script_ran_in_a_temporary_folder_gets_its_summary`; `tests/python/test_cloud_switch.py` `test_walter_workers_own_calls_of_claude_are_no_sessions` | pass 2026-12-26 |
| **TST-AO** | PRD-AD | Without the model: start and stop hooks return at once, one download runs, and the work put off is done later; a failed or incomplete download is made again; without the memory extra nothing is downloaded | `tests/python/test_search_model.py`, with a stand-in for the download. By hand, with a temporary home folder: the real download, one killed in the middle, a lost model file, two at once, and no network | pass 2026-12-26 |
| **TST-AP** | PRD-AE | Good notes stay after an empty answer, which is reported; eight long messages are sent with the whole instruction | TST-AE and TST-AI of the part on the knowledge commands | pass 2026-12-26 |
| **TST-AQ** | PRD-N, PRD-O, PRD-P | Eight hours ahead of UTC, a session from 01:00 is in the window of `today` and not in that of `yesterday`; a session with notes is skipped unless `--all` is given; the same card twice counts one and has one link row | TST-AC and TST-AG of the part on the knowledge commands; `tests/python/test_cli.py` `test_analyze_skips_sessions_that_have_notes`, `test_analyze_has_nothing_to_do_when_all_have_notes`; `tests/python/test_knowledge.py` `test_a_session_with_only_an_outcome_has_no_notes` | pass 2026-12-26 |
| **TST-AR** | PRD-A | An unreadable transcript, a provider that fails and an answer that is not JSON each leave one audit line with the kind of failure and no text of the session; a run that hangs ends at the limit; a machine that is not set up leaves no line | `tests/python/test_capture_failures.py` | pass 2026-12-26 |
| **TST-AS** | PRD-AF | A copy, another lesson on the topic, the same session twice, a search that fails | `tests/python/test_capture.py` `TestDuplicateCheck` | pass 2026-12-26 |
| **TST-AT** | PRD-AG | An answer cut off after, and before, a whole lesson | `tests/python/test_capture.py` `TestACutOffReplyKeepsItsCompleteLessons` | pass 2026-12-26 |
| **TST-AU** | PRD-AH | What is picked, and the switch | `tests/python/test_inject.py` `TestNotesForAFeature`, `TestFeatureNotesCommand`; `tests/hooks/on-session-start.bats` "gives the session the notes picked for its feature, five at most" and the cases on "picked notes" | pass 2026-12-26 |
| **TST-AV** | PRD-AI | No use is counted | `test_mem0_client.py` `test_does_not_update_entries`; `test_capture.py` `test_the_check_does_not_count_as_a_use`; `test_inject.py` `test_searches_only_the_features_projects_and_does_not_count_as_a_use`; `test_dashboard_v2.py` `test_browse_filters_and_never_searches` | pass 2026-12-26 |
| **TST-AW** | none (DSGN-C) | `memory metrics` prints the score of the dashboard, 0 without data, and no rate | `tests/python/test_metrics.py`; `test_cli.py` `TestMemoryMetricsCommand` | pass 2026-12-26 |
| **TST-AX** | PRD-A | The store is in use: an opening waits, then says so; another fault is said at once; a capture is queued, also when the store was taken while the model answered, and no attempt is counted; training does not hold the store while the model works | `tests/python/test_store_busy.py`; `tests/python/test_capture_failures.py` `test_a_store_held_open_elsewhere`, `test_a_store_taken_while_the_model_answered` | pass 2026-12-27 |
| **TST-AY** | PRD-B, PRD-C | A damaged `graph.json`: each command and both endpoints of the dashboard name the file and the way out; `init --force` keeps a backup and repairs it, with Graphify's output and without; a graph that can be read is never replaced by an empty one | `tests/python/test_damaged_graph.py` | pass 2026-12-27 |
| **TST-AZ** | PRD-AJ | A note found by its name, its text and in Chinese; by the singular and the plural of a word, by its forms in -ed and -ing; but not by another word that looks alike (`new` and `news`, `quit` and `quite`); nothing for a question that fits none; `--project`, `--days`, the local date, the name of a project outside `~/project/`, each folder of the disk listed at most once for it, as many notes as asked for, a moved folder, a damaged file (a date that does not exist, very deep nesting, half a character), no folder; both commands and the MCP server show it, also when the store fails; without the store, `memory search` ends with exit status 0 after a match and 1 without one; Claude's files stay as they were | `tests/python/test_claude_memory.py` | pass 2026-12-28 |
| **TST-BA** | PRD-A, PRD-AB | `llm.timeout`: a model that is slower gives no answer, one within the time does; the summary and the handoff wait as long; capture has time for three tries; a time that cannot be is refused. Training: a session the model gives no answer for is queued once and done later from the database; one that waits is passed over; one that never works is dropped on the third day; with capture off, or a cloud model allowed, none is queued and the run says why; after three in a row without an answer the run stops. A run of the queue starts no job after its time; a request of the dashboard waits five minutes at most | `tests/python/test_llm_timeout.py`; `tests/python/test_settings.py` `test_a_time_for_the_model_that_cannot_be_is_refused`, `test_the_time_for_the_model_is_kept` | pass 2026-12-28 |

TST-AA to TST-AL are in the part [the knowledge commands](memory-platform-test-plan-session-knowledge.md).

The open questions are in the [design](../design/memory-platform-design.md#open-questions).

## Test Execution Order

Run `tests/memory/test_graph_core.py` and `tests/python/test_mem0_client.py` first, because the stores underlie everything else. Then capture, curator, injection, safety, and knowledge tests, then the memory classes in `test_cli.py`.

## Expected Pass Threshold

Every mocked test named in a case must pass; the threshold is 100%. A skipped test counts as not run: it neither passes nor fails a case, and it never counts toward the 100%. So a run without a key verifies nothing about the key-gated tests. A run with a key and a configured mem0 should also pass them, but no case depends on that. TST-H has no test, so PRD-H is not verified.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A, TST-AR, TST-AX, TST-BA |
| PRD-B | TST-B, TST-AY |
| PRD-C | TST-C, TST-AY |
| PRD-D | TST-D |
| PRD-E | TST-E |
| PRD-F | TST-F, TST-X |
| PRD-G | TST-G |
| PRD-H | TST-H |
| PRD-I | TST-I |
| PRD-J | TST-J |
| PRD-K | TST-Y |
| PRD-L | TST-Z |
| PRD-M to PRD-S | TST-AA to TST-AL, in the [part](memory-platform-test-plan-session-knowledge.md#traceability) |
| PRD-V | TST-B |
| PRD-W | TST-C |
| PRD-X | TST-A, TST-C |
| PRD-Y | TST-C |
| PRD-Z | TST-AN |
| PRD-AA | TST-AD |
| PRD-AB | TST-AM, TST-BA |
| PRD-AC | TST-X |
| PRD-AD | TST-AO |
| PRD-AE | TST-AP |
| PRD-AF | TST-AS |
| PRD-AG | TST-AT |
| PRD-AH | TST-AU |
| PRD-AI | TST-AV |
| PRD-AJ | TST-AZ |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten with one case per requirement, mapped to tests, untested behavior listed (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: only mocked tests cited, key-gated tests and skips explained, `test_min_score_filters_quality` replaced by `TestMinScoreFiltering`, Graphify sync tests added to TST-I, new gaps listed (ARD-D, ARD-F) |
| 0.4 | 2026-11-24 | PR #22 merged: TST-A cites the SessionEnd hook tests; QUES-I left the untested list (ARD-H); commit `634adf1` |
| 0.5 | 2026-12-14 | TST-A: sessions of scripts and trials |
| 0.6 | 2026-12-14 | TST-B covers the facts of DSGN-B |
| 0.7 | 2026-12-14 | TST-C and TST-I: own starting points, the scan |
| 0.8 | 2026-12-14 | TST-C: the project of a search |
| 0.9 | 2026-12-25 | TST-H: keys are read from the environment only, not from `~/.coworker/.env` |
| 0.10 | 2026-12-25 | TST-X added: skill drafts are described in Chinese; a Result column |
| 0.11 | 2026-12-25 | TST-Y and TST-Z moved here from install-and-uninstall (TST-AA, TST-AB) |
| 0.12 | 2026-12-25 | The part on the knowledge commands added, TST-AA to TST-AL |
| 0.13 | 2026-12-26 | Traceability of PRD-V to PRD-AC; TST-AM added |
| 0.14 | 2026-12-26 | TST-C: failures, a damaged graph and brackets |
| 0.15 | 2026-12-26 | TST-AN to TST-AP added; TST-A without the case PRD-Z turned around |
| 0.16 | 2026-12-26 | New cases for the faults of the review of 2026-12-25 |
| 0.17 | 2026-12-26 | TST-AN to TST-AP pass (IMPL-X) |
| 0.18 | 2026-12-26 | TST-AQ and TST-AR pass (IMPL-Y, IMPL-Z) |
| 0.19 | 2026-12-26 | TST-AS to TST-AV added (PRD-AF to PRD-AI) |
| 0.20 | 2026-12-26 | TST-AW added (QUES-AC) |
| 0.21 | 2026-12-26 | TST-Y without the polish loop, which is gone (walter-worker IMPL-I) |
| 0.22 | 2026-12-27 | TST-D: more than 1,000 memories, one used again, a failed listing, a resumed session |
| 0.23 | 2026-12-27 | TST-AM: the test has a new name; an outage counts once a day (install-and-uninstall ARD-AK) |
| 0.23.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.23.2 | 2026-12-27 | TST-A to TST-J have a Result, from a run on this day; TST-A cites the test that replaced a deleted one, and a hook test by its present name; the introduction follows the present test markers; QUES-K and QUES-L left the list of untested behavior, because TST-AR covers them; Traceability names TST-AR for PRD-A |
| 0.24.0 | 2026-12-27 | TST-J covers the place of the wrong-history entries (ARD-X) |
| 0.25.0 | 2026-12-27 | TST-AX and TST-AY added: a store in use, a damaged graph |
| 0.26.0 | 2026-12-28 | TST-AZ added: Claude Code's own memory |
| 0.26.1 | 2026-12-28 | TST-AZ: singular and plural |
| 0.26.2 | 2026-12-28 | TST-AZ: `memory search` without the store |
| 0.27.0 | 2026-12-28 | TST-AZ: the date, the name of the project, the number of notes |
| 0.27.1 | 2026-12-28 | TST-AZ: forms in -ed and -ing, words that look alike |
| 0.27.2 | 2026-12-28 | TST-AZ: more damaged files |
| 0.27.3 | 2026-12-28 | TST-AZ: the disk is listed once, two folders with the same dashes, a home folder |
| 0.28.0 | 2026-12-28 | TST-BA added: `llm.timeout`, and training that queues |
| 0.29.0 | 2026-12-28 | TST-BA: training stops when the model is away; the time of a queue run and of a dashboard request |
| 0.30.0 | 2026-12-28 | TST-Z: a file or a command that a text names |
