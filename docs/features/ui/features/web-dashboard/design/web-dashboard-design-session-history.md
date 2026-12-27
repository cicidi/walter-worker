---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Web Dashboard — Design: session history

This is a part of the [web dashboard](web-dashboard-design.md). Requirements are in the [PRD](../prd/web-dashboard-prd-session-history.md). Decisions are in the [decision history](../decision-history/web-dashboard-decision-history-05-session-history.md). Terms used across walter-worker are in the [glossary](../../../../walter-worker/design/walter-worker-design.md#glossary).

**Identifiers are those of the whole dashboard.** They kept their letters when the documents were split and moved (ARD-DO, ARD-DV), so they are not consecutive here. Which part holds which is in the [entry design](web-dashboard-design.md#dsgn-dw).

## Problem Statement

A recorded session is long. To learn what came out of it, or to go back into it, the owner had to read the whole chat or remember its folder.

## Solution

The page lists all sessions. An opened session shows a summary, its timeline and the command that resumes it; a command searches the text of all of them. The parts hold the detail.

| Part | Holds |
|---|---|
| [page](web-dashboard-design-session-page.md) | The summary, Regenerate, the resume command, the offers of methods, and when a summary is written: DSGN-G to DSGN-I, DSGN-K, DSGN-L, DSGN-CY |
| [search](web-dashboard-design-session-search.md) | `ww search`: DSGN-DM to DSGN-DR and DSGN-DV |

## User Stories

The user stories are in the [PRD](../prd/web-dashboard-prd-session-history.md#user-stories).

## Implementation Decisions

The page shows the command that resumes a session and never runs it (ARD-I). A summary is made from every prompt and the first sentence of each reply (ARD-K). The search reads the messages and has no index (ARD-DN).

## Design

The list of sessions, how it is sorted and how a row opens are in the [dashboard design, DSGN-B](web-dashboard-design.md#dsgn-b), with the other pages. Everything else is in the two parts.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| How a session longer than the summary prompt's limit is summarised | 人决定 | ARD-K |
| What accepting an offered method does, given that skill proposals already have a review path | 人决定 | ARD-CP |

## Testing Decisions

The pages are tested in a real browser against known data, and the server with the test client, as the [dashboard design](web-dashboard-design.md#dsgn-cp) says. The cases are in the [test plan](../test-plan/web-dashboard-test-plan-session-history.md) and its [part on the search](../test-plan/web-dashboard-test-plan-session-search.md).

## Out of Scope

What this part leaves out is in the [PRD](../prd/web-dashboard-prd-session-history.md#out-of-scope).

## Further Notes

The terms of the summary are in the [part on the page](web-dashboard-design-session-page.md#terms).

## Alternatives Considered

A button that runs the resume command was rejected, because the page can be reached from other machines (ARD-I). Keeping earlier summaries as versions was rejected (ARD-H). A page of its own for the search was rejected; the search bar stands above the list (ARD-DP).

## Drawbacks

A summary leaves out tool calls and the body of each reply, so it can miss a step that no prompt or first sentence names (DSGN-L). The search finds words, not meaning.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A secret in a prompt is sent to the model or printed by the search | Known forms of keys and passwords are replaced first (DSGN-G, DSGN-DO); an unknown form is missed |
| A failed summary replaces a good one | A failure leaves the stored summary unchanged (DSGN-H) |

## Open Questions

They are in the [entry design](web-dashboard-design.md#open-questions).

## Reversibility

A summary can be written again, and the earlier one is then gone. The search stores nothing.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created as the entry of the sub-feature (ARD-DO); the open questions came from the analytics-dashboard design |
| 0.2 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.3 | 2026-12-26 | Risks: the model instead of DeepSeek |
| 0.3.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
