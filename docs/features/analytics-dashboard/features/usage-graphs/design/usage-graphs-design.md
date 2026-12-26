---
feature: usage-graphs
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Usage Graphs — Design

This is a sub-feature of the [analytics dashboard](../../../design/analytics-dashboard-design.md). Requirements are in the [PRD](../prd/usage-graphs-prd.md). Decisions are in the [decision history](../decision-history/usage-graphs-decision-history.md). Terms used across walter-worker are in the [glossary](../../../../walter-worker/design/walter-worker-design.md#glossary).

**Identifiers are those of the whole analytics dashboard.** They kept their letters when the documents were split (ARD-DO), so they are not in a row here. Which sub-feature holds which is in the [dashboard design](../../../design/analytics-dashboard-design.md#dsgn-dw).

## Problem Statement

The database holds every tool call, but a list of calls does not say how much was done, what is used, or what depends on what.

## Solution

Each page counts by one rule and draws the result. The parts hold the detail.

| Part | Holds |
|---|---|
| [pages](usage-graphs-design-pages.md) | Tools and skills, Memory, Evolution, the knowledge graph, and whether asking memory helps: DSGN-CO, DSGN-CT to DSGN-CW |
| [graphs](usage-graphs-design-graphs.md) | Usage by period, the graph of projects and the graph of skill order: DSGN-DS to DSGN-DU |

## User Stories

The user stories are in the [PRD](../prd/usage-graphs-prd.md#user-stories).

## Implementation Decisions

What a sub-agent did counts in the session that started it (ARD-CS). The knowledge graph is a picture with all its points (ARD-CM). Each skill has a wave of its weekly uses (ARD-DG).

## Design

The clauses are in the two parts.

## Testing Decisions

The pages are tested in a real browser against known data, and the server with the test client, as the [dashboard design](../../../design/analytics-dashboard-design.md#dsgn-cp) says. The cases are in the [test plan](../test-plan/usage-graphs-test-plan.md).

## Out of Scope

What the sub-feature leaves out is in the [PRD](../prd/usage-graphs-prd.md#out-of-scope). The memory graph itself belongs to the [memory platform](../../../../memory-platform/design/memory-platform-design.md).

## Further Notes

The Insights, Rules and Data health pages have no clause of their own; their endpoints are in the [dashboard design, DSGN-C](../../../design/analytics-dashboard-design.md#dsgn-c).

## Alternatives Considered

A table or a sample in place of the picture of the knowledge graph was rejected (ARD-CM). A drawing library was not added (DSGN-DU).

## Drawbacks

The drawbacks of the two graphs are in the [part on graphs](usage-graphs-design-graphs.md#drawbacks-and-risks-of-this-part).

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Two pages give two answers to one question | The figures of a period use the code the other pages use (DSGN-DS) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-CG | Should the import read the transcripts of subagents, so that their tool calls and skills count? | Answered by the owner on 2026-12-14: yes (ARD-CS; analytics listener, DSGN-C). On the data of that day it raises the tool calls from 56,036 to 80,725 and the tokens written from 18.7 to 38.3 million. The tokens of a sub-agent stand under the model that wrote them. | cicidi | no |
| QUES-CS | Do the usage table and the two graphs show what the owner used in the older skill-factory dashboard (DSGN-DS, DSGN-DT)? | UNKNOWN: that dashboard is not on this machine. A first version stands, built from the words of the owner's list. | cicidi | no |
| QUES-CT | Should a session that runs over several days count as active on each day it did something (DSGN-DS)? | Yes, by the AI's choice: otherwise today's work in a session begun yesterday would not show. | cicidi | no |

## Reversibility

The pages only read. Removing one changes no stored data.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created as the entry of the sub-feature (ARD-DO); the open questions came from the analytics-dashboard design |
