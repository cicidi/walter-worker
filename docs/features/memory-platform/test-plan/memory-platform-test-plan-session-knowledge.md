---
feature: memory-platform
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Memory Platform — Test Plan: the knowledge commands

This is a part of the [test plan](memory-platform-test-plan.md). It tests the [PRD part on the knowledge commands](../prd/memory-platform-prd-session-knowledge.md). Identifiers continue from the entry file, which ends at TST-Z.

The automated tests ran on 2026-12-25 at `07fe388`, without the tests marked `real`. The cases by hand ran the same day with a temporary home folder, a temporary database and a stand-in for the model, so nothing was sent. Tests named without a file are in `tests/python/test_knowledge.py`; those with "CLI" are in the class `TestKnowledgeCommands` of `tests/python/test_cli.py`. A result of "fail" is a known gap, with its open question.

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-AA** | PRD-M | A recorded session gets its notes, and the command names it and exits 0; an unknown id is recognized before the model is asked | `test_summarize_session_writes_the_summary`, `test_summarize_session_unknown_id_returns_none`, `test_get_session_data_found`, `test_get_session_data_not_found`; CLI `test_summarize_reports_the_session` | pass 2026-12-25 |
| **TST-AB** | PRD-N | A batch goes on after one session fails and reports two of three; an empty window says so; `yesterday`, `all` and an ISO date select the right sessions | CLI `test_analyze_keeps_going_after_one_bad_session`, `test_analyze_says_so_when_nothing_matches`; `test_a_window_is_the_days_of_this_machines_clock`, `test_get_all_sessions_since_all`, `test_get_all_sessions_since_honours_an_iso_date` | pass 2026-12-25 |
| **TST-AC** | PRD-N | With the clock eight hours ahead of UTC, a session from 01:00 local time is in the window of `--since today` | `test_a_window_is_the_days_of_this_machines_clock`, in three time zones | pass 2026-12-26 |
| **TST-AD** | PRD-O | Notes are stored in the session's row; a second write replaces them; the outcome summary in the same row stays | `test_write_summary`, `test_write_summary_upsert`; `tests/python/test_outcome.py` `test_the_outcome_and_the_older_summary_live_in_one_row` | pass 2026-12-25 |
| **TST-AE** | PRD-O | Given a session with good notes, an answer that is not JSON leaves them as they are | `test_an_answer_without_notes_leaves_the_stored_ones_and_is_a_failure`, `test_a_batch_reports_the_bad_answer_and_goes_on`, `test_an_answer_with_cards_alone_is_kept` | pass 2026-12-26 |
| **TST-AF** | PRD-P | A card is stored with its fields. One without a title or type is left out. Cards that share a word key follow the title and model checks in DSGN-N. Distinct short cards from the same Codex session are stored, including acronyms and Chinese text with shared summary words. Exact repeats are skipped. | `test_write_knowledge_basic`, `test_write_knowledge_empty_list`, `test_write_knowledge_skips_duplicate`, `test_summarize_session_writes_knowledge_cards`, `test_is_duplicate_exact_title_match`, `test_is_duplicate_close_title_same_type`, `test_is_duplicate_llm_fallback_yes`, `test_is_duplicate_llm_fallback_no`, `test_ask_llm_exception_returns_false`, `test_codex_knowledge_keeps_distinct_short_cards`; the card without a title or type by hand | short-card regression passed 2027-01-02. Earlier cases passed 2026-12-25. |
| **TST-AG** | PRD-O, PRD-P | The notes hold the four fields; a card has one link to its session, and a card that is there already is neither stored again nor counted | `test_write_summary`, `test_write_knowledge_skips_duplicate`, `test_summarize_counts_only_the_cards_it_stored` | pass 2026-12-26 |
| **TST-AH** | PRD-Q | The prompt holds the messages and the tool calls, and is never longer than 12,000 characters | `test_build_summary_prompt_carries_the_transcript`, `test_build_summary_prompt_is_bounded` | pass 2026-12-25 |
| **TST-AI** | PRD-Q | The prompt of a session with eight messages of 5,000 characters still holds the instruction | `test_a_long_session_is_sent_with_its_whole_instruction` | pass 2026-12-26 |
| **TST-AJ** | PRD-Q, PRD-S | With no `claude` command and no cloud model allowed, both commands say that the model is not available, exit 1 and send nothing | by hand | pass 2026-12-25 |
| **TST-AK** | PRD-R | No hook, setup script or service runs a `ww knowledge` command | by hand: search `src/`, `hooks/`, `setup/`, `scripts/` and `.opencode/` | pass 2026-12-25 |
| **TST-AL** | PRD-S | An unknown id and a `--since` value that is not understood exit non-zero and name the value; a batch in which every session fails exits 1 and lists them | CLI `test_summarize_unknown_session_fails_loudly`, `test_analyze_rejects_an_unrecognised_since`; `test_get_all_sessions_since_rejects_nonsense`; the batch by hand | pass 2026-12-25 |

TST-AF also checks that cards from the same Codex session retain distinct counts and measurements, including zero, reordered values, separately written units on single values and ranges, symbolic and slash-separated units, and values beyond the word limit. Repeating either card stores no new row. A sentence-ending period after a number does not create a second card, as checked by `test_codex_knowledge_deduplicates_numeric_summary_punctuation`. The test is `test_codex_knowledge_keeps_distinct_numeric_facts`.

`test_codex_knowledge_keeps_case_sensitive_measurement_units` checks that unit case distinguishes cards from the same Codex session, with attached and separate units, comparison and assignment prefixes, compound units, ranges and scientific notation. Repeated measurements and an exponent-marker case change add no rows. `test_codex_knowledge_deduplicates_count_word_case` checks that changing the case of an ordinary word after a count adds no row.

That secrets are taken out of these requests is tested for every caller of the model client by TST-Z.

## Test Execution Order

Run `tests/python/test_knowledge.py` first, because the commands build on that module, then `TestKnowledgeCommands` and the cases by hand. None needs a network or a key.

## Expected Pass Threshold

Every automated case must pass. No case is open.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-M | TST-AA |
| PRD-N | TST-AB, TST-AC |
| PRD-O | TST-AD, TST-AE, TST-AG |
| PRD-P | TST-AF, TST-AG |
| PRD-Q | TST-AH, TST-AI, TST-AJ |
| PRD-R | TST-AK |
| PRD-S | TST-AJ, TST-AL |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created from the backfilled session-knowledge test plan (TST-A to TST-R there); four gaps that were read from the code are now tried by hand |
| 0.2 | 2026-12-26 | TST-AE and TST-AI pass, each with an automated test (IMPL-X) |
| 0.3 | 2026-12-26 | TST-AC and TST-AG pass (IMPL-Y) |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.2 | 2027-01-02 | TST-AF covers distinct and repeated short cards, including summaries that share a word ([#494](https://github.com/cicidi/walter-worker/issues/494)). |
| 0.3.3 | 2027-01-02 | TST-AF checks distinct numeric facts and repeated cards with numeric punctuation. ([#525](https://github.com/cicidi/walter-worker/issues/525)) |
| 0.3.4 | 2027-01-02 | TST-AF checks distinct symbolic and slash-separated units and repeated cards. ([#543](https://github.com/cicidi/walter-worker/issues/543)) |
| 0.3.5 | 2027-01-02 | TST-AF checks case-sensitive units and repeated measurements. ([#551](https://github.com/cicidi/walter-worker/issues/551)) |
