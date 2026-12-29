---
feature: web-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-11-24
---

# Web Dashboard — Implementation Plan

IMPL-A to IMPL-D were written after the code shipped: each records a unit of work that exists at commit `a0f4ce0`, what it depends on, what it blocks, and the test that proves it. Behavior is defined in the [design](../design/web-dashboard-design.md).

This plan holds the tasks of the site as a whole. The other tasks are in its parts: [live sessions](web-dashboard-impl-plan-02-live-sessions.md), [live cards](web-dashboard-impl-plan-03-live-cards.md), [answers](web-dashboard-impl-plan-04-live-answers.md), [session history](web-dashboard-impl-plan-05-session-history.md), [search](web-dashboard-impl-plan-06-session-search.md), [usage and graphs](web-dashboard-impl-plan-07-usage-graphs.md) and [sessions of OpenCode](web-dashboard-impl-plan-08-live-opencode.md). A task named under Depends on or Blocks can be in another of these parts. IMPL-EB to IMPL-ED are in the plan of [terminal-dashboard](../../terminal-dashboard/impl-plan/terminal-dashboard-impl-plan.md).

## Global Constraints

Bind to the loopback address unless told otherwise. Every write endpoint requires the dashboard header. No read endpoint may return a server error on an empty or new database. When endpoints without a caller are removed (IMPL-DV), an endpoint the page calls keeps its address and its answer, and no test that covers a remaining endpoint, the login, or the check on write requests is removed.

## Acceptance Criteria

The feature is done when the tasks below are done, their Verify lines pass, and the open questions in the design are each fixed or explicitly accepted by the owner. None of them is blocking.

## Execution order

IMPL-A first, because the server needs the database the [analytics listener](../../../../analytics-listener/impl-plan/analytics-listener-impl-plan.md) defines (its IMPL-C and IMPL-D). IMPL-B and IMPL-C depend on IMPL-A and can proceed in parallel. IMPL-D depends on IMPL-B and IMPL-C, because the page reads through the read interface and posts skill status changes to the write interface.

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

## IMPL-I — Foreign pages are kept out

Without a password only local names are answered, no WebSocket is offered, a limit below 1 is refused, and a draft that fails the safety check says so. No file of a spec site, pictures included, can reach the dashboard (DSGN-A, DSGN-C, DSGN-D, DSGN-CK).

Depends on: IMPL-A, IMPL-B, IMPL-C. Blocks: nothing.

Verify: the tests of TST-N, TST-O, and TST-DV pass.

Status: done 2026-12-14 (097974a)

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

## IMPL-CA — The home page and the way back

The page at `/`, the dashboard at `/dashboard/`, the links the server adds to spec pages (DSGN-CA).

Depends on: nothing. Blocks: IMPL-CI.

Verify: `tests/python/test_web_site.py` passes.

Status: done 2026-12-12 (PR #75)

## IMPL-CL — The look and the left column

The colors, the panels, the groups of the left column, and the split of the Sessions page into Live and Session history (DSGN-CN).

Depends on: nothing. Blocks: IMPL-CK.

Verify: every page is opened in a browser without an error in its console, and `tests/python/test_dashboard_v2.py` `test_the_navigation_groups_the_pages` passes.

Status: done 2026-12-13 (PR #82)

## IMPL-CN — A browser test for every function of the pages

Start the dashboard on known data, use each page in Chromium, and compare what it shows with figures counted by hand. Run the tests in CI in a job of their own (DSGN-CP).

Depends on: IMPL-CK. Blocks: IMPL-CO.

Verify: `tests/browser` passes, and it fails when one of these is done to the code: a count raised by one, the polling taken out, an address of the interface misspelled, the space between two columns removed.

Status: done 2026-12-13 (PR #83)

## IMPL-CO — What the review and the browser tests of 2026-12-13 found in the code

Give spec pages an origin of their own (DSGN-CK), show unmarked tasks as unmarked and not as undone, read the marks in all forms the spec standard allows (DSGN-CJ), leave the question part of web addresses out (DSGN-CF), tell questions about code from questions about the last step (DSGN-CD), keep a hook's newer event (DSGN-CB), and raise the contrast of the spec panel (DSGN-CN). The browser tests showed that every page was loaded and drawn twice, because its main script had two addresses; it now has one.

Depends on: IMPL-CN. Blocks: IMPL-CP, IMPL-CS.

Verify: the tests of TST-CT, TST-DA, TST-DC, TST-DD, and TST-DK pass.

Status: done 2026-12-13 (PR #83)

## IMPL-CR — The left column as a tree

Draw the groups as folders with a band and the pages below them on a line, smaller and indented (DSGN-CN).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-CT and TST-DR pass, and the column is looked at in a wide and a narrow window.

Status: done 2026-12-14 (PR #87)

## IMPL-CT — One project per repository

Name a session's project by its repository even when it runs in `<repo>-worktrees`, rename the sessions and files recorded under that folder's name, and keep each checkout's folder in the file tree (DSGN-CE).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-DT pass, and no project on the pages of the real data ends in `-worktrees`.

Status: done 2026-12-14 (43e1801)

## IMPL-CU — Sessions of scripts stand apart

Tell the sessions a script ran and the trials in a temporary folder from the user's, and leave them out of the board, the Session history, and every figure under the filters until asked for (DSGN-CS).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-DU pass.

Status: done 2026-12-14 (45ac979)

## IMPL-DI — The way back on spec pages

**状态：** 已完成 2026-12-26（PR #144）

The server puts a thin bar at the top of every page it serves from a project's spec pages, a checkout's pages, and a file of a tile (DSGN-CA, DSGN-CR), in place of the links in the lower right corner. It makes the list at `/specs/` each time the list is asked for, with `src/coworker/dashboard/link_specs.py` (in `web/` until walter-worker PR #144), so the list is current even after a project got pages, moved, or went away.

**依赖：** 无

**挡住：** IMPL-DK

**完成标准：** TST-ES and TST-ET pass, TST-CA still passes, and on port 8099 every kind of spec page has the bar and the list shows every project.

## IMPL-DV — Older endpoints without a caller are removed

**状态：** 已完成 2026-12-25（PR #146）

The 35 older endpoints under `/api/` that have no caller are removed from `src/coworker/dashboard/app.py`, with the query functions only they used and the tests that called only them (ARD-DL). The read interface (DSGN-C) and the write interface (DSGN-D) of the [design](../design/web-dashboard-design.md) list what remains.

**依赖：** 无

**挡住：** 无

**完成标准：** `tests/python/test_dashboard_spec.py` and `test_every_route_answers_on_a_new_database` in `tests/python/test_dashboard.py` pass, the browser tests in `tests/browser/` pass, and no file under `src/coworker/dashboard/static/` calls an address that has no endpoint.

## IMPL-EG — Copies of a resumed session, and relations

Store no copy of a call, an answer or a prompt, and correct old records in `analytics repair` (PRD-FG). Add `session_relations` and fill it (DSGN-EF).

Depends on: nothing. Blocks: nothing.

Files: `src/coworker/analytics/auto_import.py`, `copies.py`, `relations.py`, `db.py`, `repair.py`, `status_line.py`, `hooks/status_line.py`, and `src/coworker/cli_session.py`

Verify: TST-HF and TST-HG pass.

Status: done 2026-12-26 (PR #194)

## IMPL-EH — All sessions in the figures, and totals that say from how many

The filter "Only mine" in place of `scripted` (DSGN-CS), on the web and in the terminal; "from N of M sessions" on every page with a total (DSGN-E).

Depends on: nothing. Blocks: nothing.

Files: `src/coworker/dashboard/queries*.py`, `app.py`, the pages in `static/app/`, `src/coworker/tui/`

Verify: TST-HH and TST-HI pass.

Status: done 2026-12-26 (PR #199)

## IMPL-EI — Reason and retry, and one page for all switches

The Live page and the search say why they failed and offer a button (DSGN-B). The page Flags holds all switches (DSGN-EE).

Depends on: nothing. Blocks: nothing.

Files: `static/app/pages-core.js`, `pages-flags.js`, `main.js`, `ui.js`, `src/coworker/switches.py`, `settings.py`, `app.py`, `tui/pages.py`; for the new settings `facts.py`, `handoff.py`, `llm_queue.py`, `memory/cli_memory.py`, `on-session-start.sh`

Verify: TST-HJ and TST-HK pass.

Status: done 2026-12-26 (PR #195)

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
| 0.21 | 2026-12-26 | Three sub-features (ARD-DO): their tasks moved there; IMPL-CA, IMPL-CL, IMPL-CN, IMPL-CO, IMPL-CR, IMPL-CT, IMPL-CU and IMPL-DI came from the parts on live sessions and live cards, and IMPL-DV from the part on the API cleanup, which is gone |
| 0.22 | 2026-12-26 | Part 02 on the terminal is linked |
| 0.23 | 2026-12-26 | Moved from `docs/features/analytics-dashboard/`; the former sub-features are parts, and the terminal is a sub-feature of `ui` (ARD-DV) |
| 0.24 | 2026-12-26 | IMPL-EG to IMPL-EI added |
| 0.25 | 2026-12-26 | IMPL-DI is done |
| 0.26 | 2026-12-26 | IMPL-EG is done |
| 0.27 | 2026-12-26 | IMPL-EH is done |
| 0.28 | 2026-12-26 | IMPL-EI is done |
| 0.28.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.29.0 | 2026-12-28 | Part 08, sessions of OpenCode (cicidi/walter-worker#273) |
