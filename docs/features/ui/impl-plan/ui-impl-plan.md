---
feature: ui
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# UI — Implementation Plan

Builds the [design](../design/ui-design.md). The tasks of the status bar are in [claude-status-bar](../features/claude-status-bar/impl-plan/claude-status-bar-impl-plan.md); those of the dashboards are in their own plans.

## Global Constraints

- Moving a document changes its place and its links, not its rules. Identifiers keep their letters.
- The figures and the data of the pages stay as they are; only the look and the keys change (ARD-C). The one new thing on a card is the name of the tab (ARD-D).
- A teammate changes only the files of its task. `app.css` and `app.tcss` belong to IMPL-B and then to IMPL-C; IMPL-D and IMPL-E keep the style of a new widget in the widget (`DEFAULT_CSS`). New tests go into the task's own test file.

## Acceptance Criteria

- The three sub-features stand under `docs/features/ui/features/`, and no document stands under `docs/features/analytics-dashboard/`.
- No link that worked before the move is dead after it.
- The sample pages of both dashboards, side by side, show the same colors for the same things, and the owner has seen them.

## IMPL-A — The dashboard's documents move

Status: done 2026-12-26 (branch `feat/ui`)

After pull request 174 was merged: the documents of analytics-dashboard and of its three sub-features become web-dashboard, with live-sessions, session-history and usage-graphs as parts of it. The documents on `ww dashboard` become terminal-dashboard. `docs/INDEX.md`, the module map and the pages follow (DSGN-A).

Depends on: none

Blocks: none

Verify: TST-A and TST-B pass.


## IMPL-B — One look and the sample page

Tickets: cicidi/agent-job-tracker#167, #162. DSGN-D.

Depends on: none

Blocks: IMPL-C, IMPL-D, IMPL-E

Files: `src/coworker/look.py` (new), `src/coworker/tui/` (all), `src/coworker/dashboard/static/app.css`, the part of the web page that draws the Live board, the route and the page of the sample (`app.py`, `static/app/main.js`, `look_sample.py`), `local_files.py` and `link_specs.py` in `src/coworker/dashboard/` for the colors they write, `src/coworker/cli_tui.py`, `tests/tui/test_look.py` (new), the existing tests that name a color

Verify: TST-F and TST-G pass.

Status: done 2026-12-26 (commits `ffde4c66`, `8705bdd7`, `56b8fe10`)

## IMPL-C — The left column as keys

Tickets: #168, and the second fault of #165. DSGN-E.

Depends on: IMPL-B

Blocks: none

Files: `src/coworker/tui/app.py`, `src/coworker/tui/app.tcss`, `src/coworker/dashboard/static/app.css`, `src/coworker/look.py` and `src/coworker/tui/look_page.py` for the key under the cursor, `tests/tui/test_left_column.py` (new), `tests/browser/test_pages.py`

Verify: TST-H passes.

Status: done 2026-12-26 (commits `9edd5468`, `f118ecfd`, `113d8f02`)

## IMPL-D — Movement in the terminal

Tickets: #166, #163, #169. DSGN-F.

Depends on: IMPL-B

Blocks: none

Files: `src/coworker/tui/motion.py` (new), `src/coworker/tui/board.py`, `src/coworker/tui/pages.py`, `tests/tui/test_motion.py` (new)

Verify: TST-I passes.

Status: done 2026-12-26 (commits `ac6aec00`, `4dbdb2e0`, `40f894e3`, `a058ca3f`, `d6cc015a`)

## IMPL-E — The line to type in

Tickets: #164, and the first fault of #165. terminal-dashboard PRD-EI and PRD-EK. The words of the placeholder stand in `board.py`, which belongs to IMPL-D until that is committed.

Depends on: IMPL-B

Blocks: none

Files: `src/coworker/tui/hints.py`, `src/coworker/tui/view.py`, `tests/tui/test_typing.py` (new), and after IMPL-D the function `hint` in `src/coworker/tui/board.py`

Verify: TST-J passes.

Status: done 2026-12-26 (commits `fd800c22`, `e3effa75`, `4cee2cef`, `cf6d9d72`)

## IMPL-F — The order on a card, and the arrow keys

Tickets: #180. DSGN-G, and terminal-dashboard DSGN-EB for the keys.

Depends on: IMPL-D

Blocks: IMPL-G

Files: `src/coworker/dashboard/tabs.py` (new), `src/coworker/dashboard/live.py`, `src/coworker/dashboard/look_sample.py`, `src/coworker/dashboard/static/app/pages-core.js`, `src/coworker/dashboard/static/app.css`, `src/coworker/tui/board.py`, `src/coworker/tui/app.py`, `tests/python/test_live_tabs.py` (new), `tests/tui/test_cards.py` (new), and the tests that named the old order

Verify: TST-K and TST-M pass.

Status: done 2026-12-26 (commits `0d7f6a0f`, `f1549156`, `126bb4e0`)

## IMPL-G — The two sides of the talk

Tickets: cicidi/walter-worker#270. DSGN-D, DSGN-G, web-dashboard DSGN-DC, terminal-dashboard DSGN-EC.

Depends on: IMPL-F

Blocks: none

Files: `src/ww/look.py`, `src/ww/tui/board.py`, `src/ww/dashboard/static/app.css`, `src/ww/dashboard/static/app/pages-core.js`, `src/ww/dashboard/look_sample.py`, `tests/tui/test_look.py`, `tests/tui/test_cards.py`, `tests/browser/test_pages.py`, `tests/python/test_dashboard_v2.py`

Verify: TST-N, TST-O and web-dashboard TST-EL pass.

Status: done 2026-12-28 (commit `d6f6bb17`)

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | IMPL-B to IMPL-E: one look (ARD-C) |
| 0.3 | 2026-12-26 | IMPL-F: the order on a card, the arrow keys (ARD-D) |
| 0.4.0 | 2026-12-28 | IMPL-G: the two sides of the talk (ARD-E) |
| 0.4.1 | 2026-12-28 | IMPL-G is done |
