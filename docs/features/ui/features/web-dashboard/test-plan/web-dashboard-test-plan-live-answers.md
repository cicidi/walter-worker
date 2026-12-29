---
feature: web-dashboard
type: test-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — Test Plan: answer a waiting session from the page

This is a part of the [test plan](web-dashboard-test-plan-live-sessions.md). It tests the [design part on answers](../design/web-dashboard-design-live-answers.md) and the [PRD part](../prd/web-dashboard-prd-live-answers.md).

## Test Cases

| ID | Covers | What is checked | How it runs | Result |
|---|---|---|---|---|
| **TST-EW** | PRD-DD, PRD-DE | Screens copied from Claude Code 2.1.348 and 2.1.349 give the question, the numbered answers, and the recommended one, for a choice dialog of one and of two questions, and for a permission prompt also the command in its box; each captured permission prompt that cannot be shown whole is flagged and has no answers (ARD-DM; TST-AP of walter-worker-swarm has the rest); a screen with no dialog gives none | `tests/python/test_live_answers.py` | pass 2026-12-26 |
| **TST-EX** | PRD-DG | The live states give `can_send` only to a request from a loopback address, to a loopback name, with no proxy header | `tests/python/test_live_answers.py`, new | pass 2026-12-16 |
| **TST-EY** | PRD-DI | "Reply with A or B", "Pick one", "回复 A 或 B", and "选 A 还是 B" count as waiting; a plain statement does not | `tests/analytics/test_hooks.py`, new cases | pass 2026-12-16 |
| **TST-EZ** | PRD-DE | Lettered and numbered answers, and table rows, are read from a reply, with "(Recommended)", "推荐", "建议选 B", and "I recommend B" marking the recommended one | `tests/python/test_live_answers.py`, new | pass 2026-12-16 |
| **TST-FA** | PRD-DG, PRD-DH, PRD-DJ | The answer route refuses a request without the header (403), one from another machine (403), an answer to a question that has moved on (409), and a text that is too long (422); it sends the right keys for each kind; its log holds no text | `tests/python/test_live_answers.py`, new, with a stand-in for tmux | pass 2026-12-16 |
| **TST-FB** | PRD-DF | In a pane of a throwaway tmux server that runs a stand-in dialog, a number answers it, and pasted text with quotes, `$( )`, and a new line arrives whole and runs nothing | `tests/python/test_live_answers.py`, new, skipped without tmux | pass 2026-12-16 |
| **TST-FC** | PRD-DF, PRD-DG | The card shows the box with the recommended answer marked; a click sends and shows "sent"; a refused answer says why; another machine sees no buttons | `tests/browser/test_pages.py`, new | pass 2026-12-16 |
| **TST-FD** | PRD-DD | The box stays open on a folded card and disappears when the session moves on | `tests/browser/test_pages.py`, new | pass 2026-12-16 |
| **TST-FE** | PRD-DD to PRD-DJ | On a local port that runs the branch, a throwaway Claude session in tmux is answered from its card by a choice, a permission refused with a line of text, a text question, and free text; a request to another name gets no right to send | By hand with Playwright | pass 2026-12-16 |
| **TST-FF** | PRD-DK | The suggestion is read from dim text after the prompt sign and not from typed text; an idle session at its empty prompt gives `ask` of kind `prompt` with it, and a prompt sent to it is pasted and entered | `tests/python/test_live_answers.py`, new | pass 2026-12-16 |
| **TST-FG** | PRD-DK | An idle card shows the suggestion with 💡; → in the empty box or a click fills the box and sends nothing; Send sends | `tests/browser/test_pages.py` `test_an_idle_card_offers_the_suggested_prompt` | pass 2026-12-16 |
| **TST-FH** | PRD-DL | The idle card shows 🧑‍🌾 with its animation, the waiting card 🙋, the working card 🧑‍💻 typing | `tests/browser/test_pages.py` `test_an_idle_card_offers_the_suggested_prompt` | pass 2026-12-16 |
| **TST-HO** | PRD-GE | One table of typed texts, in English and Chinese, with commands and texts without a match, gives the same results from the shared module, the terminal's line and the web request. A prompt or a command that is new is offered without a restart. A request from another machine, through a proxy or without the page's header is refused and gets no prompt text. Nothing typed is logged, and no session is reached | `tests/python/test_completion.py` | pass 2026-12-28 |
| **TST-HP** | PRD-GE | In each kind of line the rest is shown; `→` and Tab take it, and without one Tab goes to the next control; Enter and Send leave it out; Escape hides it. No rest and no key while a sign is composed; an older answer is dropped; a new suggestion moves neither cursor nor rest. The rest stands right behind the text, short or long, at 1600 and 360 pixels, with a contrast of at least 4.5 to 1 | `tests/browser/test_pages.py` | pass 2026-12-28 |
| **TST-HQ** | PRD-GF | Screens copied from Codex 0.154.0 and 0.180.0 give the question, the command and the answers; a forged, cut or unknown one gives the flag and no answers. An edit is shown whole from the session's own file. It gets the flag when no call or two calls are open, when the files differ, when it holds a sign that is not shown, or when the file is missing, double or cut. A command shows its tabs, its folder and its shell, and a sign that is not seen is named. The pane is the one with the exact title in which Codex runs in the foreground. No pane, two panes, a longer or cut title, another program there, two sessions with one title: no answer. A title that changes before the key, before the text or before Enter stops it. Without the setting the card names the line to add. An old mark, another machine, a text with `!` or with a control character, a pane in copy mode or with synchronized panes, and a second answer at the same moment are refused, the last three for Claude Code too; the command is kept nowhere; no command of Claude Code is offered. The page and the terminal dashboard show, name and send it | `tests/python/test_live_answers_codex.py`, `tests/python/test_live_answers.py`, `tests/python/test_completion.py`, `tests/tui/test_board_answers_codex.py`, `tests/browser/test_page_answers_codex.py` | pass 2026-12-28 |
| **TST-HR** | PRD-GF | On a local port, one of two real windows of Codex 0.180.0 behind its server is answered from its card, on the page and in `ww dashboard`: allowed, refused, refused with a text, a text question, a new prompt; then the same for the other window on the page. The window that is not meant stays as it was each time. A session in two windows and one left with `/new` take nothing. In 0.180.0 and 0.154.0: two edits of the same file in one reply, an edit with a line like Codex's own, three answers at once, an answer from the page and one from another process, copy mode, synchronized panes, a text that ends its paste | By hand with Playwright and with mouse and keys in tmux, with a stand-in for the model service | pass 2026-12-28 |

## Test Execution Order

The automated cases run with the rest: `python -m pytest tests/python tests/analytics tests/browser`. TST-FE and TST-HR run last, on the branch's dashboard before the merge.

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
| PRD-GE | TST-HO, TST-HP |
| PRD-GF | TST-HQ, TST-HR |
| PRD-EW | TST-GZ; on the page `test_pages.py` `test_a_permission_prompt_shows_its_command_and_a_new_one_takes_no_click_at_once` |

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-16 | Created with TST-EW to TST-FE |
| 0.2 | 2026-12-16 | Added TST-FF to TST-FH |
| 0.3 | 2026-12-16 | Added TST-FI |
| 0.4 | 2026-12-16 | TST-FH checks working's figure (ARD-DH) |
| 0.5 | 2026-12-25 | TST-EW notes that ARD-DM changes it; the new cases are TST-AP of walter-worker-swarm until its IMPL-S is built |
| 0.6 | 2026-12-26 | Moved from a part of the analytics-dashboard test plan (ARD-DO); TST-FI, the wave of a skill's use, is in usage-graphs |
| 0.7 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.8 | 2026-12-26 | TST-EW reads the command of a permission prompt and the flag, built by IMPL-S of walter-worker-swarm |
| 0.9 | 2026-12-26 | Traceability of PRD-EW |
| 0.9.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.10.0 | 2026-12-28 | TST-HO and TST-HP |
| 0.11.0 | 2026-12-28 | TST-HQ and TST-HR |
| 0.11.1 | 2026-12-28 | TST-HQ and TST-HR: edits, the lock, copy mode and control characters |
| 0.11.2 | 2026-12-28 | TST-HQ: tabs, the folder and the shell of a command |
