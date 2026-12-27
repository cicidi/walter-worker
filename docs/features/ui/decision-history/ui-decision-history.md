---
feature: ui
type: decision-history
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# UI — Decision History

Decisions about what is the same in the three places. Newest first.

## Decision Log

| ID | Date | Decision |
|---|---|---|
| ARD-C | 2026-12-26 | The two dashboards get one look, described once in this feature with a sample page, and not in Figma. The four states keep their colors; no red state is added. Replaces ARD-B. |
| ARD-B | 2026-12-26 | This round puts existing work in order and changes no look and no function of the dashboards. Improvements are discussed later. |
| ARD-A | 2026-12-26 | One feature `ui` with three sub-features in this order: the Claude status bar, the web dashboard, the terminal dashboard. tmux is a feature of its own. |

## Evidence Appendix

### ARD-C

The owner tried `ww dashboard` on 2026-12-26 (session `8fc81250`) and said that its colors are poorer than the web page's and should be the same, that the project does not stand out, that working and waiting should blink, that the small figures are missing, and that the chosen page in the left column should look pressed in. The effects of the terminal may be simpler, but the data has to be complete, and what matters has to stand out.

The owner asked whether a drawing in Figma or something like it is needed. Rejected: Figma draws pixels and a terminal has cells, a drawing and the code go apart, and those who write the code here read text. Chosen: one table of colors and parts, and a sample page drawn by the code itself.

The owner first remembered red, yellow, green and grey. Shown that the states are blue, yellow, green and grey (web-dashboard ARD-CC), the owner said: no red.

### ARD-B

**Later change.** ARD-C replaces it: the look is now worked on.

The owner, 2026-12-26: most of the features exist already; this is putting earlier work into specifications and some refactoring, and how to improve the UI is a later talk.

Rejected: improving the pages in the same pull request, because a move and a change could then not be told apart.

### ARD-A

The owner asked on 2026-12-26 for one UI feature with three sub-features and named the Claude status bar as the one with the highest priority, before the web dashboard and the terminal one. The owner agreed on the same day to the structure shown: tmux beside it as a feature of its own, and the dashboard's three sub-features (live-sessions, session-history, usage-graphs) as parts of web-dashboard, so that there are two levels.

Changes [walter-worker ARD-M](../../walter-worker/decision-history/walter-worker-decision-history.md#ard-m) in one point: the dashboard is no longer a chapter with three sub-features but one of three.

Rejected: tmux as a fourth sub-feature, and a third level.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
