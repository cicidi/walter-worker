---
feature: session-knowledge
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Session Knowledge — Test Plan

Each case names the requirement from the [PRD](../prd/session-knowledge-prd.md) it covers and the pytest test that implements it at commit `aee499f`. The tests were read, not run, for this document. Every test replaces the language model with a stand-in. The tests of the module use a database held in memory, and the tests of the commands replace the summarizing step, so no test sends a request or touches the real database. Tests named without a file are in `tests/python/test_knowledge.py`.

## Test Cases

| ID | Covers | Case | Pytest test |
|---|---|---|---|
| **TST-A** | PRD-A | Summarizing a recorded session stores its summary; an unknown id returns "no such session" before the model is asked | `test_summarize_session_writes_the_summary`, `test_summarize_session_unknown_id_returns_none`, `test_get_session_data_found`, `test_get_session_data_not_found` |
| **TST-B** | PRD-A | `knowledge summarize` prints the session it summarized and exits 0 | `test_cli.py` `test_summarize_reports_the_session` |
| **TST-C** | PRD-B | `knowledge analyze` goes on after one session fails and reports two of three; an empty window says so and exits 0 | `test_cli.py` `test_analyze_keeps_going_after_one_bad_session`, `test_analyze_says_so_when_nothing_matches` |
| **TST-D** | PRD-B | `yesterday`, `all`, and an ISO date each select the right sessions | `test_get_all_sessions_since_yesterday`, `test_get_all_sessions_since_all`, `test_get_all_sessions_since_honours_an_iso_date` |
| **TST-E** | PRD-B | A session created in the first hours of the local day is selected by `--since today`; `analyze` leaves an already summarized session alone | No test yet; by inference from the code, the first fails in a time zone ahead of UTC, and the second fails today (QUES-F, QUES-G) |
| **TST-F** | PRD-C | A summary is stored in the session's row, and a second write leaves one row with the new values | `test_write_summary`, `test_write_summary_upsert` |
| **TST-G** | PRD-C | A stored summary carries all eight fields PRD-C names | No test yet; fails today, because five of them are never written (QUES-A) |
| **TST-H** | PRD-C | A reply that is not JSON does not raise; a reply that is not JSON leaves an earlier good summary in place | `test_summarize_session_survives_a_non_json_reply` for the first half; no test for the second half, which fails today (QUES-D) |
| **TST-I** | PRD-D | A card is stored with its fields; an empty list stores nothing; a card with the same title as a stored card of the session is skipped; near titles of the same type count as duplicates | `test_write_knowledge_basic`, `test_write_knowledge_empty_list`, `test_write_knowledge_skips_duplicate`, `test_is_duplicate_exact_title_match`, `test_is_duplicate_close_title_same_type` |
| **TST-J** | PRD-D | A reply that contains cards stores the valid ones for the session | `test_summarize_session_writes_knowledge_cards` |
| **TST-K** | PRD-D | A card is stored only for a pattern seen in two or more sessions, and is linked to those sessions | No test yet; not implemented (QUES-B, QUES-C) |
| **TST-L** | PRD-E | The prompt carries the messages and the tool calls and is never longer than the total bound | `test_build_summary_prompt_carries_the_transcript`, `test_build_summary_prompt_is_bounded`, `test_build_summary_prompt`, `test_build_summary_prompt_minimal` |
| **TST-M** | PRD-E | A prompt for a session longer than the total bound still ends with the task instruction | No test yet; expected to fail today (QUES-E) |
| **TST-N** | PRD-E | The duplicate question is not sent without a key, reads YES and NO, and treats a failure as "not a duplicate" | `test_ask_llm_no_api_key`, `test_ask_llm_yes_response`, `test_ask_llm_no_response`, `test_ask_llm_exception_returns_false`, `test_is_duplicate_llm_fallback_yes`, `test_is_duplicate_llm_fallback_no` |
| **TST-O** | PRD-E | With neither key set, `knowledge summarize` names the missing keys, exits 1, and sends nothing; the summary request goes to DeepSeek first and to Gemini only after a failure | No test in this feature; the shared client's own tests are listed in the memory platform's test plan |
| **TST-P** | PRD-F | No hook and no installer step runs a `coworker knowledge` command | No test yet; checked by reading `src/`, `setup/`, and `.opencode/` at `aee499f` |
| **TST-Q** | PRD-G | An unknown session id and an unrecognized `--since` value each exit non-zero and name the value | `test_cli.py` `test_summarize_unknown_session_fails_loudly`, `test_analyze_rejects_an_unrecognised_since`; `test_get_all_sessions_since_rejects_nonsense` |
| **TST-R** | PRD-G | A batch in which every session fails exits 1 and lists each skipped session | No test yet |

Not covered today: the window near midnight and re-summarizing (TST-E), the missing summary fields (TST-G), the replaced good summary (TST-H, second half), cross-session cards (TST-K), the cut instruction (TST-M), the no-key path and provider order at the command level (TST-O), the absence of a hook caller (TST-P), and the all-failed batch (TST-R). Also untested: the printed card count (QUES-J) and the command's behavior when the `openai` package is missing (QUES-K). The open questions are in the [design](../design/session-knowledge-design.md#open-questions).

## Test Execution Order

Run `tests/python/test_knowledge.py` first, because it covers reading, prompt building, and storing, which the commands depend on. Then run the class `TestKnowledgeCommands` in `tests/python/test_cli.py`. Neither needs a network or an API key.

## Expected Pass Threshold

Every case with a test must pass; the threshold is 100%. TST-E, TST-G, TST-K, TST-M, TST-O, TST-P, and TST-R have no test, and the second half of TST-H has none, so the parts of PRD-B, PRD-C, PRD-D, PRD-E, PRD-F, and PRD-G they name are not verified by automation. TST-G, TST-K, and the second half of TST-H would fail today if written as stated; TST-M is expected to fail.

## Traceability

| Requirement | Test cases |
|---|---|
| PRD-A | TST-A, TST-B |
| PRD-B | TST-C, TST-D, TST-E |
| PRD-C | TST-F, TST-G, TST-H |
| PRD-D | TST-I, TST-J, TST-K |
| PRD-E | TST-L, TST-M, TST-N, TST-O |
| PRD-F | TST-P |
| PRD-G | TST-Q, TST-R |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created with two or more cases per requirement where behavior exists, mapped to the pytest tests at `aee499f`; untested behavior listed (ARD-D) |
