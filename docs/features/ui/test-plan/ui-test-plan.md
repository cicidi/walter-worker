---
feature: ui
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# UI — Test Plan

## Test Cases

| ID | Covers | Case | Test | Result |
|---|---|---|---|---|
| **TST-A** | PRD-A | Every identifier that the dashboard's documents defined before the move is defined once after it | By program: the identifiers of both states are compared | pass 2026-12-26 |
| **TST-B** | PRD-A | The links between the documents and between the pages work as before the move | By program: the list of dead links before and after | pass 2026-12-26 |
| **TST-C** | PRD-B | The dashboard shows the cost and the size of the context that the status bar kept | `tests/python/test_status_line.py` | pass 2026-12-25 |
| **TST-D** | PRD-B | The terminal dashboard shows the figures of the web dashboard's functions | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-E** | PRD-C, PRD-D | The colors in use are those of the palette, and nothing is sent | By reading the code | pass 2026-12-26: the five colors are in the terminal dashboard and tmux, their nearest ones in `COLORS` of `draw_status.py`, beside shades of them; only the summary the user asks for leaves the machine |
| **TST-F** | PRD-E, PRD-F | `look.py` and `app.css` have the same colors, and no other file of the dashboards writes one; a state, a stage, a kind of document, the project and each item of the status block have the same color in both; every item of a web card is on the terminal's card | `tests/tui/test_look.py` | pass 2026-12-26 |
| **TST-G** | PRD-E, PRD-F | The two sample pages and the Live pages side by side, with real sessions, look alike; the project is seen first | By hand, with screenshots, by the lead and then by the owner | not run |
| **TST-H** | PRD-G | On both dashboards, the open page's key alone looks pressed in; with the keyboard in the column, the key under the cursor has another background; at 80 by 24 every page can be reached and seen; mouse and keys work as before | `tests/tui/test_left_column.py`, `tests/browser/test_pages.py` | pass 2026-12-26 |
| **TST-I** | PRD-H | The signs of working and waiting change with their time, the others do not; each state has its figure, and no text moves; a card passes through the places in between; an open card stays; with `TEXTUAL_ANIMATIONS=none` nothing moves; the processor use in tmux with 15 cards, measured before and after, is written down | `tests/tui/test_motion.py`, and by hand in tmux | pass 2026-12-26: 1.86% of one core with 15 cards at 160 by 50, 1.34% before |
| **TST-J** | terminal-dashboard PRD-EI, PRD-EK | A word in the middle of a sentence is completed; Tab takes the rest and goes to the next control when there is none; Enter sends only what was typed; `←` at the start of a text leads to the list and the text is kept; `/` offers commands and skills; Chinese text works | `tests/tui/test_typing.py` | pass 2026-12-26 |
| **TST-K** | PRD-I | On both dashboards, by project and by state, a card says the tab, the project or its worktree, the session and agent (including leads and teammates, folded and open), both last sentences and then the status items, in this order; a long tab name does not cut the state; the tab is found through tmux and without it; nothing fails when the terminal program is missing or answers nonsense | `tests/python/test_live_tabs.py`, `tests/tui/test_cards.py`, `tests/browser/test_pages.py`, `tests/browser/test_look_page.py` | pass 2027-01-02 |
| **TST-L** | PRD-I | On a Mac with iTerm2 the name of the tab stands on the card | By hand, by the owner | not run |
| **TST-M** | PRD-J | The four arrow keys lead to the nearest card on that side, `←` from the first card to the list of pages, `→` from there back to the card chosen last, `↑` from the top row to the views and `↓` back; the chosen card has a thick border | `tests/tui/test_cards.py` | pass 2026-12-26 |
| **TST-N** | PRD-K | `look.py` and `app.css` have the same two backgrounds, different from each other and from the card; both texts reach 4.5 to 1. In both dashboards each side has its bar, its side and its type, Codex like Claude; the line stands between the two in both orders, and one side alone has neither a line nor an empty box. In the terminal a folded card is one row higher than before, and the edges of a box are straight at 60, 100 and 160 columns, with Chinese text too | `tests/tui/test_look.py`, `tests/tui/test_cards.py`, `tests/browser/test_pages.py` | pass 2026-12-28 |
| **TST-O** | PRD-K | The cards of both sample pages in the four states, folded and open, with a card chosen, at a normal and a narrow width: one look tells who said what | By eye, with screenshots | pass 2026-12-28, seen by the AI; the owner has not judged it yet |

## Test Execution Order

TST-A and TST-B with the move, then TST-C to TST-E, then TST-F to TST-O with their tasks.

## Expected Pass Threshold

Every case passes.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-A | TST-A, TST-B, and claude-status-bar's plan |
| PRD-B | TST-C, TST-D |
| PRD-C | TST-E |
| PRD-D | TST-E |
| PRD-E | TST-F, TST-G |
| PRD-F | TST-F, TST-G |
| PRD-G | TST-H |
| PRD-H | TST-I |
| PRD-I | TST-K, TST-L |
| PRD-J | TST-M |
| PRD-K | TST-N, TST-O; web-dashboard TST-EL |


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | TST-D and TST-E pass |
| 0.3 | 2026-12-26 | TST-F to TST-J (ARD-C) |
| 0.4 | 2026-12-26 | TST-K to TST-M (ARD-D) |
| 0.4.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.5.0 | 2026-12-28 | TST-N and TST-O (ARD-E) |
| 0.5.1 | 2026-12-28 | TST-N and TST-O run |
