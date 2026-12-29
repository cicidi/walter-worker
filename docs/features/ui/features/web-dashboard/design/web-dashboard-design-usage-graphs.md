---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Design: usage and graphs

This is a part of the [web dashboard](web-dashboard-design.md). Requirements are in the [PRD](../prd/web-dashboard-prd-usage-graphs.md). Decisions are in the [decision history](../decision-history/web-dashboard-decision-history-07-usage-graphs.md). Terms used across walter-worker are in the [glossary](../../../../walter-worker/design/walter-worker-design.md#glossary).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](web-dashboard-design.md#dsgn-dw).

## Problem Statement

The database holds every tool call, but a list of calls does not say how much was done, what is used, or what depends on what.

## Solution

Each page counts by one rule and draws the result. The parts hold the detail.

| Part | Holds |
|---|---|
| [pages](web-dashboard-design-usage-pages.md) | Tools and skills, Memory, Evolution, the knowledge graph, whether asking memory helps, and Claude Code's own memory: DSGN-CO, DSGN-CT to DSGN-CW, DSGN-EM |
| [graphs](web-dashboard-design-usage-periods.md) | Usage by period, the graph of projects and the graph of skill order: DSGN-DS to DSGN-DU |

## User Stories

The user stories are in the [PRD](../prd/web-dashboard-prd-usage-graphs.md#user-stories).

## Implementation Decisions

What a sub-agent did counts in the session that started it (ARD-CS). The knowledge graph is a picture with all its points (ARD-CM). Each skill has a wave of its weekly uses (ARD-DG).

## Design

The clauses are in the two parts.

## Testing Decisions

The pages are tested in a real browser against known data, and the server with the test client, as the [dashboard design](web-dashboard-design.md#dsgn-cp) says. The cases are in the [test plan](../test-plan/web-dashboard-test-plan-usage-graphs.md).

## Out of Scope

What this part leaves out is in the [PRD](../prd/web-dashboard-prd-usage-graphs.md#out-of-scope). The memory graph itself belongs to the [memory platform](../../../../memory-platform/design/memory-platform-design.md).

## Further Notes

The Insights, Rules and Data health pages have no clause of their own; their endpoints are in the [dashboard design, DSGN-C](web-dashboard-design.md#dsgn-c).

## Alternatives Considered

A table or a sample in place of the picture of the knowledge graph was rejected (ARD-CM). A drawing library was not added (DSGN-DU).

## Drawbacks

The drawbacks of the two graphs are in the [part on graphs](web-dashboard-design-usage-periods.md#drawbacks-and-risks-of-this-part).

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Two pages give two answers to one question | The figures of a period use the code the other pages use (DSGN-DS) |

## Open Questions

They are in the [entry design](web-dashboard-design.md#open-questions).

## Reversibility

The pages only read. Removing one changes no stored data.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created as the entry of the sub-feature (ARD-DO); the open questions came from the analytics-dashboard design |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.2.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.3.0 | 2026-12-28 | DSGN-EM is in the part on the pages |
