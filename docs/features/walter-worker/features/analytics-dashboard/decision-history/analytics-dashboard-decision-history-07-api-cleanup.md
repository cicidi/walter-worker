---
feature: analytics-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-25
---

# Analytics Dashboard — Decision History, part 07 (API cleanup)

This is a part of the [decision history](analytics-dashboard-decision-history.md). It holds the owner's decision of 2026-12-25 to remove the older endpoints that no page calls. The endpoints that remain are in the [design](../design/analytics-dashboard-design.md#dsgn-c--read-interface).

**Identifiers go on from part 05,** which ends at ARD-DH. ARD-DI to ARD-DK are taken by part 06, which is written on another branch.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-DL | 2026-12-25 | The 35 older endpoints under `/api/` that have no caller are removed, with their handlers, their queries, and their tests. The other 14 stay where they are: the page calls 12 of them and tests call 2. |

## Evidence Appendix

### ARD-DL

The server had two families of endpoints. The page of today reads the 26 under `/api/v2/` and calls all of them. Of the 49 older ones directly under `/api/` it calls 12. Two more are called by tests only and stay (see below). The other 35 had no caller: not the page, not a command, not a hook, and not a skill. Only their own tests called them. They still had to be listed in the design, kept correct, and swept by the tests, so they cost work and gave nothing.

The 35 removed endpoints, all `GET` unless marked:

| Group | Endpoints |
|---|---|
| Totals and lists | `/api/overview`, `/api/sessions` (the list only), `/api/activity`, `/api/daily-sessions`, `/api/projects`, `/api/features` |
| Tools | `/api/tools`, `/api/tool-detail`, `/api/tool-sessions` |
| Files | `/api/files`, `/api/top-files`, `/api/file-stats`, `/api/file-summary`, `/api/file-detail`, `/api/hotspots` |
| Skills | `/api/skills`, `/api/skill-detail`, `/api/skill-timeline`, `/api/skill-sessions`, `/api/skill-session-ids`, `/api/skill-mentions` |
| Knowledge | `/api/knowledge`, `/api/knowledge/{id}/sessions` |
| Cost and models | `/api/cost-analytics`, `/api/models`, `/api/model-usage`, `/api/efficiency` |
| Health and errors | `/api/errors`, `/api/session-errors`, `/api/data-quality`, `/api/memory-stats` |
| Evolution | `/api/evolution/experiences`, `/api/evolution/experiences/{id}` |
| Memory writes | `POST /api/memory/refresh-snapshot`, `POST /api/memory/reset-circuit` |

The module `queries_analytics.py` goes with them, because nothing else called it. Nine of its functions were copies that no endpoint reached even before this change.

Two of the 14 that stay, `/api/sessions/{id}` and `/api/sessions/{id}/messages`, are called by tests only. The owner's list kept them, so they stay.

One consequence is recorded here. The memory snapshot can still be refreshed with `coworker memory refresh`. No command resets the circuit breaker: its endpoint was the only way in, and the breaker now clears only when its 24-hour window ends. PRD-D and the memory-platform design said otherwise and are changed to say this. The function `reset_circuit_breaker` stays in `src/coworker/memory/safety.py` with its test, so a command can call it later; nothing calls it now.

Rejected: keeping `POST /api/memory/reset-circuit` alone, or adding a command for it in this change. Nobody called the endpoint, and ARD-CR already relies on the 24-hour window.

Rejected: moving the 14 older endpoints that stay under one prefix now. That is a rename of working endpoints with little gain, and the page and its tests would change for it.

Evidence: the owner's message of 2026-12-25 in session `dcaf382f`, which says that endpoints without use can be deleted. The counts were taken from the routes of `src/coworker/dashboard/app.py` at `f4fde25` and from the calls in `src/coworker/dashboard/static/`: 49 older endpoints, 12 called by the page, 2 by tests only, 35 by nothing but their own tests; 26 under `/api/v2/`, all called.

The older documents `walter-worker/spec/ai-coworker-spec.md` and the dashboard documents under `self-evolving-agent/` still listed some of these endpoints. They were design history and were deleted on 2026-12-25; their last version is at `07fe388`. DSGN-C of this feature's design is the authority for the interface.

## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-25 | Created with ARD-DL |
| 0.2 | 2026-12-25 | After the review: the 14 are 12 and 2; the reset function stays; older documents are named |
| 0.3 | 2026-12-25 | The older documents named here are deleted |
