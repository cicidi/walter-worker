---
feature: terminal-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Terminal Dashboard — Implementation Plan

This is a sub-feature of [ui](../../../design/ui-design.md). It was a part of the implementation plan of [web-dashboard](../../web-dashboard/impl-plan/web-dashboard-impl-plan.md) until 2026-12-26 (web-dashboard ARD-DV). It builds the [design part on the terminal](../design/terminal-dashboard-design.md). Tracker ticket cicidi/agent-job-tracker#131.

**Identifiers go on from those of the web dashboard, which ended at** IMPL-EA.

## Global Constraints

No figure is worked out a second time: a page takes its data from the functions behind the web's routes. No automated test reads or writes the owner's data, or uses the owner's clipboard or tmux.

## Acceptance Criteria

Every case of the [test plan part](../test-plan/terminal-dashboard-test-plan.md) passes, the whole test suite and `ruff check` pass, and every page opens on the owner's database.

## Execution order

IMPL-EB comes first. IMPL-EC and IMPL-ED need it and do not depend on each other.

## IMPL-EB — The shell and the command

**状态：** 已完成 2026-12-26（PR #174）

The command, the list of pages, the filters, the keys, the source with its cleaning, and the blocks with their widgets (DSGN-EA, DSGN-EB, DSGN-ED). The package Textual is added to `pyproject.toml`. The README and the `dashboard` skill name the command, and CI starts it from the built wheel.

**依赖：** 无

**挡住：** IMPL-EC, IMPL-ED, IMPL-EE

**完成标准：** TST-GB, TST-GC, TST-GG, TST-GM pass.

## IMPL-EC — The pages

**状态：** 已完成 2026-12-26（PR #174）

The pages other than Live, with their actions (DSGN-EB).

**依赖：** IMPL-EA, IMPL-EB

**挡住：** IMPL-EE

**完成标准：** TST-GB, TST-GD, TST-GE, TST-GF, TST-GH, TST-GI, TST-GJ pass.

## IMPL-ED — The Live page

**状态：** 已完成 2026-12-26（PR #174）

The board of DSGN-EC with its answers.

**依赖：** IMPL-EB

**挡住：** IMPL-EE

**完成标准：** TST-GK, TST-GL pass.

## IMPL-EE — Hints, the tree of specs, diagrams, and the arrow keys

**状态：** 已完成 2026-12-26（分支 `feat/typing-hints-and-status-version`，尚未推送）

The parts of DSGN-EB on the rest of a typed text and on the specs, and the keys `←` and `→`.

**依赖：** IMPL-EB, IMPL-EC, IMPL-ED

**挡住：** 无

**完成标准：** TST-GV, TST-GW, TST-GX pass.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with IMPL-EB to IMPL-ED |
| 0.2 | 2026-12-26 | Moved here from the web dashboard's documents (web-dashboard ARD-DV) |
| 0.3 | 2026-12-26 | IMPL-EE |
