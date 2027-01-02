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

The specifications of what the user sees were grouped by the code that draws it: the status bar with the configuration commands, the terminal dashboard as a part of the web dashboard. A reader who asks "what does walter-worker show me" had to know the code first.

## Solution

One feature with three sub-features, one for each place. A sub-feature has no sub-features of its own, so there are two levels (walter-worker ARD-M).

## User Stories

The stories are in the [PRD](../prd/ui-prd.md#user-stories).

## Implementation Decisions

ARD-A and ARD-C to ARD-E in the [decision history](../decision-history/ui-decision-history.md).

## Design

<a id="dsgn-a"></a>

### DSGN-A — The three places

| Order | Sub-feature | Where it is seen | Code |
|---|---|---|---|
| 1 | [claude-status-bar](../features/claude-status-bar/design/claude-status-bar-design.md) | under the prompt of Claude Code | `src/ww/analytics/draw_status.py`, `ww statusline` |
| 2 | [web-dashboard](../features/web-dashboard/design/web-dashboard-design.md) | a browser, on `localhost:8099` | `src/ww/dashboard/` |
| 3 | [terminal-dashboard](../features/terminal-dashboard/design/terminal-dashboard-design.md) | a terminal, with `ww dashboard` | `src/ww/tui/` |

The order is the owner's (PRD-A).

<a id="dsgn-b"></a>

### DSGN-B — One source for a figure

The status bar receives a session's figures from Claude Code and works out the cost and the size of the context. It keeps them in `~/.ww/analytics/status/<session>.json`, and the web dashboard reads them there. The terminal dashboard calls the functions behind the web pages' addresses and works out nothing itself. This meets PRD-B.

<a id="dsgn-c"></a>

### DSGN-C — Colors

The hex values are in PRD-C. A place that has only 256 colors uses the nearest one; the table for the status bar is `COLORS` in `draw_status.py`. The status bar and tmux's bar take their colors from the same palette, so the two lines at the foot of the terminal belong together. This meets PRD-C.

None of the three opens a connection to another machine by itself: the status bar runs `git` and `tmux`, the web dashboard listens on this machine only, and the terminal dashboard has no server. The button that writes the summary of a session asks the model through `outcome.py`. This meets PRD-D.

<a id="dsgn-d"></a>

### DSGN-D — One look

`src/ww/look.py` holds the colors by their meaning: the background and text colors, the four states, the stages of a feature, the kinds of a document, the project, and the items of the status block. The values are those the web page has now. The terminal takes them from there, for `blocks.py` and as variables of `app.tcss`. The web page keeps its variables in `app.css`, because it is a plain file; a test compares the two and fails when one differs. No other file of the two dashboards writes a color as a number, with three exceptions: black and white shadows, the icon of the web page, which cannot read a variable, and the background of a tmux session's name, which is worked out from the name. This implements PRD-E.

What was said last has these colors, in `SIDE` of `look.py`. A session of Codex has those of Claude's side.

| Side | Background | Words, and their contrast on it | Bar |
|---|---|---|---|
| The user | `you-ground`, bluish | `you`, 10.7 to 1 | `sky` |
| Claude | `claude-ground`, a warm brown | `claude-ink`, 5.9 to 1 | `claude` |

The words of Claude's side are lighter than `claude`, which reaches only 3.9 to 1 on that background. The backgrounds let nothing shine through, so the contrast is the same on a chosen card. The background of a chosen card in the terminal is close to the user's; there the bar shows where the box is. This implements the colors of PRD-K.

The states keep their colors: working sky, waiting crayon, ready forest, idle grey (web-dashboard PRD-CD). A project's name stands on a background of one color, the same in both, chosen so that the text has a contrast of 4.5 to 1 or more. This implements PRD-F.

The sample page is the address `/dashboard/#/look` on the web, to which `/dashboard/look` leads, and `ww dashboard look` in the terminal. Neither is in the left column. The sample page calls the functions that draw the real pages, gives them made-up data, and shows every part in every state: the keys of the left column, the cards in the four states, the stages, the kinds of documents, the bars, a table, and the lines to type in.

### DSGN-E — The left column

Each page is drawn as a key with a light edge at the left and a dark one at the right, so it stands out. The key of the open page looks pressed in: it has a darker background, dark edges above and at the left, light ones below and at the right, and its name in crayon. In the terminal this key is three rows high and the others are one row high, and all stand in one line at the left. When there are not enough rows, the column scrolls. The key of the open page stays in sight, except while the column has the keyboard: then it follows the cursor. When the keyboard leaves the column, the cursor goes back to the open page. When the column has the keyboard, the background of the key under the cursor is clay, starting with the first press of `←`. This implements PRD-G.

### DSGN-F — Movement in the terminal

| What | How |
|---|---|
| The sign of a state | Working blinks once a second, waiting once every two seconds, as on the web page; ready and idle stand still. This applies on the Live page and in the Session history |
| The figure | A few pictures made of characters are shown in turn, one set for each state, with the meanings of web-dashboard PRD-DL. The figure is four cells wide and made of characters, not of emoji, which some terminals draw with another width. The words of the card begin after it, so no text moves |
| A card that changes its place | A picture of the card moves to the new place row by row and column by column in 0.8 seconds, and the card itself is hidden until the picture has landed. An open card that has the keyboard holds the board still, and so does one in which someone types (web-dashboard PRD-CY). An open card without the keyboard stands at its new place at once |

On the Live page one timer drives the signs and the figures, and it stops when no card is in sight. The Session history has a timer of its own for the signs. While a picture is flying, it takes up one core of the processor (measured on 2026-12-26 with 15 cards at 160 by 50); signs and figures cost less than one hundredth of a core. Python's garbage collection is paused during a flight, because a full collection takes up to 0.4 seconds. The flight uses parts of Textual that are not public, so an update of Textual is checked with `tests/tui/test_motion.py`. With `TEXTUAL_ANIMATIONS=none`, which is Textual's own setting, nothing moves and every state still has its sign and its color. The web page follows the browser's setting for reduced motion, as before. This implements PRD-H.

### DSGN-G — The order on a card

| Line | What | Where it comes from |
|---|---|---|
| 1 | The name of the terminal's tab, then the state and the time in it | `src/ww/dashboard/tabs.py` |
| 2 | The project on its ground (DSGN-D). When the folder of the worktree has the project's name in it, such as `shop-checkout`, that folder's name is shown there, without its path | `place` in `live.py` |
| 3 | The session's name, agent and any lead or teammate mark. The web shows a local logo with the agent name on hover and for screen readers. A missing logo and the terminal use text | Live record and team roster |
| 4 | What the user and what Claude said last, the user's at the right and Claude's at the left, with a thin line between them (PRD-K). Whoever spoke last stands below | web-dashboard DSGN-CF, DSGN-DC; terminal-dashboard DSGN-EC |
| 5 | The task of a teammate, the question with its answers, what it does now, the models it asked, and the status block | web-dashboard DSGN-DB, DSGN-DG; walter-worker-swarm DSGN-AG |

The order is the same whether the cards stand by project or by state, and whether a card is folded or open. On the web, the tab, project, tmux session, tmux position and session name each have a field label on their own row. Rows for unavailable values are hidden, and state stays visible when the tab is unknown. Project groups label the project, checkout folder and branch when available. Groups without a project or folder show "no project" or "no folder" as the heading. In the terminal, line 1 is the upper border of the card. When the line is too short, the smaller part of the clock is dropped first, and then the tab's name is cut; the state is never cut. The place in tmux stands in the lower border. The two parts that belong to a state, its sign and its clock, stay in line 1, because they are what the owner looks for first.

The tab is found through the terminal it shows. `wezterm cli list` gives each tab's terminal and name, and `tmux list-clients` gives the terminals in which a tmux session is open; a session outside tmux runs in the tab's terminal itself. iTerm2 is asked with AppleScript, whose [sessions have a `tty` and a `name`](https://iterm2.com/documentation-scripting.html). macOS asks the user once whether that is allowed. When iTerm2 gives nothing, it is left alone for five minutes. A tab without a name of its own shows the title of what runs in it, as WezTerm does. The programs are asked at most every five seconds, on this machine only; one call to WezTerm took 6 milliseconds on 2026-12-26. A session whose tmux session is open in no tab has no name in line 1, and neither does a session in another terminal program. This implements PRD-I.

### Sub-problem ownership (子问题归属)

| Sub-problem | Owner | Evidence |
|---|---|---|
| Which three places, and in which order | 人决定 | ARD-A |
| Whether the looks change now, and in which way | 人决定 | ARD-C |
| Where the colors stand, the shape of a key, the pictures of a figure | AI 决定 | DSGN-D to DSGN-F |
| The order on a card, and the arrow keys | 人决定 | ARD-D |
| How the two sides of the talk are told apart | 人决定 | ARD-E |
| How the name of a tab is found, and what stands there when there is none | AI 决定 | DSGN-G |
| Where the dashboard's three former sub-features go | AI 查完人决定 | ARD-A |

## Testing Decisions

Each sub-feature tests what it draws. Whether the figures agree is tested where they are read: the dashboard's tests read the file the status bar writes.

## Out of Scope

As in the [PRD](../prd/ui-prd.md#out-of-scope).

## Further Notes

Identifiers such as `DSGN-CX` keep their letters when a document moves here, because the code and the pull requests name them.

## Alternatives Considered

- tmux as a fourth sub-feature. Rejected: a feature has at most three (walter-worker ARD-M), and tmux also covers names and restoring, which are not things that are drawn.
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
| QUES-A | Which improvements of the look and the use of the three come next? | Answered by the owner on 2026-12-26: one look, the project, the keys, the movement (ARD-C), and the line to type in (terminal-dashboard PRD-EI, PRD-EK). | cicidi | no |
| QUES-B | Does the name of an iTerm2 tab arrive on a Mac? The code follows iTerm2's description and was not run there. | UNKNOWN; the owner tries it on a Mac (TST-L) | cicidi | no |

## Reversibility

The documents that moved: Git keeps the old places. The look: nothing is stored, so undoing the change brings back the old look.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | DSGN-C: the summary asks a model |
| 0.3 | 2026-12-26 | DSGN-D to DSGN-F: one look, the left column, movement (ARD-C); QUES-A answered |
| 0.4 | 2026-12-26 | DSGN-D to DSGN-F as built (IMPL-B to IMPL-D) |
| 0.5 | 2026-12-26 | DSGN-G: the order on a card and the name of the tab (ARD-D) |
| 0.5.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.2 | 2026-12-27 | The decisions named include ARD-D |
| 0.6.0 | 2026-12-27 | `~/.ww`, `WW_*` and `src/ww` are the names (walter-worker DSGN-L) |
| 0.7.0 | 2026-12-28 | DSGN-D, DSGN-G: the two sides of the talk (ARD-E) |
| 0.8.0 | 2026-12-28 | DSGN-G: the models that a session asked stand in line 5 (cicidi/walter-worker#277) |
| 0.9.0 | 2027-01-02 | DSGN-G: labels for Live card fields and project groups (cicidi/walter-worker#332) |
