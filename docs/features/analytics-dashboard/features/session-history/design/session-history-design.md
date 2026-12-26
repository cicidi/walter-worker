---
feature: session-history
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Session History — Design

This is a sub-feature of the [analytics dashboard](../../../design/analytics-dashboard-design.md). Requirements are in the [PRD](../prd/session-history-prd.md). Decisions are in the [decision history](../decision-history/session-history-decision-history.md). Terms used across walter-worker are in the [glossary](../../../../walter-worker/design/walter-worker-design.md#glossary).

**Identifiers are those of the whole analytics dashboard.** They kept their letters when the documents were split (ARD-DO), so they are not in a row here. Which sub-feature holds which is in the [dashboard design](../../../design/analytics-dashboard-design.md#dsgn-dw).

## Problem Statement

A recorded session is long. To learn what came out of it, or to go back into it, the owner had to read the whole chat or remember its folder.

## Solution

The page lists all sessions. An opened one shows a summary, its timeline and the command that resumes it; a command searches the text of all of them. The parts hold the detail.

| Part | Holds |
|---|---|
| [page](session-history-design-page.md) | The summary, Regenerate, the resume command, the offers of methods, and when a summary is written: DSGN-G to DSGN-I, DSGN-K, DSGN-L, DSGN-CY |
| [search](session-history-design-search.md) | `ww search`: DSGN-DM to DSGN-DR and DSGN-DV |

## User Stories

The user stories are in the [PRD](../prd/session-history-prd.md#user-stories).

## Implementation Decisions

The page shows the command that resumes a session and never runs it (ARD-I). A summary is made from every prompt and the first sentence of each reply (ARD-K). The search reads the messages and has no index (ARD-DN).

## Design

The list of sessions, how it is sorted and how a row opens are in the [dashboard design, DSGN-B](../../../design/analytics-dashboard-design.md#dsgn-b), with the other pages. Everything else is in the two parts.

### Sub-problem ownership (子问题归属)

| 子问题 | 归属 | 依据 |
|---|---|---|
| How a session longer than the summary prompt's limit is summarised | 人决定 | ARD-K |
| What accepting an offered method does, given that skill proposals already have a review path | 人决定 | ARD-CP |

## Testing Decisions

The pages are tested in a real browser against known data, and the server with the test client, as the [dashboard design](../../../design/analytics-dashboard-design.md#dsgn-cp) says. The cases are in the [test plan](../test-plan/session-history-test-plan.md) and its [part on the search](../test-plan/session-history-test-plan-search.md).

## Out of Scope

What the sub-feature leaves out is in the [PRD](../prd/session-history-prd.md#out-of-scope).

## Further Notes

The terms of the summary are in the [part on the page](session-history-design-page.md#terms).

## Alternatives Considered

A button that runs the resume command was rejected, because the page can be reached from other machines (ARD-I). Keeping earlier summaries as versions was rejected (ARD-H). A page of its own for the search was rejected; the search bar stands above the list (ARD-DP).

## Drawbacks

A summary leaves out tool calls and the body of each reply, so it can miss a step that no prompt or first sentence names (DSGN-L). The search finds words, not meaning.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| A secret in a prompt is sent to DeepSeek or printed by the search | Known forms of keys and passwords are replaced first (DSGN-G, DSGN-DO); an unknown form is missed |
| A failed summary replaces a good one | A failure leaves the stored summary unchanged (DSGN-H) |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-L | Is an outcome summary generated automatically when a session ends, or only on request? | Answered by the owner on 2026-12-14: automatically, by DeepSeek (ARD-CP, DSGN-CY). | cicidi | no |
| QUES-M | Does Regenerate also store knowledge cards, as `summarize_session` does today? | No (DSGN-H). Told to the owner on 2026-12-14, who did not object. | cicidi | no |
| QUES-N | Is the outcome summary written as bullets or as a paragraph, and in which language? | Decided: one paragraph of 100 to 200 characters (ARD-L), in the language of the prompts (ARD-CP). | cicidi | no |
| QUES-R | The summary prompt keeps only a session's first 12,000 characters. How are long sessions summarised? | Answered: prompts and each reply's first sentence are sent; tool calls are not (ARD-K). | cicidi | no |
| QUES-S | When the user accepts an offered method, what does the page do? | Answered by the owner on 2026-12-14: it goes to the proposed skills that wait for approval (ARD-CP, DSGN-L). | cicidi | no |
| QUES-CN | Is `coworker analytics search` the right name for the search command (DSGN-DR)? | Answered by the owner on 2026-12-25: no, the command is `ww search` (ARD-DK). | cicidi | no |
| QUES-CO | Should the first version of the session search have a full-text index? Reading every message answers in 7 to 13 ms on the owner's database; an index would answer in under 1 ms and give a score for the order, at 50 MB and with the costs DSGN-DN lists. | Answered by the owner on 2026-12-25: no index (ARD-DN). One can be added later behind the same command. | cicidi | no |
| QUES-CP | Should a session's opening note send Claude to the session search, beside or instead of the memory search? | Answered by the owner on 2026-12-25: the note names `ww search` (ARD-DN, DSGN-DV). The memory search was removed from it the same day. | cicidi | no |
| QUES-CQ | Must all terms of a query stand in one message, or may they be spread over a session (DSGN-DP)? | Answered by the owner on 2026-12-25: one message (ARD-DN). | cicidi | no |
| QUES-CR | Is redaction by fixed patterns enough for text of other sessions that Claude reads through `ww search` (DSGN-DO)? | Answered by the owner on 2026-12-25: yes for the first version (ARD-DN). It is what the handoff and the outcome summary use. | cicidi | no |

## Reversibility

A summary can be written again, and the earlier one is then gone. The search stores nothing.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created as the entry of the sub-feature (ARD-DO); the open questions came from the analytics-dashboard design |
