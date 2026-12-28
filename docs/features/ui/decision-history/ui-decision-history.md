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
| ARD-E | 2026-12-28 | On a card the user's words and Claude's each get a background of their own, in different colors, with a line between them. The web and the terminal change together; there is no layout for phones. |
| ARD-D | 2026-12-26 | Every card of a running session has one order: the terminal's tab, the project or its worktree, the session's name, what was said last, then the status bar's items. The arrow keys choose a card. |
| ARD-C | 2026-12-26 | The two dashboards get one look, described once in this feature with a sample page, and not in Figma. The four states keep their colors; no red state is added. Replaces ARD-B. |
| ARD-B | 2026-12-26 | This round puts existing work in order and changes no look and no function of the dashboards. Improvements are discussed later. |
| ARD-A | 2026-12-26 | One feature `ui` with three sub-features in this order: the Claude status bar, the web dashboard, the terminal dashboard. tmux is a feature of its own. |

## Evidence Appendix

### ARD-E

The owner could not easily tell the own prompt from Claude's reply on a card. In the terminal both were plain lines in two colors; on the web both boxes had the same background, place and type. The owner wrote it down with its requirements in cicidi/walter-worker#270 and chose the second of the solutions drawn there.

The owner decided the two backgrounds, that both dashboards change together, that phones get no layout of their own, and the line between the sides. The AI proposed two more things and the owner agreed: bars in the terminal, and italics for the user's words only, because replies are longer and read better upright. The exact colors are the AI's and may move to keep the contrast.

Rejected: edges drawn around the boxes in the terminal, which would cost up to four rows a card; another typeface, such as a Chinese running script, which a program in a terminal cannot choose.

**Depends on:** ARD-C (one look for the two dashboards), ARD-D (the order on a card).

### ARD-D

The owner tried the terminal dashboard on 2026-12-26 (session `8fc81250`) and said that the arrow keys cannot choose a card. The owner also said what a card has to say first, on either dashboard: first the project or the name of the project's worktree, without `~/project`, then the session's name, then the last sentence of Claude or of the user, and only then the items of the Claude status bar. A minute later the owner put the name of the WezTerm or iTerm tab before all of these.

The AI's reading, kept beside this order: the state and its clock stay in the first line, and both last sentences are shown, not only the newer one, because they were there before and the owner did not ask to remove them.

The arrow keys did move from card to card before, but one after the other and not sideways, and the chosen card differed only by a slightly lighter background.

### ARD-C

The owner tried `ww dashboard` on 2026-12-26 (session `8fc81250`) and said that its colors are poorer than the web page's and should be the same, that the project does not stand out, that working and waiting should blink, that the small figures are missing, and that the chosen page in the left column should look pressed in. The effects of the terminal may be simpler, but the data has to be complete, and what matters has to stand out.

The owner asked whether a drawing in Figma or something like it is needed. Rejected: Figma draws pixels while a terminal has cells, a drawing and the code drift apart, and those who write the code here read text. Chosen: one table of colors and parts, and a sample page drawn by the code itself.

The owner first remembered red, yellow, green and grey. After being shown that the states are blue, yellow, green and grey (web-dashboard ARD-CC), the owner said: no red.

### ARD-B

**Later change.** ARD-C replaces it: the look is now worked on.

The owner, 2026-12-26: most of the features exist already; this is putting earlier work into specifications and some refactoring, and how to improve the UI is a later talk.

Rejected: improving the pages in the same pull request, because a move and a change could then not be told apart.

### ARD-A

The owner asked on 2026-12-26 for one UI feature with three sub-features and named the Claude status bar as the one with the highest priority, before the web dashboard and the terminal one. The owner agreed on the same day to the structure shown: tmux beside it as a feature of its own, and the dashboard's three sub-features (live-sessions, session-history, usage-graphs) as parts of web-dashboard, so that there are two levels.

This changes [walter-worker ARD-M](../../walter-worker/decision-history/walter-worker-decision-history.md#ard-m) in one point: the dashboard is no longer a chapter with three sub-features but one of three.

Rejected: tmux as a fourth sub-feature, and a third level.


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.4 | 2026-12-26 | ARD-D |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-28 | ARD-E |
