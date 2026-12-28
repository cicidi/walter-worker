---
feature: memory-platform
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Memory Platform — Implementation Plan

This plan was written after the code shipped. Each task records a unit of work that exists at commit `634adf1`, what it depends on, what it blocks, and the test that proves it. Behavior is defined in the [design](../design/memory-platform-design.md).

## Global Constraints

No memory step may stop a session: capture without a key returns quietly, and the curator on the hook path always exits 0. Capture and then merge run once per session, detached from a SessionEnd hook (design DSGN-A, ARD-H). Graph writes are atomic. Skill promotion needs human approval.

## Acceptance Criteria

The feature is not done while the blocking open questions are open. They are QUES-A (what happens to a bad dump) and QUES-J (the edges of folded nodes). Both are built (IMPL-I) and wait for the owner to confirm the choice. Beyond that, it is done when the tasks below are done, their Verify lines pass, and every other open question is fixed or explicitly accepted by the owner.

## Execution order

IMPL-A and IMPL-B come first, because capture, merge, and queries build on the stores. IMPL-F depends on IMPL-A and comes next, because capture stages skills through its circuit breaker. IMPL-C depends on IMPL-A, IMPL-B, and IMPL-F. IMPL-D depends on IMPL-A and IMPL-B. IMPL-E depends on IMPL-A. IMPL-H depends on IMPL-B. IMPL-G depends on IMPL-A for its model client and reads the [analytics listener](../../analytics-listener/impl-plan/analytics-listener-impl-plan.md)'s database.

## IMPL-A — Vector store and model client

mem0 over local Qdrant with local embeddings, and the language-model client: first DeepSeek, then Gemini (ARD-B), and since 2026-12-16 Claude Haiku, with a cloud model only as an allowed fallback (ARD-J). Depends on: nothing. Blocks: IMPL-C, IMPL-D, IMPL-E, IMPL-F, and IMPL-G.

Verify: these tests, which need no key, pass: `tests/python/test_llm.py` `TestLLMClientInit`, `TestLLMClientFallback`, and `TestLLMClientBuildProviderList`. The other tests in both files call DeepSeek and are skipped without `DEEPSEEK_API_KEY`.

## IMPL-B — Graph core

The graph schema, atomic storage, node folding, edge weights, and decay (DSGN-B, DSGN-C). Depends on: nothing. Blocks: IMPL-C, IMPL-D, and IMPL-H.

Verify: `tests/memory/test_graph_core.py` passes, including `TestPassiveDecay`, `TestNodeDedup`, `TestAtomicWrite`, and `TestSchemaVersion`.

## IMPL-C — Capture and merge

The capture hook and the `close` merge (DSGN-A, DSGN-B). Depends on: IMPL-A, IMPL-B, and IMPL-F. Blocks: nothing.

Verify: `tests/python/test_capture.py` `TestSkillThresholdIsConfigurable`, `TestMemoriesAreTaggedWithTheRealProject`, and `TestSessionEndHasRoomForItsOwnResponse` pass; `TestProcessTurnReal` calls DeepSeek and is skipped without a key. `tests/python/test_capture_failures.py` `test_a_machine_that_is_not_set_up_leaves_no_line` passes. `tests/python/test_cli.py` `test_empty_stdin_is_an_error_not_a_silent_pass`, and `test_a_named_session_processes_only_that_dump` pass. `tests/hooks/on-session-end.bats` "imports the chat, then runs capture with the payload, then close" and "returns before the summary finishes" pass.

## IMPL-D — Queries

`memory query` and `memory search` (DSGN-C). Depends on: IMPL-B and, for the vector side, IMPL-A. Blocks: nothing.

Verify: `tests/memory/test_query_quality.py` `test_budget_zero_returns_nothing` and `TestMinScoreFiltering` pass, with mem0 replaced. `test_min_score_filters_quality` is not part of this line: it is in `tests/memory/test_memory_integration.py`, is marked `integration`, uses the real mem0 store, and is skipped when mem0 is not configured.

## IMPL-E — Curator

The weekly curator and its steps (DSGN-D). Depends on: IMPL-A. Blocks: nothing.

Verify: `tests/python/test_curator.py` passes, including `TestDueCheck` and `test_an_imported_old_session_is_pruned`, and `tests/python/test_cli.py` `test_curate_stays_quiet_on_the_hook_path` passes.

## IMPL-F — Snapshot, staging limit, and wrong-history

`memory refresh`, the circuit breaker, and the wrong-history commands (DSGN-E, DSGN-F, DSGN-I). Depends on: IMPL-A. Blocks: IMPL-C, because capture stages skills through the circuit breaker.

Verify: `tests/python/test_inject.py` `test_different_project_markers`, `tests/python/test_safety.py` `test_trips_after_limit` and `test_corrupt_state_file`, and `tests/python/test_wrong_history.py` pass.

## IMPL-G — Knowledge commands

`knowledge summarize` and `knowledge analyze` (DSGN-G). Depends on: IMPL-A for the model client and on the analytics database. Blocks: nothing.

Verify: `tests/python/test_knowledge.py` `test_summarize_session_writes_the_summary` and `test_get_all_sessions_since_rejects_nonsense` pass.

IMPL-T to IMPL-W, the pieces of this task, are in [part 02, the knowledge commands](memory-platform-impl-plan-02-session-knowledge.md).

## IMPL-H — Graph from Graphify

`memory init` and `memory sync`, which build or extend the graph from Graphify's output (DSGN-I, PRD-I). Depends on: IMPL-B. Blocks: nothing.

Verify: TST-I passes. That is `tests/python/test_cli.py` `test_refuses_to_overwrite_a_populated_graph`, and `tests/memory/test_graph_core.py` `TestGraphifySync` and `TestGraphifyEdgeCases`.

## IMPL-I — Facts keep their session

The merge puts facts under the real session, keeps the edges of folded nodes, refreshes repeated edges, sets bad dumps aside, and holds a lock (DSGN-B). Depends on: IMPL-C. Blocks: nothing.

Verify: `tests/memory/test_graph_core.py` `TestFactsKeepTheirSession` passes. Status: done 2026-12-14.

## IMPL-J — The weekly scan of the code

`memory sync --scan`, its weekly repeat in the curator, and separate starting points for facts and code (DSGN-C, DSGN-D, DSGN-I, ARD-I). Depends on: IMPL-D, IMPL-H. Blocks: nothing.

Verify: `tests/memory/test_graph_core.py` `TestScan` and `tests/memory/test_query_quality.py` `test_code_does_not_take_the_places_of_the_facts` pass. Status: done 2026-12-14.

## IMPL-R — Skill drafts described in Chinese

**Status:** done 2026-12-25 (PR #147)

The two prompts that write a skill draft ask for a Chinese description, and the training run stages a Chinese sentence (DSGN-F, ARD-T). Depends on: nothing. Blocks: nothing.

Verify: `tests/python/test_capture.py` `test_a_skill_draft_is_described_in_chinese_under_an_english_name`, `tests/python/test_outcome.py` `test_the_method_of_an_offer_is_asked_for_in_chinese` and `tests/python/test_train.py` `test_staged_skill_is_described_in_chinese` pass.

## IMPL-S The model switch and the redaction

**状态：** 已完成 2026-12-25（walter-worker PR #144，提交 `64f4ae8`、`3d80853` 和 `15ae1cd`；后续修正提交 `aa83cd1` 和 `772b102`）

`LLMClient.chat` in `src/coworker/memory/llm.py` is the model client: the one place through which the memory, summary, handoff and knowledge code ask a model. Two commands do not use it, so the redaction does not reach them: the auto-worker and `ww memory validate` start a whole Claude Code agent with `claude -p` (QUES-S in the design). Before any model is asked, the model client now passes every message, except the system message that holds the caller's own instructions, through `coworker.redact`, which takes out known forms of keys and passwords. It leaves the caller's own list unchanged. With `llm.provider` set to `off` it asks Haiku and never the cloud model of `llm.fallback`. Between PR #144 and commit `772b102` it did not ask Haiku either, which was not what the owner meant. `llm.fallback`, `llm.base_url` and `llm.auth` name the cloud model that may stand in, and are read before the `cloud_llm` option. `scripts/polish-loop-driver.sh`, a helper script that sent a repository to a cloud model through opencode, asked the settings file before the option too (core-cli DSGN-K, install-and-uninstall DSGN-D). It was deleted on 2026-12-26 (commit `ebf98e0e`).

**依赖：** 无（本计划内）；它读取的设置模块由 core-cli 的实施计划第 02 部分完成
**挡住：** 无
**完成标准：** TST-Y and TST-Z pass, and TST-E to TST-H of install-and-uninstall still pass.

## IMPL-X — Sessions of scripts, the model in the background, and notes that stay

PRD-Z, PRD-AD and PRD-AE.

Depends on: nothing. Blocks: IMPL-Z.

Files: `src/coworker/memory/`, `src/coworker/analytics/knowledge.py`, `outcome.py`, `hooks/on-session-start.sh`, `src/coworker/llm_queue.py`

Verify: TST-AN to TST-AP pass.

Status: done 2026-12-26 (PR #193)

## IMPL-Z — A failed capture says why

QUES-K, QUES-L and QUES-O: the audit log names the kind of failure without any session text, and a run ends after ten minutes.

Depends on: IMPL-X. Blocks: nothing.

Files: `src/coworker/memory/cli_memory.py`, `capture.py`, `llm.py`, `src/coworker/llm_queue.py`

Verify: TST-AR passes.

Status: done 2026-12-26 (PR #196)

## IMPL-AA — No rates that nothing measures

The answer to QUES-AC.

Depends on: nothing. Blocks: nothing.

Files: `src/coworker/memory/metrics.py`

Verify: TST-AW passes.

Status: done 2026-12-26 (PR #201)

## IMPL-AB — Claude Code's own memory in the search

DSGN-C, PRD-AJ (ARD-Z).

Depends on: nothing. Blocks: nothing.

Files: `src/ww/memory/claude_memory.py`, `cli_memory.py`, `mcp_server.py`, `src/ww/analytics/lookups.py`, `skills/memory/SKILL.md`

Verify: TST-AZ passes.

Status: done 2026-12-28 (PR #281)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten as a record of shipped work with Verify lines; added Acceptance Criteria (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: dependency edges corrected, IMPL-H added for init and sync, Verify lines name only tests that run without a key, QUES-I and QUES-J added to the done bar (ARD-D, ARD-F) |
| 0.4 | 2026-11-24 | PR #22 merged: capture runs from SessionEnd (ARD-H); QUES-I left the done bar; IMPL-C cites the hook tests; Depends on and Blocks labels; commit `634adf1` |
| 0.5 | 2026-12-14 | IMPL-I added |
| 0.6 | 2026-12-14 | IMPL-J added |
| 0.7 | 2026-12-25 | IMPL-R added |
| 0.8 | 2026-12-25 | IMPL-R done (PR #147) |
| 0.9 | 2026-12-25 | IMPL-S moved here from install-and-uninstall (IMPL-Q) |
| 0.10 | 2026-12-25 | Part 02 on the knowledge commands added, IMPL-T to IMPL-W; QUES-X added to the done bar |
| 0.11 | 2026-12-26 | IMPL-X added |
| 0.12 | 2026-12-26 | IMPL-Z added |
| 0.13 | 2026-12-26 | IMPL-X done; QUES-X left the done bar |
| 0.14 | 2026-12-26 | IMPL-Z done |
| 0.15 | 2026-12-26 | IMPL-AA added and done |
| 0.15.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.15.2 | 2026-12-27 | IMPL-S: `scripts/polish-loop-driver.sh` is deleted. IMPL-A names the client of ARD-J and no longer cites a deleted test. IMPL-C cites the test that replaced a deleted one, and a hook test by its present name |
| 0.16.0 | 2026-12-28 | IMPL-AB added and done |
