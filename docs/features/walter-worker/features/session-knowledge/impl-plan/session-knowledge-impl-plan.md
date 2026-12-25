---
feature: session-knowledge
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-12
---

# Session Knowledge — Implementation Plan

This plan was written after the code shipped. Each task records a unit of work that exists at commit `aee499f`, what it depends on, what it blocks, and the test that proves it. Behavior is defined in the [design](../design/session-knowledge-design.md). The same work appears as one task, named for the knowledge commands, in the memory platform's plan; this plan splits that task into its parts.

## Global Constraints

The commands run only on request and never from a hook. They read and write only the analytics database, whose location the environment variable `COWORKER_ANALYTICS_DB` can change. Session content is sent only in the two requests the design's clause DSGN-E describes, and provider keys are read only from the process environment. No test may send a request: every test replaces the language model with a stand-in and uses a database that is not the user's. The code at `aee499f` does not meet every requirement; the exceptions are open questions in the [design](../design/session-knowledge-design.md#open-questions).

## Acceptance Criteria

One open question is blocking: QUES-E, a long session is sent without its instruction. The feature is done when the tasks below are done, the pytest tests in their Verify lines pass, QUES-E is fixed or explicitly accepted by the owner, and each remaining open question is fixed or accepted.

## Execution order

IMPL-A first, because the prompt needs the session's rows. IMPL-B depends on IMPL-A. IMPL-C and IMPL-D depend on nothing and can proceed in parallel with the first two. IMPL-E joins IMPL-B, IMPL-C, and IMPL-D into one summarizing step. IMPL-F selects the sessions of a window and depends on nothing. IMPL-G, the two commands, comes last and depends on IMPL-E and IMPL-F.

## IMPL-A — Read one session

Read a session's row, its messages in order, and its tool calls from the analytics database, and report an unknown id as "no such session" (DSGN-B). Depends on: nothing. Blocks: IMPL-B.

Verify: `tests/python/test_knowledge.py` `test_get_session_data_found` and `test_get_session_data_not_found` pass.

## IMPL-B — Build the bounded prompt

Build the prompt from the header, the transcript, and the task, with the per-message, per-call, and total bounds (DSGN-E). Depends on: IMPL-A. Blocks: IMPL-E.

Verify: `tests/python/test_knowledge.py` `test_build_summary_prompt_carries_the_transcript` and `test_build_summary_prompt_is_bounded` pass.

## IMPL-C — Store the summary row

Write one row per session into `session_summaries`, replacing an existing row (DSGN-D). Depends on: nothing. Blocks: IMPL-E.

Verify: `tests/python/test_knowledge.py` `test_write_summary` and `test_write_summary_upsert` pass.

## IMPL-D — Store knowledge cards without duplicates

Insert cards into `knowledge`, skipping a card that the three-stage check finds among the session's stored cards (DSGN-D). Depends on: nothing. Blocks: IMPL-E.

Verify: `tests/python/test_knowledge.py` `test_write_knowledge_basic`, `test_write_knowledge_skips_duplicate`, `test_is_duplicate_exact_title_match`, `test_is_duplicate_close_title_same_type`, and `test_ask_llm_exception_returns_false` pass.

## IMPL-E — Summarize one session

Send the prompt through the shared client, read the reply tolerantly, and store the summary and the valid cards (DSGN-B). Depends on: IMPL-B, IMPL-C, and IMPL-D. Blocks: IMPL-G.

Verify: `tests/python/test_knowledge.py` `test_summarize_session_writes_the_summary`, `test_summarize_session_unknown_id_returns_none`, `test_summarize_session_survives_a_non_json_reply`, and `test_summarize_session_writes_knowledge_cards` pass.

## IMPL-F — Select the sessions of a window

Turn a `--since` value into a lower bound and list the sessions on or after it, refusing a value it does not recognize (DSGN-C). Depends on: nothing. Blocks: IMPL-G.

Verify: `tests/python/test_knowledge.py` `test_get_all_sessions_since_yesterday`, `test_get_all_sessions_since_all`, `test_get_all_sessions_since_honours_an_iso_date`, and `test_get_all_sessions_since_rejects_nonsense` pass.

## IMPL-G — The two commands

Register `coworker knowledge summarize` and `coworker knowledge analyze`, with their output lines and exit statuses (DSGN-B, DSGN-C). Depends on: IMPL-E and IMPL-F. Blocks: nothing.

Verify: `tests/python/test_cli.py` `test_summarize_reports_the_session`, `test_summarize_unknown_session_fails_loudly`, `test_analyze_rejects_an_unrecognised_since`, `test_analyze_says_so_when_nothing_matches`, and `test_analyze_keeps_going_after_one_bad_session` pass.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-12 | Created as a record of shipped work at `aee499f`, with Verify lines (ARD-D) |
