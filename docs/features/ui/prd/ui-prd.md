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
| **PRD-C** | All three use the colors the owner calls Benjamin Blue: deep blue `#102D46` as the ground, yellow `#F2C94C` for what is active, green `#5F8D4E`, orange `#D98A3A` and red `#B95547`. |
| **PRD-D** | None of the three sends anything off the machine by itself. Only when the user asks for the summary of a session does the text of that session go to the model that [install-and-uninstall](../../install-and-uninstall/design/install-and-uninstall-design.md) DSGN-D allows. |

## Out of Scope

- tmux: its status bar, session names, save and restore are the feature [tmux](../../tmux/prd/tmux-prd.md).
- New looks or new functions of the dashboards. The owner will discuss them later (ARD-B).

## Resources Needed

- **Limits:** this round reorganizes what exists and changes nothing the dashboards show.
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
