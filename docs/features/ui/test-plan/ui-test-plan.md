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

## Test Execution Order

TST-A and TST-B with the move, then the rest.

## Expected Pass Threshold

Every case passes.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-A | TST-A, TST-B, and claude-status-bar's plan |
| PRD-B | TST-C, TST-D |
| PRD-C | TST-E |
| PRD-D | TST-E |


## Change Log

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-26 | First version |
| 0.2 | 2026-12-26 | TST-D and TST-E pass |
