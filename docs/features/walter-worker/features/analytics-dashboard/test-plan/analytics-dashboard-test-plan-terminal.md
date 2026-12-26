---
feature: analytics-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Analytics Dashboard — Test Plan: the dashboard in the terminal

This is a part of the [test plan](analytics-dashboard-test-plan.md). It tests the [design part on the terminal](../design/analytics-dashboard-design-terminal.md) and the [PRD part](../prd/analytics-dashboard-prd-terminal.md). The app runs without a terminal in Textual's test mode, is driven with keys, and reads the known data of the browser tests.

**Identifiers go on from the part on session search,** which ends at TST-GA.

## Test Cases

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-GB** | PRD-EB, PRD-EC, PRD-EG | At 160 by 50 and at 80 by 24 every page opens and says what its data says; every part that folds and one row of every table opens; a page that fails says why and is tried again; a page that comes late takes no key; the Overview loads again only when something changed and nobody uses it; quitting does not wait for a model; without a terminal, or with a name that is no page, the command refuses | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GC** | PRD-EC | The pages are those of the web's left column: same order, names, groups, and use of the filters | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GD** | PRD-EE, PRD-EG | `/`, words, and Enter list the sessions found; `y` copies the exact resume command; Enter opens the session and Escape goes back; the table fits at five widths | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GE** | PRD-EE | The command of a session that runs now is not copied, from the list or from the opened session, and the list follows when the session ends | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GF** | PRD-EE | A column sorts both ways, and unknown values stand last | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GG** | PRD-EC | A filter holds from page to page, a project's row sets it, and Clear lifts it | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GH** | PRD-EE | A switch writes the rules file; when it cannot, the switch goes back and says why | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GI** | PRD-EE | A draft is approved and another rejected | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GJ** | PRD-EC | The lessons narrow while words are typed | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GK** | PRD-EF | The board groups by project and by state; an opened card stays open in the other view; its documents open, also when the session was started in another checkout; the title of the window counts who waits; a closed session keeps its name; views changed while the board is laid, and a machine that needs longer than a poll, still give a whole board | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GL** | PRD-EE, PRD-EF | A button sends its key and the line its text, each with the mark of the question; a refusal is shown; what is typed survives a refresh, a new session, a reload, and another page; when the question changes or goes away meanwhile, the text is not sent to another, the keys do nothing, and the text can be taken back; the outcome of an answer is told whatever the board does | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GM** | PRD-EH | A name with escape sequences and markup is shown without the first and with the second as written; so is one that JSON spells in letters, and one in an error message | `tests/tui/test_tui.py` | pass 2026-12-26 |
| **TST-GN** | PRD-EB to PRD-ED | On the owner's database, in a real tmux: the pages open, a search finds sessions, a command copied with `y` is in tmux's buffer and resumes a session made for the test, and `q` ends with exit code 0 | By hand | pass 2026-12-26 |

## Test Execution Order

`python -m pytest tests/tui` runs with the rest. It needs no browser. TST-GN runs last.

## Expected Pass Threshold

Every case passes. A case that fails stops the delivery of its task.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-EB | TST-GB, TST-GN |
| PRD-EC | TST-GB, TST-GC, TST-GG, TST-GJ, TST-GN |
| PRD-ED | TST-GN |
| PRD-EE | TST-GD, TST-GE, TST-GF, TST-GH, TST-GI, TST-GL |
| PRD-EF | TST-GK, TST-GL |
| PRD-EG | TST-GB, TST-GD |
| PRD-EH | TST-GM |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-26 | Created with TST-GB to TST-GN |
| 0.2 | 2026-12-26 | After an independent review of the code: more cases in TST-GB, TST-GE, TST-GK, TST-GL, and TST-GM |
