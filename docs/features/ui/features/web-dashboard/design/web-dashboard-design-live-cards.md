---
feature: web-dashboard
type: design
state: draft
health: active
owner: cicidi
last_verified: 2026-12-15
---

# Web Dashboard — Design: live cards

This is a part of the [web dashboard design](web-dashboard-design.md) and, within it, of the [live sessions design](web-dashboard-design-live-sessions.md), which holds the required sections and the open questions. It says how one card of the Live page looks, folds, and moves. The requirements are PRD-CY to PRD-DC in the [PRD](../prd/web-dashboard-prd-live-sessions.md). The decisions are in the [decision history part 03](../decision-history/web-dashboard-decision-history-03-live-cards.md), and the tasks in the [implementation plan part 03](../impl-plan/web-dashboard-impl-plan-03-live-cards.md). Terms such as card, folded card, status block, stage color, glide, and reduced motion are in the [glossary](../../../../walter-worker/design/walter-worker-design.md#glossary).

Where the data of a card comes from stays in the [board part](web-dashboard-design-live-board.md): the board in DSGN-CE, what was said last in DSGN-CF, and the status line figures in DSGN-CX. Where that part and this one disagree about the look of a card, this part takes precedence.

<a id="dsgn-cz"></a>

## DSGN-CZ — The order of the cards

In both views of the board, the cards of a group are in alphabetical order by the name the card shows. Upper and lower case count the same, and numbers in a name compare by value, so "session 9" stands before "session 10". A session that has no name shows, and is sorted by, "session" followed by the first eight characters of its id. Two cards with the same name are ordered by session id, so the order never flickers between two redraws.

In the view by project a closed session keeps its place among the others, so a change of state moves no card there. The view by state shows no closed session. In that view a card moves when its state puts it in another column, where it takes its place by name. A card the user has open is held in place until the user leaves it (DSGN-DD).

This replaces two earlier rules of DSGN-CE: closed sessions last, and the newest state first in a column (ARD-CT). This implements PRD-CZ.

## DSGN-DA — A card that changes place glides

The board is redrawn every second. When a redraw puts a card in a different place, the card does not jump. It glides from where it was seen to where it now stands. Its path bows upward in an arc whose height in pixels is 20 plus one fifth of the distance, and never more than 90. The glide takes 1.4 seconds, starts slowly, and slows down before it lands. On the way the card grows by 4 percent, tilts by 1.5 degrees, and casts a larger shadow, and all three effects are gone when it lands. Three dashed yellow outlines follow it along the same path, each 0.11 seconds after the one before and fainter than that one. Each outline is taken away when its own trip ends, so the last one disappears about a third of a second after the card has landed. A new glide of the same card does not take away the outlines of the glide before it; they finish their trip.

The owner asked for a movement that is not fast, that reads like a cartoon, and that leaves a trace (ARD-CW). The numbers in this clause are the AI's choice; the owner accepted them on 2026-12-26 (QUES-CK).

| Case | What is seen |
|---|---|
| A card is renamed, or a session comes in before it | The card glides to its new place |
| A card moves to another column or group | The old card is taken away at once, and the card in the new place glides in from where the old one stood |
| A card that is still gliding must move again | It starts the new glide from where it is seen at that moment |
| The page opens, or the view is switched | Nothing glides; the cards are simply drawn |
| Another card opens or folds above it (DSGN-DD) | The card moves with that opening, not with a glide |
| The card itself is open by hover or keyboard focus | It does not move until it is left; then it glides to its new place |
| The user asked for reduced motion | Nothing glides |

This implements PRD-CY.

<a id="dsgn-db"></a>

## DSGN-DB — The status block

A card ends with what the session's status line shows in the terminal, with the same signs. The owner's script prints four lines; the card shows them in three, ordered so that the first line holds what a folded card keeps (DSGN-DD). The owner left three items out: the user and the machine, the changes not yet committed, and the last commit (ARD-CU). An item with nothing to show is not drawn, and a value that was not given is never shown as zero. PR #124 built an earlier order of the same items; IMPL-DH brings the card to this one.

| Line | Sign and label | Value | Where it comes from |
|---|---|---|---|
| 1 | 🤖 model | The model's name | The status line file of DSGN-CX, which the owner's status line script fills |
| 1 | 🧠 effort | low, medium, high, or max | The status line file |
| 1 | 💭 ctx | A bar and the percentage of the context that is used | The session's transcript, as DSGN-CG says |
| 1 | 💰 cost | Dollars | The status line file |
| 1 | 🔄 turns | Prompts so far | The hooks' counts and the database, as DSGN-CB says |
| 1 | 🔧 tool calls | Tool calls so far | The same counts |
| 2 | 📁 project | The project the session's folder belongs to | DSGN-CE |
| 2 | 🎯 feature | The feature, or "none" | DSGN-CH |
| 2 | 🕐 start | The clock time the session began | The time of the last drawing of the status line, less the elapsed time |
| 2 | ⏱️ elapsed | How long the session has run | The status line file, from Claude Code's `total_duration_ms` |
| 2 | ⚡ avg_api | The time spent waiting on the model, divided by the turns | The status line file, from Claude Code's `total_api_duration_ms` |
| 3 | 🌿 branch | The git branch checked out in the session's folder | Read from that folder |
| 3 | ✏️ claude_change | Lines Claude added and removed, or "clean" | The status line file |
| 3 | 📂 | The session's folder, with the home folder written as `~` | The small file the hooks keep for each session |
| 3 | 🪪 session | The name, `#`, and the first eight characters of the id | The list of running sessions that `claude agents --json` prints |

The tmux session name and its window and screen position have separate labeled rows below the project on the card (DSGN-DD). The tmux session's name is a small label with a background color of its own: every card of one tmux session has the same color, and another tmux session has a different one. The color comes from the name, so it is the same on every load (ARD-CZ).

The status line script hands the two times to the hook of DSGN-CX, which keeps them in the same file as the cost. Claude Code counts both times for one run of its process, and in a resumed session they can start again from zero. The hook therefore adds the times of the earlier runs, as DSGN-CX already does for the cost and the lines, so elapsed, start, and avg_api cover the whole session (ARD-CX). The branch is read from the session's folder at every poll, including in a worktree, which is a second checkout of the same repository. When no branch is checked out, the card shows the first eight characters of the commit instead.

A value takes a stage color by its size: green, yellow, orange, or red. The thresholds of cost, effort, turns, elapsed, and avg_api are those of the owner's status line script (`~/.claude/statusline-command.sh`). The context has four colors where the script has three, because the owner asked for green, yellow, orange, and red (ARD-CU).

| Value | Green | Yellow | Orange | Red |
|---|---|---|---|---|
| Context | below 50% | 50% to 69% | 70% to 84% | 85% and more |
| Cost | up to $1 | up to $3 | — | above $3 |
| Effort | low | medium | any other word | high |
| Turns | up to 100 | above 100 | — | — |
| Elapsed | up to 30 minutes | up to one hour | — | above one hour |
| Avg_api | up to 3 seconds | up to 8 seconds | — | above 8 seconds |

The bar of the context runs from green through yellow and orange to red over its whole length, and shows as much of that run as is used. Effort "max" is lilac. Red text is drawn in the lighter red of the theme, because the darker one does not reach the contrast of DSGN-CN on the card.

No item reaches past the edge of the card. A value too long for its line goes on the next line and may break inside a word, which a long folder path needs. On 2026-12-15 the owner saw a folder path run out of the card, because each item was kept on one line whatever its length; this rule removes that fault (IMPL-DF). This implements PRD-DA.

This clause covers PRD-EN.

## DSGN-DC — The two sunken boxes

What the user said last and what Claude said last each stand in a small box of their own. A box has rounded corners and a shadow on its inner edge, so that it looks pressed into the card. Its background differs from the card's and from the other box's; the colors are those of [ui DSGN-D](../../../design/ui-design.md#dsgn-d). The text follows the rules of DSGN-CF: the one who spoke last stands below, a prompt is cut to two lines and a reply to three, and a question is shown whole. A side with nothing to show has no box. The text in a box reaches the contrast of DSGN-CN. This implements PRD-DB.

Claude's box stands at the left with a bar on its left edge, the user's at the right with a bar on its right edge. A box is as wide as its words and at most nine tenths of the card, so the free tenth shows the side also when the words are long. The user's words are in italics. A thin line stands between the boxes, whichever of them is below, and only when there are two. A folded and an open card are the same in this. This implements ui PRD-K; the terminal's form is in [terminal-dashboard DSGN-EC](../../terminal-dashboard/design/terminal-dashboard-design.md).

## DSGN-DD — The folded card and the open card

A card is folded unless something opens it. The folded card shows only what is needed to know where to go next (ARD-CV, ARD-CX).

| Part | Folded | Open |
|---|---|---|
| The terminal's tab, the state and how long the session has been in it, the project or its worktree, the tmux place, and the name, in the order of [ui DSGN-G](../../../design/ui-design.md#dsgn-g--the-order-on-a-card) | shown | shown |
| The two boxes of DSGN-DC | shown | shown |
| What the session is doing now, such as "Edit index.py" or "thinking" | shown | shown |
| The models it asked ([walter-worker-swarm DSGN-AG](../../../../walter-worker-swarm/design/walter-worker-swarm-design-call-record.md#dsgn-ag--the-lines-on-the-card)) | those that run, and those that failed within the last hour, at most three, and one line that counts the others; on a card that waits for the user only that line | all of the last 48 hours, at most twelve, and the line that counts the others |
| Line 1 of the status block: model, effort, context, cost, turns, tool calls | shown | shown |
| The feature, its files, and its progress (DSGN-CQ) | hidden | shown |
| Lines 2 and 3 of the status block | hidden | shown |

The time beside the state is how long the session has been in that state, not the clock time it began (ARD-CV).

The card follows the disclosure pattern of the W3C (https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/). The session's name is a button that says whether the card is open (`aria-expanded`). While the card is folded, its hidden parts cannot be reached with the Tab key and are not read by a screen reader.

| What the user does | What the card does |
|---|---|
| The mouse pointer rests on the card for 200 milliseconds | It opens. A pointer that only passes over the card opens nothing |
| The pointer leaves the card | It folds after 300 milliseconds, unless the pointer comes back first |
| The Tab key reaches the name button, and Enter or Space is pressed | It opens, or folds if it is open |
| Escape is pressed inside an open card | It folds, and the focus goes back to the name button |
| The focus leaves an open card | It folds |
| A tap on a touch screen, where there is no pointer to rest | It opens; a second tap on the card folds it; a tap elsewhere or on another card folds it. A tap on a link of an open card follows the link |

On a touch screen the card ignores hover, because a touch browser keeps a tapped element hovered until something else is tapped.

When a card opens, its hidden parts grow from no height to their full height and fade in, all in about half a second. Folding is the same movement backwards. The cards below are pushed down and pulled up with it, and on a wide window the groups in the rows below move too. While a card is open, its text and numbers still change with every redraw, but the card is not moved to another place. When it folds, it glides to the place the order gives it (DSGN-DA). A user who asked for reduced motion sees the card open and fold at once. This implements PRD-DC.

## 子问题归属

| 子问题 | 归属 | 依据 |
|---|---|---|
| The order of the cards | 人决定 | ARD-CT |
| Which items of the status line a card shows, their lines, and their colors | 人决定 | ARD-CU, ARD-CX |
| What a folded card keeps: the time in the state, the tmux place, the tool calls, what it is doing | 人决定 | ARD-CV, ARD-CX |
| How the keyboard and a touch screen open a card | 人决定 | ARD-CX; https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/ |
| How an open card and the redraw get along | 人决定 | ARD-CX |
| Speed, path, and trail of the glide | AI 查完人决定 | ARD-CW for the direction; the numbers accepted in QUES-CK |
| The two delays of hover, 200 and 300 milliseconds | AI 查 | The AI's choice within ARD-CX; TST-EP tries them by hand |
| Whether a resumed run starts `total_duration_ms` again from zero | AI 查 | UNKNOWN: no resume was watched. ARD-CX makes the figures right either way, as DSGN-CX does for the cost; TST-EQ covers it |
| Existing browser tests that click or measure the files of a card, which a folded card hides | AI 查 | IMPL-DH lists them |
| Long values in other items, such as a branch or a session name | AI 查 | The rule of DSGN-DB covers every item; TST-EK tries a long path, branch, and name |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-15 | Created with DSGN-CZ to DSGN-DD: what PR #124 built, the fault of the long path, tracker ticket 74, and the owner's answers to the spec review (ARD-CT to ARD-CX) |
| 0.2 | 2026-12-15 | The tmux session's name is a colored label (ARD-CZ) |
| 0.3 | 2026-12-26 | Moved from a part of the analytics-dashboard design (ARD-DO) |
| 0.4 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.5 | 2026-12-26 | The clauses name the new requirements PRD-EN |
| 0.6 | 2026-12-26 | QUES-CK answered |
| 0.5 | 2026-12-26 | DSGN-DB, DSGN-DD: the order on a card, and the project in both views (ui IMPL-F) |
| 0.6.1 | 2026-12-27 | The part numbers of the decision history and the plan (03) match their files |
| 0.6.2 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.7.0 | 2026-12-28 | DSGN-DC: a background, a side and a bar for each box, and the line between them (ui ARD-E) |
| 0.8.0 | 2026-12-28 | DSGN-DD: the models that a session asked (cicidi/walter-worker#277) |
| 0.9.0 | 2027-01-02 | DSGN-DB: separate labels for the tmux session and position (cicidi/walter-worker#332) |
