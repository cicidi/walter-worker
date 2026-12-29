---
feature: web-dashboard
type: impl-plan
state: draft
health: active
owner: cicidi
last_verified: 2026-12-28
---

# Web Dashboard — Implementation Plan, part 04 (answer a waiting session from the page)

This is a part of the [implementation plan](web-dashboard-impl-plan-02-live-sessions.md). It builds the [design part on answers](../design/web-dashboard-design-live-answers.md). Tracker ticket cicidi/agent-job-tracker#76.

## Global Constraints

Nothing is typed into a pane except by the answer route of DSGN-DH, and only after the checks of DSGN-DI. Text sent is never written to a log or a file. Tests never press keys in a real Claude session: they use a pane of their own in a throwaway tmux server, or a stand-in for tmux.

## Acceptance Criteria

Every case of the [test plan part](../test-plan/web-dashboard-test-plan-live-answers.md) passes, and on port 8099 a throwaway session in tmux is answered from its card in each of the four ways.

## Execution order

The read side goes first: IMPL-DL reads what a session waits on and IMPL-DM finds text questions and their answers. IMPL-DN sends answers, and IMPL-DO draws them on the card.

## IMPL-DL — Read the dialog from the pane

**状态：** 已完成 2026-12-16（PR #130）

The live states keep each pane's tmux id beside its place, as PR #80 did. For a waiting session in tmux the server reads the pane's screen and finds the dialog at its foot (DSGN-DF): a choice dialog of one or more questions, or a permission prompt with its tool and purpose line but not its command. Each question gets the mark of DSGN-DF. The live states carry it as `ask`, with `can_send` true only for a request from this machine (DSGN-DI). Changed later: under ARD-DM the command is read and shown on this machine, and IMPL-S of walter-worker-swarm builds that.

**依赖：** 无

**挡住：** IMPL-DN, IMPL-DO

**完成标准：** TST-EW and TST-EX pass.

## IMPL-DM — Text questions and their answers

**状态：** 已完成 2026-12-16（PR #130）

The question finder also takes a reply that asks the owner to pick (DSGN-DJ). The answers and the recommended one are read from the reply (DSGN-DF) and given in `ask` like those of a dialog.

**依赖：** 无

**挡住：** IMPL-DO

**完成标准：** TST-EY and TST-EZ pass.

## IMPL-DN — Send the answer

**状态：** 已完成 2026-12-16（PR #130）

`POST /api/v2/sessions/{id}/answer` does the steps of DSGN-DH after the checks of DSGN-DI, and logs only the kind of answer and the session. The test that the page's source holds no call that changes anything (TST-CH) is changed to allow this one call.

**依赖：** IMPL-DL

**挡住：** IMPL-DO

**完成标准：** TST-FA and TST-FB pass.

## IMPL-DO — The answer box on the card

**状态：** 已完成 2026-12-16（PR #130）

The card draws the box of DSGN-DG, which is open on a folded card too, sends a click or the line of text, and shows "sent" or why it was refused.

**依赖：** IMPL-DL, IMPL-DM, IMPL-DN

**挡住：** IMPL-DP

**完成标准：** TST-FC and TST-FD pass, TST-FE passes by hand on port 8099, and the change is deployed there.

## IMPL-DP — The suggested prompt and the figures

**状态：** 已完成 2026-12-16（PR #131）

The live states read the pane of an idle or ready session too, and give `ask` of kind `prompt` with its `suggestion` (DSGN-DK); the card shows the suggestion and fills the box with it. The state's badge shows the figures of DSGN-DL.

**依赖：** IMPL-DO

**挡住：** IMPL-DR, IMPL-EJ, IMPL-EK

**完成标准：** TST-FF, TST-FG and TST-FH pass, and the change is deployed on port 8099.

## IMPL-DR — Working's figure

**状态：** 已完成 2026-12-16（PR #136）

The working state shows 🧑‍💻 in place of its dot, rocking as if typing (DSGN-DL, ARD-DH).

**依赖：** IMPL-DP

**挡住：** 无

**完成标准：** TST-FH passes, and the change is deployed on port 8099.

## IMPL-EJ — The rest of a typed text

**状态：** 已完成 2026-12-28（commits `cc0ab640`, `8ad5aa80`, `a9891b1f`）

The rules of the terminal dashboard move from `tui/hints.py` to `dashboard/completion.py`, which loads without Textual. A new request gives the page the completed text (DSGN-DK). The page draws the rest over the line and takes the keys (DSGN-DG). Issue cicidi/walter-worker#271.

**依赖：** IMPL-DP

**挡住：** IMPL-EK

**完成标准：** TST-HO and TST-HP pass, and `tests/tui/test_typing.py` passes unchanged.

## IMPL-EK — Answer a session of Codex

**状态：** 已完成 2026-12-28（commits `47824c19`, `7bffdf9f`, `a727a80f`, `a45c3486`, `78c94339`, `a36348e8`）

`answers.py` gets a reader for the screen of Codex, and `live.py` finds the pane by its title (DSGN-EG). `codex_title.py` holds the setting for it, which `ww setup` offers to write. `send` pastes the answer to a text question, refuses a text with `!` and looks at the line after Enter. The text of an edit or a command comes from `open_calls` in `analytics/codex.py`. `answer` in `live.py` holds the lock of the pane (DSGN-DH). The empty line names the agent, and the completion offers Codex no command. The line on the page takes the next prompt also when a reply came between two looks at the session. Issue cicidi/walter-worker#275.

**依赖：** IMPL-DP, IMPL-EJ

**挡住：** 无

**完成标准：** TST-HQ and TST-HR pass, and the cases that `tests/python/test_live_answers.py` had before pass unchanged.

## Change Log

| Version | Date | Description |
|---|---|---|
| 0.1 | 2026-12-16 | Created with IMPL-DL to IMPL-DO |
| 0.2 | 2026-12-16 | Added IMPL-DP |
| 0.3 | 2026-12-16 | Added IMPL-DQ |
| 0.4 | 2026-12-16 | IMPL-DQ done (PR #132) |
| 0.5 | 2026-12-16 | Added IMPL-DR |
| 0.6 | 2026-12-16 | IMPL-DR done (PR #136) |
| 0.7 | 2026-12-25 | IMPL-DL notes ARD-DM |
| 0.8 | 2026-12-26 | Moved from part 05 of the analytics-dashboard implementation plan (ARD-DO); IMPL-DQ, the wave of a skill's use, is in usage-graphs |
| 0.9 | 2026-12-26 | Moved into web-dashboard as a part (ARD-DV) |
| 0.9.1 | 2026-12-27 | Wording made plainer with humanizer; no change of meaning |
| 0.10.0 | 2026-12-28 | IMPL-EJ, done |
| 0.11.0 | 2026-12-28 | IMPL-EK, done |
| 0.11.1 | 2026-12-28 | IMPL-EK: the source of an edit and the lock |
