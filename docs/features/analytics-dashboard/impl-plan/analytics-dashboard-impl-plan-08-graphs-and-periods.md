---
feature: analytics-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Analytics Dashboard — Implementation Plan, part 08 (usage by period, and two graphs)

This is a part of the [implementation plan](analytics-dashboard-impl-plan.md). It builds the [design part](../design/analytics-dashboard-design-graphs-and-periods.md), DSGN-DS to DSGN-DU. Tracker ticket cicidi/agent-job-tracker#100.

**Identifiers go on from part 07,** which ends at IMPL-DV.

## Global Constraints

Nothing is stored and no file of the user is written. The figures of a period use the counting rules the other pages use, by calling the same code, so that two pages never give two answers. No library is added to the page.

## Acceptance Criteria

The three sections show on the Overview, the Projects page and the page Tools and skills in a real browser; the figures of "all time" agree with the Overview and with the page Tools and skills on the owner's database (TST-FV); the design and the code name the same endpoints.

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

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with IMPL-DW to IMPL-DY, all three built |
| 0.2 | 2026-12-25 | The corrections after review (commit `5e7ca44`) |
