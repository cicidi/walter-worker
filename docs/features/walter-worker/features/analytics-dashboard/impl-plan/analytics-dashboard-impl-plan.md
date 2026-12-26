---
feature: analytics-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Analytics Dashboard — Implementation Plan

This plan was written after the code shipped. Each task records a unit of work that exists at commit `a0f4ce0`, what it depends on, what it blocks, and the test that proves it. Behavior is defined in the [design](../design/analytics-dashboard-design.md).

IMPL-CA to IMPL-DD are in the part [live sessions](analytics-dashboard-impl-plan-03-live-sessions.md). IMPL-DE to IMPL-DK are in the part [live cards](analytics-dashboard-impl-plan-04-live-cards.md). IMPL-DL to IMPL-DR are in the part [live answers](analytics-dashboard-impl-plan-05-live-answers.md). IMPL-DS to IMPL-DU, IMPL-DZ, and IMPL-EA are in the part [session search](analytics-dashboard-impl-plan-06-session-search.md). IMPL-DV is in the part [API cleanup](analytics-dashboard-impl-plan-07-api-cleanup.md). IMPL-DW to IMPL-DY are in the part [graphs and periods](analytics-dashboard-impl-plan-08-graphs-and-periods.md). IMPL-EB to IMPL-ED are in the part [terminal](analytics-dashboard-impl-plan-09-terminal.md).

## Global Constraints

Bind to the loopback address unless told otherwise. Every write endpoint requires the dashboard header. No read endpoint may return a server error on an empty or new database.

## Acceptance Criteria

The feature is done when the tasks below are done, their Verify lines pass, and the open questions in the design are each fixed or explicitly accepted by the owner. None of them is blocking.

## Execution order

IMPL-A first, because the server needs the database the [analytics listener](../../analytics-listener/impl-plan/analytics-listener-impl-plan.md) defines (its IMPL-C and IMPL-D). IMPL-B and IMPL-C depend on IMPL-A and can proceed in parallel. IMPL-D depends on IMPL-B and IMPL-C, because the page reads through the read interface and posts skill status changes to the write interface.

## IMPL-A — Server and launch

The FastAPI application, the launch command with port, host, and database options, and the loopback default with its warning (DSGN-A).

Depends on: the analytics listener's database. Blocks: IMPL-B, IMPL-C, IMPL-D, IMPL-I.

Verify: `tests/python/test_cli.py` `test_the_default_host_is_loopback` and `test_an_explicit_host_is_honoured_and_warned_about` pass.

Status: done 2026-11-24 (`a0f4ce0`)

## IMPL-B — Read interface

The read endpoints, including one session's detail and timeline (DSGN-C).

Depends on: IMPL-A. Blocks: IMPL-D, IMPL-E, IMPL-F, IMPL-G, IMPL-H, IMPL-I, IMPL-J, IMPL-K, IMPL-L.

Verify: `tests/python/test_dashboard.py` `test_no_get_route_returns_5xx`, `test_returns_200_with_null_session_for_missing_id`, `test_returns_200_with_full_detail`, and `test_returns_200_with_interleaved_timeline` pass.

Status: done 2026-11-24 (`a0f4ce0`)

## IMPL-C — Write interface

The write endpoints behind the dashboard header (DSGN-D).

Depends on: IMPL-A. Blocks: IMPL-D, IMPL-F, IMPL-I.

Verify: `tests/python/test_dashboard.py` `test_a_bare_post_is_refused` passes.

Status: done 2026-11-24 (`a0f4ce0`)

## IMPL-D — Front end

The static pages with their filters, session view, and error panels (DSGN-B). The first front end was replaced later; its pages are those of DSGN-CN.

Depends on: IMPL-A, IMPL-B, IMPL-C. Blocks: IMPL-E, IMPL-F, IMPL-G, IMPL-H, IMPL-J, IMPL-K, IMPL-L.

Verify: `tests/python/test_dashboard.py` `test_the_dashboards_own_js_sends_the_header` passes; it checks that every POST in the page's script carries the header. `tests/browser/` passes (IMPL-CN).

Status: done 2026-11-24 (`a0f4ce0`)

## IMPL-E — Resume command

The command that continues a past session, on its opened row and as a button in the Session history (DSGN-I). The code is `src/coworker/dashboard/resume.py`, read by `/api/v2/sessions` and `/api/v2/sessions/{id}/resume`.

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: `tests/python/test_resume.py` passes, and so do `test_a_session_gives_the_command_that_resumes_it` and `test_the_command_is_copied_without_a_clipboard_object` in `tests/browser/test_pages.py`.

Status: done 2026-12-14 (PR #86)

## IMPL-I — Foreign pages are kept out

Without a password only local names are answered, no WebSocket is offered, a limit below 1 is refused, and a draft that fails the safety check says so. No file of a spec site, pictures included, can reach the dashboard (DSGN-A, DSGN-C, DSGN-D, DSGN-CK).

Depends on: IMPL-A, IMPL-B, IMPL-C. Blocks: nothing.

Verify: the tests of TST-N, TST-O, and TST-DV pass.

Status: done 2026-12-14 (097974a)

## IMPL-J — The user's own words

One rule for what counts as a prompt (DSGN-C), in `src/coworker/analytics/prompts.py`, read by the Session history, the Overview, Insights, the Live page, and the timeline. The importer also stores what the user typed while Claude was working, which a transcript holds as an attachment (`_queued_prompt` in `auto_import.py`).

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: `TestWhatTheUserSaid` in `tests/python/test_dashboard_v2.py` and `test_import_claude_jsonl_stores_what_the_user_typed_while_claude_worked` in `tests/python/test_auto_import.py` pass.

Status: done 2026-12-14 (0804dab)

## IMPL-K — The session's name

The name in the database (`sessions.name`, with a migration), read by both importers, and shown over the opening prompt in the Session history, the latest sessions of the Overview, and an opened project (DSGN-B).

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: `test_import_claude_jsonl_stores_the_session_name` and `test_import_opencode_stores_the_session_name` in `tests/python/test_auto_import.py` pass, and so do `test_the_overview_shows_the_recorded_figures` and `test_the_history_lists_sorts_and_opens_sessions` in `tests/browser/test_pages.py`.

Status: done 2026-12-14 (35af880)

## IMPL-L — Every session in the history

The Session history asks for all sessions (`MOST_SESSIONS` in `queries_v2.py`), and a table keeps its opened rows (`table` in `ui.js`) (DSGN-B).

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: `test_the_history_reaches_the_oldest_of_many_sessions` in `tests/browser/test_pages.py` passes.

Status: done 2026-12-14 (55dcd00)

## IMPL-F — Outcome summary

What a session did, with a button that writes it again and the methods worth keeping (DSGN-G, DSGN-H, DSGN-L). The code is `src/coworker/analytics/outcome.py`, behind `/api/sessions/{id}/summary`.

Depends on: IMPL-B, IMPL-C, IMPL-D. Blocks: nothing.

Verify: `tests/python/test_outcome.py` passes, and so does `test_a_session_gets_a_summary_of_what_it_did` in `tests/browser/test_pages.py`.

Status: done 2026-12-14 (ca3db8e)

## IMPL-G — The Overview refreshes itself

The Overview follows the recorded figures while it is open, without disturbing the user (DSGN-B).

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: `test_the_overview_follows_the_work_while_it_is_open` in `tests/browser/test_pages.py` passes.

Status: done 2026-12-14 (ccc55bd)

## IMPL-H — Missing figures stay apart from zero

The endpoints under `/api/v2/` give null for a figure nobody recorded, and the pages show it as a dash (DSGN-E).

Depends on: IMPL-B, IMPL-D. Blocks: nothing.

Verify: the tests of TST-E pass.

Status: done 2026-12-14 (0ca8d73)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-11-04 | Draft (never committed) |
| 0.2 | 2026-11-24 | Rewritten as a record of shipped work with Verify lines; added Acceptance Criteria (ARD-A) |
| 0.3 | 2026-11-24 | Review fixes: IMPL-C blocks IMPL-D; the JavaScript header test moved to IMPL-D; session detail tests added to IMPL-B; blocking QUES-G and QUES-H named in Acceptance Criteria (ARD-E) |
| 0.4 | 2026-12-13 | Linked the part on live sessions; added a status line to each task |
| 0.5 | 2026-12-13 | Dependencies on lines of their own; IMPL-D points to the browser tests |
| 0.6 | 2026-12-14 | IMPL-E added |
| 0.7 | 2026-12-14 | IMPL-I added; the WebSocket taken out of IMPL-B; QUES-G and QUES-H no longer block |
| 0.8 | 2026-12-14 | IMPL-J added |
| 0.9 | 2026-12-14 | IMPL-K added |
| 0.10 | 2026-12-14 | IMPL-L added |
| 0.11 | 2026-12-14 | IMPL-F added |
| 0.12 | 2026-12-14 | IMPL-G added |
| 0.13 | 2026-12-14 | IMPL-H added |
| 0.14 | 2026-12-14 | QUES-K is answered |
| 0.15 | 2026-12-15 | Part 04 on live cards is linked |
| 0.16 | 2026-12-16 | Part 05 on live answers is linked |
| 0.17 | 2026-12-25 | Part 06 on session search is linked |
| 0.18 | 2026-12-25 | Part 07 on the API cleanup is linked |
| 0.19 | 2026-12-25 | Part 08 on usage by period and two graphs is linked |
| 0.20 | 2026-12-25 | IMPL-DZ is in part 06 |
| 0.21 | 2026-12-26 | Part 09 on the terminal is linked; IMPL-EA is in part 06 |
