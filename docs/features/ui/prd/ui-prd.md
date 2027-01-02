---
feature: ui
type: prd
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# UI — PRD

## Overview

walter-worker shows its user what happens in three places: the status bar under the prompt of Claude Code, the dashboard in a browser, and the dashboard in a terminal. Until 2026-12-26 they were specified in different features: the status bar in core-cli, the two dashboards in analytics-dashboard. This feature holds the three together, in the order of their importance to the owner (ARD-A). It says what is the same in all three; each sub-feature says what its own place shows.

## Goals and Success Metrics

| Goal | How we know it is met |
|---|---|
| One place for what the user sees | Every requirement about something drawn on a screen is in one of the three sub-features |
| The three agree | A figure of one session is the same in the status bar, in the web dashboard and in the terminal dashboard |

## User Stories

- As the owner, I look at the bar under the prompt and know which project, feature, model and cost I am working with, without opening anything.
- As the owner, I open the dashboard in a browser or in a terminal and see the same sessions with the same figures.

## Functional Requirements

| ID | Requirement |
|---|---|
| **PRD-A** | The Claude status bar comes first: its requirements are met before new work on the dashboards ([claude-status-bar](../features/claude-status-bar/prd/claude-status-bar-prd.md)). |
| **PRD-B** | A figure that more than one of the three shows is worked out in one place, and the others read it. |
| **PRD-C** | All three use the colors the owner calls Benjamin Blue: deep blue `#102D46` as the background, yellow `#F2C94C` for what is active, green `#5F8D4E`, orange `#D98A3A` and red `#B95547`. |
| **PRD-D** | None of the three sends anything off the machine by itself. Only when the user asks for the summary of a session does the text of that session go to the model that [install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-D allows. |
| **PRD-E** | The web dashboard and the terminal dashboard have one look: the same thing has the same color in both, and each color is defined in one place. A sample page in each shows every part in every state, drawn by the code that draws the pages. |
| **PRD-F** | What the web page shows of a session, the terminal shows too. The project's name stands on a colored background in both, so it is seen before the names of the sessions. |
| **PRD-G** | The left column of both is a row of keys. The key of the open page looks pressed in, and it is plain to see when the column has the keyboard. |
| **PRD-H** | In both, the signs of working and waiting blink, the state is marked by a small moving figure, and a card that changes its place glides to the new one. Anyone who does not want movement can turn it off. |
| **PRD-I** | Every card of a running session, in both and in every view, says things in the same order: the name of the terminal's tab (WezTerm or iTerm2), the project or the name of its worktree without the path, the session's name and agent, what the user and Claude said last, and then what the Claude status bar shows. |
| **PRD-J** | In the terminal the arrow keys lead from card to card in all four directions, and it is plain to see which card is chosen. |
| **PRD-K** | One look at a card tells what the user said from what Claude said, in the same way in both: each side has its own background, its own side of the card and a bar in its color, a thin line stands between them, and only the user's words are in italics. The words have a contrast of at least 4.5 to 1. In the terminal a card grows by that line only, apart from words that wrap anew (ARD-E). |

## Out of Scope

- tmux: its status bar, session names, save and restore are the feature [tmux](../../tmux/prd/tmux-prd.md).
- A drawing in Figma or a like program (ARD-C).
- A fifth state, or red as the color of a state (ARD-C).

## Resources Needed

- **Limits:** a terminal has cells and no pixels, so its effects are simpler than the web page's, but it leaves out no data because of that.
- **Preferences:** the status bar first, then the web dashboard, then the terminal dashboard.
- **Time:** not apply; the owner set no date.
- **Resources:** the owner's Linux machine; a Mac, to test there.
- **Tools:** Claude Code, a browser, a terminal with 256 colors.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | Resources: a Mac instead of macOS runners (walter-worker ARD-N) |
| 0.3 | 2026-12-26 | PRD-D names the one exception, the summary that the user asks for |
| 0.4 | 2026-12-26 | PRD-E to PRD-H: one look, the project, the keys, the movement (ARD-C) |
| 0.5 | 2026-12-26 | PRD-I and PRD-J: the order on a card, the arrow keys (ARD-D) |
| 0.5.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.6.0 | 2026-12-28 | PRD-K: the two sides of the talk (ARD-E, cicidi/walter-worker#270) |
