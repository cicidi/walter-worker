---
feature: analytics-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Analytics Dashboard — Implementation Plan, part 07 (API cleanup)

This is a part of the [implementation plan](analytics-dashboard-impl-plan.md). It carries out the decision ARD-DL of the [decision history part on the API cleanup](../decision-history/analytics-dashboard-decision-history-07-api-cleanup.md). Tracker ticket cicidi/agent-job-tracker#97.

**Identifiers go on from part 06,** which is written on another branch and ends at IMPL-DU.

## Global Constraints

Only endpoints without a caller are removed. An endpoint the page calls keeps its address and its answer. No test that covers a remaining endpoint, the login, or the check on write requests is removed.

## Acceptance Criteria

The design and the code name the same endpoints, every remaining endpoint answers on a new database, and every page of the dashboard loads without an error in the browser's console.

## IMPL-DV — Older endpoints without a caller are removed

**状态：** 已完成 2026-12-25（PR #146）

The 35 older endpoints under `/api/` that have no caller are removed from `src/coworker/dashboard/app.py`, with the query functions only they used and the tests that called only them (ARD-DL). The read interface (DSGN-C) and the write interface (DSGN-D) of the [design](../design/analytics-dashboard-design.md) list what remains.

**依赖：** 无

**挡住：** 无

**完成标准：** `tests/python/test_dashboard_spec.py` and `test_every_route_answers_on_a_new_database` in `tests/python/test_dashboard.py` pass, the browser tests in `tests/browser/` pass, and no file under `src/coworker/dashboard/static/` calls an address that has no endpoint.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-25 | Created with IMPL-DV |
| 0.2 | 2026-12-25 | IMPL-DV done (PR #146) |
