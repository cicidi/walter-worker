---
feature: web-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Implementation Plan, part 06 (search the text of recorded sessions)

This is a part of the [implementation plan](web-dashboard-impl-plan-05-session-history.md). It builds the [design part on the search](../design/web-dashboard-design-session-search.md). Tracker ticket cicidi/agent-job-tracker#95.

## Global Constraints

The search stores nothing in the database. Words typed by the user reach the database only as values of a query. No automated test reads or writes the owner's real database: each test makes a database of its own in a temporary folder, named through `WW_ANALYTICS_DB`. The code that makes the resume command and the code that replaces secrets are used as they are and are not copied.

## Acceptance Criteria

Every case of the [test plan part](../test-plan/web-dashboard-test-plan-session-search.md) passes, the whole test suite and `ruff check` pass, and on the owner's database a phrase from a known session finds that session with a command that resumes it (TST-FQ).

## Execution order

IMPL-DS and IMPL-DT do not depend on each other and can be built in either order. IMPL-DU needs both: it puts the command on top of the search, and the command is typed under the name `ww`. IMPL-DZ comes after IMPL-DU, because the note names the command.

## IMPL-DS — The name `ww`

**状态：** 已完成 2026-12-25（PR #158）

`pyproject.toml` names `ww` as a second entry point of the program. The installer links `~/.coworker/bin/ww` and `~/.local/bin/ww` beside the two links for `coworker`, under the same rule for a file that is already there, and `ww purge` removes the `ww` links too (ARD-DK, DSGN-DR). The design, the implementation plan, and the test plan of the feature install-and-uninstall get this change in the same pull request, because that feature owns the links.

**依赖：** 无

**挡住：** IMPL-DU

**完成标准：** TST-FM passes.

## IMPL-DT — The search

**状态：** 已完成 2026-12-25（PR #158）

One function takes the terms and the limits of DSGN-DP and gives the sessions found, each with the number of messages found, the time, and the piece of text of DSGN-DQ with secrets replaced (DSGN-DO). It reads the messages and stores nothing (DSGN-DN). No sign in a term is read as an instruction.

**依赖：** 无

**挡住：** IMPL-DU, IMPL-EA

**完成标准：** TST-FJ, TST-FK, TST-FL, and TST-FO pass.

## IMPL-DU — The command

**状态：** 已完成 2026-12-25（PR #158）

`ww search` calls the search of IMPL-DT, adds to each session the resume command of DSGN-I, and prints the result as text or as JSON, with the cases and exit codes of DSGN-DR. The README names `ww` and the new command.

**依赖：** IMPL-DS, IMPL-DT

**挡住：** IMPL-DZ

**完成标准：** TST-FN, TST-FP, and TST-FQ pass.

## IMPL-DZ — The note at the start of a session

**状态：** 已完成 2026-12-25（PR #164）

`on-session-start.sh` adds the sentences of DSGN-DV to the note for the model, when the build has `ww` (ARD-DN). Tracker ticket cicidi/agent-job-tracker#126.

**依赖：** IMPL-DU

**挡住：** 无

**完成标准：** TST-FW passes.

## IMPL-EA — The search bar

**状态：** 已完成 2026-12-26（分支 `feat/98-session-history-search`，尚未推送）

The route and the page of DSGN-DX, and the division of the line of DSGN-DY. The search of IMPL-DT gets one more limit, the filters of the page. Tracker ticket cicidi/agent-job-tracker#98.

**依赖：** IMPL-DT

**挡住：** IMPL-EC

**完成标准：** TST-FX to TST-GA pass.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with IMPL-DS to IMPL-DU |
| 0.2 | 2026-12-25 | IMPL-DU installs the name `ww` and builds `ww search` (ARD-DK) |
| 0.3 | 2026-12-25 | After the review: no index; IMPL-DS is now the name `ww` with its links |
| 0.4 | 2026-12-25 | IMPL-DZ, the note at the start of a session |
| 0.5 | 2026-12-26 | Moved from part 06 of the analytics-dashboard implementation plan (ARD-DO) |
| 0.6 | 2026-12-26 | IMPL-EA, the search bar |
| 0.7 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.8.0 | 2026-12-27 | Global Constraints: `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
