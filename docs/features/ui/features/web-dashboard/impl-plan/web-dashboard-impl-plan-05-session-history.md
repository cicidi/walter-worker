---
feature: web-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Implementation Plan, part 05 (session history)

This document holds the tasks for the [part on an opened session](../design/web-dashboard-design-session-page.md). The tasks for the search are in [part 06](web-dashboard-impl-plan-06-session-search.md).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

IMPL-B, IMPL-C and IMPL-D are in the plan of the [site](web-dashboard-impl-plan.md), and IMPL-CV in that of [live-sessions](web-dashboard-impl-plan-02-live-sessions.md).

## Global Constraints

The constraints of the [dashboard's plan](web-dashboard-impl-plan.md#global-constraints) hold. The page never runs the command that resumes a session.

## Acceptance Criteria

Every task is marked done and every case of the [test plan](../test-plan/web-dashboard-test-plan-session-history.md) has passed.

## Execution order

IMPL-E, IMPL-F, IMPL-J, IMPL-K and IMPL-L need the read interface and the front end of the site and do not depend on each other. IMPL-DC comes last, because it writes the summary of IMPL-F automatically.

## IMPL-E — Resume command

The command that continues a past session, on its opened row and as a button in the Session history (DSGN-I). The code is `src/coworker/dashboard/resume.py`, read by `/api/v2/sessions` and `/api/v2/sessions/{id}/resume`.

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: `tests/python/test_resume.py` passes, and so do `test_a_session_gives_the_command_that_resumes_it` and `test_the_command_is_copied_without_a_clipboard_object` in `tests/browser/test_pages.py`.

Status: done 2026-12-14 (PR #86)

## IMPL-F — Outcome summary

What a session did, with a button that writes it again and the methods worth keeping (DSGN-G, DSGN-H, DSGN-L). The code is `src/coworker/analytics/outcome.py`, behind `/api/sessions/{id}/summary`.

Depends on: IMPL-B, IMPL-C, IMPL-D. Blocks: IMPL-DC.

Verify: `tests/python/test_outcome.py` passes, and so does `test_a_session_gets_a_summary_of_what_it_did` in `tests/browser/test_pages.py`.

Status: done 2026-12-14 (ca3db8e)

## IMPL-J — The user's own words

One rule for what counts as a prompt (DSGN-C), in `src/coworker/analytics/prompts.py`, read by the Session history, the Overview, Insights, the Live page, and the timeline. The importer also stores what the user typed while Claude was working, which a transcript holds as an attachment (`_queued_prompt` in `auto_import.py`).

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: `TestWhatTheUserSaid` in `tests/python/test_dashboard_v2.py` and `test_import_claude_jsonl_stores_what_the_user_typed_while_claude_worked` in `tests/python/test_auto_import.py` pass.

Status: done 2026-12-14 (0804dab)

## IMPL-K — The session's name

The name in the database (`sessions.name`, with a migration), read by both importers, and shown above the opening prompt in the Session history, the latest sessions of the Overview, and an opened project (DSGN-B).

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: `test_import_claude_jsonl_stores_the_session_name` and `test_import_opencode_stores_the_session_name` in `tests/python/test_auto_import.py` pass, and so do `test_the_overview_shows_the_recorded_figures` and `test_the_history_lists_sorts_and_opens_sessions` in `tests/browser/test_pages.py`.

Status: done 2026-12-14 (35af880)

## IMPL-L — Every session in the history

The Session history asks for all sessions (`MOST_SESSIONS` in `queries_v2.py`), and a table keeps its opened rows (`table` in `ui.js`) (DSGN-B).

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: `test_the_history_reaches_the_oldest_of_many_sessions` in `tests/browser/test_pages.py` passes.

Status: done 2026-12-14 (55dcd00)

## IMPL-DC — Summaries by themselves, and offers that can be accepted

Write the summary at the end of a session and for killed ones, and put an accepted offer with the proposed skills (DSGN-CY, DSGN-L).

Depends on: IMPL-F, IMPL-CV. Blocks: nothing.

Verify: the tests of TST-ED pass, and those of TST-M in the entry file.

Status: done 2026-12-14 (240c8fa)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with IMPL-E, IMPL-F, IMPL-J, IMPL-K, IMPL-L and IMPL-DC, moved from the analytics-dashboard implementation plan (ARD-DO) |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.2.2 | 2026-12-27 | The part number of the search is 06; IMPL-DC depends on IMPL-F, as the execution order says |
