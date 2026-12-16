---
feature: analytics-dashboard
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Analytics Dashboard — Decision History, part 04 (live cards)

This is a part of the [decision history](analytics-dashboard-decision-history.md). It holds the owner's decisions of 2026-12-15 about how a card of the Live page looks, folds, and moves, and the way back on spec pages and the file panel (ARD-CY, ARD-DA, in DSGN-CA and DSGN-CR). The behavior is in the [design part on live cards](../design/analytics-dashboard-design-live-cards.md). Choices the AI made and the owner has not confirmed are not here; they are open questions in the [entry design](../design/analytics-dashboard-design.md#open-questions).

**Identifiers go on from part 03,** which ends at ARD-CS.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-DA | 2026-12-15 | A tile opens its file in a panel that drifts in over the right half of the window, not in a new window. |
| ARD-CZ | 2026-12-15 | On a card the tmux session's name is a colored label; one tmux session has one color, another has another. |
| ARD-CY | 2026-12-15 | Every spec page and file page has a bar at its top that leads to the home page, to every project's specs, and to the dashboard. The list of projects is made anew each time it opens. |
| ARD-CX | 2026-12-15 | The folded card also keeps the tmux place. A card opens by a disclosure button, by a resting pointer, or by a tap, and is not moved while open. Elapsed and model time count every run of a session. |
| ARD-CW | 2026-12-15 | A card that changes place moves there slowly and visibly, like a cartoon, and leaves a trace of its path. |
| ARD-CV | 2026-12-15 | A card is folded until it is hovered, focused, or tapped. Folded, it keeps the state with the time in it, the two sunken boxes, what it is doing, and model, effort, context, cost, turns, and tool calls. |
| ARD-CU | 2026-12-15 | A card shows what the status line shows, with its signs and colors, except the user, the uncommitted change, and the last commit. The context is a bar in green, yellow, orange, and red. |
| ARD-CT | 2026-12-15 | In every group the cards are in the order of the alphabet by session name. |

## Evidence Appendix

### ARD-DA

The owner found the new windows that the tiles opened tiring to look at, and asked for a box that drifts in with a movement, floats over the right half of the screen, has a half see-through ground, fits the size of the screen, and scrolls. It replaces the new tab of DSGN-CR. The owner said the box comes "from left to right" and floats on the right half; the AI read it as a drawer from the right edge, which the owner can change.

Rejected: a new window or tab for every file, as before. Evidence: the owner's message of 2026-12-15 in session 6aa508bf; tracker ticket cicidi/agent-job-tracker#75.

### ARD-CZ

The owner asked that the tmux session's name be a label with a small ground of its own color, the same for one tmux session and different between sessions, the colors chosen at random. The color is worked out from the name, so it looks random but stays the same after a reload.

Rejected: a color drawn anew on each load, which would change under the user's eyes. Evidence: the owner's message of 2026-12-15 in session 6aa508bf.

### ARD-CY

The owner found no way from an SDD page back to the home page, and a spec home that showed one project only. On 8099 the way back was a small pill in the lower right corner of a checkout's pages; the 35 file pages opened from the tiles had none; and the list at `/specs/` was written by hand on 2026-12-13, so its walter-worker card led nowhere.

Rejected: a bigger pill in the same corner (the owner chose the top); changing the SDD builder in the-super-lab, which serves other sites too. Evidence: the owner's answers of 2026-12-15 in session 6aa508bf; tracker ticket cicidi/agent-job-tracker#75.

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
| 0.2 | 2026-12-15 | ARD-CY: a bar at the top of every spec page, and a list of every project's specs |
| 0.3 | 2026-12-15 | ARD-CZ, the tmux label, and ARD-DA, the file panel |
