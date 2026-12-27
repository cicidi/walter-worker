---
feature: ui
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# UI — Design

Requirements are in the [PRD](../prd/ui-prd.md), decisions in the [decision history](../decision-history/ui-decision-history.md). Terms are in the [walter-worker glossary](../../walter-worker/design/walter-worker-design.md#glossary).

## Problem Statement

What the user sees was specified by the code that draws it: the status bar with the configuration commands, the terminal dashboard as a part of the web dashboard. A reader who asks "what does walter-worker show me" had to know the code first.

## Solution

One feature with three sub-features, one for each place. A sub-feature has no sub-features of its own, so there are two levels (walter-worker ARD-M).

## User Stories

The stories are in the [PRD](../prd/ui-prd.md#user-stories).

## Implementation Decisions

ARD-A and ARD-B in the [decision history](../decision-history/ui-decision-history.md).

## Design

<a id="dsgn-a"></a>

### DSGN-A — The three places

| Order | Sub-feature | Where it is seen | Code |
|---|---|---|---|
| 1 | [claude-status-bar](../features/claude-status-bar/design/claude-status-bar-design.md) | under the prompt of Claude Code | `src/coworker/analytics/draw_status.py`, `ww statusline` |
| 2 | [web-dashboard](../features/web-dashboard/design/web-dashboard-design.md) | a browser, on `localhost:8099` | `src/coworker/dashboard/` |
| 3 | [terminal-dashboard](../features/terminal-dashboard/design/terminal-dashboard-design.md) | a terminal, with `ww dashboard` | `src/coworker/tui/` |

The order is the owner's (PRD-A).

<a id="dsgn-b"></a>

### DSGN-B — One source for a figure

The status bar receives a session's figures from Claude Code and works out the cost and the size of the context. It keeps them in `~/.coworker/analytics/status/<session>.json`, and the web dashboard reads them there. The terminal dashboard calls the functions behind the web pages' addresses and works out nothing itself. This meets PRD-B.

<a id="dsgn-c"></a>

### DSGN-C — Colors

The hex values stand in PRD-C. A place that has only 256 colors uses the nearest one; the table for the status bar is `COLORS` in `draw_status.py`. The status bar and tmux's bar take their colors from the same palette, so the two lines at the foot of the terminal belong together. This meets PRD-C.

None of the three opens a connection to another machine by itself: the status bar runs `git` and `tmux`, the web dashboard listens on this machine only, and the terminal dashboard has no server. The button that writes the summary of a session asks the model through `outcome.py`. This meets PRD-D.

### Sub-problem ownership (子问题归属)

| Sub-problem | Owner | Evidence |
|---|---|---|
| Which three places, and in which order | 人决定 | ARD-A |
| Whether the looks change now | 人决定 | ARD-B |
| Where the dashboard's three former sub-features go | AI 查完人决定 | ARD-A |

## Testing Decisions

Each sub-feature tests what it draws. That the figures agree is tested where they are read: the dashboard's tests read the file the status bar writes.

## Out of Scope

As in the [PRD](../prd/ui-prd.md#out-of-scope).

## Further Notes

Identifiers such as `DSGN-CX` keep their letters when a document moves here, because the code and the pull requests name them.

## Alternatives Considered

- tmux as a fourth sub-feature. Rejected: a feature has at most three (walter-worker ARD-M), and tmux also carries names and restoring, which are not something drawn.
- The dashboard's former sub-features as a third level below web-dashboard. Rejected: the owner wants two levels.

## Drawbacks

Older pull requests, code comments and tickets say `analytics-dashboard`. The name is explained in the web dashboard's design.

## Risks and Mitigations

| Risk | Mitigation |
|---|---|
| Another session writes in the dashboard's documents while they move | They move only after that session's pull request is merged |

## Open Questions

| ID | Question | Answer so far | Owner | Blocking |
|---|---|---|---|---|
| QUES-A | Which improvements of the look and the use of the three come next? | The owner will discuss them later (2026-12-26). | cicidi | no |

## Reversibility

Only documents move. Git keeps the old places.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | DSGN-C: the summary asks a model |
