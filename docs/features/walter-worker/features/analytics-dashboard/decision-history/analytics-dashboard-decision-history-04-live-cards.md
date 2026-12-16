---
feature: analytics-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Analytics Dashboard — Decision History, part 04 (live cards)

This is a part of the [decision history](analytics-dashboard-decision-history.md). It holds the owner's decisions of 2026-12-15 about how a card of the Live page looks, folds, and moves. The behavior is in the [design part on live cards](../design/analytics-dashboard-design-live-cards.md). Choices the AI made and the owner has not confirmed are not here; they are open questions in the [entry design](../design/analytics-dashboard-design.md#open-questions).

**Identifiers go on from part 03,** which ends at ARD-CS.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-CX | 2026-12-15 | The folded card also keeps the tmux place. A card opens by a disclosure button, by a resting pointer, or by a tap, and is not moved while open. Elapsed and model time count every run of a session. |
| ARD-CW | 2026-12-15 | A card that changes place moves there slowly and visibly, like a cartoon, and leaves a trace of its path. |
| ARD-CV | 2026-12-15 | A card is folded until it is hovered, focused, or tapped. Folded, it keeps the state with the time in it, the two sunken boxes, what it is doing, and model, effort, context, cost, turns, and tool calls. |
| ARD-CU | 2026-12-15 | A card shows what the status line shows, with its signs and colors, except the user, the uncommitted change, and the last commit. The context is a bar in green, yellow, orange, and red. |
| ARD-CT | 2026-12-15 | In every group the cards are in the order of the alphabet by session name. |

## Evidence Appendix

### ARD-CX

The spec review of 2026-12-15 found that the folded card of ARD-CV hid the tmux place the PRD's first goal needs, that nothing on a folded card could take the keyboard, that a redraw could move an open card away from the pointer, that a touch browser keeps a tapped card hovered, and that a resumed session restarts the two times. The owner chose, for each, the first of two options: keep the tmux place (and the project in the view by state) on the folded card; follow the W3C disclosure pattern, with Enter, Space, and Escape; hold an open card in place, open it after the pointer rests and fold it after a short grace; on touch, open with a tap and fold with a second tap or a tap elsewhere; and add the times of earlier runs as the hook does for the cost.

Rejected: hiding the tmux place and the project; making the whole card focusable without a button; opening the card as an overlay above the others; a tap that toggles only its own card; leaving the times per run and saying so. Evidence: `raw/review/2026-12-15-spec-review-live-cards-gaps.md`; the owner's answers of 2026-12-15 in session `6cfefe81`; DSGN-DB, DSGN-DD.

### ARD-CW

The owner wanted to see a card travel when cards swap places, for example left and right, and asked that it not be fast, that it look like a cartoon or a video, and that it leave a trace. Before, a card that moved simply stood somewhere else at the next redraw.

Rejected: nothing was weighed against it. The speed, the arc, and the three outlines were chosen by the AI and built in PR #124; whether they are right is QUES-CK. Evidence: the owner's instruction of 2026-12-15 in session `6cfefe81`; DSGN-DA.

### ARD-CV

The owner asked for a short version of each card in tracker ticket 74, written in session `521bd8c8` and passed to session `6cfefe81`. A board of many open cards was too long to see at a glance. The owner then answered four questions in session `6cfefe81`: the time beside the state is how long the session has been in it; the tool calls stay on the folded card; the line of what the session is doing stays too; and besides the mouse, keyboard focus and a tap open a card.

Rejected: the clock time the state began; the tool calls and the doing line only in the open card; a card that opens only with the mouse. Evidence: `gh issue view 74 -R cicidi/agent-job-tracker`; the owner's answers of 2026-12-15 in session `6cfefe81`; DSGN-DC, DSGN-DD.

**后来的修改。** ARD-CX adds the tmux place to what the folded card keeps, and says how the keyboard and a touch screen open it.

### ARD-CU

The owner wanted the card to show all of the status line, signs included, except the GitHub changes, the last commit, and the user. For the context the owner asked for a bar whose colors run green, yellow, orange, red, and for the cost to be colored as in the status line.

Rejected: the status line's own context bar, which has three colors at 50% and 80%; showing the uncommitted change and the last commit, which belong to the folder rather than to the session (DSGN-CX). Evidence: the owner's instructions of 2026-12-15 in session `6cfefe81`; `~/.claude/statusline-command.sh`; DSGN-DB.

### ARD-CT

The owner asked that the cards be ordered by session name in the order of the alphabet. Before, closed sessions went last in the view by project, and in the view by state the session that came to its state last stood first, so a card moved whenever a state changed.

Rejected: keeping closed sessions last; the newest state first in a column. Evidence: the owner's instruction of 2026-12-15 in session `6cfefe81`; DSGN-CZ.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-15 | Created with ARD-CT to ARD-CX |
