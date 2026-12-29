---
feature: web-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Web Dashboard — Implementation Plan, part 07 (usage and graphs)

This part of the plan builds the [part on graphs](../design/web-dashboard-design-usage-periods.md), DSGN-DS to DSGN-DU, for tracker ticket cicidi/agent-job-tracker#100, and the [part on the pages](../design/web-dashboard-design-usage-pages.md). IMPL-CM, IMPL-CX to IMPL-DA and IMPL-DQ were done before, with the board of live sessions; tasks they name that are not here are in the plan of [live-sessions](web-dashboard-impl-plan-02-live-sessions.md).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](../design/web-dashboard-design.md#dsgn-dw).

## Global Constraints

Nothing is stored and no file of the user is written. The figures of a period use the counting rules the other pages use, by calling the same code, so that two pages never give two answers. No library is added to the page.

## Acceptance Criteria

The three sections appear on the Overview, the Projects page and the page Tools and skills in a real browser; the figures of "all time" agree with the Overview and with the page Tools and skills on the owner's database (TST-FV); the design and the code name the same endpoints.

## Execution Order

IMPL-DW and IMPL-DX depend on nothing and can be built in either order. IMPL-DY shows what they answer, so it comes last.

## IMPL-DW — The counts of four periods

**状态：** 已完成 2026-12-25（提交 `2544e4b`；审查后的修正提交 `5e7ca44`）

`usage` in `src/coworker/dashboard/queries_v2.py` and the route `/api/v2/usage` (DSGN-DS). The uses of skills are taken one by one from `_skill_uses`, which the Skills table now uses too, so both count by one rule.

**依赖：** 无

**挡住：** IMPL-DY

**完成标准：** TST-FR passes.

## IMPL-DX — The two graphs from the user's files

**状态：** 已完成 2026-12-25（提交 `2544e4b`；审查后的修正提交 `5e7ca44`）

`project_graph` and `skill_order` in `src/coworker/dashboard/graphs.py`, and the routes `/api/v2/projects/graph` and `/api/v2/skills/order` (DSGN-DT).

**依赖：** 无

**挡住：** IMPL-DY

**完成标准：** TST-FS passes.

## IMPL-DY — The table and the drawing on the pages

**状态：** 已完成 2026-12-25（提交 `2544e4b`；审查后的修正提交 `5e7ca44`）

`flow` in `src/coworker/dashboard/static/app/ui.js` draws a graph (DSGN-DU). `pages-core.js` puts the table of periods on the Overview, the project graph on the Projects page and the skill order on the page Tools and skills.

**依赖：** IMPL-DW, IMPL-DX

**挡住：** 无

**完成标准：** TST-FT and TST-FU pass, and TST-FV is run by hand.

## IMPL-CM — Skills first, and every use of a skill counted

The order of the Tools and skills page, the count of typed skills, and the space between a figure and the column after it (DSGN-CO).

Depends on: nothing. Blocks: IMPL-CK.

Verify: `tests/python/test_dashboard_v2.py` `test_a_skill_counts_when_it_is_typed_and_once_when_resumed` passes, and the counts of the skills typed most equal a count in the transcripts.

Status: done 2026-12-13 (PR #82); the skills never used, the average time, and the folders of the Files page done 2026-12-14

## IMPL-CX — The Memory page judges what is true now

Count the sessions whose lessons never got through instead of the failed attempts, and read the notes a new session is given from the place where the hook reads them (DSGN-CT).

Depends on: IMPL-CQ. Blocks: IMPL-DA.

Verify: the tests of TST-DX pass.

Status: done 2026-12-14 (81c90e8)

## IMPL-CY — The Evolution page counts real use

Read the uses of agent-written skills from the sessions, count only undecided drafts, say which skills are not installed, and give the bars their colors back (DSGN-CU).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-DY pass.

Status: done 2026-12-14 (899906a)

## IMPL-CZ — The knowledge graph turns

Draw the graph in space, color it by kind, name its main points, write names as text, and test the functions that had no browser test (DSGN-CV, ARD-CH).

Depends on: IMPL-CQ. Blocks: nothing.

Verify: the tests of TST-DZ and TST-EA pass.

Status: done 2026-12-14 (9dd12ad)

## IMPL-DA — Whether asking memory helps

Tell lookups from mentions, keep their answers on import, count what was found, what was enough, and what is missing, compare turns, and show the time of each prompt (DSGN-CW).

Depends on: IMPL-CX. Blocks: nothing.

Verify: the tests of TST-EB pass. `ww analytics repair` fills in the answers of earlier lookups whose transcript is still there.

Status: done 2026-12-14 (f2d8456)

## IMPL-DQ — The wave of a skill's use

**状态：** 已完成 2026-12-16（PR #132）

The skills of `/api/v2/tools` carry `trend`, the uses in each 7-day period of the last 13 weeks, and the skills table draws it after the Last used column (DSGN-CO, ARD-DG).

**依赖：** 无

**挡住：** 无

**完成标准：** TST-FI passes, and the change is deployed on port 8099.

## IMPL-EO — Claude Code's own memory on the Memory page

The reader of the memory search gives all its notes or those that fit, the endpoint passes them on, and the web and the terminal page list them, also for a question without an answer (DSGN-EM, PRD-GM).

Depends on: memory-platform IMPL-AB. Blocks: nothing.

Files: `src/ww/memory/claude_memory.py`, `src/ww/dashboard/app.py`, `queries_memory_roi.py`, `static/app/pages-memory.js`, `src/ww/tui/pages.py`, `view.py`

Verify: TST-HS passes.

Status: done 2026-12-28 (655adafa)

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with IMPL-DW to IMPL-DY, all three built |
| 0.2 | 2026-12-25 | The corrections after review (commit `5e7ca44`) |
| 0.3 | 2026-12-26 | Moved from part 08 of the analytics-dashboard implementation plan (ARD-DO); IMPL-CM, IMPL-CX to IMPL-DA and IMPL-DQ came from the parts on live sessions and live answers |
| 0.4 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-28 | IMPL-EO added (cicidi/walter-worker#291) |
| 0.5.1 | 2026-12-28 | IMPL-EO is done |
