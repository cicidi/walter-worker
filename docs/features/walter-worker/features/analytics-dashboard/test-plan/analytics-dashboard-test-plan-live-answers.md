---
feature: analytics-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-26
---

# Analytics Dashboard — Test Plan: live answers

This is a part of the [test plan](analytics-dashboard-test-plan.md). It tests the [design part on live answers](../design/analytics-dashboard-design-live-answers.md) and the [PRD part](../prd/analytics-dashboard-prd-live-answers.md).

**Identifiers go on from the part on live cards,** which ends at TST-EV.

## Test Cases

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-EW** | PRD-DD, PRD-DE | Screens copied from Claude Code 2.1.348 and 2.1.349 give the question, the numbered answers, and the recommended one, for a choice dialog of one and of two questions, and for a permission prompt also the command in its box; each captured permission prompt that cannot be shown whole is flagged and has no answers (ARD-DM; TST-AP of walter-worker-swarm has the rest); a screen with no dialog gives none | `tests/python/test_live_answers.py` | pass 2026-12-26 |
| **TST-EX** | PRD-DG | The live states give `can_send` only to a request from a loopback address, to a loopback name, with no proxy header | `tests/python/test_live_answers.py`, new | pass 2026-12-16 |
| **TST-EY** | PRD-DI | "Reply with A or B", "Pick one", "回复 A 或 B", and "选 A 还是 B" count as waiting; a plain statement does not | `tests/analytics/test_hooks.py`, new cases | pass 2026-12-16 |
| **TST-EZ** | PRD-DE | Lettered and numbered answers, and table rows, are read from a reply, with "(Recommended)", "推荐", "建议选 B", and "I recommend B" marking the recommended one | `tests/python/test_live_answers.py`, new | pass 2026-12-16 |
| **TST-FA** | PRD-DG, PRD-DH, PRD-DJ | The answer route refuses without the header (403), from another machine (403), to a moved-on question (409), and an over-long text (422); it sends the right keys for each kind; its log holds no text | `tests/python/test_live_answers.py`, new, with a stand-in for tmux | pass 2026-12-16 |
| **TST-FB** | PRD-DF | In a pane of a throwaway tmux server that runs a stand-in dialog, a number answers it, and pasted text with quotes, `$( )`, and a new line arrives whole and runs nothing | `tests/python/test_live_answers.py`, new, skipped without tmux | pass 2026-12-16 |
| **TST-FC** | PRD-DF, PRD-DG | The card shows the box with the recommended answer marked; a click sends and shows "sent"; a refused answer says why; another machine sees no buttons | `tests/browser/test_pages.py`, new | pass 2026-12-16 |
| **TST-FD** | PRD-DD | The box stays open on a folded card and goes when the session moves on | `tests/browser/test_pages.py`, new | pass 2026-12-16 |
| **TST-FE** | PRD-DD to PRD-DJ | On a local port that runs the branch, a throwaway Claude session in tmux is answered from its card by a choice, a permission refused with a line of text, a text question, and free text; a request to another name gets no right to send | By hand with Playwright | pass 2026-12-16 |
| **TST-FF** | PRD-DK | The suggestion is read from dim text after the prompt sign and not from typed text; an idle session at its empty prompt gives `ask` of kind `prompt` with it, and a prompt sent to it is pasted and entered | `tests/python/test_live_answers.py`, new | pass 2026-12-16 |
| **TST-FG** | PRD-DK | An idle card shows the suggestion with 💡; → in the empty box or a click fills the box and sends nothing; Send sends | `tests/browser/test_pages.py` `test_an_idle_card_offers_the_suggested_prompt` | pass 2026-12-16 |
| **TST-FH** | PRD-DL | The idle card shows 🧑‍🌾 with its animation, the waiting card 🙋, the working card 🧑‍💻 typing | `tests/browser/test_pages.py` `test_an_idle_card_offers_the_suggested_prompt` | pass 2026-12-16 |
| **TST-FI** | PRD-DM | A time falls in the right one of 13 rolling weeks, or none; each skill row has a wave of 13 points after Last used | `tests/python/test_dashboard_v2.py` `test_the_trend_of_a_skill_goes_by_week`, `tests/browser/test_pages.py` `test_each_skill_has_its_wave_of_the_last_three_months` | pass 2026-12-16 |

## Test Execution Order

The automated cases run with the rest: `python -m pytest tests/python tests/analytics tests/browser`. TST-FE runs last, on the branch's dashboard before the merge.

## Expected Pass Threshold

Every case passes. A case that fails stops the delivery of its task.

## Traceability

| Requirement | Cases |
|---|---|
| PRD-DD | TST-EW, TST-FD, TST-FE |
| PRD-DE | TST-EW, TST-EZ, TST-FE |
| PRD-DF | TST-FB, TST-FC, TST-FE |
| PRD-DG | TST-EX, TST-FA, TST-FC, TST-FE |
| PRD-DH | TST-FA, TST-FE |
| PRD-DI | TST-EY, TST-FE |
| PRD-DJ | TST-FA, TST-FB, TST-FE |
| PRD-DK | TST-FF, TST-FG |
| PRD-DL | TST-FH |
| PRD-DM | TST-FI |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-16 | Created with TST-EW to TST-FE |
| 0.2 | 2026-12-16 | Added TST-FF to TST-FH |
| 0.3 | 2026-12-16 | Added TST-FI |
| 0.4 | 2026-12-16 | TST-FH checks working's figure (ARD-DH) |
| 0.5 | 2026-12-25 | TST-EW notes that ARD-DM changes it; the new cases are TST-AP of walter-worker-swarm until its IMPL-S is built |
| 0.6 | 2026-12-26 | TST-EW reads the command of a permission prompt and the flag, built by IMPL-S of walter-worker-swarm |
