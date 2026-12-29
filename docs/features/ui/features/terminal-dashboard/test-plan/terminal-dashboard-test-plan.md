---
feature: terminal-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Terminal Dashboard — Test Plan

This is a sub-feature of [ui](../../../design/ui-design.md). It was a part of the test plan of [web-dashboard](../../web-dashboard/test-plan/web-dashboard-test-plan.md) until 2026-12-26 (web-dashboard ARD-DV). It tests the [design part on the terminal](../design/terminal-dashboard-design.md) and the [PRD part](../prd/terminal-dashboard-prd.md). The app runs without a terminal in Textual's test mode, is driven with keys, and reads the known data of the browser tests.

**Identifiers go on from those of the web dashboard, which ended at** TST-GA.

## Test Cases

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-GB** | PRD-EB, PRD-EC, PRD-EG | At 160 by 50 and at 80 by 24 every page opens and says what its data says; every part that folds and one row of every table opens; a page that fails says why and is tried again; a page that comes late takes no key; the Overview loads again only when something changed and nobody uses it; quitting does not wait for a model; without a terminal, or with a name that is not a page, the command refuses | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GC** | PRD-EC | The pages are those of the web's left column: same order, names, groups, and use of the filters | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GD** | PRD-EE, PRD-EG | `/`, words, and Enter list the sessions found; `y` copies the exact resume command; Enter opens the session and Escape goes back; the table fits at five widths | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GE** | PRD-EE | The command of a session that runs now is not copied, from the list or from the opened session, and the list follows when the session ends | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GF** | PRD-EE | A column sorts both ways, and unknown values stand last | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GG** | PRD-EC | A filter holds from page to page, a project's row sets it, and Clear lifts it | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GH** | PRD-EE | A switch writes the rules file; when it cannot, the switch goes back and says why | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GI** | PRD-EE | A draft is approved and another rejected | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GJ** | PRD-EC | The lessons narrow while words are typed | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GK** | PRD-EF | The board groups by project and by state; an opened card stays open in the other view; its documents open, even when the session was started in another checkout; the title of the window counts who waits; a closed session keeps its name; views changed while the board is being laid out, and a machine that needs longer than a poll, still give a whole board | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GL** | PRD-EE, PRD-EF | A button sends its key and the line sends its text, each with the mark of the question; a refusal is shown; what is typed survives a refresh, a new session, a reload, and another page; when the question changes or goes away meanwhile, the text is not sent to another, the keys do nothing, and the text can be taken back; the outcome of an answer is told whatever the board does | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GM** | PRD-EH | A name with escape sequences and markup is shown without the first and with the second as written; so is one that JSON spells in letters, and one in an error message | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GN** | PRD-EB to PRD-ED | On the owner's database, in a real tmux: the pages open, a search finds sessions, a command copied with `y` is in tmux's buffer and resumes a session made for the test, and `q` ends with exit code 0 | By hand | pass 2026-12-26 |
| **TST-GO** | PRD-EE, PRD-EF | When the running sessions cannot be read, the table keeps the last states, no command is copied, and the program goes on; a machine that needs longer than a poll still gets the states | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GP** | PRD-EE | A state that changes leaves the table where it was scrolled to, and a session the table does not hold changes nothing in it | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GQ** | PRD-EF | A suggestion that comes while someone types leaves the text and the cursor as they are; a paste of several lines stays whole; a clock that ticks while cards are made does nothing; a name with a raised digit has its place in the order | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GR** | PRD-EC, PRD-EG | The minute's refresh does not stop an Overview that is loading; words typed after `/` before the page is there go into the search line, even in one burst and while the page arrives, and Enter sends them; a page that ends loading does not take the keys from a line in it | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GS** | PRD-EE | A switch that was saved does not take the keys back from another control; an action that ends after another row was opened rebuilds its own screen, not the one on top | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GT** | PRD-EB, PRD-EC | A folder that may not be read does not hide the specs of the others; only the Overview keeps what was answered | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GU** | PRD-EB | Halves are rounded up as the web page rounds them, and 4.0 is written 4 | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GV** | PRD-EI | The rest comes from Claude Code's suggestion, then the same project, then the others; the right arrow takes it; Enter sends only what was typed; a search is completed from earlier searches, words, and short prompts | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GW** | PRD-EJ | The specs open from project to document in the order of writing, with sub-features beside; a sequence diagram is drawn, including one with Chinese names; one that cannot be drawn shows its source | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GX** | PRD-EK | From four pages, at two sizes, the left arrow leads to the list and the right arrow into the page pointed at; in a text both move the cursor | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GY** | PRD-EF | A page that is left while its data arrives, while a view is drawn, or while a card is made does not end the program; a program that is quit while it asks for the choices of the filters ends without an error; an error on a page that is shown is still raised | `tests/tui/test_tui.py` | pass 2026-12-28 |
| **TST-GZ** | PRD-EE, PRD-EF | A permission prompt shows its whole command; a flagged one has no answers and says why; one that follows another question takes no answer for a moment; a session that runs in the folder of checkouts stands first in its project | `tests/tui/test_tui.py` | pass 2026-12-26 |

## Test Execution Order

`python -m pytest tests/tui` runs with the rest. It needs no browser. TST-GN runs last.

## Expected Pass Threshold

Every case passes. A case that fails stops the delivery of its task.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-EB | TST-GB, TST-GN, TST-GT, TST-GU |
| PRD-EC | TST-GB, TST-GC, TST-GG, TST-GJ, TST-GN, TST-GR, TST-GT; web-dashboard TST-HH, TST-HI |
| PRD-ED | TST-GN |
| PRD-EE | TST-GD, TST-GE, TST-GF, TST-GH, TST-GI, TST-GL, TST-GO, TST-GP, TST-GS |
| PRD-EF | TST-GK, TST-GL, TST-GO, TST-GQ, TST-GY, TST-GZ |
| PRD-EG | TST-GB, TST-GD, TST-GR |
| PRD-EH | TST-GM |
| PRD-EI | TST-GV |
| PRD-EJ | TST-GW |
| PRD-EK | TST-GX |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with TST-GB to TST-GN |
| 0.2 | 2026-12-26 | After an independent review of the code: more cases in TST-GB, TST-GE, TST-GK, TST-GL, and TST-GM |
| 0.3 | 2026-12-26 | TST-GO to TST-GU, after a second review of the code |
| 0.4 | 2026-12-26 | Moved here from the web dashboard's documents (web-dashboard ARD-DV) |
| 0.5 | 2026-12-26 | TST-GV to TST-GX |
| 0.6 | 2026-12-26 | TST-GY, from a failure on macOS in the CI run of master; TST-GZ |
| 0.7 | 2026-12-26 | PRD-EC: the cases of the web dashboard that also run in the terminal |
| 0.7.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.7.2 | 2026-12-28 | TST-GY: quitting while the choices of the filters are asked for |
