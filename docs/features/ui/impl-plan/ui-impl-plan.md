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
- No code of the dashboards changes in this round (ARD-B).

## Acceptance Criteria

- The three sub-features stand under `docs/features/ui/features/`, and no document stands under `docs/features/analytics-dashboard/`.
- No link that worked before the move is dead after it.

## IMPL-A — The dashboard's documents move

Status: done 2026-12-26 (branch `feat/ui`)

After pull request 174 was merged: the documents of analytics-dashboard and of its three sub-features become web-dashboard, with live-sessions, session-history and usage-graphs as parts of it. The documents on `ww dashboard` become terminal-dashboard. `docs/INDEX.md`, the module map and the pages follow (DSGN-A).

Depends on: none

Blocks: none

Verify: TST-A and TST-B pass.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
